'use client';
import { ArrowUpRight, Receipt } from 'lucide-react';
import type { Summary } from '@/lib/api';
import { kwh, vnd } from '@/lib/format';
import { TierLadder } from './TierLadder';

/** Tiền điện từ đầu tháng: hoá đơn luỹ tiến 6 bậc + VAT, tính ở máy chủ. */
export function BillCard({ s }: { s: Summary }) {
  const monthName = `tháng ${s.period.month}`;
  const budget = s.budget;
  return (
    <section className="glass flex h-full flex-col p-6 sm:p-7" aria-labelledby="bill-h">
      <div className="flex items-center justify-between">
        <h2 id="bill-h" className="eyebrow">Tiền điện {monthName} tới hôm nay</h2>
        <span className="grid h-9 w-9 place-items-center rounded-full bg-ink text-white"><Receipt size={16} strokeWidth={1.8} /></span>
      </div>

      <p className="num mt-5 flex items-baseline gap-2 text-ink">
        <span className="text-[56px] font-semibold leading-none tracking-[-0.04em] sm:text-[64px]">
          {new Intl.NumberFormat('vi-VN').format(s.month.bill.total)}
        </span>
        <span className="text-lg font-medium text-ink-3">đồng</span>
      </p>
      <p className="mt-2 text-sm text-ink-2">
        Đã dùng <b className="num font-semibold">{kwh(s.month.kwh)} kWh</b> · giá bậc hiện tại{' '}
        <b className="num font-semibold">{vnd(s.month.bill.marginalPrice)}</b>/kWh
      </p>

      <div className="mt-6">
        <TierLadder tiers={s.tariff.tiers} used={s.month.kwh} projected={s.projection.projectedKwh} />
      </div>

      <div className="mt-auto grid grid-cols-2 gap-3 pt-6">
        <div className="rounded-2xl bg-white/70 p-4">
          <p className="text-xs text-ink-3">Dự báo cả tháng</p>
          <p className="num mt-1 text-lg font-semibold text-ink">{vnd(s.projection.bill.total)}</p>
          <p className="num text-xs text-ink-3">{kwh(s.projection.projectedKwh)} kWh · còn {s.projection.daysLeft} ngày</p>
        </div>
        <div className="rounded-2xl bg-white/70 p-4">
          <p className="text-xs text-ink-3">{s.nextTier ? 'Tới bậc giá sau' : 'Bậc giá'}</p>
          {s.nextTier ? (
            <>
              <p className="num mt-1 text-lg font-semibold text-ink">{kwh(s.nextTier.kwhToNext)} kWh</p>
              <p className="num flex items-center gap-1 text-xs text-ink-3">
                rồi lên {vnd(s.nextTier.nextPrice)} <ArrowUpRight size={12} />
              </p>
            </>
          ) : (
            <p className="mt-1 text-lg font-semibold text-ink">Bậc cao nhất</p>
          )}
        </div>
      </div>

      {budget && (
        <div className="mt-4">
          <div className="flex justify-between text-xs text-ink-3">
            <span>Mục tiêu {vnd(budget.amount)}</span>
            <span className="num">{budget.usedPercent}% · dự kiến {budget.projectedPercent}%</span>
          </div>
          <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-ink/10">
            <div className={`h-full rounded-full ${budget.projectedPercent > 100 ? 'bg-bad' : 'bg-good'}`}
              style={{ width: `${Math.min(100, budget.usedPercent)}%` }} />
          </div>
        </div>
      )}
      <p className="mt-4 text-[11px] leading-relaxed text-ink-3">
        {s.tariff.name}{s.tariff.ref ? ` (${s.tariff.ref})` : ''}, đã gồm VAT {s.tariff.vatPercent}%.
      </p>
    </section>
  );
}
