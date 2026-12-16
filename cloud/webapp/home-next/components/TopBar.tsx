'use client';
import { Bell, Search } from 'lucide-react';
import { initials } from '@/lib/format';

type Props = {
  name: string;
  subtitle: string;
  query: string;
  onQuery: (q: string) => void;
  alertCount: number;
  onAlerts: () => void;
};

export function TopBar({ name, subtitle, query, onQuery, alertCount, onAlerts }: Props) {
  return (
    <header className="flex flex-wrap items-center gap-3 sm:gap-4">
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm text-white/60">{subtitle}</p>
        <h1 className="truncate text-[26px] font-semibold tracking-tight text-white sm:text-[30px]">
          Xin chào, {name}
        </h1>
      </div>

      <label className="glass-dark order-last flex h-12 w-full items-center gap-2.5 rounded-full px-4 text-white/80 focus-within:border-white/40 sm:order-none sm:w-72">
        <Search size={17} strokeWidth={1.8} aria-hidden />
        <span className="sr-only">Tìm thiết bị</span>
        <input
          value={query}
          onChange={e => onQuery(e.target.value)}
          placeholder="Tìm thiết bị theo tên"
          className="w-full bg-transparent text-sm text-white placeholder:text-white/50 focus:outline-none"
        />
      </label>

      <button
        onClick={onAlerts}
        aria-label={alertCount ? `${alertCount} cảnh báo hôm nay` : 'Cảnh báo'}
        className="focus-ring glass-dark relative grid h-12 w-12 shrink-0 place-items-center rounded-full text-white/85 transition hover:bg-white/20"
      >
        <Bell size={18} strokeWidth={1.8} />
        {alertCount > 0 && (
          <span className="num absolute -right-0.5 -top-0.5 grid h-5 min-w-5 place-items-center rounded-full bg-warm px-1 text-[11px] font-semibold text-white">
            {alertCount}
          </span>
        )}
      </button>

      <div className="glass-dark flex shrink-0 items-center gap-3 rounded-full py-1 pl-1 pr-1 sm:pr-4">
        <span className="grid h-10 w-10 place-items-center rounded-full bg-gradient-to-br from-[#F3E3CF] to-[#C8894A] text-sm font-semibold text-ink">
          {initials(name)}
        </span>
        <span className="hidden text-sm font-medium text-white sm:block">{name}</span>
      </div>
    </header>
  );
}
