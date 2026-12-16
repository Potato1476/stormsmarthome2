'use client';
import { motion } from 'framer-motion';

type Props = { rooms: { key: string; label: string; count: number }[]; value: string; onChange: (k: string) => void };

/** Lọc thiết bị theo phòng do chủ nhà tự khai (user_device.room). */
export function RoomPills({ rooms, value, onChange }: Props) {
  return (
    <div role="tablist" aria-label="Lọc theo phòng" className="no-scrollbar -mx-1 flex gap-2 overflow-x-auto px-1 py-1">
      {rooms.map(r => {
        const active = r.key === value;
        return (
          <button
            key={r.key}
            role="tab"
            aria-selected={active}
            onClick={() => onChange(r.key)}
            className={`focus-ring relative shrink-0 rounded-full px-4 py-2 text-sm font-medium transition-colors ${
              active ? 'text-ink' : 'glass-dark text-white/80 hover:text-white'
            }`}
          >
            {active && (
              <motion.span layoutId="room-pill" className="absolute inset-0 rounded-full bg-white"
                transition={{ type: 'spring', stiffness: 420, damping: 34 }} />
            )}
            <span className="relative">{r.label}</span>
            <span className={`num relative ml-1.5 text-xs ${active ? 'text-ink-3' : 'text-white/50'}`}>{r.count}</span>
          </button>
        );
      })}
    </div>
  );
}
