'use client';
import { AnimatePresence, motion } from 'framer-motion';
import { ArrowUp, MessageCircle } from 'lucide-react';
import { useState } from 'react';
import { api, type AssistantStatus } from '@/lib/api';

type Turn = { q: string; a?: string; err?: string; cached?: boolean };

/** Hỏi đáp trên số liệu của đúng hộ đang đăng nhập (công cụ chỉ đọc, khoá theo phiên). */
export function AssistantCard({ status }: { status: AssistantStatus | null }) {
  const [turns, setTurns] = useState<Turn[]>([]);
  const [q, setQ] = useState('');
  const [busy, setBusy] = useState(false);
  const [quota, setQuota] = useState(status?.quota ?? null);

  if (!status?.available) return null;

  async function ask(question: string) {
    const text = question.trim();
    if (!text || busy) return;
    setBusy(true); setQ('');
    setTurns(t => [...t, { q: text }]);
    try {
      const r = await api.ask(text);
      setQuota(r.quota);
      setTurns(t => t.map((x, i) => (i === t.length - 1 ? { ...x, a: r.answer, cached: r.fromCache } : x)));
    } catch (e) {
      setTurns(t => t.map((x, i) => (i === t.length - 1 ? { ...x, err: (e as Error).message } : x)));
    } finally { setBusy(false); }
  }

  return (
    <section id="assistant" className="glass flex flex-col p-6" aria-labelledby="ast-h">
      <div className="flex items-center justify-between">
        <h2 id="ast-h" className="eyebrow flex items-center gap-2"><MessageCircle size={14} /> Hỏi trợ lý</h2>
        {quota && <span className="num text-xs text-ink-3">còn {quota.remaining}/{quota.limit} lượt hôm nay</span>}
      </div>

      <div className="mt-4 min-h-[180px] flex-1 space-y-3">
        {turns.length === 0 && (
          <div className="flex flex-wrap gap-2">
            {status.suggestions.map(s => (
              <button key={s} onClick={() => ask(s)}
                className="focus-ring rounded-full bg-white/70 px-3.5 py-2 text-left text-[13px] text-ink-2 transition hover:bg-white">
                {s}
              </button>
            ))}
          </div>
        )}
        <AnimatePresence initial={false}>
          {turns.map((t, i) => (
            <motion.div key={i} initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} className="space-y-2">
              <p className="ml-auto w-fit max-w-[85%] rounded-2xl rounded-br-md bg-ink px-4 py-2.5 text-sm text-white">{t.q}</p>
              {t.a ? (
                <div className="max-w-[92%] rounded-2xl rounded-bl-md bg-white/80 px-4 py-3 text-sm leading-relaxed text-ink">
                  {t.a}
                  {t.cached && <p className="mt-1.5 text-[11px] text-ink-3">trả lời đã lưu trong hôm nay</p>}
                </div>
              ) : t.err ? (
                <p className="text-sm text-bad">{t.err}</p>
              ) : (
                <div className="flex w-16 gap-1 rounded-2xl bg-white/80 px-4 py-3" aria-label="Đang trả lời">
                  {[0, 1, 2].map(k => (
                    <motion.span key={k} className="h-1.5 w-1.5 rounded-full bg-ink/50"
                      animate={{ opacity: [0.3, 1, 0.3] }} transition={{ repeat: Infinity, duration: 1, delay: k * 0.15 }} />
                  ))}
                </div>
              )}
            </motion.div>
          ))}
        </AnimatePresence>
      </div>

      <form onSubmit={e => { e.preventDefault(); ask(q); }} className="mt-4 flex items-center gap-2 rounded-full bg-white/80 p-1.5 pl-4">
        <label htmlFor="ask" className="sr-only">Câu hỏi về điện nhà bạn</label>
        <input id="ask" value={q} onChange={e => setQ(e.target.value)} placeholder="Tháng này tốn nhiều vì sao?"
          className="w-full bg-transparent text-sm text-ink placeholder:text-ink-3 focus:outline-none" maxLength={300} />
        <button type="submit" disabled={busy || !q.trim()} aria-label="Gửi câu hỏi"
          className="focus-ring grid h-9 w-9 shrink-0 place-items-center rounded-full bg-ink text-white disabled:opacity-40">
          <ArrowUp size={16} />
        </button>
      </form>
    </section>
  );
}
