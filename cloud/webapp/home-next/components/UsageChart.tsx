'use client';
import { useState } from 'react';
import type { Forecast, HourPoint } from '@/lib/api';
import { kwh } from '@/lib/format';

type Props = { points: HourPoint[]; forecast?: Forecast | null; height?: number; compact?: boolean };

/**
 * Cột theo giờ. Giờ không có số đo KHÔNG vẽ cột (chỉ một chấm mờ ở đáy):
 * 0 kWh và "không có số đo" là hai điều khác nhau. Dự báo vẽ nét đứt.
 */
export function UsageChart({ points, forecast, height = 200, compact = false }: Props) {
  const [hover, setHover] = useState<number | null>(null);
  const W = 720, H = height, padL = 8, padR = 8, padT = 14, padB = 26;
  const fc = forecast?.available ? forecast.points : null;
  const max = Math.max(
    0.001,
    ...points.map(p => p.kwh ?? 0),
    ...(fc ? fc.map(p => p.forecastKwh ?? 0) : []),
  ) * 1.12;
  const bw = (W - padL - padR) / 24;
  const y = (v: number) => padT + (H - padT - padB) * (1 - v / max);

  const fcPath = fc
    ? fc.reduce((acc, p, i) => {
        if (p.forecastKwh == null) return acc + ' ';
        const cmd = acc.endsWith(' ') || acc === '' ? 'M' : 'L';
        return acc + `${cmd}${padL + bw * i + bw / 2},${y(p.forecastKwh)}`;
      }, '')
    : '';

  const known = points.filter(p => p.kwh != null);
  const peak = known.length ? known.reduce((a, b) => ((b.kwh ?? 0) > (a.kwh ?? 0) ? b : a)) : null;
  const shown = hover != null ? points[hover] : null;

  return (
    <div>
      <div className="relative">
        <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
          aria-label={`Điện dùng theo giờ: tổng ${kwh(known.reduce((s, p) => s + (p.kwh ?? 0), 0), true)} kWh`}
          onMouseLeave={() => setHover(null)}>
          {[0.5, 1].map(f => (
            <line key={f} x1={padL} x2={W - padR} y1={y(max * f / 1.12)} y2={y(max * f / 1.12)}
              stroke="#0F142B" strokeOpacity={0.07} />
          ))}
          {points.map((p, i) => {
            const x = padL + bw * i;
            const has = p.kwh != null;
            const isPeak = peak && p.hour === peak.hour;
            return (
              <g key={p.hour} onMouseEnter={() => setHover(i)}>
                <rect x={x} y={padT} width={bw} height={H - padT - padB} fill="transparent" />
                {has ? (
                  <rect x={x + bw * 0.18} width={bw * 0.64} rx={Math.min(6, bw * 0.3)}
                    y={y(p.kwh!)} height={Math.max(2, H - padB - y(p.kwh!))}
                    fill={isPeak ? '#C8894A' : '#0F142B'} fillOpacity={hover === i ? 1 : isPeak ? 0.95 : 0.78} />
                ) : (
                  <circle cx={x + bw / 2} cy={H - padB - 3} r={1.6} fill="#0F142B" fillOpacity={0.18} />
                )}
                {i % (compact ? 6 : 3) === 0 && (
                  <text x={x + bw / 2} y={H - 8} textAnchor="middle" fontSize={compact ? 13 : 11} fill="#6B7085">{p.hour}h</text>
                )}
              </g>
            );
          })}
          {fcPath && (
            <path d={fcPath} fill="none" stroke="#C8894A" strokeWidth={2} strokeDasharray="5 5" strokeLinecap="round" />
          )}
          {/* chấm rỗng ở từng giờ có dự báo: một giờ lẻ loi không tạo thành đường */}
          {fc?.map((p, i) => p.forecastKwh == null ? null : (
            <circle key={i} cx={padL + bw * i + bw / 2} cy={y(p.forecastKwh)} r={3.5}
              fill="#fff" stroke="#C8894A" strokeWidth={2} />
          ))}
        </svg>
        {shown && (
          <div className="num pointer-events-none absolute left-1/2 top-0 -translate-x-1/2 rounded-full bg-ink px-3 py-1 text-xs text-white shadow-lg">
            {shown.hour}h: {shown.kwh == null ? 'không có số đo' : `${kwh(shown.kwh, true)} kWh`}
            {fc?.[shown.hour]?.forecastKwh != null && ` · dự báo ${kwh(fc[shown.hour].forecastKwh, true)}`}
          </div>
        )}
      </div>
      {!compact && (
        <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-ink-3">
          <span className="num">Tổng {kwh(known.reduce((s, p) => s + (p.kwh ?? 0), 0), true)} kWh</span>
          {peak && <span className="flex items-center gap-1.5"><i className="h-2 w-2 rounded-sm bg-warm" />Cao nhất lúc {peak.hour}h</span>}
          {known.length < 24 && <span className="num">{24 - known.length} giờ không có số đo</span>}
          {fc && <span className="flex items-center gap-1.5"><i className="h-2.5 w-2.5 rounded-full border-2 border-warm bg-white" />dự báo của hệ thống</span>}
        </div>
      )}
    </div>
  );
}
