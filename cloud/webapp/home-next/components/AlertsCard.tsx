'use client';
import { Bell } from 'lucide-react';
import type { Alert } from '@/lib/api';
import { timeAgo } from '@/lib/format';

export function AlertsCard({ items }: { items: Alert[] }) {
  return (
    <section id="alerts" className="glass p-6" aria-labelledby="alerts-h">
      <div className="flex items-center justify-between">
        <h2 id="alerts-h" className="eyebrow flex items-center gap-2"><Bell size={14} /> Cảnh báo</h2>
        <span className="flex items-center gap-1.5 text-[11px] text-ink-3">
          <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-good" /> theo dõi trực tiếp
        </span>
      </div>
      {items.length === 0 ? (
        <p className="mt-4 text-sm text-ink-3">Không có gì bất thường. Đặt ngưỡng công suất trong Cài đặt để được báo khi cả nhà dùng quá mức.</p>
      ) : (
        <ul className="mt-4 divide-y divide-ink/10">
          {items.slice(0, 4).map((a, i) => (
            <li key={i} className="flex gap-3 py-3 first:pt-0 last:pb-0">
              <span className={`mt-1.5 h-2 w-2 shrink-0 rounded-full ${/CRIT/.test(a.severity) ? 'bg-bad' : 'bg-warm'}`} />
              <p className="flex-1 text-sm leading-snug text-ink">{a.message}</p>
              <time className="num shrink-0 text-[11px] text-ink-3" dateTime={a.time}>{timeAgo(a.time)}</time>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
