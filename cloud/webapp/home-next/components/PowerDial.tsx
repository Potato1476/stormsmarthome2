'use client';
import { motion } from 'framer-motion';
import { CalendarDays, Gauge, Sun } from 'lucide-react';
import { useState } from 'react';
import { kwh, num } from '@/lib/format';

type Mode = 'power' | 'today' | 'month';

type Props = {
  currentWatt: number | null;   // Σ công suất 1 phút mới nhất của các thiết bị
  currentAt: string | null;
  thresholdWatt: number | null; // user_setting.alert_power_watt
  todayKwh: number | null;
  avgPerDay: number;
  monthKwh: number;
  projectedKwh: number;
};

const START = 135;     // cung 270°, mở ở phía dưới
const SWEEP = 270;
const R = 92;
const C = 120;

function polar(deg: number, r = R) {
  const a = (deg * Math.PI) / 180;
  return [C + r * Math.cos(a), C + r * Math.sin(a)];
}
function arc(from: number, to: number, r = R) {
  const [x1, y1] = polar(from, r);
  const [x2, y2] = polar(to, r);
  return `M ${x1} ${y1} A ${r} ${r} 0 ${to - from > 180 ? 1 : 0} 1 ${x2} ${y2}`;
}

/**
 * Đồng hồ tròn: ba chế độ, mỗi chế độ là một số đo thật so với một mốc thật.
 *   Công suất: W cả nhà lúc này  so với ngưỡng cảnh báo người dùng đặt
 *   Hôm nay:   kWh hôm nay        so với trung bình một ngày của tháng
 *   Tháng này: kWh tháng          so với dự báo cả tháng
 */
export function PowerDial(p: Props) {
  const [mode, setMode] = useState<Mode>('power');

  const view = (() => {
    if (mode === 'power') {
      const v = p.currentWatt;
      const ref = p.thresholdWatt;
      const max = Math.max(ref ? ref * 1.4 : 0, (v ?? 0) * 1.15, 100);
      return {
        value: v == null ? '—' : num(v), unit: 'W', label: 'Công suất cả nhà',
        ratio: v == null ? 0 : v / max, mark: ref ? ref / max : null,
        note: ref ? `Ngưỡng cảnh báo ${num(ref)} W` : 'Chưa đặt ngưỡng cảnh báo',
        over: v != null && ref != null && v > ref,
      };
    }
    if (mode === 'today') {
      const v = p.todayKwh;
      const max = Math.max(p.avgPerDay * 1.5, v ?? 0, 0.1);
      return {
        value: kwh(v, true), unit: 'kWh', label: 'Đã dùng hôm nay',
        ratio: v == null ? 0 : v / max, mark: p.avgPerDay ? p.avgPerDay / max : null,
        note: `Trung bình ngày ${kwh(p.avgPerDay, true)} kWh`, over: false,
      };
    }
    const max = Math.max(p.projectedKwh, p.monthKwh, 0.1);
    return {
      value: kwh(p.monthKwh), unit: 'kWh', label: 'Đã dùng tháng này',
      ratio: p.monthKwh / max, mark: null,
      note: `Dự báo cả tháng ${kwh(p.projectedKwh)} kWh`, over: false,
    };
  })();

  const end = START + SWEEP * Math.min(1, Math.max(0, view.ratio));
  const markDeg = view.mark != null ? START + SWEEP * Math.min(1, view.mark) : null;
  const tone = view.over ? '#B4473B' : '#C8894A';

  const modes: { key: Mode; label: string; icon: typeof Gauge }[] = [
    { key: 'power', label: 'Công suất', icon: Gauge },
    { key: 'today', label: 'Hôm nay', icon: Sun },
    { key: 'month', label: 'Tháng này', icon: CalendarDays },
  ];

  return (
    <section className="glass flex h-full flex-col p-6" aria-labelledby="dial-h">
      <div className="flex items-center justify-between">
        <h2 id="dial-h" className="eyebrow">Đồng hồ điện</h2>
        {mode === 'power' && p.currentAt && (
          <span className="num rounded-full bg-white/70 px-2.5 py-1 text-[11px] text-ink-3">số đo lúc {p.currentAt.slice(11)}</span>
        )}
      </div>

      <div className="relative mx-auto mt-2 w-full max-w-[260px]">
        <svg viewBox="0 0 240 240" className="w-full" role="img"
          aria-label={`${view.label}: ${view.value} ${view.unit}. ${view.note}`}>
          <defs>
            <filter id="glow" x="-50%" y="-50%" width="200%" height="200%">
              <feGaussianBlur stdDeviation="5" result="b" />
              <feMerge><feMergeNode in="b" /><feMergeNode in="SourceGraphic" /></feMerge>
            </filter>
          </defs>
          {Array.from({ length: 46 }, (_, i) => {
            const d = START + (SWEEP * i) / 45;
            const [x1, y1] = polar(d, 112);
            const [x2, y2] = polar(d, i % 5 === 0 ? 104 : 107);
            return <line key={i} x1={x1} y1={y1} x2={x2} y2={y2} stroke="#0F142B" strokeOpacity={i % 5 === 0 ? 0.35 : 0.15} strokeWidth={1.2} strokeLinecap="round" />;
          })}
          <path d={arc(START, START + SWEEP)} fill="none" stroke="#0F142B" strokeOpacity={0.08} strokeWidth={16} strokeLinecap="round" />
          <motion.path
            key={mode}
            d={arc(START, Math.max(end, START + 0.5))}
            fill="none" stroke={tone} strokeWidth={16} strokeLinecap="round" filter="url(#glow)"
            initial={{ pathLength: 0 }} animate={{ pathLength: 1 }}
            transition={{ duration: 0.9, ease: [0.22, 1, 0.36, 1] }}
          />
          {markDeg != null && (() => {
            const [x1, y1] = polar(markDeg, 80);
            const [x2, y2] = polar(markDeg, 104);
            return <line x1={x1} y1={y1} x2={x2} y2={y2} stroke="#0F142B" strokeWidth={2.5} strokeLinecap="round" />;
          })()}
        </svg>
        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
          <span className="text-xs text-ink-3">{view.label}</span>
          <span className="num mt-0.5 text-[44px] font-semibold leading-none tracking-[-0.03em] text-ink">
            {view.value}<span className="ml-1 text-base font-medium text-ink-3">{view.unit}</span>
          </span>
          <span className={`mt-2 text-[11px] ${view.over ? 'font-medium text-bad' : 'text-ink-3'}`}>
            {view.over ? 'Đang vượt ngưỡng' : view.note}
          </span>
        </div>
      </div>

      <div role="tablist" aria-label="Chế độ đồng hồ" className="mt-auto grid grid-cols-3 gap-2 pt-3">
        {modes.map(m => {
          const Icon = m.icon;
          const active = m.key === mode;
          return (
            <button key={m.key} role="tab" aria-selected={active} onClick={() => setMode(m.key)}
              className={`focus-ring flex flex-col items-center gap-1.5 rounded-2xl py-2.5 text-xs font-medium transition ${
                active ? 'bg-ink text-white shadow-[0_8px_22px_-6px_rgba(200,137,74,0.65)]' : 'bg-white/60 text-ink-2 hover:bg-white'
              }`}>
              <Icon size={17} strokeWidth={1.8} className={active ? 'text-warm' : ''} />
              {m.label}
            </button>
          );
        })}
      </div>
    </section>
  );
}
