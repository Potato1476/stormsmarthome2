'use strict';
/**
 * Kết nối CSDL dùng cho các tính năng của trang chủ nhà.
 *
 * Dùng connection POOL với API promise, khác `iot-db.js` (một connection đơn,
 * callback style, tự nối lại thủ công). Pool xử lý đứt kết nối và truy vấn
 * đồng thời tốt hơn — cần thiết khi nhiều hộ cùng mở trang. Hai lớp tồn tại
 * song song có chủ đích: không sửa đường cũ đang chạy ổn định.
 */
const fs = require('fs');
const path = require('path');
const mysql = require('mysql2/promise');

const pool = mysql.createPool({
  host: process.env.DB_HOST || 'cloud-mysql',
  port: Number(process.env.DB_PORT) || 3306,
  user: process.env.DB_USER || 'user1',
  // ?? chứ không phải || : mật khẩu RỖNG là giá trị hợp lệ (máy dev, CI).
  // Dùng || sẽ âm thầm thay bằng mật khẩu mặc định và báo "access denied".
  password: process.env.DB_PASS ?? 'Uet123',
  database: process.env.DB_NAME || 'iotdata_fog',
  waitForConnections: true,
  connectionLimit: 10,
  charset: 'utf8mb4_unicode_ci',
  timezone: 'Z',
});

/**
 * Tạo bảng người dùng và nạp biểu giá nếu chưa có. Idempotent — chạy mỗi lần
 * khởi động để một lần deploy mới là đủ, không cần bước migrate thủ công.
 */
async function initUserSchema() {
  const run = async (file) => {
    const sql = fs.readFileSync(path.join(__dirname, file), 'utf8');
    // tách theo dấu ; ở cuối câu lệnh, bỏ comment và dòng trống
    const statements = sql
      .split(/;\s*$/m)
      .map(s => s.replace(/^\s*--.*$/gm, '').trim())
      .filter(Boolean);
    for (const st of statements) {
      await pool.query(st);
    }
  };
  await run('schema-user.sql');
  await run('seed-tariff.sql');
  console.log('[db] Bảng người dùng và biểu giá đã sẵn sàng.');
}

module.exports = { pool, initUserSchema };
