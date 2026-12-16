'use client';
import { AnimatePresence, motion } from 'framer-motion';
import { X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api, type Tariff } from '@/lib/api';

export function SettingsDialog({ open, onClose, onSaved }: { open: boolean; onClose: () => void; onSaved: () => void }) {
  const [tariffs, setTariffs] = useState<Tariff[]>([]);
  const [name, setName] = useState('');
  const [budget, setBudget] = useState('');
  const [limit, setLimit] = useState('');
  const [tariffId, setTariffId] = useState('');
  const [current, setCurrent] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setErr(null);
    Promise.all([api.settings(), api.tariffs()]).then(([s, t]) => {
      setTariffs(t.tariffs);
      setName(s.setting.display_name ?? '');
      setBudget(s.setting.monthly_budget_vnd?.toString() ?? '');
      setLimit(s.setting.alert_power_watt?.toString() ?? '');
      setTariffId(s.setting.tariff_id?.toString() ?? '');
      setCurrent(s.tariff?.name ?? null);
    }).catch(e => setErr((e as Error).message));
  }, [open]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const toNum = (v: string) => (v.trim() === '' ? null : Number(v));
    const b = toNum(budget), w = toNum(limit);
    if ((b != null && !(b >= 0)) || (w != null && !(w >= 0))) return setErr('Mục tiêu và ngưỡng phải là số không âm.');
    setBusy(true); setErr(null);
    try {
      await api.saveSettings({ displayName: name.trim() || null, monthlyBudgetVnd: b, alertPowerWatt: w, tariffId: tariffId ? Number(tariffId) : null });
      onSaved(); onClose();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  const field = 'mt-1.5 w-full rounded-2xl border border-ink/10 bg-white/80 px-4 py-3 text-sm text-ink placeholder:text-ink-3 focus:border-warm focus:outline-none';
  return (
    <AnimatePresence>
      {open && (
        <div className="fixed inset-0 z-50 grid place-items-center p-3">
          <motion.div className="absolute inset-0 bg-[#0F142B]/55 backdrop-blur-sm" onClick={onClose}
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
          <motion.form onSubmit={submit} noValidate role="dialog" aria-modal="true" aria-labelledby="set-h"
            className="glass relative w-full max-w-md p-7"
            initial={{ opacity: 0, scale: 0.96, y: 12 }} animate={{ opacity: 1, scale: 1, y: 0 }} exit={{ opacity: 0, scale: 0.97 }}
            transition={{ type: 'spring', stiffness: 380, damping: 32 }}>
            <div className="flex items-center justify-between">
              <h2 id="set-h" className="text-xl font-semibold text-ink">Cài đặt</h2>
              <button type="button" onClick={onClose} aria-label="Đóng"
                className="focus-ring grid h-9 w-9 place-items-center rounded-full bg-white/70 text-ink-2"><X size={16} /></button>
            </div>
            <div className="mt-5 space-y-4">
              <label className="block text-sm font-medium text-ink">Tên hiển thị của nhà
                <input className={field} value={name} onChange={e => setName(e.target.value)} placeholder="Ví dụ: Nhà chú Ba" />
              </label>
              <label className="block text-sm font-medium text-ink">Mục tiêu tiền điện mỗi tháng (đồng)
                <input className={field} value={budget} onChange={e => setBudget(e.target.value)} inputMode="numeric" placeholder="Ví dụ: 800000" />
              </label>
              <label className="block text-sm font-medium text-ink">Ngưỡng cảnh báo công suất cả nhà (W)
                <input className={field} value={limit} onChange={e => setLimit(e.target.value)} inputMode="numeric" placeholder="Ví dụ: 2500" />
              </label>
              <label className="block text-sm font-medium text-ink">Biểu giá điện
                <select className={field} value={tariffId} onChange={e => setTariffId(e.target.value)}>
                  <option value="">Mặc định: biểu giá mới nhất còn hiệu lực</option>
                  {tariffs.map(t => (
                    <option key={t.tariff_id} value={t.tariff_id}>{t.name}{t.authority_ref ? ` (${t.authority_ref})` : ''}</option>
                  ))}
                </select>
                {current && <span className="mt-1 block text-xs font-normal text-ink-3">Đang áp dụng: {current}</span>}
              </label>
            </div>
            {err && <p role="alert" className="mt-4 text-sm text-bad">{err}</p>}
            <div className="mt-6 flex justify-end gap-2">
              <button type="button" onClick={onClose} className="focus-ring rounded-full bg-white/70 px-5 py-3 text-sm font-medium text-ink">Huỷ</button>
              <button type="submit" disabled={busy} className="focus-ring rounded-full bg-ink px-6 py-3 text-sm font-semibold text-white disabled:opacity-60">
                {busy ? 'Đang lưu…' : 'Lưu'}
              </button>
            </div>
          </motion.form>
        </div>
      )}
    </AnimatePresence>
  );
}
