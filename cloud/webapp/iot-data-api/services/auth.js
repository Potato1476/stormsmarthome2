'use strict';
/**
 * Xác thực và phiên đăng nhập.
 *
 * Không dùng thư viện ngoài: `crypto.scrypt` và HMAC đều có sẵn trong Node, đủ
 * cho mô hình phiên đơn giản này và giữ ảnh Docker gọn.
 *
 * Phiên nằm trong một cookie ĐÃ KÝ, chứa mã tài khoản và hạn dùng. Chữ ký
 * chặn việc tự chế cookie; cookie httpOnly chặn JavaScript trên trang đọc
 * trộm; SameSite=Lax chặn gửi kèm từ site khác.
 *
 * Điểm quan trọng nhất về bảo mật của cả sản phẩm: PHẠM VI DỮ LIỆU (mã nhà,
 * mã hộ) luôn lấy từ phiên đăng nhập — không bao giờ từ tham số URL do trình
 * duyệt gửi lên. Trước đây chỉ cần sửa `?house_id=` trên thanh địa chỉ là xem
 * được nhà người khác.
 */
const crypto = require('crypto');
const { pool } = require('../db/pool');

const COOKIE = 'dnt_session';
const TTL_MS = Number(process.env.SESSION_TTL_HOURS || 24 * 14) * 3600 * 1000;

/**
 * Khoá ký phiên. Trong môi trường thật phải đặt SESSION_SECRET; nếu thiếu thì
 * sinh ngẫu nhiên lúc khởi động — an toàn, nhưng mọi người sẽ bị đăng xuất sau
 * mỗi lần khởi động lại, nên cảnh báo rõ.
 */
const SECRET = process.env.SESSION_SECRET || (() => {
  console.warn('[auth] Thiếu SESSION_SECRET — dùng khoá tạm, phiên sẽ mất khi khởi động lại.');
  return crypto.randomBytes(32).toString('hex');
})();

// ── Mật khẩu ────────────────────────────────────────────────────────────────

function hashPassword(plain) {
  const salt = crypto.randomBytes(16);
  const hash = crypto.scryptSync(plain, salt, 64);
  return `scrypt$${salt.toString('hex')}$${hash.toString('hex')}`;
}

function verifyPassword(plain, stored) {
  const [scheme, saltHex, hashHex] = String(stored).split('$');
  if (scheme !== 'scrypt' || !saltHex || !hashHex) return false;
  const expected = Buffer.from(hashHex, 'hex');
  const actual = crypto.scryptSync(plain, Buffer.from(saltHex, 'hex'), expected.length);
  // So sánh thời gian hằng định: so sánh chuỗi thường để lộ độ dài khớp qua
  // thời gian phản hồi.
  return crypto.timingSafeEqual(expected, actual);
}

// ── Cookie phiên ────────────────────────────────────────────────────────────

function sign(payload) {
  const body = Buffer.from(JSON.stringify(payload)).toString('base64url');
  const mac = crypto.createHmac('sha256', SECRET).update(body).digest('base64url');
  return `${body}.${mac}`;
}

function unsign(token) {
  if (typeof token !== 'string' || !token.includes('.')) return null;
  const [body, mac] = token.split('.');
  const expected = crypto.createHmac('sha256', SECRET).update(body).digest('base64url');
  const a = Buffer.from(mac || '');
  const b = Buffer.from(expected);
  if (a.length !== b.length || !crypto.timingSafeEqual(a, b)) return null;
  try {
    const payload = JSON.parse(Buffer.from(body, 'base64url').toString());
    if (!payload.exp || Date.now() > payload.exp) return null;
    return payload;
  } catch {
    return null;
  }
}

function setSessionCookie(res, account) {
  const token = sign({
    id: account.account_id,
    h: account.house_id,
    hh: account.household_id,
    exp: Date.now() + TTL_MS,
  });
  const parts = [
    `${COOKIE}=${token}`,
    'Path=/',
    'HttpOnly',
    'SameSite=Lax',
    `Max-Age=${Math.floor(TTL_MS / 1000)}`,
  ];
  // Chỉ bật Secure khi chạy sau HTTPS — bật ở môi trường dev http sẽ khiến
  // trình duyệt bỏ qua cookie và đăng nhập không bao giờ thành công.
  if (process.env.COOKIE_SECURE === 'true') parts.push('Secure');
  res.setHeader('Set-Cookie', parts.join('; '));
}

function clearSessionCookie(res) {
  res.setHeader('Set-Cookie', `${COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0`);
}

function readCookie(req, name) {
  const raw = req.headers.cookie;
  if (!raw) return null;
  for (const part of raw.split(';')) {
    const idx = part.indexOf('=');
    if (idx < 0) continue;
    if (part.slice(0, idx).trim() === name) return part.slice(idx + 1).trim();
  }
  return null;
}

// ── Truy vấn tài khoản ──────────────────────────────────────────────────────

async function findByUsername(username) {
  const [rows] = await pool.query(
    `SELECT account_id, username, password_hash, full_name, house_id, household_id, role
       FROM account WHERE username = ? LIMIT 1`, [String(username).trim().toLowerCase()]);
  return rows[0] || null;
}

async function findById(id) {
  const [rows] = await pool.query(
    `SELECT account_id, username, full_name, house_id, household_id, role
       FROM account WHERE account_id = ? LIMIT 1`, [id]);
  return rows[0] || null;
}

async function touchLogin(id) {
  await pool.query('UPDATE account SET last_login_at = ? WHERE account_id = ?', [Date.now(), id]);
}

async function createAccount({ username, password, fullName, houseId, householdId, role = 'owner' }) {
  await pool.query(
    `INSERT INTO account (username, password_hash, full_name, house_id, household_id, role, created_at)
     VALUES (?,?,?,?,?,?,?)`,
    [String(username).trim().toLowerCase(), hashPassword(password), fullName || null,
     houseId, householdId, role, Date.now()]);
}

async function countAccounts() {
  const [rows] = await pool.query('SELECT COUNT(*) AS n FROM account');
  return Number(rows[0]?.n || 0);
}

// ── Middleware ──────────────────────────────────────────────────────────────

/** Gắn req.session nếu cookie hợp lệ. Không chặn request. */
async function attachSession(req, _res, next) {
  const payload = unsign(readCookie(req, COOKIE));
  if (payload) {
    const acc = await findById(payload.id).catch(() => null);
    // Đối chiếu lại với CSDL: nếu tài khoản bị đổi hộ hoặc xoá thì cookie cũ
    // phải hết hiệu lực ngay, không đợi hết hạn.
    if (acc) {
      req.session = {
        accountId: acc.account_id,
        username: acc.username,
        fullName: acc.full_name,
        role: acc.role,
        scope: { houseId: acc.house_id, householdId: acc.household_id },
      };
    }
  }
  next();
}

/** Chặn request chưa đăng nhập. */
function requireAuth(req, res, next) {
  if (!req.session) {
    return res.status(401).json({ error: 'Bạn cần đăng nhập để xem dữ liệu này.' });
  }
  next();
}

module.exports = {
  COOKIE, hashPassword, verifyPassword, setSessionCookie, clearSessionCookie,
  findByUsername, findById, touchLogin, createAccount, countAccounts,
  attachSession, requireAuth,
};
