'use strict';
/**
 * Đọc dự báo của topology (bảng fog_forecast) cho trang chủ nhà.
 *
 * CHỈ DÙNG DÒNG level = 'device'. Kiểm chứng trên DB thật (hộ 0/0, lát 30 phút):
 *   level='household'          28,83
 *   Σ level='device' (10 cái)  288,25
 *   thực đo cả hộ               288,26
 * Bolt_cloudMerge.forecastAndSave() lấy `cs[1] / cs[0]` cho MỌI level, mà ở
 * bảng gộp cs[0] là số thiết bị — nên dòng mức hộ/nhà là dự báo của trung bình
 * MỘT thiết bị. Topology cố ý giữ đối xứng với Bolt_forecast của bản Monolithic
 * để so sánh hiệu năng, nên không sửa ở đó; tầng hiển thị cộng từ mức thiết bị.
 *
 * Bản chất số liệu: đây là dự báo cho TỪNG LÁT (forecast = (avg + median)/2 trên
 * các lát gần đây của cùng thiết bị), không phải "dự báo ngày mai".
 */
const tz = require('./timezone');

/**
 * keyStr mức thiết bị "houseId:householdId:deviceId:year:month:day:sliceIndex".
 * Sai định dạng trả null — không đoán.
 */
function parseDeviceKey(keyStr) {
  const p = String(keyStr).split(':');
  if (p.length !== 7) return null;
  const [h, hh, dev, year, month, day, slice] = p;
  const ints = [h, hh, dev, slice].map(Number);
  if (ints.some(n => !Number.isInteger(n) || n < 0)) return null;
  if (!/^\d{4}$/.test(year) || !/^\d{2}$/.test(month) || !/^\d{2}$/.test(day)) return null;
  return {
    houseId: ints[0], householdId: ints[1], deviceId: ints[2],
    year, month, day, sliceIndex: ints[3],
  };
}

/**
 * Dự báo theo giờ cho MỘT NGÀY ĐỊA PHƯƠNG, cùng đơn vị với biểu đồ thực đo
 * (kWh mỗi giờ) để vẽ chồng lên nhau.
 *
 * @param {{keyStr:string, forecastValue:number}[]} rows dòng level='device'
 * @param {number} sliceGapMinutes
 * @param {string} localDate YYYY-MM-DD
 * @param {number} [deviceId] chỉ lấy một thiết bị; bỏ trống = cả hộ (cộng các thiết bị)
 * @returns {{hour:number, forecastKwh:number|null}[]} 24 điểm; giờ không có dự báo = null
 */
function hourlyForecast(rows, sliceGapMinutes, localDate, deviceId) {
  // Cộng các thiết bị theo TỪNG LÁT trước (công suất cộng được), rồi mới đổi
  // lát → giờ địa phương.
  const bySlice = new Map();
  for (const r of rows) {
    const k = parseDeviceKey(r.keyStr);
    if (!k) continue;
    if (deviceId != null && k.deviceId !== Number(deviceId)) continue;
    const sk = `${k.year}:${k.month}:${k.day}:${k.sliceIndex}`;
    const cur = bySlice.get(sk) || { ...k, watt: 0 };
    cur.watt += Number(r.forecastValue);
    bySlice.set(sk, cur);
  }

  const hours = Array.from({ length: 24 }, (_, h) => ({ hour: h, kwh: 0, n: 0 }));
  for (const s of bySlice.values()) {
    const local = tz.toLocal(s.year, s.month, s.day, s.sliceIndex, sliceGapMinutes);
    if (local.date !== localDate) continue;
    hours[local.hour].kwh += (s.watt * (sliceGapMinutes / 60)) / 1000;
    hours[local.hour].n += 1;
  }
  return hours.map(h => ({
    hour: h.hour,
    forecastKwh: h.n ? Math.round(h.kwh * 1e6) / 1e6 : null,
  }));
}

module.exports = { parseDeviceKey, hourlyForecast };
