'use client';
import { Lightbulb } from 'lucide-react';
import type { Insight } from '@/lib/api';
import { vnd } from '@/lib/format';

export function TipsCard({ items }: { items: Insight[] }) {
  return (
    <section className="glass p-6" aria-labelledby="tips-h">
      <h2 id="tips-h" className="eyebrow flex items-center gap-2"><Lightbulb size={14} /> Gợi ý cho bạn</h2>
      {items.length === 0 ? (
        <p className="mt-4 text-sm text-ink-3">Chưa có gợi ý: dữ liệu tháng này chưa đủ để kết luận điều gì.</p>
      ) : (
        <ul className="mt-4 space-y-3">
          {items.slice(0, 3).map(it => (
            <li key={it.id} className="rounded-2xl bg-white/70 p-4">
              <div className="flex items-start justify-between gap-3">
                <p className="text-sm font-semibold text-ink">{it.title}</p>
                {it.savingVnd ? <span className="num shrink-0 text-xs font-semibold text-good">−{vnd(it.savingVnd)}</span> : null}
              </div>
              <p className="mt-1 text-[13px] leading-relaxed text-ink-2">{it.body}</p>
              {it.action && <p className="mt-2 text-[13px] text-ink-3">{it.action}</p>}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
