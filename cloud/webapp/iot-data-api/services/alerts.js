'use strict';
/**
 * Cảnh báo cho chủ nhà, TÍNH TẠI CHỖ từ số đo thật so với ngưỡng họ tự đặt.
 *
 * Không đọc bảng *_notification nào: topology không ghi vào chúng (SHOW TABLES
 * trên DB thật không có), chỉ seed-demo.js từng tạo device_notification. Mọi
 * cảnh báo ở đây truy được về đúng một nguồn:
 *   vượt ngưỡng cả nhà   fog_household_data.sumValue  vs user_setting.alert_power_watt
 *   vượt định mức        fog_device_data (lát 1 phút)  vs user_device.rated_watt
 *   vượt ngân sách       hoá đơn tính từ các lát       vs user_setting.monthly_budget_vnd
 * Thiếu ngưỡng nào thì bỏ luật đó — không tự nghĩ ra ngưỡng thay người dùng.
 */
const tz = require('./timezone');

/**
 * Thiết bị chạy quá công suất định mức bao nhiêu lần thì mới cảnh báo. Định mức
 * ghi trên nhãn là số danh định; động cơ khởi động hay sai số đo vượt nó một
 * chút là bình thường. Giữ khớp với nhãn "vượt định mức" ở giao diện
 * (public/static/home/home.js).
 */
const RATED_TOLERANCE = 1.3;

/** Thời điểm bắt đầu lát, giờ tuyệt đối (ISO) — để giao diện tính "x phút trước". */
function sliceStartIso(r, sliceGapMinutes) {
  return new Date(Date.UTC(Number(r.year), Number(r.month) - 1, Number(r.day),
    0, Number(r.sliceIndex) * sliceGapMinutes)).toISOString();
}

/** Nhãn giờ địa phương "12h30" của đầu lát. */
function localClock(r, sliceGapMinutes) {
  const { hour } = tz.toLocal(r.year, r.month, r.day, r.sliceIndex, sliceGapMinutes);
  const minute = (Number(r.sliceIndex) * sliceGapMinutes) % 60;
  return minute ? `${hour}h${String(minute).padStart(2, '0')}` : `${hour}h`;
}

const orderKey = r => `${r.year}${r.month}${r.day}${String(r.sliceIndex).padStart(4, '0')}`;
const vnd = n => new Intl.NumberFormat('vi-VN').format(Math.round(n)) + ' đ';

/**
 * @param {object} p
 * @param {object[]} p.householdRows   lát mức hộ ĐÃ QUA energy.fromRollup()
 * @param {object[]} p.latestDevices   lát 1 phút mới nhất của từng thiết bị
 * @param {Map<number, object>} p.profiles  user_device theo deviceId
 * @param {object|null} p.setting      user_setting của hộ
 * @param {{total:number}} p.bill          hoá đơn tháng tới hiện tại
 * @param {{total:number}} p.projectedBill hoá đơn dự kiến cả tháng
 * @param {number} p.sliceGap          sliceGap của householdRows
 * @param {string} p.localDate         "hôm nay" theo giờ địa phương
 */
function buildAlerts(p) {
  const alerts = [];
  const setting = p.setting || {};

  // 1. Công suất cả nhà vượt ngưỡng — chỉ trong hôm nay theo giờ địa phương
  const limit = Number(setting.alert_power_watt);
  if (limit > 0) {
    const over = p.householdRows.filter(r => {
      if (!(Number(r.count) > 0)) return false;
      if (tz.toLocal(r.year, r.month, r.day, r.sliceIndex, p.sliceGap).date !== p.localDate) return false;
      return Number(r.sumValue) / Number(r.count) > limit;
    });
    if (over.length) {
      const last = over.reduce((a, b) => (orderKey(b) > orderKey(a) ? b : a));
      const w = Math.round(Number(last.sumValue) / Number(last.count));
      alerts.push({
        type: 'household_power',
        severity: 'WARN',
        message: `Công suất cả nhà đạt ${w} W lúc ${localClock(last, p.sliceGap)}, `
               + `vượt ngưỡng ${limit} W bạn đặt`
               + (over.length > 1 ? ` (${over.length} lần trong hôm nay)` : '') + '.',
        time: sliceStartIso(last, p.sliceGap),
      });
    }
  }

  // 2. Thiết bị chạy vượt công suất định mức — so với lát 1 phút mới nhất
  for (const r of p.latestDevices) {
    if (!(Number(r.count) > 0)) continue;
    const prof = p.profiles.get(Number(r.deviceId));
    const rated = Number(prof?.rated_watt);
    if (!(rated > 0)) continue;     // chưa khai định mức thì không có gì để so
    const w = Number(r.sumValue) / Number(r.count);
    if (w > rated * RATED_TOLERANCE) {
      alerts.push({
        type: 'device_over_rated',
        severity: 'WARN',
        deviceId: Number(r.deviceId),
        message: `${prof.name} đang chạy ${Math.round(w)} W, gấp ${(w / rated).toFixed(1)} lần `
               + `công suất định mức ${rated} W.`,
        time: sliceStartIso(r, 1),
      });
    }
  }

  // 3. Ngân sách tiền điện tháng
  const budget = Number(setting.monthly_budget_vnd);
  if (budget > 0) {
    if (p.bill.total > budget) {
      alerts.push({
        type: 'budget_exceeded', severity: 'CRIT', time: null,
        message: `Tiền điện tháng này đã tới ${vnd(p.bill.total)}, vượt mục tiêu ${vnd(budget)}.`,
      });
    } else if (p.projectedBill.total > budget) {
      alerts.push({
        type: 'budget_projected', severity: 'WARN', time: null,
        message: `Theo nhịp dùng hiện tại, tiền điện cả tháng dự kiến ${vnd(p.projectedBill.total)}, `
               + `vượt mục tiêu ${vnd(budget)}.`,
      });
    }
  }

  // Nghiêm trọng trước, rồi mới nhất trước; cảnh báo không có thời điểm xếp cuối nhóm
  const rank = { CRIT: 0, WARN: 1 };
  return alerts.sort((a, b) =>
    (rank[a.severity] - rank[b.severity])
    || String(b.time || '').localeCompare(String(a.time || '')));
}

module.exports = { buildAlerts, RATED_TOLERANCE };
