'use strict';
/**
 * Quy đổi dữ liệu đo lường thành sản lượng điện (kWh) và các phép tổng hợp.
 *
 * ĐƠN VỊ — chỗ dễ sai nhất của cả sản phẩm. HAI cột `sumValue`/`count` mang
 * nghĩa KHÁC NHAU tuỳ bảng (kiểm chứng trên DB thật và trong Bolt_cloudMerge):
 *
 *   fog_device_data:    sumValue = tổng các SỐ ĐO công suất (W), count = số MẪU
 *                       ⇒ công suất của thiết bị = sumValue / count
 *   fog_household_data, fog_house_data:
 *                       sumValue = Σ công suất TB của từng THIẾT BỊ (= tổng W),
 *                       count    = SỐ THIẾT BỊ góp vào lát đó
 *                       ⇒ công suất của cả hộ = sumValue (KHÔNG chia count)
 *
 *   Áp công thức của bảng thiết bị lên bảng gộp sẽ chia tổng cho số thiết bị:
 *   hoá đơn hiện ra thấp hơn thực tế đúng bằng số thiết bị lần. Dòng của bảng
 *   gộp phải đi qua fromRollup() trước, rồi mọi phép quy đổi đi qua sliceToKwh():
 *        kWh = (sumValue / count) [W] × (sliceGap / 60) [h] / 1000
 */
const tz = require('./timezone');

/** Năng lượng (kWh) của một lát thời gian. */
function sliceToKwh(sumValue, count, sliceGapMinutes) {
  if (!count || count <= 0) return 0;
  const avgWatt = sumValue / count;
  return (avgWatt * (sliceGapMinutes / 60)) / 1000;
}

/**
 * Điện năng của MỘT DÒNG lát, có tính phần thời gian lát đã trôi qua.
 *
 * kWh = công suất TB × độ dài lát chỉ đúng khi lát đã kết thúc. Với lát đang
 * diễn ra, công thức đó coi như thiết bị đã chạy đủ cả lát: lúc 15:03, lát
 * 15:00–15:30 mới có 3 phút số đo ở 446 W đã bị tính đủ 0,22 kWh, rồi khi có
 * thêm mẫu thì trung bình hạ xuống và tiền điện "tới hôm nay" GIẢM (đo thật
 * 07/11/2026: 1.530 đ → 1.419 đ). `coverage` (0..1) do inLocalRange() gắn cho
 * lát chứa thời điểm hiện tại; các lát khác không có trường này nên bằng 1.
 */
function rowKwh(r, sliceGapMinutes) {
  const k = sliceToKwh(Number(r.sumValue), Number(r.count), sliceGapMinutes);
  return r.coverage == null ? k : k * r.coverage;
}

/** Phần đã trôi qua của lát chứa `now` (0..1), hoặc null nếu lát đã xong. */
function sliceCoverage(r, sliceGapMinutes, now) {
  const start = Date.UTC(Number(r.year), Number(r.month) - 1, Number(r.day), 0,
    Number(r.sliceIndex) * sliceGapMinutes);
  const len = sliceGapMinutes * 60000;
  const elapsed = now.getTime() - start;
  if (elapsed >= len) return null;
  // Tối thiểu 1 phút: đồng hồ gateway và máy chủ lệch nhau vài giây không được
  // làm một lát vừa có số đo biến mất.
  return Math.min(1, Math.max(60000, elapsed) / len);
}

/**
 * Dòng fog_household_data / fog_house_data → cùng dạng với dòng thiết bị.
 *
 * Bolt_cloudMerge.rollupToHousehold() gộp bằng `acc[1] += devAvg; acc[0] += 1`,
 * nên ở bảng gộp sumValue đã là tổng công suất và count là số thiết bị. Quy về
 * "một mẫu có giá trị bằng tổng" để sumValue/count và sliceToKwh() ra đúng tổng
 * của cả hộ, còn số thiết bị giữ lại ở `devices`.
 *
 * Từng bị che khuất: seed-demo.js sinh dòng hộ theo kiểu bảng thiết bị
 * (count = số mẫu), nên trên dữ liệu giả công thức sai vẫn cho số trông đúng.
 */
function fromRollup(r) {
  const devices = Number(r.count);
  return { ...r, sumValue: Number(r.sumValue), count: devices > 0 ? 1 : 0, devices };
}

/** Cộng dồn nhiều lát thành tổng kWh. */
function sumKwh(rows, sliceGapMinutes) {
  return rows.reduce(
    (acc, r) => acc + rowKwh(r, sliceGapMinutes),
    0
  );
}

/**
 * Gom các lát của MỘT NGÀY ĐỊA PHƯƠNG thành chuỗi theo giờ (24 điểm).
 *
 * sliceIndex được topology tính theo UTC, còn người dùng đọc biểu đồ theo giờ
 * địa phương — nên phải quy đổi cả GIỜ lẫn NGÀY (xem services/timezone.js).
 * `rows` nên lấy từ tz.storageDayRange() để có đủ phần của ngày lưu trữ hôm
 * trước; hàm tự bỏ những lát không thuộc `localDate`.
 *
 * Giờ không có lát nào trả `null`, KHÔNG phải 0: 0 W là số đo thật (thiết bị
 * tắt), còn null là không biết. Biểu đồ dựa vào đó để ngắt đường thay vì vẽ
 * như thể nhà không dùng điện.
 *
 * @param {string} localDate YYYY-MM-DD theo giờ địa phương
 */
function toHourlySeries(rows, sliceGapMinutes, localDate) {
  const hours = Array.from({ length: 24 }, (_, h) => ({ hour: h, kwh: 0, watt: 0, samples: 0 }));
  for (const r of rows) {
    if (!(Number(r.count) > 0)) continue;   // lát không có mẫu: không biết, không phải 0 W
    const local = tz.toLocal(r.year, r.month, r.day, r.sliceIndex, sliceGapMinutes);
    if (local.date !== localDate) continue;
    const h = hours[local.hour];
    h.kwh += rowKwh(r, sliceGapMinutes);
    h.watt += Number(r.sumValue) / Number(r.count);
    h.samples += 1;
  }
  return hours.map(h => ({
    hour: h.hour,
    kwh: h.samples ? round3(h.kwh) : null,
    avgWatt: h.samples ? Math.round(h.watt / h.samples) : null,
  }));
}

/**
 * Tổng kWh theo NGÀY ĐỊA PHƯƠNG.
 *
 * Khoá theo ngày lưu trữ (UTC) thì mỗi "ngày" lệch 7 tiếng: tổng hôm nay thiếu
 * buổi sáng sớm và lẫn sáng sớm của ngày mai.
 *
 * @returns {Map<string, number>} YYYY-MM-DD → kWh; ngày không có lát nào thì
 *          không có khoá (khác với ngày có lát mà tổng bằng 0)
 */
function dailyKwhLocal(rows, sliceGapMinutes) {
  const byDay = new Map();
  for (const r of rows) {
    if (!(Number(r.count) > 0)) continue;
    const { date } = tz.toLocal(r.year, r.month, r.day, r.sliceIndex, sliceGapMinutes);
    const kwh = rowKwh(r, sliceGapMinutes);
    byDay.set(date, (byDay.get(date) || 0) + kwh);
  }
  return byDay;
}

/** Giữ lại những lát thuộc khoảng ngày ĐỊA PHƯƠNG [from, to] (YYYY-MM-DD). */
function inLocalRange(rows, sliceGapMinutes, from, to, now = new Date()) {
  return rows.filter(r => {
    const { date } = tz.toLocal(r.year, r.month, r.day, r.sliceIndex, sliceGapMinutes);
    return date >= from && date <= to;
  }).map(r => {
    const coverage = sliceCoverage(r, sliceGapMinutes, now);
    return coverage == null ? r : { ...r, coverage };
  });
}

/**
 * Dự báo sản lượng cả tháng từ phần đã dùng.
 *
 * Cố ý dùng phép ngoại suy tuyến tính theo số ngày đã trôi qua, KHÔNG dùng mô
 * hình phức tạp: người dùng phải hiểu được con số này đến từ đâu ("bạn đang
 * dùng trung bình X kWh/ngày, còn Y ngày nữa"). Trả kèm avgPerDay để giao
 * diện giải thích được cách tính thay vì đưa ra một con số bí ẩn.
 */
function projectMonth(kwhSoFar, daysElapsed, daysInMonth) {
  if (daysElapsed <= 0) return { projectedKwh: 0, avgPerDay: 0, daysLeft: daysInMonth };
  const avgPerDay = kwhSoFar / daysElapsed;
  return {
    projectedKwh: round2(avgPerDay * daysInMonth),
    avgPerDay: round2(avgPerDay),
    daysLeft: Math.max(0, daysInMonth - daysElapsed),
  };
}

/** So sánh hai kỳ, trả về % thay đổi (dương = tăng). */
function compare(current, previous) {
  if (!previous || previous === 0) return { delta: null, percent: null };
  const delta = current - previous;
  return { delta: round2(delta), percent: Math.round((delta / previous) * 100) };
}

function daysInMonth(year, month) {
  return new Date(year, month, 0).getDate();
}

function round2(n) { return Math.round(n * 100) / 100; }
function round3(n) { return Math.round(n * 1000) / 1000; }

module.exports = {
  sliceToKwh, rowKwh, fromRollup, sumKwh, toHourlySeries, dailyKwhLocal, inLocalRange,
  projectMonth, compare, daysInMonth,
};
