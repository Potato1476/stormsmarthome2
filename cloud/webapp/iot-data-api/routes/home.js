'use strict';
/**
 * API cho trang chủ nhà.
 *
 * Khác các endpoint cũ (/api/query…) vốn trả dữ liệu thô đúng như trong bảng,
 * các endpoint ở đây trả DỮ LIỆU ĐÃ TRẢ LỜI CÂU HỎI của người dùng: tháng này
 * hết bao nhiêu tiền, thiết bị nào tốn nhất, nên làm gì. Việc tổng hợp nằm ở
 * máy chủ để trình duyệt trên điện thoại không phải tải hàng nghìn lát dữ liệu.
 */
const express = require('express');
const repo = require('../db/home-repo');
const { calculateBill, distanceToNextTier } = require('../services/tariff');
const energy = require('../services/energy');
const { buildInsights } = require('../services/insights');
const { buildAlerts } = require('../services/alerts');
const forecast = require('../services/forecast');

const tz = require('../services/timezone');

const router = express.Router();

// ── tiện ích ────────────────────────────────────────────────────────────────

/** Bọc handler async: lỗi được chuyển sang middleware thay vì làm treo request. */
const wrap = fn => (req, res, next) => Promise.resolve(fn(req, res, next)).catch(next);

/**
 * Phạm vi dữ liệu của request — LUÔN lấy từ phiên đăng nhập.
 *
 * Trước đây hàm này đọc `?house_id=` từ URL, nghĩa là chỉ cần sửa con số trên
 * thanh địa chỉ là xem được dữ liệu điện của nhà hàng xóm. Giờ tham số URL bị
 * bỏ qua hoàn toàn: mã nhà và mã hộ đến từ cookie phiên đã ký, do máy chủ cấp.
 */
function readScope(req) {
  if (!req.session?.scope) {
    const err = new Error('Bạn cần đăng nhập để xem dữ liệu này.');
    err.status = 401;
    throw err;
  }
  return req.session.scope;
}

function pad(n) { return String(n).padStart(2, '0'); }

/**
 * Ngày tham chiếu THEO GIỜ ĐỊA PHƯƠNG: cho phép ?date=YYYY-MM-DD để xem lại
 * quá khứ và để test. Trả cả các phần đã tách để route không phải gọi
 * getDate()/getMonth() — những hàm đó theo múi giờ máy chủ, không theo người dùng.
 */
function refDay(req) {
  const raw = req.query.date;
  let date = new Date();
  if (raw && /^\d{4}-\d{2}-\d{2}$/.test(raw)) {
    const d = new Date(`${raw}T12:00:00Z`);
    if (!Number.isNaN(d.getTime())) date = d;
  }
  const iso = tz.localDateOf(date);
  const [y, m, d] = iso.split('-').map(Number);
  return { date, iso, y, m, d };
}

/** Khoảng ngày địa phương [from, to] của tháng y/m. */
function monthRange(y, m) {
  return { from: `${y}-${pad(m)}-01`, to: `${y}-${pad(m)}-${pad(energy.daysInMonth(y, m))}` };
}

// Hai hàm dưới đọc fog_household_data / fog_device_data
// (year, month, day, sliceIndex, sumValue, count) rồi lọc theo NGÀY ĐỊA PHƯƠNG.
// Ngày lưu trữ là UTC, nên khoảng truy vấn được nới mỗi đầu một ngày.

/** Các lát mức hộ thuộc khoảng ngày địa phương [from, to]. */
async function householdSlicesLocal(houseId, householdId, from, to) {
  const s = tz.storageDayRange(from, to);
  const rows = await repo.getHouseholdSlices(houseId, householdId, s.from, s.to);
  return energy.inLocalRange(rows, repo.SLICE_GAP, from, to);
}

/** Các lát mức thiết bị thuộc khoảng ngày địa phương [from, to]. */
async function deviceSlicesLocal(houseId, householdId, from, to) {
  const s = tz.storageDayRange(from, to);
  const rows = await repo.getDeviceSlicesForRange(houseId, householdId, s.from, s.to);
  return energy.inLocalRange(rows, repo.SLICE_GAP, from, to);
}

// ── GET /api/home/summary ───────────────────────────────────────────────────
// Câu trả lời cho "tháng này tôi tốn bao nhiêu, có vượt mục tiêu không".
router.get('/summary', wrap(async (req, res) => {
  const { houseId, householdId } = readScope(req);
  const { date: now, iso: today, y, m, d } = refDay(req);
  const dim = energy.daysInMonth(y, m);

  const cur = monthRange(y, m);
  const py = m === 1 ? y - 1 : y, pm = m === 1 ? 12 : m - 1;
  const prev = monthRange(py, pm);

  const [tariff, monthRows, prevRows, setting] = await Promise.all([
    repo.getTariffForHousehold(houseId, householdId, now),
    householdSlicesLocal(houseId, householdId, cur.from, cur.to),
    householdSlicesLocal(houseId, householdId, prev.from, prev.to),
    repo.getSetting(houseId, householdId),
  ]);

  if (!tariff) {
    return res.status(503).json({ error: 'Chưa cấu hình biểu giá điện.' });
  }

  const monthKwh = energy.sumKwh(monthRows, repo.SLICE_GAP);
  const prevKwh = energy.sumKwh(prevRows, repo.SLICE_GAP);
  const byDay = energy.dailyKwhLocal(monthRows, repo.SLICE_GAP);
  // Hôm nay chưa có lát nào → null ("chưa có số"), không phải 0 kWh.
  const todayKwh = byDay.has(today) ? byDay.get(today) : null;

  const daysWithData = byDay.size || d;
  const projection = energy.projectMonth(monthKwh, daysWithData, dim);

  const bill = calculateBill(monthKwh, tariff.tiers, tariff.vat_percent);
  const projectedBill = calculateBill(projection.projectedKwh, tariff.tiers, tariff.vat_percent);
  const prevBill = calculateBill(prevKwh, tariff.tiers, tariff.vat_percent);

  res.json({
    scope: { houseId, householdId, displayName: setting?.display_name || null },
    period: { year: y, month: m, daysInMonth: dim, daysWithData, date: today },
    // Tiền của hôm nay = phần hoá đơn tháng tăng thêm vì hôm nay, nên đã gồm
    // bậc thang lẫn VAT (trước đây trình duyệt nhân với giá biên chưa VAT → thấp 8%).
    today: {
      kwh: todayKwh == null ? null : Math.round(todayKwh * 100) / 100,
      vnd: todayKwh == null ? null
        : bill.total - calculateBill(Math.max(monthKwh - todayKwh, 0), tariff.tiers, tariff.vat_percent).total,
    },
    month: { kwh: bill.kwh, bill },
    projection: { ...projection, bill: projectedBill },
    previousMonth: { kwh: prevBill.kwh, total: prevBill.total },
    comparison: energy.compare(monthKwh, prevKwh),
    budget: setting?.monthly_budget_vnd
      ? {
          amount: setting.monthly_budget_vnd,
          usedPercent: Math.round((bill.total / setting.monthly_budget_vnd) * 100),
          projectedPercent: Math.round((projectedBill.total / setting.monthly_budget_vnd) * 100),
        }
      : null,
    nextTier: distanceToNextTier(monthKwh, tariff.tiers),
    tariff: {
      name: tariff.name, ref: tariff.authority_ref,
      vatPercent: tariff.vat_percent, tiers: tariff.tiers,
    },
  });
}));

// ── GET /api/home/devices ───────────────────────────────────────────────────
// Câu trả lời cho "thiết bị nào ngốn điện nhất".
// Đọc: fog_device_data (deviceId, year, month, day, sliceIndex, sliceGap,
// sumValue, count) + user_device (name, category, room, rated_watt, is_essential).
router.get('/devices', wrap(async (req, res) => {
  const { houseId, householdId } = readScope(req);
  const { date: now, iso: today, y, m } = refDay(req);
  const { from, to } = monthRange(y, m);

  const [tariff, inventory, rows, latest, profiles] = await Promise.all([
    repo.getTariffForHousehold(houseId, householdId, now),
    repo.getDeviceInventory(houseId, householdId),
    deviceSlicesLocal(houseId, householdId, from, to),
    // Công suất "hiện tại" chỉ tính từ lát của hôm qua trở đi (ngày lưu trữ):
    // một số đo cũ hơn thế không còn là hiện tại nữa.
    repo.getLatestDevicePower(houseId, householdId, tz.storageDayRange(today, today).from),
    repo.getDeviceProfiles(houseId, householdId),
  ]);
  if (!tariff) return res.status(503).json({ error: 'Chưa cấu hình biểu giá điện.' });

  const agg = new Map();
  for (const r of rows) {
    if (!(Number(r.count) > 0)) continue;
    const id = Number(r.deviceId);
    if (!agg.has(id)) agg.set(id, { kwh: 0, peakWatt: 0, nightKwh: 0 });
    const a = agg.get(id);
    const kwh = energy.rowKwh(r, repo.SLICE_GAP);
    a.kwh += kwh;
    const avgWatt = Number(r.sumValue) / Number(r.count);
    if (avgWatt > a.peakWatt) a.peakWatt = avgWatt;
    if (tz.isNightSlice(r.sliceIndex, repo.SLICE_GAP)) a.nightKwh += kwh;
  }

  const latestPower = new Map();
  for (const r of latest) {
    const local = tz.toLocal(r.year, r.month, r.day, r.sliceIndex, 1);
    latestPower.set(Number(r.deviceId), {
      watt: Math.round(Number(r.sumValue) / Number(r.count)),
      // lát 1 phút: phút trong giờ không đổi khi quy đổi múi giờ lệch giờ chẵn
      at: `${local.date} ${pad(local.hour)}:${pad(Number(r.sliceIndex) % 60)}`,
    });
  }

  const totalKwh = [...agg.values()].reduce((s, a) => s + a.kwh, 0);
  const totalBill = calculateBill(totalKwh, tariff.tiers, tariff.vat_percent);
  // Chia tiền theo tỉ lệ sản lượng: hoá đơn bậc thang là của cả hộ, không thể
  // tính riêng cho từng thiết bị, nên phân bổ theo tỉ trọng — và nói rõ điều
  // này ở giao diện thay vì để người dùng tưởng là số tuyệt đối.
  //
  // Danh mục lấy từ mọi deviceId từng báo về, KHÔNG từ "có dữ liệu tháng này".
  // Thiết bị không có lát nào trong kỳ trả null (không biết), khác 0 kWh.
  const devices = inventory.map((deviceId) => {
    const p = profiles.get(deviceId);
    const a = agg.get(deviceId);
    return {
      deviceId,
      name: p?.name || `Thiết bị #${deviceId}`,
      category: p?.category || 'khac',
      room: p?.room || null,
      ratedWatt: p?.rated_watt || null,
      isEssential: Boolean(p?.is_essential),
      isNamed: Boolean(p),
      hasDataInPeriod: Boolean(a),
      currentWatt: latestPower.get(deviceId)?.watt ?? null,
      currentAt: latestPower.get(deviceId)?.at ?? null,
      kwh: a ? Math.round(a.kwh * 100) / 100 : null,
      peakWatt: a ? Math.round(a.peakWatt) : null,
      nightKwh: a ? Math.round(a.nightKwh * 100) / 100 : null,
      sharePercent: a && totalKwh > 0 ? Math.round((a.kwh / totalKwh) * 100) : null,
      cost: a && totalKwh > 0 ? Math.round(totalBill.total * (a.kwh / totalKwh)) : null,
    };
  }).sort((x, z) => (z.kwh ?? -1) - (x.kwh ?? -1));

  res.json({
    period: { year: y, month: m },
    totalKwh: Math.round(totalKwh * 100) / 100,
    totalCost: totalBill.total,
    costAllocation: 'Tiền của từng thiết bị được chia theo tỉ trọng sản lượng trên hoá đơn bậc thang của cả hộ.',
    estimateNote: 'Điện năng ước tính từ công suất đo được, không phải số đọc công tơ.',
    devices,
  });
}));

// ── GET /api/home/timeline ──────────────────────────────────────────────────
// Dữ liệu cho biểu đồ: ?range=day|month
// Đọc: fog_household_data (year, month, day, sliceIndex, sumValue, count).
// Điểm không có dữ liệu trả kwh = null để biểu đồ ngắt đường, không vẽ như 0.
router.get('/timeline', wrap(async (req, res) => {
  const { houseId, householdId } = readScope(req);
  const { iso: today, y, m } = refDay(req);
  const range = req.query.range === 'month' ? 'month' : 'day';

  // ?deviceId= : chuỗi theo giờ của riêng một thiết bị (fog_device_data,
  // sumValue/count = W). Chỉ hỗ trợ range=day — đủ cho thẻ chi tiết thiết bị.
  const deviceId = req.query.deviceId == null || req.query.deviceId === ''
    ? null : Number(req.query.deviceId);
  if (deviceId != null && !Number.isInteger(deviceId)) {
    return res.status(400).json({ error: 'deviceId phải là số nguyên.' });
  }

  if (range === 'day') {
    const rows = deviceId == null
      ? await householdSlicesLocal(houseId, householdId, today, today)
      : (await deviceSlicesLocal(houseId, householdId, today, today))
          .filter(r => Number(r.deviceId) === deviceId);
    return res.json({
      range, date: today,
      ...(deviceId != null && { deviceId }),
      points: energy.toHourlySeries(rows, repo.SLICE_GAP, today),
    });
  }

  const { from, to } = monthRange(y, m);
  const rows = await householdSlicesLocal(houseId, householdId, from, to);
  const byDay = energy.dailyKwhLocal(rows, repo.SLICE_GAP);
  const points = Array.from({ length: energy.daysInMonth(y, m) }, (_, i) => {
    const key = `${y}-${pad(m)}-${pad(i + 1)}`;
    return { day: i + 1, kwh: byDay.has(key) ? Math.round(byDay.get(key) * 1000) / 1000 : null };
  });
  res.json({ range, year: y, month: m, points });
}));

// ── GET /api/home/insights ──────────────────────────────────────────────────
// Câu trả lời cho "tôi nên làm gì".
router.get('/insights', wrap(async (req, res) => {
  const { houseId, householdId } = readScope(req);
  const { date: now, y, m, d } = refDay(req);
  const dim = energy.daysInMonth(y, m);
  const { from, to } = monthRange(y, m);

  const [tariff, hhRows, devRows, profiles, setting] = await Promise.all([
    repo.getTariffForHousehold(houseId, householdId, now),
    householdSlicesLocal(houseId, householdId, from, to),
    deviceSlicesLocal(houseId, householdId, from, to),
    repo.getDeviceProfiles(houseId, householdId),
    repo.getSetting(houseId, householdId),
  ]);
  if (!tariff) return res.status(503).json({ error: 'Chưa cấu hình biểu giá điện.' });

  const monthKwh = energy.sumKwh(hhRows, repo.SLICE_GAP);
  const byDay = energy.dailyKwhLocal(hhRows, repo.SLICE_GAP);
  const projection = energy.projectMonth(monthKwh, byDay.size || d, dim);
  const bill = calculateBill(monthKwh, tariff.tiers, tariff.vat_percent);
  const projectedBill = calculateBill(projection.projectedKwh, tariff.tiers, tariff.vat_percent);

  // Công suất NỀN = phân vị 5% của toàn bộ các lát trong tháng: mức điện mà
  // nhà luôn tiêu thụ kể cả lúc gần như không dùng gì.
  //
  // Cố ý KHÔNG lấy mức thấp nhất ban đêm: ở Việt Nam ban đêm là lúc điều hoà
  // chạy mạnh nhất, nên cách đó cho ra con số hàng trăm W và gợi ý sai hoàn
  // toàn. Dùng phân vị thay vì giá trị nhỏ nhất tuyệt đối để một lát nhiễu
  // (mất điện, mất mẫu) không kéo kết quả về 0.
  const wattSamples = [];
  let nightKwh = 0;
  for (const r of hhRows) {
    const avgWatt = Number(r.count) > 0 ? Number(r.sumValue) / Number(r.count) : 0;
    if (avgWatt > 0) wattSamples.push(avgWatt);
    if (tz.isNightSlice(r.sliceIndex, repo.SLICE_GAP)) {
      nightKwh += energy.rowKwh(r, repo.SLICE_GAP);
    }
  }
  wattSamples.sort((a, b) => a - b);
  const standbyWatt = wattSamples.length
    ? wattSamples[Math.floor(wattSamples.length * 0.05)]
    : 0;

  const agg = new Map();
  for (const r of devRows) {
    const id = Number(r.deviceId);
    if (!agg.has(id)) agg.set(id, { kwh: 0, peakWatt: 0 });
    const a = agg.get(id);
    a.kwh += energy.rowKwh(r, repo.SLICE_GAP);
    const w = Number(r.count) > 0 ? Number(r.sumValue) / Number(r.count) : 0;
    if (w > a.peakWatt) a.peakWatt = w;
  }
  const totalDevKwh = [...agg.values()].reduce((s, a) => s + a.kwh, 0);
  const devices = [...agg.entries()].map(([deviceId, a]) => ({
    deviceId,
    name: profiles.get(deviceId)?.name || `Thiết bị #${deviceId}`,
    ratedWatt: profiles.get(deviceId)?.rated_watt || null,
    kwh: a.kwh,
    peakWatt: Math.round(a.peakWatt),
    cost: totalDevKwh > 0 ? Math.round(bill.total * (a.kwh / totalDevKwh)) : 0,
  }));

  res.json({
    insights: buildInsights({
      monthKwh, projectedKwh: projection.projectedKwh,
      budgetVnd: setting?.monthly_budget_vnd || null,
      projectedBill, tiers: tariff.tiers, devices,
      nightKwh, standbyWatt: Math.round(standbyWatt),
      standbyCoverageHours: new Set(hhRows.filter(r => Number(r.count) > 0)
        .map(r => tz.sliceToLocalHour(r.sliceIndex, repo.SLICE_GAP))).size,
      marginalPrice: bill.marginalPrice,
    }),
  });
}));

// ── GET /api/home/alerts ────────────────────────────────────────────────────
// Tính tại chỗ (services/alerts.js), KHÔNG đọc bảng *_notification — topology
// không ghi vào chúng. Đọc: fog_household_data (sumValue = tổng W, sau
// fromRollup), fog_device_data lát 1 phút, user_device.rated_watt,
// user_setting (alert_power_watt, monthly_budget_vnd).
router.get('/alerts', wrap(async (req, res) => {
  const { houseId, householdId } = readScope(req);
  const { date: now, iso: today, y, m, d } = refDay(req);
  const { from, to } = monthRange(y, m);

  const [tariff, monthRows, latest, profiles, setting] = await Promise.all([
    repo.getTariffForHousehold(houseId, householdId, now),
    householdSlicesLocal(houseId, householdId, from, to),
    repo.getLatestDevicePower(houseId, householdId, tz.storageDayRange(today, today).from),
    repo.getDeviceProfiles(houseId, householdId),
    repo.getSetting(houseId, householdId),
  ]);

  // Hoá đơn chỉ cần khi có ngân sách để so; thiếu biểu giá thì bỏ luật ngân sách
  // thay vì trả lỗi cho cả danh sách cảnh báo.
  let bill = { total: 0 }, projectedBill = { total: 0 };
  if (tariff) {
    const kwh = energy.sumKwh(monthRows, repo.SLICE_GAP);
    const days = energy.dailyKwhLocal(monthRows, repo.SLICE_GAP).size || d;
    const proj = energy.projectMonth(kwh, days, energy.daysInMonth(y, m));
    bill = calculateBill(kwh, tariff.tiers, tariff.vat_percent);
    projectedBill = calculateBill(proj.projectedKwh, tariff.tiers, tariff.vat_percent);
  }

  const limit = Math.min(Number(req.query.limit) || 20, 100);
  const alerts = buildAlerts({
    householdRows: monthRows, latestDevices: latest, profiles, setting,
    bill, projectedBill, sliceGap: repo.SLICE_GAP, localDate: today,
  });
  res.json({ alerts: alerts.slice(0, limit) });
}));

// ── GET /api/home/forecast ──────────────────────────────────────────────────
// Dự báo theo giờ cho một ngày, vẽ chồng lên biểu đồ thực đo cùng đơn vị kWh.
// Đọc: fog_forecast (keyStr, forecastValue) CHỈ level='device' — dòng mức hộ
// là dự báo của trung bình một thiết bị (services/forecast.js). Cả hộ = Σ
// dự báo các thiết bị. ?deviceId= để xem một thiết bị.
router.get('/forecast', wrap(async (req, res) => {
  const { houseId, householdId } = readScope(req);
  const { iso: today } = refDay(req);
  const deviceId = req.query.deviceId == null || req.query.deviceId === ''
    ? null : Number(req.query.deviceId);
  if (deviceId != null && !Number.isInteger(deviceId)) {
    return res.status(400).json({ error: 'deviceId phải là số nguyên.' });
  }

  const s = tz.storageDayRange(today, today);
  const days = [s.from, today, s.to];
  const rows = await repo.getDeviceForecasts(houseId, householdId, days, repo.SLICE_GAP);
  const points = forecast.hourlyForecast(rows, repo.SLICE_GAP, today, deviceId);
  const known = points.filter(p => p.forecastKwh != null);

  res.json({
    date: today,
    scope: deviceId == null ? 'household' : 'device',
    deviceId,
    // Không có dòng nào, hoặc toàn 0, thì giao diện ẩn đường dự báo — không tự tính thay
    available: known.length > 0 && known.some(p => p.forecastKwh > 0),
    note: 'Dự báo cho từng lát 30 phút do hệ thống tính từ các lát gần đây của từng thiết bị; '
        + 'cả nhà là tổng dự báo các thiết bị.',
    points,
  });
}));

// ── GET /api/home/tariffs ───────────────────────────────────────────────────
// Danh sách biểu giá để chủ hộ CHỌN cho nhà mình (user_setting.tariff_id).
// Sửa biểu giá là việc của quản trị viên: xem routes/admin.js.
router.get('/tariffs', wrap(async (req, res) => {
  readScope(req);
  res.json({ tariffs: await repo.listTariffs() });
}));

// Endpoint /households (liệt kê mọi hộ) đã bị GỠ BỎ: khi mỗi tài khoản gắn
// với đúng một hộ, việc trả danh sách toàn bộ hộ trong hệ thống vừa vô dụng
// vừa để lộ quy mô và cấu trúc khách hàng.

// ── Thiết bị: đặt tên, phân loại ────────────────────────────────────────────
router.put('/devices/:deviceId', wrap(async (req, res) => {
  const { houseId, householdId } = readScope(req);
  const deviceId = Number(req.params.deviceId);
  const name = String(req.body?.name || '').trim();
  if (!Number.isInteger(deviceId)) {
    return res.status(400).json({ error: 'deviceId phải là số nguyên.' });
  }
  if (!name) {
    return res.status(400).json({ error: 'Tên thiết bị không được để trống.' });
  }
  if (name.length > 80) {
    return res.status(400).json({ error: 'Tên thiết bị tối đa 80 ký tự.' });
  }
  const ratedWatt = req.body?.ratedWatt == null ? null : Number(req.body.ratedWatt);
  if (ratedWatt != null && (!Number.isFinite(ratedWatt) || ratedWatt < 0 || ratedWatt > 100000)) {
    return res.status(400).json({ error: 'Công suất định mức phải từ 0 đến 100000 W.' });
  }
  await repo.upsertDeviceProfile(houseId, householdId, deviceId, {
    name, category: req.body?.category, room: req.body?.room,
    ratedWatt, isEssential: req.body?.isEssential,
  });
  res.json({ ok: true, deviceId, name });
}));

// ── Thiết lập của hộ ────────────────────────────────────────────────────────
router.get('/settings', wrap(async (req, res) => {
  const { houseId, householdId } = readScope(req);
  const [setting, tariff] = await Promise.all([
    repo.getSetting(houseId, householdId),
    repo.getTariffForHousehold(houseId, householdId),
  ]);
  res.json({
    setting: setting || { display_name: null, monthly_budget_vnd: null, alert_power_watt: null },
    tariff,
  });
}));

router.put('/settings', wrap(async (req, res) => {
  const { houseId, householdId } = readScope(req);
  const budget = req.body?.monthlyBudgetVnd;
  if (budget != null && (!Number.isFinite(Number(budget)) || Number(budget) < 0)) {
    return res.status(400).json({ error: 'Mục tiêu chi tiêu phải là số không âm.' });
  }
  const watt = req.body?.alertPowerWatt;
  if (watt != null && (!Number.isFinite(Number(watt)) || Number(watt) < 0)) {
    return res.status(400).json({ error: 'Ngưỡng công suất phải là số không âm.' });
  }
  // Biểu giá được chọn phải tồn tại — nếu không, lựa chọn bị lưu mà tiền vẫn
  // tính theo biểu giá mặc định và người dùng không biết vì sao.
  const tariffId = req.body?.tariffId == null || req.body.tariffId === '' ? null : Number(req.body.tariffId);
  if (tariffId != null && !(Number.isInteger(tariffId) && await repo.getTariffById(tariffId))) {
    return res.status(400).json({ error: 'Biểu giá đã chọn không tồn tại.' });
  }
  await repo.upsertSetting(houseId, householdId, {
    displayName: req.body?.displayName,
    monthlyBudgetVnd: budget == null ? null : Number(budget),
    alertPowerWatt: watt == null ? null : Number(watt),
    tariffId,
  });
  res.json({ ok: true });
}));

// ── Trợ lý hỏi-đáp ──────────────────────────────────────────────────────────
const assistant = require('../services/assistant');
const quota = require('../services/assistant-quota');

router.get('/assistant/status', wrap(async (req, res) => {
  const scope = readScope(req);
  const [q, cost] = await Promise.all([quota.quotaStatus(scope), quota.monthlyCost(scope)]);
  res.json({
    available: Boolean(process.env.GEMINI_API_KEY || process.env.GOOGLE_API_KEY),
    quota: q,
    suggestions: assistant.SUGGESTIONS,
    monthlyUsage: cost,
  });
}));

router.post('/assistant/ask', wrap(async (req, res) => {
  // Phạm vi dữ liệu lấy từ tham số phiên, KHÔNG bao giờ từ nội dung câu hỏi.
  const scope = readScope(req);
  const question = String(req.body?.question || '').trim();
  if (!question) return res.status(400).json({ error: 'Bạn chưa nhập câu hỏi.' });

  // Đệm trước: câu hỏi lặp trong ngày không tốn thêm tiền API.
  const cached = await quota.findCached(scope, question);
  if (cached) {
    await quota.record(scope, question, cached.answer, { fromCache: true });
    return res.json({
      answer: cached.answer, fromCache: true,
      quota: await quota.quotaStatus(scope),
    });
  }

  const status = await quota.quotaStatus(scope);
  if (status.remaining <= 0) {
    return res.status(429).json({
      error: `Bạn đã dùng hết ${status.limit} lượt hỏi trong hôm nay. `
           + 'Lượt mới sẽ được cấp lại vào ngày mai.',
      quota: status,
    });
  }

  try {
    const result = await assistant.ask(scope, question);
    await quota.record(scope, question, result.answer, result);
    res.json({
      answer: result.answer,
      fromCache: false,
      toolsUsed: [...new Set(result.toolsUsed)],
      quota: await quota.quotaStatus(scope),
    });
  } catch (err) {
    if (err instanceof assistant.AssistantError) {
      return res.status(err.code === 'NO_KEY' ? 503 : 400).json({ error: err.message });
    }
    console.error('[assistant]', err);
    res.status(502).json({
      error: 'Trợ lý đang bận. Bạn thử lại sau một lát nhé.',
    });
  }
}));

// ── Xử lý lỗi tập trung ─────────────────────────────────────────────────────
router.use((err, _req, res, _next) => {
  const status = err.status || 500;
  if (status >= 500) console.error('[api/home]', err);
  res.status(status).json({
    error: status >= 500
      ? 'Máy chủ gặp sự cố khi xử lý yêu cầu. Vui lòng thử lại.'
      : err.message,
  });
});

module.exports = router;
