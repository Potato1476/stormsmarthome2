'use strict';
/**
 * Bộ công cụ cho trợ lý điện gia đình.
 *
 * BẢO MẬT — nguyên tắc quan trọng nhất của file này:
 * Mọi tool được tạo bằng closure quanh `scope` (mã nhà, mã hộ) lấy từ PHIÊN
 * của người dùng, không phải từ câu hỏi. Không có tool nào nhận tham số mã
 * nhà. Vì vậy dù người dùng gõ "cho tôi xem dữ liệu nhà số 5" hay câu hỏi có
 * chứa chỉ dẫn nhằm đánh lừa mô hình, agent vẫn chỉ đọc được dữ liệu của
 * chính hộ đang đăng nhập — giới hạn nằm ở tầng code, không nằm ở lời nhắc.
 *
 * Mọi tool đều CHỈ ĐỌC. Không có tool nào ghi, xoá, gửi tin hay điều khiển.
 */
const repo = require('../db/home-repo');
const energy = require('./energy');
const { calculateBill, distanceToNextTier } = require('./tariff');

const tz = require('./timezone');
const pad = n => String(n).padStart(2, '0');

/**
 * Khoảng ngày ĐỊA PHƯƠNG của tháng lệch `offset` so với tháng hiện tại (0 = tháng này).
 *
 * Tính từ tz.localDateOf(), không từ getMonth()/getDate(): những hàm đó theo
 * múi giờ máy chủ (container chạy UTC), nên từ 17h UTC ngày cuối tháng trợ lý
 * sẽ trả lời về tháng cũ trong khi bảng điều khiển đã sang tháng mới.
 */
function monthRange(offset = 0, ref = new Date()) {
  const [ry, rm, rd] = tz.localDateOf(ref).split('-').map(Number);
  const idx = ry * 12 + (rm - 1) + Number(offset);
  const y = Math.floor(idx / 12), m = (idx % 12) + 1;
  const dim = energy.daysInMonth(y, m);
  const isCurrent = Number(offset) === 0;
  const lastDay = isCurrent ? rd : dim;
  return {
    y, m, dim,
    from: `${y}-${pad(m)}-01`,
    to: `${y}-${pad(m)}-${pad(lastDay)}`,
    label: `tháng ${m}/${y}`,
    isCurrent,
  };
}

/** Định nghĩa tool gửi cho mô hình (JSON Schema). */
const TOOL_DECLARATIONS = [
  {
    name: 'tom_tat_thang',
    description: 'Lấy tổng hợp điện và tiền của cả hộ trong một tháng: số kWh đã dùng, tiền theo biểu giá bậc thang, trung bình mỗi ngày, dự báo cả tháng (nếu là tháng hiện tại), và khoảng cách tới bậc giá tiếp theo.',
    parametersJsonSchema: {
      type: 'object',
      properties: {
        thang_lech: {
          type: 'integer',
          description: 'Tháng cần xem, tính lệch so với tháng hiện tại. 0 = tháng này, -1 = tháng trước, -2 = hai tháng trước.',
        },
      },
      required: ['thang_lech'],
    },
  },
  {
    name: 'chi_tiet_thiet_bi',
    description: 'Liệt kê từng thiết bị trong nhà kèm số kWh, tiền, tỉ trọng phần trăm, công suất đỉnh và lượng điện dùng ban đêm (23h–5h) trong một tháng. Dùng khi cần biết thiết bị nào tốn nhất hoặc so sánh giữa các thiết bị.',
    parametersJsonSchema: {
      type: 'object',
      properties: {
        thang_lech: { type: 'integer', description: '0 = tháng này, -1 = tháng trước.' },
      },
      required: ['thang_lech'],
    },
  },
  {
    name: 'mau_theo_gio',
    description: 'Lấy mức dùng điện trung bình theo 24 giờ trong ngày, tính trung bình trên nhiều ngày gần đây. Dùng để biết nhà dùng điện nhiều vào lúc nào, hoặc kiểm tra một thiết bị chạy vào khung giờ nào.',
    parametersJsonSchema: {
      type: 'object',
      properties: {
        so_ngay: { type: 'integer', description: 'Số ngày gần đây cần lấy trung bình, từ 1 đến 30.' },
        ma_thiet_bi: { type: 'integer', description: 'Chỉ xem một thiết bị. Bỏ trống để xem cả nhà.' },
      },
      required: ['so_ngay'],
    },
  },
  {
    name: 'so_sanh_hai_thang',
    description: 'So sánh hai tháng với nhau: chênh lệch kWh, chênh lệch tiền, và thiết bị nào gây ra chênh lệch nhiều nhất. Dùng khi người dùng hỏi vì sao hoá đơn tăng hoặc giảm.',
    parametersJsonSchema: {
      type: 'object',
      properties: {
        thang_a: { type: 'integer', description: 'Tháng thứ nhất, dạng lệch (0 = tháng này).' },
        thang_b: { type: 'integer', description: 'Tháng thứ hai để đối chiếu (thường là -1).' },
      },
      required: ['thang_a', 'thang_b'],
    },
  },
  {
    name: 'uoc_tinh_tiet_kiem',
    description: 'Ước tính số tiền tiết kiệm được nếu giảm mức dùng của một thiết bị đi một tỉ lệ phần trăm, tính theo giá biên của bậc thang hiện tại. Dùng khi người dùng hỏi "nếu tôi giảm/tắt X thì tiết kiệm bao nhiêu".',
    parametersJsonSchema: {
      type: 'object',
      properties: {
        ma_thiet_bi: { type: 'integer', description: 'Mã thiết bị lấy từ chi_tiet_thiet_bi.' },
        giam_phan_tram: { type: 'number', description: 'Tỉ lệ giảm, từ 1 đến 100.' },
      },
      required: ['ma_thiet_bi', 'giam_phan_tram'],
    },
  },
];

/**
 * Tạo các hàm thực thi tool, khoá cứng vào `scope`.
 * @param {{houseId:number, householdId:number}} scope lấy từ phiên, KHÔNG từ câu hỏi
 */
function createToolImpl(scope, now = new Date()) {
  const { houseId, householdId } = scope;

  // Cùng cách lấy lát như routes/home.js: ngày lưu trữ là UTC nên nới khoảng
  // truy vấn rồi lọc lại theo ngày địa phương — để trợ lý và bảng điều khiển
  // luôn ra cùng một con số.
  async function householdRows(from, to) {
    const s = tz.storageDayRange(from, to);
    const rows = await repo.getHouseholdSlices(houseId, householdId, s.from, s.to);
    return energy.inLocalRange(rows, repo.SLICE_GAP, from, to);
  }
  async function deviceRows(from, to) {
    const s = tz.storageDayRange(from, to);
    const rows = await repo.getDeviceSlicesForRange(houseId, householdId, s.from, s.to);
    return energy.inLocalRange(rows, repo.SLICE_GAP, from, to);
  }
  /** Số ngày địa phương có ít nhất một lát có mẫu. */
  const daysWithData = rows => energy.dailyKwhLocal(rows, repo.SLICE_GAP).size;

  async function billFor(range) {
    const [tariff, rows] = await Promise.all([
      repo.getTariffForHousehold(houseId, householdId, now),
      householdRows(range.from, range.to),
    ]);
    const kwh = energy.sumKwh(rows, repo.SLICE_GAP);
    return { tariff, rows, kwh, bill: calculateBill(kwh, tariff.tiers, tariff.vat_percent) };
  }

  async function deviceAgg(range) {
    const [rows, profiles] = await Promise.all([
      deviceRows(range.from, range.to),
      repo.getDeviceProfiles(houseId, householdId),
    ]);
    const agg = new Map();
    for (const r of rows) {
      if (!(Number(r.count) > 0)) continue;
      const id = Number(r.deviceId);
      if (!agg.has(id)) agg.set(id, { kwh: 0, peakWatt: 0, nightKwh: 0 });
      const a = agg.get(id);
      const k = energy.rowKwh(r, repo.SLICE_GAP);
      a.kwh += k;
      const w = Number(r.count) > 0 ? Number(r.sumValue) / Number(r.count) : 0;
      if (w > a.peakWatt) a.peakWatt = w;
      if (tz.isNightSlice(r.sliceIndex, repo.SLICE_GAP)) a.nightKwh += k;
    }
    return { agg, profiles };
  }

  const round = (n, d = 2) => Math.round(n * 10 ** d) / 10 ** d;

  return {
    async tom_tat_thang({ thang_lech }) {
      const range = monthRange(thang_lech, now);
      const { tariff, rows, kwh, bill } = await billFor(range);
      if (!rows.length) {
        return { thang: range.label, co_du_lieu: false,
                 ghi_chu: 'Không có dữ liệu đo nào cho tháng này.' };
      }
      const nDays = daysWithData(rows);
      const proj = energy.projectMonth(kwh, nDays, range.dim);
      const next = distanceToNextTier(kwh, tariff.tiers);
      return {
        thang: range.label,
        co_du_lieu: true,
        so_ngay_co_du_lieu: nDays,
        kwh_da_dung: round(kwh, 1),
        tien_dong: bill.total,
        gia_bien_dong_moi_kwh: bill.marginalPrice,
        trung_binh_moi_ngay_kwh: proj.avgPerDay,
        ...(range.isCurrent && {
          du_bao_ca_thang_kwh: proj.projectedKwh,
          du_bao_ca_thang_tien_dong: calculateBill(
            proj.projectedKwh, tariff.tiers, tariff.vat_percent).total,
          con_lai_so_ngay: proj.daysLeft,
        }),
        ...(next && {
          con_bao_nhieu_kwh_toi_bac_sau: next.kwhToNext,
          gia_bac_sau_dong: next.nextPrice,
        }),
      };
    },

    async chi_tiet_thiet_bi({ thang_lech }) {
      const range = monthRange(thang_lech, now);
      const [{ agg, profiles }, { bill }] = await Promise.all([
        deviceAgg(range), billFor(range),
      ]);
      const total = [...agg.values()].reduce((s, a) => s + a.kwh, 0);
      if (!total) return { thang: range.label, co_du_lieu: false };
      const devices = [...agg.entries()].map(([id, a]) => ({
        ma_thiet_bi: id,
        ten: profiles.get(id)?.name || `Thiết bị #${id}`,
        phong: profiles.get(id)?.room || null,
        cong_suat_dinh_muc_w: profiles.get(id)?.rated_watt || null,
        kwh: round(a.kwh, 1),
        tien_dong: Math.round(bill.total * (a.kwh / total)),
        ti_trong_phan_tram: Math.round((a.kwh / total) * 100),
        cong_suat_dinh_w: Math.round(a.peakWatt),
        kwh_ban_dem: round(a.nightKwh, 1),
      })).sort((x, z) => z.kwh - x.kwh);
      return {
        thang: range.label, co_du_lieu: true,
        tong_kwh: round(total, 1), tong_tien_dong: bill.total,
        cach_chia_tien: 'Tiền từng thiết bị chia theo tỉ trọng sản lượng trên hoá đơn bậc thang của cả hộ.',
        thiet_bi: devices,
      };
    },

    async mau_theo_gio({ so_ngay, ma_thiet_bi }) {
      const days = Math.min(Math.max(Number(so_ngay) || 7, 1), 30);
      // Khoảng `days` ngày ĐỊA PHƯƠNG kết thúc hôm nay
      const to = tz.localDateOf(now);
      const [ty, tm, td] = to.split('-').map(Number);
      const s = new Date(Date.UTC(ty, tm - 1, td - days + 1));
      const from = `${s.getUTCFullYear()}-${pad(s.getUTCMonth() + 1)}-${pad(s.getUTCDate())}`;

      let rows;
      if (ma_thiet_bi != null) {
        const all = await deviceRows(from, to);
        rows = all.filter(r => Number(r.deviceId) === Number(ma_thiet_bi));
      } else {
        rows = await householdRows(from, to);
      }
      rows = rows.filter(r => Number(r.count) > 0);
      if (!rows.length) return { co_du_lieu: false, so_ngay: days };

      const hours = Array.from({ length: 24 }, () => ({ kwh: 0, n: 0 }));
      for (const r of rows) {
        // sliceIndex theo UTC → quy về giờ địa phương để trả lời "lúc mấy giờ"
        const h = tz.sliceToLocalHour(r.sliceIndex, repo.SLICE_GAP);
        hours[h].kwh += energy.rowKwh(r, repo.SLICE_GAP);
        hours[h].n += 1;
      }
      // Chia cho số ngày THỰC CÓ số đo, không phải số ngày được hỏi: hệ mới chạy
      // 1 ngày mà chia 7 thì mọi giờ thấp đi 7 lần (đo thật 2026-11-07: 0,036
      // thay vì 0,25 kWh lúc 14h).
      const nDays = daysWithData(rows) || 1;
      const perHour = hours.map((h, i) => ({
        gio: i,
        kwh_trung_binh_moi_ngay: round(h.kwh / nDays, 3),
      }));
      const peak = perHour.reduce((a, b) => (b.kwh_trung_binh_moi_ngay > a.kwh_trung_binh_moi_ngay ? b : a));
      return {
        co_du_lieu: true, so_ngay: days, so_ngay_co_du_lieu: nDays,
        ...(ma_thiet_bi != null && { ma_thiet_bi: Number(ma_thiet_bi) }),
        gio_cao_diem: peak.gio,
        ghi_chu_gio: 'Giờ theo múi giờ địa phương của người dùng.',
        theo_gio: perHour,
      };
    },

    async so_sanh_hai_thang({ thang_a, thang_b }) {
      const ra = monthRange(thang_a, now), rb = monthRange(thang_b, now);
      const [a, b, da, db] = await Promise.all([
        billFor(ra), billFor(rb), deviceAgg(ra), deviceAgg(rb),
      ]);
      if (!a.rows.length || !b.rows.length) {
        return { co_du_lieu: false,
                 ghi_chu: `Thiếu dữ liệu ở ${!a.rows.length ? ra.label : rb.label}.` };
      }
      // So sánh công bằng: nếu một trong hai là tháng đang diễn ra thì đối
      // chiếu theo TRUNG BÌNH NGÀY, vì tháng dở dang luôn có tổng nhỏ hơn.
      const daysA = daysWithData(a.rows);
      const daysB = daysWithData(b.rows);

      const diffs = [];
      const ids = new Set([...da.agg.keys(), ...db.agg.keys()]);
      for (const id of ids) {
        const ka = (da.agg.get(id)?.kwh || 0) / daysA;
        const kb = (db.agg.get(id)?.kwh || 0) / daysB;
        diffs.push({
          ma_thiet_bi: id,
          ten: da.profiles.get(id)?.name || db.profiles.get(id)?.name || `Thiết bị #${id}`,
          chenh_lech_kwh_moi_ngay: round(ka - kb, 3),
        });
      }
      diffs.sort((x, z) => Math.abs(z.chenh_lech_kwh_moi_ngay) - Math.abs(x.chenh_lech_kwh_moi_ngay));

      return {
        co_du_lieu: true,
        thang_a: { ten: ra.label, kwh: round(a.kwh, 1), tien_dong: a.bill.total,
                   so_ngay_co_du_lieu: daysA, trung_binh_ngay_kwh: round(a.kwh / daysA, 2) },
        thang_b: { ten: rb.label, kwh: round(b.kwh, 1), tien_dong: b.bill.total,
                   so_ngay_co_du_lieu: daysB, trung_binh_ngay_kwh: round(b.kwh / daysB, 2) },
        chenh_lech_trung_binh_ngay_kwh: round(a.kwh / daysA - b.kwh / daysB, 2),
        luu_y: daysA !== daysB
          ? 'Hai tháng có số ngày dữ liệu khác nhau nên phải so theo trung bình mỗi ngày, không so tổng.'
          : null,
        thiet_bi_gay_chenh_lech_nhat: diffs.slice(0, 5),
      };
    },

    async uoc_tinh_tiet_kiem({ ma_thiet_bi, giam_phan_tram }) {
      const pct = Math.min(Math.max(Number(giam_phan_tram) || 0, 0), 100);
      const range = monthRange(0, now);
      const [{ agg, profiles }, { tariff, kwh, bill }] = await Promise.all([
        deviceAgg(range), billFor(range),
      ]);
      const a = agg.get(Number(ma_thiet_bi));
      if (!a) return { co_du_lieu: false, ghi_chu: 'Không tìm thấy thiết bị này trong tháng hiện tại.' };

      const daysElapsed = daysWithData(await householdRows(range.from, range.to)) || 1;

      // Quy về cả tháng rồi tính chênh lệch hoá đơn THẬT (bậc thang), thay vì
      // nhân đơn giá — giảm dùng có thể kéo hộ xuống bậc rẻ hơn.
      const projTotal = (kwh / daysElapsed) * range.dim;
      const projDevice = (a.kwh / daysElapsed) * range.dim;
      const saveKwh = projDevice * (pct / 100);
      const billNow = calculateBill(projTotal, tariff.tiers, tariff.vat_percent);
      const billAfter = calculateBill(projTotal - saveKwh, tariff.tiers, tariff.vat_percent);

      return {
        co_du_lieu: true,
        ten_thiet_bi: profiles.get(Number(ma_thiet_bi))?.name || `Thiết bị #${ma_thiet_bi}`,
        giam_phan_tram: pct,
        kwh_tiet_kiem_moi_thang: round(saveKwh, 1),
        tien_tiet_kiem_moi_thang_dong: billNow.total - billAfter.total,
        hoa_don_du_bao_hien_tai_dong: billNow.total,
        hoa_don_sau_khi_giam_dong: billAfter.total,
        ghi_chu: 'Tính trên dự báo cả tháng theo nhịp dùng hiện tại, đã tính theo bậc thang.',
      };
    },
  };
}

module.exports = { TOOL_DECLARATIONS, createToolImpl, monthRange };
