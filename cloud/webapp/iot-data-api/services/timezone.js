'use strict';
/**
 * Quy đổi múi giờ giữa lớp lưu trữ và người dùng.
 *
 * VÌ SAO CẦN FILE NÀY — kiểm chứng trên dữ liệu thật:
 *
 * Topology tính `sliceIndex` từ epoch, tức là theo **UTC**:
 *     sliceIndex = (epochMillis % 86_400_000) / (sliceGap * 60_000)
 *
 * Nên `sliceIndex = 0` là 00:00 UTC, tương ứng **07:00 giờ Việt Nam**.
 * Trên bộ dữ liệu DEBS (thu tại Đức, UTC+2), đỉnh tiêu thụ rơi vào
 * sliceIndex 21 = 10:00 UTC = 12:00 trưa giờ Đức — đúng giờ nấu ăn. Nếu hiển
 * thị thẳng sliceIndex như giờ địa phương, biểu đồ sẽ báo đỉnh lúc "10h" và
 * mọi kết luận về giờ cao điểm, khung giờ đêm hay lời khuyên "đặt hẹn giờ tắt"
 * đều lệch.
 *
 * Vì vậy: lưu trữ theo UTC (không đổi, tránh phá dữ liệu cũ), quy đổi tại
 * tầng hiển thị. Toàn bộ chỗ nào diễn giải "giờ" phải đi qua file này.
 */

/** Lệch giờ của người dùng so với UTC. Việt Nam +7, không có giờ mùa hè. */
const OFFSET_HOURS = Number(process.env.DISPLAY_TZ_OFFSET_HOURS ?? 7);

/** Khung giờ đêm THEO GIỜ ĐỊA PHƯƠNG của người dùng (23h–5h). */
const NIGHT_HOURS_LOCAL = new Set([23, 0, 1, 2, 3, 4]);

/**
 * sliceIndex (UTC) → giờ địa phương 0..23.
 * @param {number} sliceIndex chỉ số lát trong ngày
 * @param {number} sliceGapMinutes bề rộng lát (phút)
 */
function sliceToLocalHour(sliceIndex, sliceGapMinutes) {
  const utcHour = Math.floor((Number(sliceIndex) * sliceGapMinutes) / 60);
  return ((utcHour + OFFSET_HOURS) % 24 + 24) % 24;
}

/** Lát này có rơi vào ban đêm theo giờ người dùng không. */
function isNightSlice(sliceIndex, sliceGapMinutes) {
  return NIGHT_HOURS_LOCAL.has(sliceToLocalHour(sliceIndex, sliceGapMinutes));
}

/**
 * Đổi ngày lưu trữ (UTC) sang ngày địa phương khi một lát bị đẩy qua ngày khác.
 * Trả về số ngày lệch: 0 = cùng ngày, +1 = thuộc ngày hôm sau theo giờ địa phương.
 *
 * Ví dụ với +7: lát 22:00 UTC ngày 25 chính là 05:00 ngày 26 giờ Việt Nam.
 */
function localDayShift(sliceIndex, sliceGapMinutes) {
  const utcHour = Math.floor((Number(sliceIndex) * sliceGapMinutes) / 60);
  return Math.floor((utcHour + OFFSET_HOURS) / 24);
}

/** Nhãn giờ hiển thị, ví dụ "19h". */
function hourLabel(localHour) {
  return `${localHour}h`;
}

function pad(n) { return String(n).padStart(2, '0'); }
function isoDate(d) {
  return `${d.getUTCFullYear()}-${pad(d.getUTCMonth() + 1)}-${pad(d.getUTCDate())}`;
}

/**
 * Một lát lưu trữ (ngày UTC + sliceIndex) → ngày và giờ theo giờ địa phương.
 *
 * Chỉ quy đổi GIỜ là chưa đủ: với +7, mọi lát từ 17h UTC trở đi thuộc về ngày
 * hôm sau. Lấy giờ modulo 24 mà giữ nguyên ngày lưu trữ sẽ gói 6h sáng hôm sau
 * vào ô 6h của hôm nay — biểu đồ một ngày khi đó trộn dữ liệu của hai ngày.
 *
 * @returns {{date: string, hour: number}} date dạng YYYY-MM-DD
 */
function toLocal(year, month, day, sliceIndex, sliceGapMinutes) {
  const shift = localDayShift(sliceIndex, sliceGapMinutes);
  const d = new Date(Date.UTC(Number(year), Number(month) - 1, Number(day) + shift));
  return { date: isoDate(d), hour: sliceToLocalHour(sliceIndex, sliceGapMinutes) };
}

/**
 * Ngày địa phương (YYYY-MM-DD) của một thời điểm.
 *
 * Không dùng date.getDate(): hàm đó trả theo múi giờ của MÁY CHỦ (container
 * chạy UTC), nên từ 17h UTC trở đi "hôm nay" của máy chủ đã là hôm qua của
 * người dùng.
 */
function localDateOf(date) {
  return isoDate(new Date(date.getTime() + OFFSET_HOURS * 3600 * 1000));
}

/**
 * Khoảng ngày LƯU TRỮ cần truy vấn để phủ trọn một khoảng ngày địa phương.
 *
 * Nới mỗi đầu một ngày rồi để toLocal() lọc lại: một ngày giờ Việt Nam bắt đầu
 * từ 17h UTC của ngày lưu trữ hôm trước. Nới cả hai đầu thay vì chỉ một đầu để
 * đúng với mọi độ lệch trong khoảng ±24h, kể cả múi giờ âm.
 *
 * @param {string} localFrom YYYY-MM-DD
 * @param {string} localTo   YYYY-MM-DD
 */
function storageDayRange(localFrom, localTo) {
  const shift = (iso, days) => {
    const [y, m, d] = iso.split('-').map(Number);
    return isoDate(new Date(Date.UTC(y, m - 1, d + days)));
  };
  return { from: shift(localFrom, -1), to: shift(localTo, 1) };
}

module.exports = {
  OFFSET_HOURS, NIGHT_HOURS_LOCAL,
  sliceToLocalHour, isNightSlice, localDayShift, hourLabel,
  toLocal, localDateOf, storageDayRange,
};
