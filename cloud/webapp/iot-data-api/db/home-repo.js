'use strict';
/**
 * Truy vấn dữ liệu cho trang chủ nhà.
 *
 * Toàn bộ truy vấn dùng tham số hoá (?) — bảo vệ khỏi SQL injection. Lớp cũ
 * (iot-db.js) nối chuỗi trực tiếp; code mới không lặp lại lỗi đó.
 *
 * Quy ước sliceGap: mọi truy vấn ở đây dùng cửa sổ 30 phút (48 lát/ngày) —
 * đủ mịn để vẽ đường theo giờ, đủ thô để một tháng chỉ vài nghìn dòng.
 */
const { pool } = require('./pool');
const { fromRollup } = require('../services/energy');

const SLICE_GAP = 30;

/** Biểu giá còn hiệu lực tại `date` (mặc định hôm nay), kèm các bậc. */
async function getActiveTariff(date = new Date()) {
  const iso = date.toISOString().slice(0, 10);
  const [tariffs] = await pool.query(
    `SELECT tariff_id, name, authority_ref, effective_from, vat_percent
       FROM tariff WHERE effective_from <= ?
      ORDER BY effective_from DESC LIMIT 1`, [iso]);
  if (!tariffs.length) return null;
  const tariff = tariffs[0];
  const [tiers] = await pool.query(
    `SELECT tier_no, kwh_from, kwh_to, price_vnd
       FROM tariff_tier WHERE tariff_id = ? ORDER BY tier_no`, [tariff.tariff_id]);
  return { ...tariff, vat_percent: Number(tariff.vat_percent), tiers };
}

/** Một biểu giá theo mã, kèm các bậc; null nếu không có. */
async function getTariffById(tariffId) {
  const [tariffs] = await pool.query(
    `SELECT tariff_id, name, authority_ref, effective_from, vat_percent
       FROM tariff WHERE tariff_id = ?`, [tariffId]);
  if (!tariffs.length) return null;
  const [tiers] = await pool.query(
    `SELECT tier_no, kwh_from, kwh_to, price_vnd
       FROM tariff_tier WHERE tariff_id = ? ORDER BY tier_no`, [tariffId]);
  return { ...tariffs[0], vat_percent: Number(tariffs[0].vat_percent), tiers };
}

/**
 * Biểu giá áp cho MỘT HỘ: biểu giá chủ hộ đã chọn (user_setting.tariff_id),
 * nếu không chọn thì biểu giá mới nhất còn hiệu lực.
 *
 * Trước đây mọi chỗ tính tiền đều gọi thẳng getActiveTariff(), nên lựa chọn
 * biểu giá trong phần thiết lập được lưu lại mà không bao giờ được dùng.
 */
async function getTariffForHousehold(houseId, householdId, date = new Date()) {
  const [rows] = await pool.query(
    `SELECT tariff_id FROM user_setting WHERE house_id = ? AND household_id = ?`,
    [houseId, householdId]);
  const chosen = rows[0]?.tariff_id;
  if (chosen) {
    const t = await getTariffById(chosen);
    if (t) return t;            // biểu giá đã chọn bị xoá thì rơi về mặc định
  }
  return getActiveTariff(date);
}

/** Danh sách biểu giá (không kèm bậc) để chủ hộ chọn. */
async function listTariffs() {
  const [rows] = await pool.query(
    `SELECT tariff_id, name, authority_ref, effective_from, vat_percent
       FROM tariff ORDER BY effective_from DESC, tariff_id DESC`);
  return rows.map(r => ({ ...r, vat_percent: Number(r.vat_percent) }));
}

/**
 * Ghi biểu giá và các bậc trong MỘT transaction: biểu giá thiếu bậc (hoặc bậc
 * mồ côi) mà lọt vào DB thì mọi hộ đang dùng nó tính tiền sai.
 * Bậc phải đã qua tariff.validateTiers() trước khi gọi.
 * @param {number|null} tariffId null = tạo mới
 */
async function saveTariff(tariffId, header, tiers) {
  const conn = await pool.getConnection();
  try {
    await conn.beginTransaction();
    let id = tariffId;
    if (id == null) {
      const [r] = await conn.query(
        `INSERT INTO tariff (name, authority_ref, effective_from, vat_percent) VALUES (?,?,?,?)`,
        [header.name, header.authorityRef || null, header.effectiveFrom, header.vatPercent]);
      id = r.insertId;
    } else {
      const [r] = await conn.query(
        `UPDATE tariff SET name = ?, authority_ref = ?, effective_from = ?, vat_percent = ?
          WHERE tariff_id = ?`,
        [header.name, header.authorityRef || null, header.effectiveFrom, header.vatPercent, id]);
      if (!r.affectedRows) { await conn.rollback(); return null; }
      await conn.query(`DELETE FROM tariff_tier WHERE tariff_id = ?`, [id]);
    }
    for (const t of tiers) {
      await conn.query(
        `INSERT INTO tariff_tier (tariff_id, tier_no, kwh_from, kwh_to, price_vnd) VALUES (?,?,?,?,?)`,
        [id, t.tier_no, t.kwh_from, t.kwh_to, t.price_vnd]);
    }
    await conn.commit();
    return id;
  } catch (e) {
    await conn.rollback();
    throw e;
  } finally {
    conn.release();
  }
}

/** Xoá biểu giá (bậc bị xoá theo, FK ON DELETE CASCADE). Trả false nếu không có. */
async function deleteTariff(tariffId) {
  const [r] = await pool.query(`DELETE FROM tariff WHERE tariff_id = ?`, [tariffId]);
  return r.affectedRows > 0;
}

/** Số hộ đang chọn biểu giá này — không cho xoá biểu giá còn người dùng. */
async function countHouseholdsOnTariff(tariffId) {
  const [rows] = await pool.query(
    `SELECT COUNT(*) AS n FROM user_setting WHERE tariff_id = ?`, [tariffId]);
  return Number(rows[0].n);
}

/**
 * Dự báo mức THIẾT BỊ của một hộ trong các ngày lưu trữ cho trước — đọc
 * fog_forecast (keyStr, forecastValue) với level = 'device'.
 *
 * Không đọc dòng level='household'/'house': ở đó forecastValue là dự báo của
 * trung bình MỘT thiết bị (xem services/forecast.js). Lọc theo tiền tố khoá
 * "houseId:householdId:" — có dấu hai chấm ở cuối để hộ 1 không khớp nhầm hộ 10.
 *
 * @param {string[]} storageDays YYYY-MM-DD (UTC) — thường lấy từ tz.storageDayRange()
 */
async function getDeviceForecasts(houseId, householdId, storageDays, sliceGap) {
  if (!storageDays.length) return [];
  const likes = storageDays.map(d => {
    const [y, m, dd] = d.split('-');
    return `${houseId}:${householdId}:%:${y}:${m}:${dd}:%`;
  });
  const [rows] = await pool.query(
    `SELECT keyStr, forecastValue FROM fog_forecast
      WHERE level = 'device' AND sliceGap = ?
        AND (${likes.map(() => 'keyStr LIKE ?').join(' OR ')})`,
    [sliceGap, ...likes]);
  return rows;
}

/**
 * Các lát dữ liệu ở mức HỘ trong một khoảng ngày LƯU TRỮ.
 *
 * Trả về đã qua energy.fromRollup(): ở bảng gộp, sumValue là TỔNG công suất và
 * count là số thiết bị — khác bảng thiết bị. Quy đổi ngay tại đây, một chỗ
 * duy nhất, để mọi nơi gọi (bảng điều khiển, biểu đồ, gợi ý, trợ lý) dùng chung
 * sliceToKwh() mà không phải nhớ bảng nào mang nghĩa gì.
 */
async function getHouseholdSlices(houseId, householdId, from, to) {
  const [rows] = await pool.query(
    `SELECT year, month, day, sliceIndex, sumValue, count
       FROM fog_household_data
      WHERE houseId = ? AND householdId = ? AND sliceGap = ?
        AND CONCAT(year,'-',month,'-',day) BETWEEN ? AND ?
      ORDER BY year, month, day, sliceIndex`,
    [houseId, householdId, SLICE_GAP, from, to]);
  return rows.map(fromRollup);
}

/** Các lát của một ngày, tách theo thiết bị. */
async function getDeviceSlicesForRange(houseId, householdId, from, to) {
  const [rows] = await pool.query(
    `SELECT deviceId, year, month, day, sliceIndex, sumValue, count
       FROM fog_device_data
      WHERE houseId = ? AND householdId = ? AND sliceGap = ?
        AND CONCAT(year,'-',month,'-',day) BETWEEN ? AND ?`,
    [houseId, householdId, SLICE_GAP, from, to]);
  return rows;
}

/**
 * Mọi thiết bị từng báo số về — đọc fog_device_data.deviceId.
 *
 * Danh mục thiết bị không được suy ra từ "có dữ liệu trong tháng này": làm vậy
 * thì thiết bị đã đặt tên mà tháng này chưa báo về sẽ biến khỏi danh sách.
 * DISTINCT trên tiền tố khoá chính (houseId, householdId, deviceId) nên MySQL
 * quét theo chỉ mục, không đọc cả bảng.
 */
async function getDeviceInventory(houseId, householdId) {
  const [rows] = await pool.query(
    `SELECT DISTINCT deviceId FROM fog_device_data
      WHERE houseId = ? AND householdId = ?
      ORDER BY deviceId`,
    [houseId, householdId]);
  return rows.map(r => Number(r.deviceId));
}

/**
 * Lát 1 phút gần nhất CÓ MẪU của mỗi thiết bị — đọc fog_device_data
 * (deviceId, year, month, day, sliceIndex, sumValue, count) với sliceGap = 1.
 *
 * Chỉ xét `fromDay` trở đi (ngày lưu trữ): thiết bị im lặng lâu hơn thì không
 * có "công suất hiện tại" để báo, trả về không có dòng thay vì một số cũ đội
 * lốt số mới. Cửa sổ ngắn cũng giữ truy vấn nhẹ: lát 1 phút là bảng lớn nhất.
 */
async function getLatestDevicePower(houseId, householdId, fromDay) {
  const [rows] = await pool.query(
    `SELECT deviceId, year, month, day, sliceIndex, sumValue, count FROM (
       SELECT deviceId, year, month, day, sliceIndex, sumValue, count,
              ROW_NUMBER() OVER (PARTITION BY deviceId
                ORDER BY year DESC, month DESC, day DESC, sliceIndex DESC) AS rn
         FROM fog_device_data
        WHERE houseId = ? AND householdId = ? AND sliceGap = 1 AND count > 0
          AND CONCAT(year,'-',month,'-',day) >= ?
     ) t WHERE rn = 1`,
    [houseId, householdId, fromDay]);
  return rows;
}

/** Hồ sơ thiết bị do người dùng đặt (tên, loại, phòng, công suất định mức). */
async function getDeviceProfiles(houseId, householdId) {
  const [rows] = await pool.query(
    `SELECT device_id, name, category, room, rated_watt, is_essential
       FROM user_device WHERE house_id = ? AND household_id = ?`,
    [houseId, householdId]);
  const map = new Map();
  for (const r of rows) map.set(Number(r.device_id), r);
  return map;
}

async function upsertDeviceProfile(houseId, householdId, deviceId, patch) {
  const now = Date.now();
  await pool.query(
    `INSERT INTO user_device
       (house_id, household_id, device_id, name, category, room, rated_watt, is_essential, updated_at)
     VALUES (?,?,?,?,?,?,?,?,?)
     ON DUPLICATE KEY UPDATE
       name = VALUES(name), category = VALUES(category), room = VALUES(room),
       rated_watt = VALUES(rated_watt), is_essential = VALUES(is_essential),
       updated_at = VALUES(updated_at)`,
    [houseId, householdId, deviceId, patch.name, patch.category || 'khac',
     patch.room || null, patch.ratedWatt || null, patch.isEssential ? 1 : 0, now]);
}

async function getSetting(houseId, householdId) {
  const [rows] = await pool.query(
    `SELECT display_name, monthly_budget_vnd, alert_power_watt, tariff_id
       FROM user_setting WHERE house_id = ? AND household_id = ?`,
    [houseId, householdId]);
  return rows[0] || null;
}

async function upsertSetting(houseId, householdId, patch) {
  const now = Date.now();
  await pool.query(
    `INSERT INTO user_setting
       (house_id, household_id, display_name, monthly_budget_vnd, alert_power_watt, tariff_id, updated_at)
     VALUES (?,?,?,?,?,?,?)
     ON DUPLICATE KEY UPDATE
       display_name = VALUES(display_name),
       monthly_budget_vnd = VALUES(monthly_budget_vnd),
       alert_power_watt = VALUES(alert_power_watt),
       tariff_id = VALUES(tariff_id),
       updated_at = VALUES(updated_at)`,
    [houseId, householdId, patch.displayName || null, patch.monthlyBudgetVnd || null,
     patch.alertPowerWatt || null, patch.tariffId || null, now]);
}

/** Danh sách nhà/hộ có dữ liệu — dùng cho bộ chọn khi chưa đăng nhập. */
async function listHouseholds(limit = 200) {
  const [rows] = await pool.query(
    `SELECT DISTINCT h.houseId, h.householdId, s.display_name
       FROM fog_household_data h
       LEFT JOIN user_setting s
         ON s.house_id = h.houseId AND s.household_id = h.householdId
      ORDER BY h.houseId, h.householdId LIMIT ?`, [limit]);
  return rows;
}

module.exports = {
  SLICE_GAP, getActiveTariff, getTariffById, getTariffForHousehold, listTariffs,
  saveTariff, deleteTariff, countHouseholdsOnTariff, getDeviceForecasts,
  getHouseholdSlices, getDeviceSlicesForRange,
  getDeviceInventory, getLatestDevicePower,
  getDeviceProfiles, upsertDeviceProfile, getSetting, upsertSetting,
  listHouseholds,
};
