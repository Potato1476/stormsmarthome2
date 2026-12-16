'use strict';
/**
 * API quản trị — hiện chỉ có biểu giá điện.
 *
 * VÌ SAO CẦN QUYỀN RIÊNG: bảng `tariff` dùng chung cho mọi hộ, không gắn với
 * hộ nào. Mọi tài khoản tạo ra đều mặc định role='owner' (services/auth.js),
 * nên cho 'owner' sửa biểu giá nghĩa là bất kỳ chủ hộ nào cũng đổi được giá
 * điện của mọi hộ khác. Ở đây chỉ role='admin' được ghi; chủ hộ chỉ CHỌN biểu
 * giá cho nhà mình qua PUT /api/home/settings (user_setting.tariff_id).
 *
 * role được attachSession() đọc lại từ CSDL ở mỗi request, nên thu hồi quyền
 * quản trị có hiệu lực ngay, không đợi cookie hết hạn.
 */
const express = require('express');
const repo = require('../db/home-repo');
const { validateTiers, validateTariffHeader } = require('../services/tariff');

const router = express.Router();
const wrap = fn => (req, res, next) => Promise.resolve(fn(req, res, next)).catch(next);

router.use((req, res, next) => {
  if (req.session?.role !== 'admin') {
    return res.status(403).json({ error: 'Chỉ quản trị viên được sửa biểu giá điện.' });
  }
  next();
});

/** Đọc và kiểm tra thân request; trả {header, tiers} hoặc {error}. */
function parseTariffBody(body) {
  const header = {
    name: String(body?.name ?? '').trim(),
    authorityRef: body?.authorityRef ? String(body.authorityRef).trim() : null,
    effectiveFrom: body?.effectiveFrom,
    vatPercent: body?.vatPercent,
  };
  const h = validateTariffHeader(header);
  if (!h.ok) return { error: h.error };
  const tiers = (Array.isArray(body?.tiers) ? body.tiers : []).map(t => ({
    tier_no: Number(t.tierNo ?? t.tier_no),
    kwh_from: Number(t.kwhFrom ?? t.kwh_from),
    kwh_to: (t.kwhTo ?? t.kwh_to) == null ? null : Number(t.kwhTo ?? t.kwh_to),
    price_vnd: Number(t.priceVnd ?? t.price_vnd),
  }));
  const v = validateTiers(tiers);
  if (!v.ok) return { error: v.error };
  return { header: { ...header, vatPercent: Number(header.vatPercent) }, tiers };
}

function parseId(req, res) {
  const id = Number(req.params.id);
  if (!Number.isInteger(id) || id <= 0) {
    res.status(400).json({ error: 'Mã biểu giá không hợp lệ.' });
    return null;
  }
  return id;
}

// Đọc/ghi: tariff (tariff_id, name, authority_ref, effective_from, vat_percent)
//          tariff_tier (tariff_id, tier_no, kwh_from, kwh_to, price_vnd)

router.get('/tariffs', wrap(async (_req, res) => {
  res.json({ tariffs: await repo.listTariffs() });
}));

router.get('/tariffs/:id', wrap(async (req, res) => {
  const id = parseId(req, res); if (id == null) return;
  const t = await repo.getTariffById(id);
  if (!t) return res.status(404).json({ error: 'Không có biểu giá này.' });
  res.json({ tariff: t });
}));

router.post('/tariffs', wrap(async (req, res) => {
  const p = parseTariffBody(req.body);
  if (p.error) return res.status(400).json({ error: p.error });
  const id = await repo.saveTariff(null, p.header, p.tiers);
  res.status(201).json({ ok: true, tariffId: id });
}));

router.put('/tariffs/:id', wrap(async (req, res) => {
  const id = parseId(req, res); if (id == null) return;
  const p = parseTariffBody(req.body);
  if (p.error) return res.status(400).json({ error: p.error });
  const saved = await repo.saveTariff(id, p.header, p.tiers);
  if (saved == null) return res.status(404).json({ error: 'Không có biểu giá này.' });
  res.json({ ok: true, tariffId: id });
}));

router.delete('/tariffs/:id', wrap(async (req, res) => {
  const id = parseId(req, res); if (id == null) return;
  // Xoá biểu giá còn hộ đang chọn thì hộ đó âm thầm bị đổi sang biểu giá mặc
  // định — chặn lại để quản trị viên biết và chuyển các hộ trước.
  const n = await repo.countHouseholdsOnTariff(id);
  if (n > 0) {
    return res.status(409).json({ error: `Còn ${n} hộ đang dùng biểu giá này, không xoá được.` });
  }
  if (!(await repo.deleteTariff(id))) return res.status(404).json({ error: 'Không có biểu giá này.' });
  res.json({ ok: true });
}));

router.use((err, _req, res, _next) => {
  // Trùng (effective_from, name) — khoá UNIQUE uq_tariff_effective
  if (err.code === 'ER_DUP_ENTRY') {
    return res.status(409).json({ error: 'Đã có biểu giá cùng tên và cùng ngày hiệu lực.' });
  }
  console.error('[api/admin]', err);
  res.status(500).json({ error: 'Máy chủ gặp sự cố khi xử lý yêu cầu. Vui lòng thử lại.' });
});

module.exports = router;
