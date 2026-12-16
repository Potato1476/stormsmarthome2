'use client';
import { motion } from 'framer-motion';
import { Bell, ChartColumn, Home, LogOut, MessageCircle, Plug, Settings, Zap } from 'lucide-react';

export type NavKey = 'overview' | 'devices' | 'usage' | 'alerts' | 'assistant';

const ITEMS: { key: NavKey; label: string; icon: typeof Home }[] = [
  { key: 'overview', label: 'Tổng quan', icon: Home },
  { key: 'devices', label: 'Thiết bị', icon: Plug },
  { key: 'usage', label: 'Mức dùng điện', icon: ChartColumn },
  { key: 'alerts', label: 'Cảnh báo', icon: Bell },
  { key: 'assistant', label: 'Hỏi trợ lý', icon: MessageCircle },
];

type Props = {
  active: NavKey;
  onNavigate: (k: NavKey) => void;
  onSettings: () => void;
  onLogout: () => void;
  alertCount: number;
};

function NavButton({ item, active, onClick, badge }: {
  item: (typeof ITEMS)[number]; active: boolean; onClick: () => void; badge?: number;
}) {
  const Icon = item.icon;
  return (
    <button
      onClick={onClick}
      aria-label={item.label}
      aria-current={active ? 'page' : undefined}
      className="focus-ring group relative grid h-11 w-11 place-items-center rounded-2xl text-white/70 transition-colors hover:text-white"
    >
      {active && (
        <motion.span
          layoutId="nav-active"
          className="absolute inset-0 rounded-2xl bg-white shadow-[0_8px_24px_-8px_rgba(0,0,0,0.5)]"
          transition={{ type: 'spring', stiffness: 420, damping: 34 }}
        />
      )}
      <Icon size={19} strokeWidth={1.7} className={`relative ${active ? 'text-ink' : ''}`} />
      {badge ? (
        <span className="absolute right-1.5 top-1.5 h-2 w-2 rounded-full bg-warm ring-2 ring-[#1b2033]" />
      ) : null}
      <span className="pointer-events-none absolute left-14 hidden whitespace-nowrap rounded-lg bg-ink px-2.5 py-1 text-xs font-medium text-white opacity-0 shadow-lg transition-opacity group-hover:opacity-100 lg:block">
        {item.label}
      </span>
    </button>
  );
}

export function Sidebar({ active, onNavigate, onSettings, onLogout, alertCount }: Props) {
  return (
    <>
      {/* Máy tính: cột dọc bên trái */}
      <nav className="glass-dark fixed inset-y-4 left-4 z-30 hidden w-[68px] flex-col items-center rounded-[26px] py-5 lg:flex">
        <div className="mb-8 grid h-10 w-10 place-items-center rounded-2xl bg-warm/90 text-white shadow-lg">
          <Zap size={19} strokeWidth={2} />
        </div>
        <div className="flex flex-1 flex-col items-center gap-2">
          {ITEMS.map(it => (
            <NavButton key={it.key} item={it} active={active === it.key}
              onClick={() => onNavigate(it.key)} badge={it.key === 'alerts' ? alertCount : undefined} />
          ))}
        </div>
        <div className="flex flex-col items-center gap-2">
          <NavButton item={{ key: 'overview', label: 'Cài đặt', icon: Settings }} active={false} onClick={onSettings} />
          <NavButton item={{ key: 'overview', label: 'Đăng xuất', icon: LogOut }} active={false} onClick={onLogout} />
        </div>
      </nav>

      {/* Điện thoại: thanh dưới cùng */}
      <nav className="glass-dark fixed inset-x-3 bottom-3 z-30 flex items-center justify-around rounded-[22px] px-2 py-2 lg:hidden">
        {ITEMS.map(it => (
          <NavButton key={it.key} item={it} active={active === it.key}
            onClick={() => onNavigate(it.key)} badge={it.key === 'alerts' ? alertCount : undefined} />
        ))}
        <NavButton item={{ key: 'overview', label: 'Cài đặt', icon: Settings }} active={false} onClick={onSettings} />
      </nav>
    </>
  );
}
