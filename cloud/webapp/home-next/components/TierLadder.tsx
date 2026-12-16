'use client';
import { motion } from 'framer-motion';
import type { TariffTier } from '@/lib/api';
import { num } from '@/lib/format';

/**
 * Sáu bậc giá EVN xếp thành thang. Mốc đậm là điện năng đã dùng, mốc rỗng là
 * dự báo cả tháng. Bậc cuối không có trần nên vẽ rộng bằng bậc trước nó.
 */
export function TierLadder({ tiers, used, projected }: { tiers: TariffTier[]; used: number; projected: number }) {
  if (!tiers.length) return null;
  const sorted = [...tiers].sort((a, b) => a.tier_no - b.tier_no);
  const widths = sorted.map((t, i) => {
    if (t.kwh_to != null) return t.kwh_to - t.kwh_from;
    const prev = sorted[i - 1];
    return prev?.kwh_to != null ? prev.kwh_to - prev.kwh_from : 100;
  });
  const total = widths.reduce((a, b) => a + b, 0);
  const pos = (k: number) => {
    let acc = 0;
    for (let i = 0; i < sorted.length; i++) {
      const t = sorted[i];
      const top = t.kwh_to ?? t.kwh_from + widths[i];
      if (k <= top || i === sorted.length - 1) return Math.min(100, ((acc + Math.max(0, k - t.kwh_from)) / total) * 100);
      acc += widths[i];
    }
    return 100;
  };
  const current = sorted.find(t => t.kwh_to == null || used < t.kwh_to)?.tier_no;

  return (
    <div>
      <div className="relative">
        <div className="flex h-9 gap-1">
          {sorted.map((t, i) => (
            <div key={t.tier_no} style={{ width: `${(widths[i] / total) * 100}%` }}
              className={`flex items-end justify-center rounded-lg pb-1 text-[10px] font-medium ${
                t.tier_no === current ? 'bg-ink text-white' : t.tier_no < (current ?? 0) ? 'bg-ink/25 text-ink' : 'bg-ink/[0.07] text-ink-3'
              }`}
              title={`Bậc ${t.tier_no}: ${num(t.price_vnd)} đ/kWh`}>
              {num(t.price_vnd)}
            </div>
          ))}
        </div>
        <motion.span className="absolute -top-1.5 h-12 w-[3px] -translate-x-1/2 rounded-full bg-warm shadow-[0_0_10px_rgba(200,137,74,0.8)]"
          initial={{ left: '0%' }} animate={{ left: `${pos(used)}%` }} transition={{ duration: 1, ease: [0.22, 1, 0.36, 1] }} />
        {projected > used && (
          <span className="absolute -top-1.5 h-12 w-0 -translate-x-1/2 border-l-2 border-dashed border-warm/70" style={{ left: `${pos(projected)}%` }} />
        )}
      </div>
      <div className="mt-2 flex justify-between text-[11px] text-ink-3">
        <span className="flex items-center gap-1.5"><i className="h-2.5 w-[3px] rounded bg-warm" />đã dùng</span>
        <span className="flex items-center gap-1.5"><i className="h-2.5 border-l-2 border-dashed border-warm/70" />dự báo cả tháng</span>
        <span>giá mỗi bậc, đ/kWh</span>
      </div>
    </div>
  );
}
