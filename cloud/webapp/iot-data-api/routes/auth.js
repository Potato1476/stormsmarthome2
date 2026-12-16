'use strict';
/**
 * Đăng nhập, đăng xuất, xem thông tin phiên.
 *
 * Chống dò mật khẩu bằng cách đếm số lần sai theo tên đăng nhập + địa chỉ IP
 * và tạm khoá sau nhiều lần thất bại. Bộ đếm nằm trong bộ nhớ tiến trình:
 * đủ cho một máy chủ đơn; nếu chạy nhiều bản sao thì nên chuyển sang Redis.
 */
const express = require('express');
const auth = require('../services/auth');

const router = express.Router();

const MAX_FAILS = 8;
const WINDOW_MS = 15 * 60 * 1000;
const fails = new Map();   // khoá → { count, until }

function failKey(req, username) {
  return `${req.ip}|${String(username).toLowerCase()}`;
}

function isLocked(key) {
  const rec = fails.get(key);
  if (!rec) return false;
  if (Date.now() > rec.until) { fails.delete(key); return false; }
  return rec.count >= MAX_FAILS;
}

function noteFail(key) {
  const rec = fails.get(key) || { count: 0, until: Date.now() + WINDOW_MS };
  rec.count += 1;
  rec.until = Date.now() + WINDOW_MS;
  fails.set(key, rec);
}

const wrap = fn => (req, res, next) => Promise.resolve(fn(req, res, next)).catch(next);

/** Ai đang đăng nhập. Trả 200 kèm null để trang biết mà chuyển hướng. */
router.get('/me', (req, res) => {
  if (!req.session) return res.json({ account: null });
  res.json({
    account: {
      username: req.session.username,
      fullName: req.session.fullName,
      role: req.session.role,
      scope: req.session.scope,
    },
  });
});

router.post('/login', wrap(async (req, res) => {
  const username = String(req.body?.username || '').trim();
  const password = String(req.body?.password || '');

  if (!username || !password) {
    return res.status(400).json({ error: 'Vui lòng nhập đầy đủ tên đăng nhập và mật khẩu.' });
  }

  const key = failKey(req, username);
  if (isLocked(key)) {
    return res.status(429).json({
      error: 'Bạn đã nhập sai quá nhiều lần. Vui lòng thử lại sau 15 phút.',
    });
  }

  const account = await auth.findByUsername(username);
  // Cùng một thông điệp cho "không có tài khoản" và "sai mật khẩu" — nếu tách
  // ra, kẻ tấn công dò được tên đăng nhập nào tồn tại.
  const ok = account && auth.verifyPassword(password, account.password_hash);
  if (!ok) {
    noteFail(key);
    return res.status(401).json({ error: 'Tên đăng nhập hoặc mật khẩu không đúng.' });
  }

  fails.delete(key);
  await auth.touchLogin(account.account_id);
  auth.setSessionCookie(res, account);
  res.json({
    account: {
      username: account.username,
      fullName: account.full_name,
      scope: { houseId: account.house_id, householdId: account.household_id },
    },
  });
}));

router.post('/logout', (req, res) => {
  auth.clearSessionCookie(res);
  res.json({ ok: true });
});

module.exports = router;
