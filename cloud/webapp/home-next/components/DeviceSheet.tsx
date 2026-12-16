'use client';
import { AnimatePresence, motion } from 'framer-motion';
import { Pencil, X } from 'lucide-react';
import { useEffect, useState } from 'react';
import { api, type Device, type Forecast, type Timeline } from '@/lib/api';
import { CATEGORIES, categoryLabel, kwh, vnd, watt } from '@/lib/format';
import { DeviceIcon } from './DeviceIcon';
import { deviceState } from './DeviceCard';
import { UsageChart } from './UsageChart';

type Props = { device: Device | null; onClose: () => void; onSaved: () => void };

/**
 * Thẻ thiết bị mở rộng (chung layoutId với DeviceCard nên thẻ "nở" ra tại chỗ).
 * Biểu đồ dùng /timeline?deviceId= và /forecast?deviceId= — số đo của riêng
 * thiết bị này, không chia từ tổng cả nhà.
 */
export function DeviceSheet({ device, onClose, onSaved }: Props) {
  const [tl, setTl] = useState<Timeline | null>(null);
  const [fc, setFc] = useState<Forecast | null>(null);
  const [editing, setEditing] = useState(false);

  useEffect(() => {
    if (!device) return;
    setTl(null); setFc(null); setEditing(false);
    api.timeline(device.deviceId).then(setTl).catch(() => setTl(null));
    api.forecast(device.deviceId).then(setFc).catch(() => setFc(null));
  }, [device]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose();
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onClose]);

  return (
    <AnimatePresence>
      {device && (
        <div className="fixed inset-0 z-50 grid place-items-center p-3 sm:p-6">
          <motion.div className="absolute inset-0 bg-[#0F142B]/55 backdrop-blur-sm" onClick={onClose}
            initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} />
          <motion.div
            layoutId={`device-${device.deviceId}`}
            role="dialog" aria-modal="true" aria-labelledby="dev-title"
            className="glass relative max-h-[92vh] w-full max-w-2xl overflow-y-auto p-6 sm:p-8"
            transition={{ type: 'spring', stiffness: 300, damping: 32 }}
          >
            <div className="flex items-start gap-4">
              <motion.span layoutId={`device-icon-${device.deviceId}`}
                className="grid h-14 w-14 shrink-0 place-items-center rounded-2xl bg-ink text-warm">
                <DeviceIcon category={device.category} size={24} />
              </motion.span>
              <div className="min-w-0 flex-1">
                <h2 id="dev-title" className="truncate text-2xl font-semibold tracking-tight text-ink">{device.name}</h2>
                <p className="text-sm text-ink-3">
                  {device.isNamed ? `${categoryLabel(device.category)}${device.room ? ` · ${device.room}` : ''}` : 'Chưa đặt tên'} · mã #{device.deviceId}
                </p>
              </div>
              <button onClick={() => setEditing(e => !e)} aria-label="Sửa thông tin thiết bị"
                className="focus-ring grid h-10 w-10 place-items-center rounded-full bg-white/70 text-ink-2 hover:bg-white"><Pencil size={16} /></button>
              <button onClick={onClose} aria-label="Đóng"
                className="focus-ring grid h-10 w-10 place-items-center rounded-full bg-ink text-white"><X size={17} /></button>
            </div>

            <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15 }}>
              {editing ? (
                <DeviceForm device={device} onDone={() => { setEditing(false); onSaved(); }} />
              ) : (
                <>
                  <dl className="mt-6 grid grid-cols-2 gap-3 sm:grid-cols-4">
                    {[
                      ['Lúc này', device.currentWatt == null ? '—' : watt(device.currentWatt), deviceState(device).tone === 'on' ? 'đang chạy' : device.currentAt ? 'đang nghỉ' : 'chưa có số đo'],
                      ['Tháng này', device.kwh == null ? '—' : `${kwh(device.kwh, true)} kWh`, device.sharePercent == null ? '' : `${device.sharePercent}% cả nhà`],
                      ['Tiền phân bổ', vnd(device.cost), 'theo tỉ trọng'],
                      ['Đỉnh tháng', watt(device.peakWatt), device.ratedWatt ? `định mức ${watt(device.ratedWatt)}` : 'chưa khai định mức'],
                    ].map(([k, v, n]) => (
                      <div key={k} className="rounded-2xl bg-white/70 p-4">
                        <dt className="text-xs text-ink-3">{k}</dt>
                        <dd className="num mt-1 text-lg font-semibold text-ink">{v}</dd>
                        <dd className="text-[11px] text-ink-3">{n}</dd>
                      </div>
                    ))}
                  </dl>
                  <div className="mt-6">
                    <p className="eyebrow mb-2">Điện dùng theo giờ hôm nay</p>
                    {tl ? <UsageChart points={tl.points} forecast={fc} height={190} />
                      : <div className="h-[190px] animate-pulse rounded-2xl bg-white/50" />}
                  </div>
                  {device.currentAt && (
                    <p className="num mt-4 text-xs text-ink-3">Số đo công suất gần nhất: {device.currentAt}.</p>
                  )}
                </>
              )}
            </motion.div>
          </motion.div>
        </div>
      )}
    </AnimatePresence>
  );
}

function DeviceForm({ device, onDone }: { device: Device; onDone: () => void }) {
  const [name, setName] = useState(device.isNamed ? device.name : '');
  const [category, setCategory] = useState(device.category);
  const [room, setRoom] = useState(device.room ?? '');
  const [rated, setRated] = useState(device.ratedWatt?.toString() ?? '');
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return setErr('Bạn chưa nhập tên thiết bị.');
    const r = rated.trim() === '' ? null : Number(rated);
    if (r != null && (!Number.isFinite(r) || r < 0)) return setErr('Công suất định mức phải là số không âm.');
    setBusy(true); setErr(null);
    try {
      await api.saveDevice(device.deviceId, { name: name.trim(), category, room: room.trim() || null, ratedWatt: r });
      onDone();
    } catch (e) { setErr((e as Error).message); } finally { setBusy(false); }
  }

  const field = 'mt-1.5 w-full rounded-2xl border border-ink/10 bg-white/80 px-4 py-3 text-sm text-ink placeholder:text-ink-3 focus:border-warm focus:outline-none';
  return (
    <form onSubmit={submit} className="mt-6 grid gap-4 sm:grid-cols-2" noValidate>
      <label className="text-sm font-medium text-ink sm:col-span-2">Tên thiết bị
        <input className={field} value={name} onChange={e => setName(e.target.value)} placeholder="Ví dụ: Điều hoà phòng ngủ" maxLength={80} />
      </label>
      <label className="text-sm font-medium text-ink">Loại
        <select className={field} value={category} onChange={e => setCategory(e.target.value)}>
          {CATEGORIES.map(c => <option key={c.value} value={c.value}>{c.label}</option>)}
        </select>
      </label>
      <label className="text-sm font-medium text-ink">Phòng
        <input className={field} value={room} onChange={e => setRoom(e.target.value)} placeholder="Ví dụ: Phòng khách" />
      </label>
      <label className="text-sm font-medium text-ink sm:col-span-2">Công suất định mức (W)
        <input className={field} value={rated} onChange={e => setRated(e.target.value)} inputMode="numeric" placeholder="Xem trên tem thiết bị" />
        <span className="mt-1 block text-xs font-normal text-ink-3">Dùng để báo khi thiết bị chạy quá 1,3 lần mức này.</span>
      </label>
      {err && <p role="alert" className="text-sm text-bad sm:col-span-2">{err}</p>}
      <div className="flex justify-end gap-2 sm:col-span-2">
        <button type="submit" disabled={busy}
          className="focus-ring rounded-full bg-ink px-6 py-3 text-sm font-semibold text-white disabled:opacity-60">
          {busy ? 'Đang lưu…' : 'Lưu'}
        </button>
      </div>
    </form>
  );
}
