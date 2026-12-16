'use client';
import { useRouter } from 'next/navigation';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { AlertsCard } from '@/components/AlertsCard';
import { AssistantCard } from '@/components/AssistantCard';
import { Backdrop } from '@/components/Backdrop';
import { BillCard } from '@/components/BillCard';
import { DeviceCard } from '@/components/DeviceCard';
import { DeviceSheet } from '@/components/DeviceSheet';
import { PowerDial } from '@/components/PowerDial';
import { RoomPills } from '@/components/RoomPills';
import { SettingsDialog } from '@/components/SettingsDialog';
import { Sidebar, type NavKey } from '@/components/Sidebar';
import { TipsCard } from '@/components/TipsCard';
import { TodayCard } from '@/components/TodayCard';
import { TopBar } from '@/components/TopBar';
import { UsageChart } from '@/components/UsageChart';
import {
  api, ApiError, type Account, type Alert, type AssistantStatus, type DevicesResp,
  type Forecast, type Insight, type Settings, type Summary, type Timeline,
} from '@/lib/api';

type Data = {
  summary: Summary; devices: DevicesResp; timeline: Timeline; forecast: Forecast | null;
  insights: Insight[]; alerts: Alert[]; settings: Settings; assistant: AssistantStatus | null;
};

const NO_ROOM = '__none__';

export default function Dashboard() {
  const router = useRouter();
  const [account, setAccount] = useState<Account | null>(null);
  const [data, setData] = useState<Data | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [room, setRoom] = useState('all');
  const [query, setQuery] = useState('');
  const [openId, setOpenId] = useState<number | null>(null);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [nav, setNav] = useState<NavKey>('overview');

  const load = useCallback(async () => {
    try {
      const [summary, devices, timeline, forecast, insights, alerts, settings, assistant] = await Promise.all([
        api.summary(), api.devices(), api.timeline(), api.forecast().catch(() => null),
        api.insights().then(r => r.insights).catch(() => []),
        api.alerts().then(r => r.alerts).catch(() => []),
        api.settings(), api.assistantStatus().catch(() => null),
      ]);
      setData({ summary, devices, timeline, forecast, insights, alerts, settings, assistant });
      setError(null);
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return router.replace('/login');
      setError((e as Error).message);
    }
  }, [router]);

  useEffect(() => {
    api.me().then(r => {
      if (!r.account) return router.replace('/login');
      setAccount(r.account);
      load();
    }).catch(() => setError('Không kết nối được máy chủ.'));
  }, [load, router]);

  // Công suất cả nhà lúc này = tổng lát 1 phút mới nhất của từng thiết bị
  const live = useMemo(() => {
    const ds = data?.devices.devices.filter(d => d.currentWatt != null) ?? [];
    if (!ds.length) return { watt: null as number | null, at: null as string | null };
    const at = ds.map(d => d.currentAt!).sort().at(-1)!;
    return { watt: ds.reduce((s, d) => s + (d.currentWatt ?? 0), 0), at };
  }, [data]);

  const rooms = useMemo(() => {
    const ds = data?.devices.devices ?? [];
    const named = [...new Set(ds.map(d => d.room).filter((r): r is string => !!r))].sort();
    const out = [{ key: 'all', label: 'Tất cả', count: ds.length }];
    for (const r of named) out.push({ key: r, label: r, count: ds.filter(d => d.room === r).length });
    const none = ds.filter(d => !d.room).length;
    if (none && named.length) out.push({ key: NO_ROOM, label: 'Chưa xếp phòng', count: none });
    return out;
  }, [data]);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (data?.devices.devices ?? []).filter(d =>
      (room === 'all' || (room === NO_ROOM ? !d.room : d.room === room))
      && (!q || d.name.toLowerCase().includes(q) || String(d.deviceId) === q));
  }, [data, room, query]);

  const go = (k: NavKey) => {
    setNav(k);
    const id = { overview: 'top', devices: 'devices', usage: 'usage', alerts: 'alerts', assistant: 'assistant' }[k];
    document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };

  const logout = async () => { await api.logout().catch(() => {}); router.replace('/login'); };
  const openDevice = data?.devices.devices.find(d => d.deviceId === openId) ?? null;
  const name = data?.summary.scope.displayName || account?.fullName || account?.username || '';
  const dateLabel = data
    ? new Date(`${data.summary.period.date}T12:00:00`).toLocaleDateString('vi-VN', { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })
    : '';

  return (
    <div className="relative min-h-screen">
      <Backdrop />
      <Sidebar active={nav} onNavigate={go} onSettings={() => setSettingsOpen(true)} onLogout={logout}
        alertCount={data?.alerts.length ?? 0} />

      <main id="top" className="mx-auto max-w-[1480px] px-4 pb-28 pt-6 sm:px-6 lg:pb-10 lg:pl-[108px] lg:pr-8 lg:pt-8">
        <TopBar name={name} subtitle={dateLabel} query={query} onQuery={setQuery}
          alertCount={data?.alerts.length ?? 0} onAlerts={() => go('alerts')} />

        {error && (
          <div className="glass mt-6 p-6 text-sm text-ink">
            {error} <button onClick={load} className="ml-2 font-semibold underline">Thử lại</button>
          </div>
        )}

        {!data && !error && <Skeleton />}

        {data && (
          <>
            <div className="mt-6"><RoomPills rooms={rooms} value={room} onChange={setRoom} /></div>

            <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-12 xl:gap-5">
              <div className="md:col-span-2 xl:col-span-5"><BillCard s={data.summary} /></div>
              <div className="xl:col-span-4">
                <PowerDial currentWatt={live.watt} currentAt={live.at}
                  thresholdWatt={data.settings.setting.alert_power_watt}
                  todayKwh={data.summary.today.kwh} avgPerDay={data.summary.projection.avgPerDay}
                  monthKwh={data.summary.month.kwh} projectedKwh={data.summary.projection.projectedKwh} />
              </div>
              <div className="xl:col-span-3"><TodayCard s={data.summary} devices={data.devices.devices} points={data.timeline.points} /></div>

              <div className="flex flex-col gap-4 md:col-span-2 xl:col-span-8 xl:gap-5">
                <section id="devices" aria-labelledby="dev-h">
                  <div className="mb-3 flex items-baseline justify-between px-1">
                    <h2 id="dev-h" className="text-lg font-semibold text-white">Thiết bị</h2>
                    <p className="hidden text-xs text-white/60 sm:block">xếp theo điện năng tháng này · bấm để xem chi tiết</p>
                  </div>
                  {shown.length ? (
                    <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
                      {shown.map((d, i) => <DeviceCard key={d.deviceId} d={d} index={i} onOpen={() => setOpenId(d.deviceId)} />)}
                    </div>
                  ) : (
                    <p className="glass p-6 text-sm text-ink-2">Không có thiết bị nào khớp bộ lọc.</p>
                  )}
                  <p className="mt-3 px-1 text-xs text-white/55">{data.devices.costAllocation} {data.devices.estimateNote}</p>
                </section>

                <section id="usage" className="glass p-6" aria-labelledby="use-h">
                  <h2 id="use-h" className="eyebrow">Điện dùng theo giờ hôm nay</h2>
                  <div className="mt-4"><UsageChart points={data.timeline.points} forecast={data.forecast} /></div>
                </section>
              </div>

              <div className="flex flex-col gap-4 md:col-span-2 xl:col-span-4 xl:gap-5 xl:pt-9">
                <AlertsCard items={data.alerts} />
                <AssistantCard status={data.assistant} />
                <TipsCard items={data.insights} />
              </div>
            </div>
          </>
        )}
      </main>

      <DeviceSheet device={openDevice} onClose={() => setOpenId(null)} onSaved={load} />
      <SettingsDialog open={settingsOpen} onClose={() => setSettingsOpen(false)} onSaved={load} />
    </div>
  );
}

function Skeleton() {
  return (
    <div className="mt-11 grid grid-cols-1 gap-5 xl:grid-cols-12" aria-busy="true" aria-label="Đang tải">
      {[5, 4, 3, 8, 4].map((c, i) => (
        <div key={i} className="h-64 animate-pulse rounded-[28px] bg-white/15" style={{ gridColumn: `span ${c} / span ${c}` }} />
      ))}
    </div>
  );
}
