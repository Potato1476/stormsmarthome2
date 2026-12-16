'use client';
import { Activity, Clock, Plug, Sun } from 'lucide-react';
import type { Device, HourPoint, Summary } from '@/lib/api';
import { kwh, vnd } from '@/lib/format';
import { RUNNING_WATT } from './DeviceCard';

/** Hôm nay tóm gọn: điện năng, tiền (phần hoá đơn tăng thêm), thiết bị đang chạy, giờ cao nhất. */
export function TodayCard({ s, devices, points }: { s: Summary; devices: Device[]; points: HourPoint[] }) {
  const running = devices.filter(d => (d.currentWatt ?? 0) >= RUNNING_WATT).length;
  const measured = devices.filter(d => d.currentWatt != null).length;
  const known = points.filter(p => p.kwh != null);
  const peak = known.length ? known.reduce((a, b) => ((b.kwh ?? 0) > (a.kwh ?? 0) ? b : a)) : null;
  const rows = [
    { icon: Sun, k: 'Điện hôm nay', v: s.today.kwh == null ? '—' : `${kwh(s.today.kwh, true)} kWh`, n: s.today.vnd == null ? 'chưa có số đo' : `≈ ${vnd(s.today.vnd)}` },
    { icon: Plug, k: 'Đang chạy', v: `${running}/${devices.length}`, n: `${measured} thiết bị có số đo hôm nay` },
    { icon: Clock, k: 'Giờ dùng nhiều nhất', v: peak ? `${peak.hour}h` : '—', n: peak ? `${kwh(peak.kwh, true)} kWh trong giờ đó` : 'chưa có số đo' },
    { icon: Activity, k: 'Trung bình mỗi ngày', v: `${kwh(s.projection.avgPerDay, true)} kWh`, n: `${s.period.daysWithData} ngày có số đo tháng này` },
  ];
  return (
    <section className="glass flex h-full flex-col p-6" aria-labelledby="today-h">
      <h2 id="today-h" className="eyebrow">Hôm nay</h2>
      <ul className="mt-4 flex flex-1 flex-col justify-between gap-3">
        {rows.map(({ icon: Icon, k, v, n }) => (
          <li key={k} className="flex items-center gap-3">
            <span className="grid h-10 w-10 shrink-0 place-items-center rounded-2xl bg-white text-ink-2"><Icon size={17} strokeWidth={1.8} /></span>
            <div className="min-w-0 flex-1">
              <p className="text-xs text-ink-3">{k}</p>
              <p className="text-[11px] leading-snug text-ink-3">{n}</p>
            </div>
            <p className="num shrink-0 text-lg font-semibold text-ink">{v}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
