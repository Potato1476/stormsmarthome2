'use client';
import { motion } from 'framer-motion';
import type { Device } from '@/lib/api';
import { categoryLabel, vnd, watt } from '@/lib/format';
import { DeviceIcon } from './DeviceIcon';

/** Ngưỡng coi là "đang chạy": dưới mức này là chờ/rò điện của ổ cắm. */
export const RUNNING_WATT = 5;

export function deviceState(d: Device): { label: string; tone: 'on' | 'idle' | 'none' } {
  if (d.currentWatt == null) return { label: 'Chưa có số đo hôm nay', tone: 'none' };
  if (d.currentWatt >= RUNNING_WATT) return { label: `Đang chạy · ${watt(d.currentWatt)}`, tone: 'on' };
  return { label: `Đang nghỉ · ${watt(d.currentWatt)}`, tone: 'idle' };
}

export function DeviceCard({ d, onOpen, index }: { d: Device; onOpen: () => void; index: number }) {
  const st = deviceState(d);
  const over = d.ratedWatt && d.currentWatt != null && d.currentWatt > d.ratedWatt * 1.3;
  return (
    <motion.button
      layoutId={`device-${d.deviceId}`}
      onClick={onOpen}
      initial={{ opacity: 0, y: 12 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.03, type: 'spring', stiffness: 380, damping: 32 }}
      whileHover={{ y: -3 }}
      className="focus-ring glass group flex h-full flex-col rounded-[24px] p-4 text-left"
    >
      <div className="flex items-start justify-between">
        <motion.span layoutId={`device-icon-${d.deviceId}`}
          className={`grid h-11 w-11 place-items-center rounded-2xl ${st.tone === 'on' ? 'bg-ink text-warm' : 'bg-white text-ink-2'}`}>
          <DeviceIcon category={d.category} />
        </motion.span>
        <span className="num text-sm font-semibold text-ink">{d.cost == null ? '—' : vnd(d.cost)}</span>
      </div>
      <p className="mt-3 truncate text-[15px] font-semibold text-ink">{d.name}</p>
      <p className="truncate text-xs text-ink-3">
        {d.isNamed ? `${categoryLabel(d.category)}${d.room ? ` · ${d.room}` : ''}` : 'Chưa đặt tên'}
      </p>
      <p className={`mt-3 flex items-center gap-1.5 text-xs font-medium ${over ? 'text-bad' : 'text-ink-2'}`}>
        <span className={`h-1.5 w-1.5 rounded-full ${st.tone === 'on' ? 'bg-warm shadow-[0_0_8px_2px_rgba(200,137,74,0.6)]' : st.tone === 'idle' ? 'bg-ink/30' : 'bg-ink/15'}`} />
        <span className="num truncate">{over ? `Vượt định mức · ${watt(d.currentWatt)}` : st.label}</span>
      </p>
      <div className="mt-auto pt-3">
        <div className="h-1 overflow-hidden rounded-full bg-ink/10">
          <div className="h-full rounded-full bg-ink/70" style={{ width: `${d.sharePercent ?? 0}%` }} />
        </div>
        <p className="num mt-1 text-[11px] text-ink-3">{d.sharePercent == null ? 'không có số đo tháng này' : `${d.sharePercent}% điện năng tháng`}</p>
      </div>
    </motion.button>
  );
}
