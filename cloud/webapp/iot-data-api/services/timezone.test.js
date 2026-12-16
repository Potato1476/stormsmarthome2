'use strict';
/**
 * Khoá lại quy ước: lưu trữ theo UTC, hiển thị theo giờ địa phương.
 * Chạy: node services/timezone.test.js
 */
const assert = require('assert');

process.env.DISPLAY_TZ_OFFSET_HOURS = '7';   // Việt Nam
delete require.cache[require.resolve('./timezone')];
const tz = require('./timezone');

let passed = 0;
function test(name, fn) {
  try { fn(); passed++; console.log(`  ✓ ${name}`); }
  catch (e) { console.error(`  ✗ ${name}\n    ${e.message}`); process.exitCode = 1; }
}

console.log('\nQUY ĐỔI MÚI GIỜ (lưu UTC → hiện giờ Việt Nam +7)');

test('lát 0 là nửa đêm UTC, tức 7 giờ sáng ở Việt Nam', () => {
  assert.strictEqual(tz.sliceToLocalHour(0, 30), 7);
});

test('đỉnh dữ liệu DEBS: lát 21 = 10h UTC = 17h giờ Việt Nam', () => {
  // 10h UTC cũng là 12h trưa giờ Đức — giờ nấu ăn, khớp với đỉnh đo được
  assert.strictEqual(tz.sliceToLocalHour(21, 30), 17);
});

test('quay vòng qua nửa đêm không cho ra giờ âm hay quá 23', () => {
  for (let s = 0; s < 48; s++) {
    const h = tz.sliceToLocalHour(s, 30);
    assert.ok(h >= 0 && h <= 23, `lát ${s} cho giờ ${h}`);
  }
});

test('lát 22h UTC là 5h sáng hôm sau ở Việt Nam', () => {
  assert.strictEqual(tz.sliceToLocalHour(44, 30), 5);
  assert.strictEqual(tz.localDayShift(44, 30), 1);   // đã sang ngày hôm sau
});

test('ban đêm tính theo giờ NGƯỜI DÙNG, không phải giờ UTC', () => {
  // 23h giờ Việt Nam = 16h UTC = lát 32
  assert.strictEqual(tz.sliceToLocalHour(32, 30), 23);
  assert.ok(tz.isNightSlice(32, 30), 'lát 32 phải là ban đêm');
  // 12h trưa giờ Việt Nam = 5h UTC = lát 10 — không phải ban đêm
  assert.strictEqual(tz.sliceToLocalHour(10, 30), 12);
  assert.ok(!tz.isNightSlice(10, 30), 'lát 10 là giữa trưa, không phải ban đêm');
});

test('đúng với mọi bề rộng cửa sổ mà topology ghi', () => {
  // 6h UTC = 13h giờ Việt Nam, bất kể chia lát thế nào
  assert.strictEqual(tz.sliceToLocalHour(12, 30), 13);
  assert.strictEqual(tz.sliceToLocalHour(6, 60), 13);
  assert.strictEqual(tz.sliceToLocalHour(24, 15), 13);
  assert.strictEqual(tz.sliceToLocalHour(360, 1), 13);
});

test('đổi offset thì giờ hiển thị đổi theo', () => {
  process.env.DISPLAY_TZ_OFFSET_HOURS = '0';
  delete require.cache[require.resolve('./timezone')];
  const utcTz = require('./timezone');
  assert.strictEqual(utcTz.sliceToLocalHour(0, 30), 0, 'offset 0 thì lát 0 là 0h');
  assert.strictEqual(utcTz.sliceToLocalHour(21, 30), 10);
  process.env.DISPLAY_TZ_OFFSET_HOURS = '7';
  delete require.cache[require.resolve('./timezone')];
});

console.log('\nNGÀY LƯU TRỮ (UTC) → NGÀY ĐỊA PHƯƠNG');

test('lát 0h UTC ngày 25 vẫn là ngày 25, lúc 7h', () => {
  assert.deepStrictEqual(tz.toLocal('2026', '11', '25', 0, 30), { date: '2026-11-25', hour: 7 });
});

test('lát 23h UTC ngày 25 là 6h sáng ngày 26', () => {
  assert.deepStrictEqual(tz.toLocal('2026', '11', '25', 46, 30), { date: '2026-11-26', hour: 6 });
});

test('vắt qua ranh giới tháng: 22h UTC 31/10 là 5h ngày 01/11', () => {
  assert.deepStrictEqual(tz.toLocal('2026', '10', '31', 44, 30), { date: '2026-11-01', hour: 5 });
});

test('dùng được với lát 1 phút, không chỉ lát 30 phút', () => {
  // 17:00 UTC = phút 1020 của ngày → 0h ngày hôm sau theo giờ Việt Nam
  assert.deepStrictEqual(tz.toLocal('2026', '11', '07', 1020, 1), { date: '2026-11-08', hour: 0 });
});

test('"hôm nay" theo giờ địa phương, không theo múi giờ của máy chủ', () => {
  // Container chạy UTC: 20h UTC ngày 07 đã là 3h sáng ngày 08 ở Việt Nam.
  assert.strictEqual(tz.localDateOf(new Date('2026-11-07T20:00:00Z')), '2026-11-08');
  assert.strictEqual(tz.localDateOf(new Date('2026-11-07T16:59:00Z')), '2026-11-07');
});

test('khoảng ngày lưu trữ nới mỗi đầu một ngày để phủ trọn ngày địa phương', () => {
  // Một ngày giờ Việt Nam bắt đầu từ 17h UTC hôm trước — phải lấy cả ngày đó.
  assert.deepStrictEqual(tz.storageDayRange('2026-11-01', '2026-11-30'),
    { from: '2026-10-31', to: '2026-12-01' });
});

console.log(`\n${passed} test đạt.\n`);
