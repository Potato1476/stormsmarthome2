/**
 * Sinh dữ liệu mẫu để kiểm thử giao diện: 2 hộ gia đình, dữ liệu cả tháng
 * hiện tại + tháng trước, với thói quen dùng điện thực tế của một nhà VN
 * (điều hoà đêm, bình nóng lạnh sáng/tối, tủ lạnh chạy liên tục, bếp buổi trưa
 * và tối). Có chủ ý cài vài "vấn đề" để kiểm tra phần gợi ý: điện nền cao,
 * một thiết bị chiếm tỉ trọng lớn.
 */
const mysql = require('mysql2/promise');

const CFG = {
  host: process.env.DB_HOST || '127.0.0.1',
  port: Number(process.env.DB_PORT) || 3399,
  user: process.env.DB_USER || 'root',
  password: process.env.DB_PASS ?? '',
};
const DB = process.env.DB_NAME || 'iotdata_fog';
const SLICE_GAP = 30;                 // phút
const SLICES = (24 * 60) / SLICE_GAP; // 48 lát/ngày
const SAMPLES = 60;                   // số mẫu mỗi lát (mô phỏng đo 30s/lần)

// Hồ sơ thiết bị: [id, tên, công suất W, hàm hoạt động theo giờ → hệ số 0..1]
const DEVICES = [
  [1, 'Tủ lạnh', 120, () => 0.55 + Math.random() * 0.25],
  [2, 'Điều hoà phòng ngủ', 1100, h => (h >= 22 || h <= 6) ? 0.75 + Math.random() * 0.2 : (h >= 13 && h <= 15 ? 0.5 : 0.02)],
  [3, 'Bình nóng lạnh', 2500, h => (h >= 5 && h <= 7) || (h >= 18 && h <= 21) ? 0.45 + Math.random() * 0.3 : 0.01],
  [4, 'Bếp từ', 1800, h => (h >= 11 && h <= 12) || (h >= 17 && h <= 19) ? 0.5 + Math.random() * 0.35 : 0],
  [5, 'Máy giặt', 500, h => (h >= 8 && h <= 9) && Math.random() > 0.6 ? 0.7 : 0],
  [6, 'TV phòng khách', 90, h => (h >= 19 && h <= 23) ? 0.8 : 0.06],  // 0.06 = điện chờ
  [7, 'Đèn chiếu sáng', 150, h => (h >= 18 || h <= 5) ? 0.6 : 0.05],
];

const pad = n => String(n).padStart(2, '0');

async function main() {
  const conn = await mysql.createConnection({ ...CFG, multipleStatements: true });
  await conn.query(`CREATE DATABASE IF NOT EXISTS \`${DB}\` CHARACTER SET utf8mb4`);
  await conn.query(`USE \`${DB}\``);

  // Bảng do topology Storm tạo — dựng lại đúng schema để test đường thật
  await conn.query(`CREATE TABLE IF NOT EXISTS fog_device_data (
    houseId INT NOT NULL, householdId INT NOT NULL, deviceId INT NOT NULL,
    year VARCHAR(4) NOT NULL, month VARCHAR(2) NOT NULL, day VARCHAR(2) NOT NULL,
    sliceIndex INT NOT NULL, sliceGap INT NOT NULL,
    sumValue DOUBLE DEFAULT 0, count DOUBLE DEFAULT 0, updatedAt BIGINT,
    event_ts BIGINT DEFAULT 0, firstWrittenAt BIGINT DEFAULT 0,
    PRIMARY KEY (houseId, householdId, deviceId, year, month, day, sliceIndex, sliceGap)
  ) ENGINE=InnoDB DEFAULT CHARSET=utf8`);
  await conn.query(`CREATE TABLE IF NOT EXISTS fog_household_data (
    houseId INT NOT NULL, householdId INT NOT NULL,
    year VARCHAR(4) NOT NULL, month VARCHAR(2) NOT NULL, day VARCHAR(2) NOT NULL,
    sliceIndex INT NOT NULL, sliceGap INT NOT NULL,
    sumValue DOUBLE DEFAULT 0, count DOUBLE DEFAULT 0, updatedAt BIGINT,
    PRIMARY KEY (houseId, householdId, year, month, day, sliceIndex, sliceGap)
  ) ENGINE=InnoDB DEFAULT CHARSET=utf8`);
  await conn.query(`CREATE TABLE IF NOT EXISTS fog_house_data (
    houseId INT NOT NULL, year VARCHAR(4) NOT NULL, month VARCHAR(2) NOT NULL,
    day VARCHAR(2) NOT NULL, sliceIndex INT NOT NULL, sliceGap INT NOT NULL,
    sumValue DOUBLE DEFAULT 0, count DOUBLE DEFAULT 0, updatedAt BIGINT,
    PRIMARY KEY (houseId, year, month, day, sliceIndex, sliceGap)
  ) ENGINE=InnoDB DEFAULT CHARSET=utf8`);
  await conn.query(`CREATE TABLE IF NOT EXISTS device_notification (
    id INT AUTO_INCREMENT PRIMARY KEY,
    house_id VARCHAR(16), household_id INT, device_id INT,
    message TEXT, severity VARCHAR(16), reg_date DATETIME
  ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);

  for (const t of ['fog_device_data', 'fog_household_data', 'fog_house_data', 'device_notification']) {
    await conn.query(`TRUNCATE TABLE ${t}`);
  }

  const now = new Date();
  const households = [
    { houseId: 1, householdId: 0, scale: 0.42 },
    { houseId: 1, householdId: 1, scale: 0.26 },  // hộ nhỏ hơn, dùng ít
  ];

  const devRows = [], hhRows = [], houseRows = [];
  const months = [
    { y: now.getFullYear(), m: now.getMonth() + 1, upto: now.getDate() },
    { y: new Date(now.getFullYear(), now.getMonth() - 1, 1).getFullYear(),
      m: new Date(now.getFullYear(), now.getMonth() - 1, 1).getMonth() + 1,
      upto: new Date(now.getFullYear(), now.getMonth(), 0).getDate() },
  ];

  for (const { y, m, upto } of months) {
    for (let d = 1; d <= upto; d++) {
      for (const hh of households) {
        const houseTotals = new Array(SLICES).fill(0);
        for (const [devId, , ratedW, profile] of DEVICES) {
          for (let s = 0; s < SLICES; s++) {
            // sliceIndex là giờ UTC (đúng như Bolt_ingest tính). Hồ sơ thói
            // quen dùng điện viết theo giờ VIỆT NAM, nên phải cộng +7 khi tra.
            const hour = (Math.floor((s * SLICE_GAP) / 60) + 7) % 24;
            // Tháng trước dùng ít hơn ~12% để phần "so với tháng trước" có nghĩa
            const monthFactor = m === months[0].m ? 1 : 0.88;
            const duty = profile(hour) * hh.scale * monthFactor;
            const avgW = Math.max(0, ratedW * duty);
            if (avgW < 0.5) continue;
            const sumValue = avgW * SAMPLES;
            devRows.push([hh.houseId, hh.householdId, devId, String(y), pad(m), pad(d),
                          s, SLICE_GAP, sumValue, SAMPLES, Date.now()]);
            houseTotals[s] += avgW;
          }
        }
        for (let s = 0; s < SLICES; s++) {
          if (houseTotals[s] <= 0) continue;
          hhRows.push([hh.houseId, hh.householdId, String(y), pad(m), pad(d),
                       s, SLICE_GAP, houseTotals[s] * SAMPLES, SAMPLES, Date.now()]);
          houseRows.push([hh.houseId, String(y), pad(m), pad(d), s, SLICE_GAP,
                          houseTotals[s] * SAMPLES, SAMPLES, Date.now()]);
        }
      }
    }
  }

  await insertBatch(conn, 'fog_device_data',
    '(houseId,householdId,deviceId,year,month,day,sliceIndex,sliceGap,sumValue,count,updatedAt)', devRows);
  await insertBatch(conn, 'fog_household_data',
    '(houseId,householdId,year,month,day,sliceIndex,sliceGap,sumValue,count,updatedAt)', hhRows);
  await insertBatch(conn, 'fog_house_data',
    '(houseId,year,month,day,sliceIndex,sliceGap,sumValue,count,updatedAt)',
    dedupeHouse(houseRows));

  // Vài cảnh báo mẫu
  const alerts = [
    ['1', 0, 3, 'Bình nóng lạnh tiêu thụ 3.180 W, vượt xa mức bình thường 2.500 W', 'WARNING', minutesAgo(35)],
    ['1', 0, 2, 'Điều hoà phòng ngủ chạy liên tục 9 giờ không nghỉ', 'INFO', minutesAgo(190)],
    ['1', 0, 4, 'Bếp từ đạt đỉnh 2.940 W lúc 18:20', 'INFO', minutesAgo(1400)],
  ];
  for (const a of alerts) {
    await conn.query(
      'INSERT INTO device_notification (house_id,household_id,device_id,message,severity,reg_date) VALUES (?,?,?,?,?,?)', a);
  }

  // Đặt sẵn tên cho vài thiết bị, để trống vài cái nhằm kiểm tra luồng "đặt tên"
  await conn.query(`CREATE TABLE IF NOT EXISTS user_device (
    house_id INT NOT NULL, household_id INT NOT NULL, device_id INT NOT NULL,
    name VARCHAR(80) NOT NULL, category VARCHAR(32) NOT NULL DEFAULT 'khac',
    room VARCHAR(48) DEFAULT NULL, rated_watt INT DEFAULT NULL,
    is_essential TINYINT(1) NOT NULL DEFAULT 0, updated_at BIGINT NOT NULL,
    PRIMARY KEY (house_id, household_id, device_id)
  ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
  const named = [
    [1, 0, 1, 'Tủ lạnh', 'tu-lanh', 'Bếp', 120],
    [1, 0, 2, 'Điều hoà phòng ngủ', 'dieu-hoa', 'Phòng ngủ', 1100],
    [1, 0, 3, 'Bình nóng lạnh', 'binh-nong-lanh', 'Nhà tắm', 2500],
    [1, 0, 4, 'Bếp từ', 'bep', 'Bếp', 1800],
  ];
  for (const n of named) {
    await conn.query(
      `INSERT IGNORE INTO user_device
       (house_id,household_id,device_id,name,category,room,rated_watt,updated_at)
       VALUES (?,?,?,?,?,?,?,?)`, [...n, Date.now()]);
  }

  await conn.query(`CREATE TABLE IF NOT EXISTS user_setting (
    house_id INT NOT NULL, household_id INT NOT NULL,
    display_name VARCHAR(80) DEFAULT NULL, monthly_budget_vnd INT DEFAULT NULL,
    alert_power_watt INT DEFAULT NULL, tariff_id INT DEFAULT NULL,
    updated_at BIGINT NOT NULL, PRIMARY KEY (house_id, household_id)
  ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4`);
  await conn.query(
    `INSERT IGNORE INTO user_setting
     (house_id,household_id,display_name,monthly_budget_vnd,alert_power_watt,updated_at)
     VALUES (1,0,'Nhà anh Bảo',900000,5000,?), (1,1,'Nhà cô Lan',600000,4000,?)`,
    [Date.now(), Date.now()]);

  console.log(`✓ Đã nạp: ${devRows.length} lát thiết bị, ${hhRows.length} lát hộ, ${alerts.length} cảnh báo`);
  await conn.end();
}

function dedupeHouse(rows) {
  const map = new Map();
  for (const r of rows) {
    const key = r.slice(0, 6).join('|');
    if (map.has(key)) {
      map.get(key)[6] += r[6];
    } else map.set(key, [...r]);
  }
  return [...map.values()];
}

async function insertBatch(conn, table, cols, rows) {
  const CHUNK = 2000;
  for (let i = 0; i < rows.length; i += CHUNK) {
    const chunk = rows.slice(i, i + CHUNK);
    const ph = chunk.map(r => `(${r.map(() => '?').join(',')})`).join(',');
    await conn.query(`INSERT IGNORE INTO ${table} ${cols} VALUES ${ph}`, chunk.flat());
  }
}

function minutesAgo(m) {
  return new Date(Date.now() - m * 60000).toISOString().slice(0, 19).replace('T', ' ');
}

main().catch(e => { console.error(e); process.exit(1); });
