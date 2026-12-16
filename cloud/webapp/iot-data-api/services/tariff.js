'use strict';
/**
 * Tính tiền điện theo biểu giá bậc thang.
 *
 * Điện sinh hoạt Việt Nam tính LŨY TIẾN: 50 kWh đầu tính giá bậc 1, 50 kWh
 * tiếp theo giá bậc 2, v.v. — không phải toàn bộ sản lượng nhân đơn giá của
 * bậc cao nhất. Đây là chỗ người dùng hay hiểu sai và cũng là chỗ phần mềm
 * hay tính sai, nên tách riêng thành module thuần (không I/O) để test được.
 */

/**
 * Chia sản lượng theo từng bậc.
 * @param {number} kwh sản lượng trong kỳ (kWh)
 * @param {Array<{tier_no:number, kwh_from:number, kwh_to:number|null, price_vnd:number}>} tiers
 * @returns {Array<{tier:number, kwh:number, price:number, amount:number}>} phần đã dùng ở mỗi bậc
 */
function splitByTier(kwh, tiers) {
  const sorted = [...tiers].sort((a, b) => a.tier_no - b.tier_no);
  const out = [];
  let remaining = Math.max(0, kwh);

  for (const t of sorted) {
    if (remaining <= 0) break;
    const span = t.kwh_to == null ? Infinity : t.kwh_to - t.kwh_from;
    const used = Math.min(remaining, span);
    if (used > 0) {
      out.push({
        tier: t.tier_no,
        kwh: round2(used),
        price: t.price_vnd,
        amount: Math.round(used * t.price_vnd),
      });
      remaining -= used;
    }
  }
  return out;
}

/**
 * Tính hoá đơn cho một kỳ.
 * @returns {{kwh:number, subtotal:number, vat:number, total:number,
 *            breakdown:Array, marginalPrice:number, avgPrice:number}}
 *   marginalPrice = đơn giá của kWh TIẾP THEO — con số quyết định việc tiết
 *   kiệm có đáng không, và luôn cao hơn giá trung bình khi đã lên bậc cao.
 */
function calculateBill(kwh, tiers, vatPercent = 8) {
  const breakdown = splitByTier(kwh, tiers);
  const subtotal = breakdown.reduce((s, b) => s + b.amount, 0);
  const vat = Math.round(subtotal * (vatPercent / 100));
  const sorted = [...tiers].sort((a, b) => a.tier_no - b.tier_no);
  const marginal = sorted.find(t => t.kwh_to == null || kwh < t.kwh_to) || sorted[sorted.length - 1];

  return {
    kwh: round2(kwh),
    subtotal,
    vat,
    total: subtotal + vat,
    breakdown,
    marginalPrice: marginal.price_vnd,
    avgPrice: kwh > 0 ? Math.round((subtotal + vat) / kwh) : 0,
  };
}

/**
 * Ngưỡng kWh còn lại trước khi nhảy sang bậc giá cao hơn.
 * Dùng để cảnh báo sớm: "còn 12 kWh nữa là sang bậc 2.998 đ/kWh".
 * @returns {{nextTier:number, kwhToNext:number, nextPrice:number}|null}
 */
function distanceToNextTier(kwh, tiers) {
  const sorted = [...tiers].sort((a, b) => a.tier_no - b.tier_no);
  for (const t of sorted) {
    if (t.kwh_to != null && kwh < t.kwh_to) {
      const next = sorted.find(x => x.tier_no === t.tier_no + 1);
      if (!next) return null;
      return {
        nextTier: next.tier_no,
        kwhToNext: round2(t.kwh_to - kwh),
        nextPrice: next.price_vnd,
      };
    }
  }
  return null; // đã ở bậc cuối
}

function round2(n) {
  return Math.round(n * 100) / 100;
}

/**
 * Kiểm tra các bậc giá TRƯỚC khi lưu.
 *
 * Biểu giá dùng chung cho mọi hộ, nên một biểu giá sai làm sai hoá đơn của tất
 * cả cùng lúc. Các bậc phải phủ kín [0, ∞) không hở, không chồng: hở thì số kWh
 * rơi vào khe không bị tính tiền; chồng thì một kWh bị tính hai lần; bậc cuối
 * có trần thì phần vượt trần biến mất khỏi hoá đơn.
 *
 * @param {{tier_no:number, kwh_from:number, kwh_to:number|null, price_vnd:number}[]} tiers
 * @returns {{ok:true} | {ok:false, error:string}}
 */
function validateTiers(tiers) {
  const fail = error => ({ ok: false, error });
  if (!Array.isArray(tiers) || !tiers.length) return fail('Biểu giá phải có ít nhất một bậc.');
  const t = [...tiers].sort((a, b) => Number(a.tier_no) - Number(b.tier_no));
  for (let i = 0; i < t.length; i++) {
    const x = t[i];
    if (Number(x.tier_no) !== i + 1) return fail('Số thứ tự bậc phải liền nhau từ 1.');
    if (!Number.isInteger(x.price_vnd) || x.price_vnd <= 0) {
      return fail(`Bậc ${i + 1}: giá phải là số nguyên đồng dương.`);
    }
    if (!Number.isInteger(x.kwh_from) || x.kwh_from < 0) {
      return fail(`Bậc ${i + 1}: mốc bắt đầu phải là số nguyên không âm.`);
    }
    if (i === 0 && x.kwh_from !== 0) return fail('Bậc 1 phải bắt đầu từ 0 kWh.');
    if (i > 0 && x.kwh_from !== t[i - 1].kwh_to) {
      return fail(`Bậc ${i + 1} phải bắt đầu đúng tại mốc kết thúc của bậc ${i} — các bậc phải liền nhau, không hở, không chồng.`);
    }
    const last = i === t.length - 1;
    if (last && x.kwh_to != null) return fail('Bậc cuối không được có mốc kết thúc.');
    if (!last && (!Number.isInteger(x.kwh_to) || x.kwh_to <= x.kwh_from)) {
      return fail(`Bậc ${i + 1}: mốc kết thúc phải lớn hơn mốc bắt đầu.`);
    }
  }
  return { ok: true };
}

/**
 * Kiểm tra phần đầu biểu giá. Ngày hiệu lực phải là ngày CÓ THẬT: MySQL ở chế
 * độ không nghiêm sẽ âm thầm đổi '2025-02-30' thành ngày khác hoặc 0000-00-00,
 * và biểu giá khi đó bắt đầu áp vào một ngày không ai định.
 */
function validateTariffHeader(h) {
  const fail = error => ({ ok: false, error });
  const name = String(h?.name ?? '').trim();
  if (!name || name.length > 120) return fail('Tên biểu giá từ 1 đến 120 ký tự.');
  if (h.authorityRef != null && String(h.authorityRef).length > 120) {
    return fail('Số quyết định tối đa 120 ký tự.');
  }
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(String(h.effectiveFrom ?? ''));
  const d = m && new Date(Date.UTC(+m[1], +m[2] - 1, +m[3]));
  if (!d || d.getUTCFullYear() !== +m[1] || d.getUTCMonth() !== +m[2] - 1 || d.getUTCDate() !== +m[3]) {
    return fail('Ngày hiệu lực phải là ngày có thật, dạng YYYY-MM-DD.');
  }
  const vat = Number(h.vatPercent);
  if (!Number.isFinite(vat) || vat < 0 || vat > 100) return fail('VAT phải từ 0 đến 100%.');
  return { ok: true };
}

module.exports = {
  splitByTier, calculateBill, distanceToNextTier, validateTiers, validateTariffHeader,
};
