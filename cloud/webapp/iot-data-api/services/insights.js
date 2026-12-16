'use strict';
/**
 * Sinh gợi ý hành động cho chủ nhà.
 *
 * Nguyên tắc: mỗi gợi ý phải (1) dựa trên số liệu thật của chính nhà đó,
 * (2) nói rõ tiết kiệm được BAO NHIÊU TIỀN, (3) đề xuất một hành động cụ thể.
 * Không đưa lời khuyên chung chung kiểu "hãy tiết kiệm điện" — người dùng đã
 * biết điều đó; cái họ không biết là thiết bị nào, lúc nào, và đáng bao nhiêu.
 *
 * Module thuần, không I/O — nhận dữ liệu đã tổng hợp, trả danh sách gợi ý.
 */

const { distanceToNextTier } = require('./tariff');

const SEVERITY = { info: 0, tip: 1, warn: 2 };

/**
 * @param {object} ctx
 *   ctx.monthKwh        sản lượng tháng này tới giờ
 *   ctx.projectedKwh    dự báo cả tháng
 *   ctx.budgetVnd       mục tiêu tiền điện/tháng (có thể null)
 *   ctx.projectedBill   hoá đơn dự báo (object từ calculateBill)
 *   ctx.tiers           biểu giá
 *   ctx.devices         [{deviceId, name, kwh, cost, ratedWatt, nightKwh, category}]
 *   ctx.nightKwh        kWh dùng trong khung 23h–5h
 *   ctx.standbyWatt     công suất nền (phân vị 5% các lát của tháng)
 *   ctx.standbyCoverageHours  số giờ khác nhau trong ngày (giờ địa phương) có dữ liệu
 * @returns {Array<{id,severity,title,body,action,savingVnd}>}
 */
function buildInsights(ctx) {
  const out = [];
  const {
    monthKwh = 0, projectedKwh = 0, budgetVnd, projectedBill,
    tiers = [], devices = [], nightKwh = 0, standbyWatt = 0, standbyCoverageHours = 0,
  } = ctx;

  // 1. Sắp vượt mục tiêu chi tiêu — cảnh báo sớm khi còn kịp điều chỉnh
  if (budgetVnd && projectedBill && projectedBill.total > budgetVnd) {
    const over = projectedBill.total - budgetVnd;
    out.push({
      id: 'over-budget',
      severity: 'warn',
      title: 'Dự báo vượt mục tiêu chi tiêu',
      body: `Với nhịp dùng hiện tại, hoá đơn tháng này khoảng ${vnd(projectedBill.total)}, `
          + `vượt mục tiêu ${vnd(budgetVnd)} khoảng ${vnd(over)}.`,
      action: 'Xem thiết bị tốn điện nhất bên dưới để biết cắt ở đâu hiệu quả nhất.',
      savingVnd: over,
    });
  }

  // 2. Sắp nhảy bậc giá — lời khuyên đắt giá nhất mà biểu giá bậc thang tạo ra
  const next = distanceToNextTier(projectedKwh, tiers);
  if (next && next.kwhToNext <= 30) {
    out.push({
      id: 'tier-jump',
      severity: 'tip',
      title: `Còn ${fmt(next.kwhToNext)} kWh nữa là sang bậc giá cao hơn`,
      body: `Vượt mốc này, mỗi kWh tiếp theo tính ${vnd(next.nextPrice)}/kWh thay vì mức hiện tại. `
          + `Giữ dưới ngưỡng đến cuối tháng sẽ tránh được phần chênh này.`,
      action: 'Giảm dùng thiết bị công suất lớn vào giờ cao điểm trong những ngày cuối tháng.',
      savingVnd: null,
    });
  }

  // 3. Thiết bị ngốn điện nhất — chỉ đích danh, kèm số tiền
  const top = devices.filter(d => d.kwh > 0).sort((a, b) => b.cost - a.cost)[0];
  if (top && devices.length > 1) {
    const totalCost = devices.reduce((s, d) => s + d.cost, 0);
    const share = totalCost > 0 ? Math.round((top.cost / totalCost) * 100) : 0;
    if (share >= 30) {
      out.push({
        id: 'dominant-device',
        severity: 'info',
        title: `${top.name} chiếm ${share}% tiền điện của bạn`,
        body: `Thiết bị này dùng ${fmt(top.kwh)} kWh tháng này, tương đương ${vnd(top.cost)}.`,
        action: `Giảm 20% thời gian dùng ${top.name} sẽ tiết kiệm khoảng ${vnd(Math.round(top.cost * 0.2))}/tháng.`,
        savingVnd: Math.round(top.cost * 0.2),
      });
    }
  }

  // 4. Điện nền — mức luôn chạy kể cả khi nhà gần như không dùng gì.
  // Ngưỡng 80 W: dưới mức này thường chỉ là tủ lạnh và modem, tức là bình
  // thường và không có gì để khuyên. Trên mức đó mới đáng đi kiểm tra.
  // Điện nền chỉ ước lượng được khi dữ liệu phủ gần đủ một ngày (có giờ đêm,
  // giờ nhà vắng). Với vài giờ ban ngày, phân vị thấp chính là mức ĐANG dùng
  // điện; nhân lên cả tháng từng cho ra số lớn hơn cả hoá đơn dự báo.
  if (standbyWatt >= 80 && standbyCoverageHours >= 20) {
    const kwhMonth = (standbyWatt * 24 * 30) / 1000;
    const cost = estimateCost(kwhMonth, tiers, ctx.marginalPrice);
    out.push({
      id: 'standby',
      severity: 'tip',
      title: `Nhà bạn luôn tiêu thụ khoảng ${Math.round(standbyWatt)} W, kể cả lúc gần như không dùng gì`,
      body: `Đây là điện nền của các thiết bị chạy liên tục hoặc cắm sẵn (tủ lạnh, modem, `
          + `thiết bị ở chế độ chờ). Cả tháng tốn khoảng ${fmt(kwhMonth)} kWh, tức ${vnd(cost)}.`,
      action: 'Rút phích hoặc dùng ổ cắm có công tắc cho những thiết bị ít dùng tới.',
      savingVnd: cost,
    });
  }

  // 5. Dùng nhiều về đêm — thường là điều hoà chạy suốt đêm
  if (monthKwh > 0 && nightKwh / monthKwh >= 0.35) {
    const pct = Math.round((nightKwh / monthKwh) * 100);
    out.push({
      id: 'night-heavy',
      severity: 'info',
      title: `${pct}% điện của bạn dùng từ 23h đến 5h sáng`,
      body: 'Tỉ lệ này thường đến từ điều hoà chạy qua đêm.',
      action: 'Đặt hẹn giờ tắt sau 2–3 tiếng, hoặc tăng nhiệt độ thêm 1–2°C khi ngủ.',
      savingVnd: null,
    });
  }

  // 6. Thiết bị vượt công suất định mức — dấu hiệu hỏng hóc, không phải tiền
  for (const d of devices) {
    if (d.ratedWatt && d.peakWatt && d.peakWatt > d.ratedWatt * 1.3) {
      out.push({
        id: `overrated-${d.deviceId}`,
        severity: 'warn',
        title: `${d.name} đang tiêu thụ cao hơn công suất định mức`,
        body: `Ghi nhận đỉnh ${fmt(d.peakWatt)} W, trong khi định mức là ${d.ratedWatt} W.`,
        action: 'Kiểm tra thiết bị — chênh lệch lớn kéo dài có thể là dấu hiệu hỏng hoặc quá tải.',
        savingVnd: null,
      });
    }
  }

  return out.sort((a, b) => SEVERITY[b.severity] - SEVERITY[a.severity]);
}

/** Ước tính tiền cho một lượng kWh tăng thêm, dùng giá biên (đúng hơn giá TB). */
function estimateCost(kwh, tiers, marginalPrice) {
  if (marginalPrice) return Math.round(kwh * marginalPrice);
  const last = [...tiers].sort((a, b) => b.tier_no - a.tier_no)[0];
  return last ? Math.round(kwh * last.price_vnd) : 0;
}

function vnd(n) {
  return new Intl.NumberFormat('vi-VN').format(Math.round(n)) + ' đ';
}
function fmt(n) {
  return new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 1 }).format(n);
}

module.exports = { buildInsights };
