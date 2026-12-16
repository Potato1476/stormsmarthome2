'use strict';
/**
 * Test cho lớp tính toán. Chạy: node services/services.test.js
 * (không dùng framework — giữ Docker image gọn, không thêm devDependency)
 */
const assert = require('assert');
const {
  splitByTier, calculateBill, distanceToNextTier, validateTiers, validateTariffHeader,
} = require('./tariff');
const {
  sliceToKwh, toHourlySeries, dailyKwhLocal, fromRollup, projectMonth, compare,
} = require('./energy');

// Biểu giá EVN theo QĐ 1279/QĐ-BCT
const TIERS = [
  { tier_no: 1, kwh_from: 0, kwh_to: 50, price_vnd: 1984 },
  { tier_no: 2, kwh_from: 50, kwh_to: 100, price_vnd: 2050 },
  { tier_no: 3, kwh_from: 100, kwh_to: 200, price_vnd: 2380 },
  { tier_no: 4, kwh_from: 200, kwh_to: 300, price_vnd: 2998 },
  { tier_no: 5, kwh_from: 300, kwh_to: 400, price_vnd: 3350 },
  { tier_no: 6, kwh_from: 400, kwh_to: null, price_vnd: 3460 },
];

let passed = 0;
function test(name, fn) {
  try { fn(); passed++; console.log(`  ✓ ${name}`); }
  catch (e) { console.error(`  ✗ ${name}\n    ${e.message}`); process.exitCode = 1; }
}

console.log('\nTÍNH TIỀN BẬC THANG');

test('dưới bậc 1 thì chỉ tính giá bậc 1', () => {
  const b = calculateBill(30, TIERS, 8);
  assert.strictEqual(b.breakdown.length, 1);
  assert.strictEqual(b.subtotal, 30 * 1984);
});

test('đúng ranh giới 50 kWh không tràn sang bậc 2', () => {
  const parts = splitByTier(50, TIERS);
  assert.strictEqual(parts.length, 1);
  assert.strictEqual(parts[0].kwh, 50);
});

test('lũy tiến: 250 kWh chia đúng 4 bậc', () => {
  const parts = splitByTier(250, TIERS);
  assert.deepStrictEqual(parts.map(p => p.kwh), [50, 50, 100, 50]);
  // 50×1984 + 50×2050 + 100×2380 + 50×2998 = 99200+102500+238000+149900
  assert.strictEqual(parts.reduce((s, p) => s + p.amount, 0), 589600);
});

test('KHÔNG tính toàn bộ theo đơn giá bậc cao nhất', () => {
  const b = calculateBill(250, TIERS, 0);
  assert.ok(b.subtotal < 250 * 2998,
    'tính lũy tiến phải rẻ hơn nhân đơn giá bậc cao nhất');
});

test('bậc cuối không giới hạn trên', () => {
  const parts = splitByTier(1000, TIERS);
  assert.strictEqual(parts[parts.length - 1].tier, 6);
  assert.strictEqual(parts.reduce((s, p) => s + p.kwh, 0), 1000);
});

test('VAT cộng đúng vào tổng', () => {
  const b = calculateBill(100, TIERS, 8);
  assert.strictEqual(b.subtotal, 50 * 1984 + 50 * 2050);
  assert.strictEqual(b.vat, Math.round(b.subtotal * 0.08));
  assert.strictEqual(b.total, b.subtotal + b.vat);
});

test('sản lượng 0 không lỗi chia cho 0', () => {
  const b = calculateBill(0, TIERS, 8);
  assert.strictEqual(b.total, 0);
  assert.strictEqual(b.avgPrice, 0);
});

test('giá biên cao hơn giá trung bình khi đã lên bậc cao', () => {
  const b = calculateBill(350, TIERS, 8);
  assert.strictEqual(b.marginalPrice, 3350);
  assert.ok(b.marginalPrice > b.avgPrice);
});

test('khoảng cách tới bậc kế tiếp tính đúng', () => {
  const d = distanceToNextTier(88, TIERS);
  assert.strictEqual(d.nextTier, 3);
  assert.strictEqual(d.kwhToNext, 12);
  assert.strictEqual(d.nextPrice, 2380);
});

test('ở bậc cuối thì không còn bậc kế tiếp', () => {
  assert.strictEqual(distanceToNextTier(500, TIERS), null);
});

console.log('\nQUY ĐỔI NĂNG LƯỢNG');

test('slice → kWh dùng công suất TRUNG BÌNH, không phải tổng', () => {
  // 10 mẫu, tổng 1000 W → trung bình 100 W, trong 30 phút → 0,05 kWh
  assert.strictEqual(sliceToKwh(1000, 10, 30), 0.05);
});

test('nhân thẳng sumValue sẽ sai gấp count lần', () => {
  const dung = sliceToKwh(1000, 10, 60);          // 100 W × 1h = 0,1 kWh
  const sai = (1000 * (60 / 60)) / 1000;          // lỗi hay gặp
  assert.strictEqual(dung, 0.1);
  assert.strictEqual(sai / dung, 10);
});

test('count = 0 trả 0 thay vì NaN', () => {
  assert.strictEqual(sliceToKwh(500, 0, 30), 0);
});

test('gom theo giờ ĐỊA PHƯƠNG, không phải giờ UTC đã lưu', () => {
  // sliceIndex do topology tính theo UTC; biểu đồ phải hiện theo giờ người
  // dùng (+7). Đây chính là lỗi từng làm đỉnh tiêu thụ hiện sai vị trí.
  const rows = [
    { year: '2026', month: '11', day: '07', sliceIndex: 0, sumValue: 600, count: 6 },  // 0h UTC 07 → 7h VN 07
    { year: '2026', month: '11', day: '07', sliceIndex: 2, sumValue: 600, count: 6 },  // 1h UTC 07 → 8h VN 07
  ];
  const s = toHourlySeries(rows, 30, '2026-11-07');
  assert.strictEqual(s.length, 24);
  assert.ok(s[7].kwh > 0, 'lát 0h UTC phải nằm ở 7h giờ Việt Nam');
  assert.ok(s[8].kwh > 0, 'lát 1h UTC phải nằm ở 8h giờ Việt Nam');
});

test('lát 23h UTC thuộc buổi sáng HÔM SAU, không gói vòng vào cùng ngày', () => {
  // Bản trước lấy sliceIndex modulo 24 nên lát 23h UTC ngày 07 rơi vào ô 6h của
  // chính ngày 07 — trong khi đó là 6h sáng ngày 08 giờ Việt Nam. Ngược lại,
  // 6h sáng thật của ngày 07 nằm ở ngày lưu trữ 06 và không bao giờ được lấy.
  const rows = [
    { year: '2026', month: '11', day: '06', sliceIndex: 46, sumValue: 1200, count: 6 }, // → 6h VN ngày 07
    { year: '2026', month: '11', day: '07', sliceIndex: 46, sumValue: 9000, count: 6 }, // → 6h VN ngày 08
  ];
  const s = toHourlySeries(rows, 30, '2026-11-07');
  assert.strictEqual(s[6].avgWatt, 200, '6h ngày 07 phải lấy từ ngày lưu trữ 06');
});

test('giờ không có dữ liệu là null, khác hẳn giờ đo được 0 W', () => {
  // 0 W là số đo thật (thiết bị tắt). Điền 0 vào chỗ thiếu dữ liệu sẽ khiến
  // biểu đồ nói dối rằng nhà không dùng điện trong giờ đó.
  const rows = [
    { year: '2026', month: '11', day: '07', sliceIndex: 0, sumValue: 0, count: 4 },   // 7h VN: tắt, 0 W
  ];
  const s = toHourlySeries(rows, 30, '2026-11-07');
  assert.strictEqual(s[7].avgWatt, 0, 'giờ đo được 0 W phải giữ 0');
  assert.strictEqual(s[7].kwh, 0);
  assert.strictEqual(s[0].kwh, null, 'giờ không có dòng nào phải là null');
  assert.strictEqual(s[0].avgWatt, null);
});

test('lát count = 0 bị bỏ qua, không kéo công suất trung bình xuống', () => {
  const rows = [
    { year: '2026', month: '11', day: '07', sliceIndex: 0, sumValue: 600, count: 6 }, // 100 W
    { year: '2026', month: '11', day: '07', sliceIndex: 1, sumValue: 0, count: 0 },   // không có mẫu
  ];
  const s = toHourlySeries(rows, 30, '2026-11-07');
  assert.strictEqual(s[7].avgWatt, 100, 'lát rỗng không được tính là một mẫu 0 W');
});

test('tổng theo ngày gán lát vào ngày ĐỊA PHƯƠNG', () => {
  const rows = [
    { year: '2026', month: '11', day: '06', sliceIndex: 46, sumValue: 600, count: 6 }, // → ngày 07
    { year: '2026', month: '11', day: '07', sliceIndex: 10, sumValue: 600, count: 6 }, // → ngày 07
    { year: '2026', month: '11', day: '07', sliceIndex: 46, sumValue: 600, count: 6 }, // → ngày 08
    { year: '2026', month: '11', day: '07', sliceIndex: 11, sumValue: 0, count: 0 },   // bỏ
  ];
  const byDay = dailyKwhLocal(rows, 30);
  const perSlice = sliceToKwh(600, 6, 30);
  assert.strictEqual(byDay.get('2026-11-07'), perSlice * 2);
  assert.strictEqual(byDay.get('2026-11-08'), perSlice);
  assert.strictEqual(byDay.has('2026-11-06'), false);
});

console.log('\nKIỂM TRA BIỂU GIÁ TRƯỚC KHI LƯU');

test('biểu giá EVN thật hợp lệ', () => {
  assert.deepStrictEqual(validateTiers(TIERS), { ok: true });
});

test('từ chối bậc đầu không bắt đầu từ 0', () => {
  const t = TIERS.map(x => ({ ...x }));
  t[0].kwh_from = 10;
  assert.strictEqual(validateTiers(t).ok, false);
});

test('từ chối hai bậc hở khoảng — số kWh rơi vào khe sẽ không bị tính tiền', () => {
  const t = TIERS.map(x => ({ ...x }));
  t[1].kwh_from = 60;          // bậc 1 tới 50, bậc 2 lại từ 60
  assert.match(validateTiers(t).error, /liền/);
});

test('từ chối hai bậc chồng nhau — một kWh bị tính tiền hai lần', () => {
  const t = TIERS.map(x => ({ ...x }));
  t[1].kwh_from = 40;
  assert.strictEqual(validateTiers(t).ok, false);
});

test('bậc cuối phải không có trần, nếu không kWh vượt trần không được tính', () => {
  const t = TIERS.map(x => ({ ...x }));
  t[5].kwh_to = 500;
  assert.match(validateTiers(t).error, /cuối/);
});

test('từ chối giá âm, bằng 0 hoặc không nguyên', () => {
  for (const bad of [0, -5, 1984.5, 'abc']) {
    const t = TIERS.map(x => ({ ...x }));
    t[2].price_vnd = bad;
    assert.strictEqual(validateTiers(t).ok, false, `giá ${bad} phải bị từ chối`);
  }
});

test('thứ tự nhập không quan trọng, số bậc phải liền 1..n', () => {
  assert.deepStrictEqual(validateTiers([...TIERS].reverse()), { ok: true });
  const t = TIERS.map(x => ({ ...x }));
  t[3].tier_no = 9;
  assert.strictEqual(validateTiers(t).ok, false);
});

test('phần đầu biểu giá: tên, ngày hiệu lực có thật, VAT 0–100%', () => {
  const ok = { name: 'Điện sinh hoạt bậc thang', effectiveFrom: '2025-05-10', vatPercent: 8 };
  assert.deepStrictEqual(validateTariffHeader(ok), { ok: true });
  assert.strictEqual(validateTariffHeader({ ...ok, name: '  ' }).ok, false);
  assert.strictEqual(validateTariffHeader({ ...ok, effectiveFrom: '2025-02-30' }).ok, false,
    'ngày không có thật phải bị từ chối, không để MySQL tự đổi thành ngày khác');
  assert.strictEqual(validateTariffHeader({ ...ok, vatPercent: 108 }).ok, false);
  assert.strictEqual(validateTariffHeader({ ...ok, vatPercent: -1 }).ok, false);
});

console.log('\nBẢNG GỘP (fog_household_data / fog_house_data)');

test('dòng hộ: sumValue đã là TỔNG công suất, count là số thiết bị', () => {
  // Đo thật trên DB (hộ 0/0, lát 30 phút): 10 thiết bị, tổng ≈ 290 W.
  // Bản trước lấy sumValue/count = 29 W — chia tổng cho số thiết bị — nên
  // hoá đơn hiện ra thấp hơn thực tế đúng bằng số thiết bị lần.
  const r = fromRollup({ year: '2026', month: '11', day: '07', sliceIndex: 10, sumValue: 290, count: 10 });
  assert.strictEqual(r.sumValue / r.count, 290, 'công suất của cả hộ là 290 W, không phải 29 W');
  assert.strictEqual(r.devices, 10);
  assert.strictEqual(sliceToKwh(r.sumValue, r.count, 30), 0.145);
});

test('bất biến: tổng cả hộ bằng tổng các thiết bị của nó', () => {
  // Mô phỏng đúng Bolt_cloudMerge.rollupToHousehold():
  //   acc[1] += devAvg; acc[0] += 1;
  const devices = [
    { sumValue: 1500, count: 6 },  // 250 W
    { sumValue: 132, count: 6 },   //  22 W
    { sumValue: 40, count: 4 },    //  10 W
  ];
  const hh = { sumValue: 0, count: 0 };
  for (const d of devices) { hh.sumValue += d.sumValue / d.count; hh.count += 1; }

  const devKwh = devices.reduce((s, d) => s + sliceToKwh(d.sumValue, d.count, 30), 0);
  const r = fromRollup({ ...hh, year: '2026', month: '11', day: '07', sliceIndex: 10 });
  assert.ok(Math.abs(sliceToKwh(r.sumValue, r.count, 30) - devKwh) < 1e-9,
    'kWh cả hộ phải bằng tổng kWh các thiết bị');
});

test('dòng hộ có count = 0 vẫn bị bỏ qua như dòng thiết bị', () => {
  const r = fromRollup({ sumValue: 0, count: 0 });
  assert.strictEqual(sliceToKwh(r.sumValue, r.count, 30), 0);
  assert.strictEqual(r.count, 0);
});

test('trợ lý: "tháng này" tính theo ngày ĐỊA PHƯƠNG ở đêm cuối tháng', () => {
  // 20h UTC 30/11 đã là 3h sáng 01/12 ở Việt Nam: "tháng này" phải là tháng 12.
  // Bản trước dùng getMonth() của máy chủ (UTC) nên trợ lý vẫn trả lời về
  // tháng 11 — lệch hẳn với bảng điều khiển trên cùng trang.
  const { monthRange } = require('./assistant-tools');
  const r = monthRange(0, new Date('2026-11-30T20:00:00Z'));
  assert.strictEqual(r.m, 12);
  assert.strictEqual(r.from, '2026-12-01');
  assert.strictEqual(r.to, '2026-12-01', 'tháng đang diễn ra chỉ tính tới hôm nay');
  const prev = monthRange(-1, new Date('2026-11-30T20:00:00Z'));
  assert.strictEqual(prev.from, '2026-11-01');
  assert.strictEqual(prev.to, '2026-11-30');
});

test('dự báo tháng ngoại suy theo trung bình ngày', () => {
  const p = projectMonth(90, 9, 30);
  assert.strictEqual(p.avgPerDay, 10);
  assert.strictEqual(p.projectedKwh, 300);
  assert.strictEqual(p.daysLeft, 21);
});

test('ngày trôi qua = 0 không chia cho 0', () => {
  assert.strictEqual(projectMonth(0, 0, 31).projectedKwh, 0);
});

test('so sánh kỳ trước ra % đúng dấu', () => {
  assert.strictEqual(compare(120, 100).percent, 20);
  assert.strictEqual(compare(80, 100).percent, -20);
  assert.strictEqual(compare(50, 0).percent, null);
});

console.log(`\n${passed} test đạt.\n`);
