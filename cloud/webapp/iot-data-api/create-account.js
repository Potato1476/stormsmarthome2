#!/usr/bin/env node
'use strict';
/**
 * Tạo tài khoản.
 *
 *   node create-account.js <tên đăng nhập> <mật khẩu> <mã nhà> <mã hộ> [họ tên]
 *
 * Ví dụ:
 *   node create-account.js baonguyen 'Mk@2026kho' 1 0 'Nguyễn Gia Bảo'
 *
 * Mật khẩu truyền qua tham số dòng lệnh sẽ nằm trong lịch sử shell — với môi
 * trường thật, hãy đặt biến ACCOUNT_PASSWORD thay vì truyền trực tiếp.
 */
const { pool, initUserSchema } = require('./db/pool');
const auth = require('./services/auth');

async function main() {
  const [username, passwordArg, houseId, householdId, ...nameParts] = process.argv.slice(2);
  const password = process.env.ACCOUNT_PASSWORD || passwordArg;

  if (!username || !password || houseId === undefined || householdId === undefined) {
    console.error('Dùng: node create-account.js <tên đăng nhập> <mật khẩu> <mã nhà> <mã hộ> [họ tên]');
    process.exit(1);
  }
  if (password.length < 8) {
    console.error('Mật khẩu phải từ 8 ký tự trở lên.');
    process.exit(1);
  }

  await initUserSchema();

  const existing = await auth.findByUsername(username);
  if (existing) {
    console.error(`Tên đăng nhập "${username}" đã tồn tại.`);
    process.exit(1);
  }

  await auth.createAccount({
    username, password,
    fullName: nameParts.join(' ') || null,
    houseId: Number(houseId),
    householdId: Number(householdId),
  });

  console.log(`✓ Đã tạo tài khoản "${username}" cho nhà ${houseId}, hộ ${householdId}.`);
  await pool.end();
}

main().catch(e => { console.error(e.message); process.exit(1); });
