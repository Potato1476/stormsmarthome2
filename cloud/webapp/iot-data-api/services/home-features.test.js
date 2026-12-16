'use strict';
/**
 * Test cho dự báo (5.4) và cảnh báo tính tại chỗ (5.5).
 * Chạy: TZ=UTC node services/home-features.test.js
 * (không dùng framework — giữ Docker image gọn, không thêm devDependency)
 */
const assert = require('assert');

process.env.DISPLAY_TZ_OFFSET_HOURS = '7';   // Việt Nam
const { parseDeviceKey, hourlyForecast } = require('./forecast');
const { buildAlerts, RATED_TOLERANCE } = require('./alerts');
const { buildInsights } = require('./insights');

let passed = 0;
function test(name, fn) {
  try { fn(); passed++; console.log(`  ✓ ${name}`); }
  catch (e) { console.error(`  ✗ ${name}\n    ${e.message}`); process.exitCode = 1; }
}

console.log('\nDỰ BÁO (fog_forecast, mức thiết bị)');

test('tách khoá thiết bị đúng định dạng đã kiểm chứng trên DB', () => {
  assert.deepStrictEqual(parseDeviceKey('0:0:11:2026:11:07:304'), {
    houseId: 0, householdId: 0, deviceId: 11,
    year: '2026', month: '11', day: '07', sliceIndex: 304,
  });
});

test('khoá sai định dạng trả null thay vì đoán', () => {
  assert.strictEqual(parseDeviceKey('0:2026:11:07:303'), null, 'khoá mức nhà không phải khoá thiết bị');
  assert.strictEqual(parseDeviceKey('0:0:x:2026:11:07:1'), null);
});

test('dự báo cả hộ = TỔNG dự báo các thiết bị, không dùng dòng mức hộ', () => {
  // Dòng level=household trong fog_forecast là trung bình MỘT thiết bị
  // (đo thật: 28,83 so với tổng 288,25 của 10 thiết bị) — nên phải cộng từ
  // mức thiết bị.
  const rows = [
    { keyStr: '0:0:11:2026:11:07:10', forecastValue: 250 },
    { keyStr: '0:0:7:2026:11:07:10', forecastValue: 22 },
  ];
  const s = hourlyForecast(rows, 30, '2026-11-07');
  assert.strictEqual(s[12].forecastKwh, (272 * 30 / 60) / 1000, 'lát 10 (5h UTC) = 12h giờ Việt Nam');
});

test('lọc được một thiết bị', () => {
  const rows = [
    { keyStr: '0:0:11:2026:11:07:10', forecastValue: 250 },
    { keyStr: '0:0:7:2026:11:07:10', forecastValue: 22 },
  ];
  const s = hourlyForecast(rows, 30, '2026-11-07', 7);
  assert.strictEqual(s[12].forecastKwh, (22 * 30 / 60) / 1000);
});

test('dự báo cũng quy đổi NGÀY địa phương, không chỉ giờ', () => {
  const rows = [
    { keyStr: '0:0:1:2026:11:06:46', forecastValue: 100 },  // 23h UTC 06 → 6h VN ngày 07
    { keyStr: '0:0:1:2026:11:07:46', forecastValue: 999 },  // 23h UTC 07 → 6h VN ngày 08
  ];
  const s = hourlyForecast(rows, 30, '2026-11-07');
  assert.strictEqual(s[6].forecastKwh, (100 * 30 / 60) / 1000);
});

test('giờ không có dự báo là null; dự báo bằng 0 vẫn giữ 0', () => {
  const s = hourlyForecast([{ keyStr: '0:0:1:2026:11:07:0', forecastValue: 0 }], 30, '2026-11-07');
  assert.strictEqual(s[7].forecastKwh, 0, '0 là một dự báo thật');
  assert.strictEqual(s[3].forecastKwh, null);
});

console.log('\nCẢNH BÁO TÍNH TẠI CHỖ (không đọc bảng *_notification)');

const base = {
  sliceGap: 30, localDate: '2026-11-07', profiles: new Map(),
  householdRows: [], latestDevices: [], setting: null,
  bill: { total: 0 }, projectedBill: { total: 0 },
};

test('chưa đặt ngưỡng nào thì không bịa cảnh báo', () => {
  assert.deepStrictEqual(buildAlerts(base), []);
});

test('công suất cả nhà vượt ngưỡng người dùng đặt', () => {
  const a = buildAlerts({
    ...base,
    setting: { alert_power_watt: 250 },
    householdRows: [
      // đã qua fromRollup: count = 1, sumValue = tổng W cả hộ
      { year: '2026', month: '11', day: '07', sliceIndex: 10, sumValue: 288, count: 1 },
      { year: '2026', month: '11', day: '07', sliceIndex: 11, sumValue: 100, count: 1 },
    ],
  });
  assert.strictEqual(a.length, 1);
  assert.match(a[0].message, /288 W/);
  assert.match(a[0].severity, /WARN/);
  assert.strictEqual(a[0].time, new Date(Date.UTC(2026, 10, 7, 5, 0)).toISOString(),
    'thời điểm là đầu lát theo giờ tuyệt đối, để "x phút trước" đúng');
});

test('đúng bằng ngưỡng thì chưa phải vượt', () => {
  const a = buildAlerts({
    ...base, setting: { alert_power_watt: 288 },
    householdRows: [{ year: '2026', month: '11', day: '07', sliceIndex: 10, sumValue: 288, count: 1 }],
  });
  assert.deepStrictEqual(a, []);
});

test('lát của ngày địa phương khác không tính vào cảnh báo hôm nay', () => {
  const a = buildAlerts({
    ...base, setting: { alert_power_watt: 100 },
    householdRows: [{ year: '2026', month: '11', day: '07', sliceIndex: 46, sumValue: 500, count: 1 }], // → ngày 08
  });
  assert.deepStrictEqual(a, []);
});

test('thiết bị chạy vượt công suất định mức (có dung sai)', () => {
  const profiles = new Map([[11, { name: 'Điều hoà', rated_watt: 300 }]]);
  const row = w => ({ deviceId: 11, year: '2026', month: '11', day: '07', sliceIndex: 308, sumValue: w, count: 1 });
  assert.deepStrictEqual(
    buildAlerts({ ...base, profiles, latestDevices: [row(300 * RATED_TOLERANCE)] }), [],
    'chạm đúng mức dung sai thì chưa cảnh báo');
  const a = buildAlerts({ ...base, profiles, latestDevices: [row(512)] });
  assert.strictEqual(a.length, 1);
  assert.match(a[0].message, /Điều hoà/);
  assert.strictEqual(a[0].deviceId, 11);
});

test('thiết bị chưa khai công suất định mức thì không so được — không cảnh báo', () => {
  const a = buildAlerts({
    ...base,
    latestDevices: [{ deviceId: 11, year: '2026', month: '11', day: '07', sliceIndex: 308, sumValue: 5000, count: 1 }],
  });
  assert.deepStrictEqual(a, []);
});

test('đã vượt ngân sách là CRIT, mới dự kiến vượt là WARN', () => {
  const over = buildAlerts({
    ...base, setting: { monthly_budget_vnd: 500000 },
    bill: { total: 520000 }, projectedBill: { total: 900000 },
  });
  assert.strictEqual(over.length, 1);
  assert.match(over[0].severity, /CRIT/);
  const soon = buildAlerts({
    ...base, setting: { monthly_budget_vnd: 500000 },
    bill: { total: 200000 }, projectedBill: { total: 600000 },
  });
  assert.match(soon[0].severity, /WARN/);
});

test('cảnh báo nghiêm trọng xếp trước', () => {
  const profiles = new Map([[11, { name: 'Điều hoà', rated_watt: 100 }]]);
  const a = buildAlerts({
    ...base, profiles, setting: { monthly_budget_vnd: 1000 },
    bill: { total: 2000 }, projectedBill: { total: 3000 },
    latestDevices: [{ deviceId: 11, year: '2026', month: '11', day: '07', sliceIndex: 308, sumValue: 512, count: 1 }],
  });
  assert.match(a[0].severity, /CRIT/);
});

console.log('\nGỢI Ý ĐIỆN NỀN');

const TIERS6 = [{ tier_no: 1, kwh_from: 0, kwh_to: null, price_vnd: 1984 }];
const baseCtx = { monthKwh: 0.6, projectedKwh: 18, projectedBill: { total: 41140 },
  tiers: TIERS6, devices: [], nightKwh: 0, marginalPrice: 1984, budgetVnd: null };

test('không suy ra "điện nền" khi dữ liệu chưa phủ đủ giờ trong ngày', () => {
  // Đo thật 2026-11-07: mới có 3 giờ ban ngày, phân vị 5% = 197 W là mức ĐANG
  // DÙNG điện; nhân lên cả tháng ra 281.411 đ — lớn hơn cả hoá đơn dự báo 41.140 đ.
  const out = buildInsights({ ...baseCtx, standbyWatt: 197, standbyCoverageHours: 3 });
  assert.ok(!out.some(i => i.id === 'standby'));
});

test('đủ 20 giờ trở lên thì đưa ra gợi ý điện nền', () => {
  const out = buildInsights({ ...baseCtx, standbyWatt: 120, standbyCoverageHours: 22 });
  assert.ok(out.some(i => i.id === 'standby'));
});

console.log('\nLÁT ĐANG DIỄN RA');
const energy = require('./energy');

test('lát đang chạy chỉ tính phần thời gian đã trôi qua', () => {
  // Lát 16 (gap 30') của 07/11 UTC = 08:00-08:30 UTC = 15:00-15:30 giờ VN.
  // Đúng tình huống đo được: 15:03 mới có 3 phút số đo ở 446 W.
  const row = { year: '2026', month: '11', day: '07', sliceIndex: 16, sumValue: 446, count: 1 };
  const now = new Date(Date.UTC(2026, 10, 7, 8, 3));
  const [r] = energy.inLocalRange([row], 30, '2026-11-07', '2026-11-07', now);
  assert.strictEqual(r.coverage, 0.1);
  assert.ok(Math.abs(energy.sumKwh([r], 30) - 446 * (3 / 60) / 1000) < 1e-9,
    'chỉ 3 phút, không phải đủ 30 phút (0,223 kWh)');
});

test('lát đã kết thúc giữ nguyên, không gắn coverage', () => {
  const row = { year: '2026', month: '11', day: '07', sliceIndex: 16, sumValue: 446, count: 1 };
  const now = new Date(Date.UTC(2026, 10, 7, 8, 30));
  const [r] = energy.inLocalRange([row], 30, '2026-11-07', '2026-11-07', now);
  assert.strictEqual(r.coverage, undefined);
  assert.ok(Math.abs(energy.sumKwh([r], 30) - 0.223) < 1e-9);
});

test('tiền tới hiện tại không giảm khi lát có thêm mẫu thấp hơn', () => {
  // 15:03: 3 phút ở 446 W; 15:20: trung bình lát hạ xuống 342 W sau 20 phút
  const at = (w, m) => energy.sumKwh(energy.inLocalRange(
    [{ year: '2026', month: '11', day: '07', sliceIndex: 16, sumValue: w, count: 1 }],
    30, '2026-11-07', '2026-11-07', new Date(Date.UTC(2026, 10, 7, 8, m))), 30);
  assert.ok(at(342, 20) > at(446, 3));
});

test('đồng hồ lệch: lát "chưa bắt đầu" vẫn tính tối thiểu 1 phút, không biến mất', () => {
  const row = { year: '2026', month: '11', day: '07', sliceIndex: 16, sumValue: 300, count: 1 };
  const now = new Date(Date.UTC(2026, 10, 7, 7, 59, 50));
  const [r] = energy.inLocalRange([row], 30, '2026-11-07', '2026-11-07', now);
  assert.strictEqual(r.coverage, 1 / 30);
});

console.log('\nTRỢ LÝ: mẫu theo giờ');

const repo = require('../db/home-repo');
const { createToolImpl } = require('./assistant-tools');

async function asyncTest(name, fn) {
  try { await fn(); passed++; console.log(`  ✓ ${name}`); }
  catch (e) { console.error(`  ✗ ${name}\n    ${e.message}`); process.exitCode = 1; }
}

const hourlyDone = asyncTest('hỏi 7 ngày mà chỉ 1 ngày có số đo thì chia cho 1, không chia cho 7', async () => {
  // 288 W cả hộ suốt giờ 14 (VN) = lát 14 và 15 của 07/11 UTC (gap 30')
  const orig = repo.getHouseholdSlices;
  repo.getHouseholdSlices = async () => [14, 15].map(i => ({
    year: '2026', month: '11', day: '07', sliceIndex: i, sumValue: 288, count: 1,
  }));
  try {
    const tools = createToolImpl({ houseId: 0, householdId: 0 }, new Date(Date.UTC(2026, 10, 7, 9)));
    const out = await tools.mau_theo_gio({ so_ngay: 7 });
    assert.strictEqual(out.so_ngay_co_du_lieu, 1);
    assert.strictEqual(out.gio_cao_diem, 14);
    assert.strictEqual(out.theo_gio[14].kwh_trung_binh_moi_ngay, 0.288);
  } finally { repo.getHouseholdSlices = orig; }
});

hourlyDone.then(() => console.log(`\n${passed} test đạt.\n`));
