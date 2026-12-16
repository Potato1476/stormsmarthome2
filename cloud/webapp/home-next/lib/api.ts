/**
 * Lớp gọi API Express (/api/*). Kiểu dữ liệu khớp đúng JSON mà
 * cloud/webapp/iot-data-api/routes/home.js trả về — không thêm trường nào
 * máy chủ không có.
 */

export type Account = {
  username: string;
  fullName: string | null;
  role?: string;
  scope: { houseId: number; householdId: number };
};

export type Bill = {
  kwh: number; subtotal: number; vat: number; total: number;
  marginalPrice: number; avgPrice: number;
};

export type TariffTier = { tier_no: number; kwh_from: number; kwh_to: number | null; price_vnd: number };

export type Summary = {
  scope: { houseId: number; householdId: number; displayName: string | null };
  period: { year: number; month: number; daysInMonth: number; daysWithData: number; date: string };
  today: { kwh: number | null; vnd: number | null };
  month: { kwh: number; bill: Bill };
  projection: { projectedKwh: number; avgPerDay: number; daysLeft: number; bill: Bill };
  previousMonth: { kwh: number; total: number };
  budget: { amount: number; usedPercent: number; projectedPercent: number } | null;
  nextTier: { kwhToNext: number; nextPrice: number } | null;
  tariff: { name: string; ref: string | null; vatPercent: number; tiers: TariffTier[] };
};

export type Device = {
  deviceId: number;
  name: string;
  category: string;
  room: string | null;
  ratedWatt: number | null;
  isNamed: boolean;
  hasDataInPeriod: boolean;
  currentWatt: number | null;
  currentAt: string | null;
  kwh: number | null;
  peakWatt: number | null;
  sharePercent: number | null;
  cost: number | null;
};

export type DevicesResp = {
  totalKwh: number; totalCost: number; costAllocation: string; estimateNote: string;
  devices: Device[];
};

export type HourPoint = { hour: number; kwh: number | null };
export type Timeline = { range: 'day'; date: string; points: HourPoint[]; deviceId?: number };
export type Forecast = {
  available: boolean; note: string;
  points: { hour: number; forecastKwh: number | null }[];
};
export type Insight = {
  id: string; severity: 'warn' | 'tip' | 'info';
  title: string; body: string; action?: string; savingVnd?: number;
};
export type Alert = { severity: string; message: string; time: string; deviceId?: number };
export type Settings = {
  setting: {
    display_name: string | null; monthly_budget_vnd: number | null;
    alert_power_watt: number | null; tariff_id?: number | null;
  };
  tariff: { tariff_id: number; name: string } | null;
};
export type Tariff = { tariff_id: number; name: string; authority_ref: string | null; effective_from: string };
export type AssistantStatus = {
  available: boolean;
  quota: { limit: number; used: number; remaining: number };
  suggestions: string[];
};
export type AssistantAnswer = {
  answer: string; fromCache: boolean; toolsUsed?: string[];
  quota: AssistantStatus['quota'];
};

export class ApiError extends Error {
  constructor(message: string, public status: number) { super(message); }
}

/** ?date=YYYY-MM-DD trên URL trang được chuyển nguyên cho API (xem lại một ngày cũ). */
function withDate(path: string): string {
  if (typeof window === 'undefined') return path;
  const d = new URLSearchParams(window.location.search).get('date');
  if (!d || !/^\d{4}-\d{2}-\d{2}$/.test(d)) return path;
  return path + (path.includes('?') ? '&' : '?') + 'date=' + d;
}

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(withDate(path), {
    credentials: 'same-origin',
    headers: init?.body ? { 'Content-Type': 'application/json' } : undefined,
    ...init,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) throw new ApiError(body.error || `Lỗi ${res.status}`, res.status);
  return body as T;
}

export const api = {
  me: () => call<{ account: Account | null }>('/api/auth/me'),
  login: (username: string, password: string) =>
    call<{ account: Account }>('/api/auth/login', { method: 'POST', body: JSON.stringify({ username, password }) }),
  logout: () => call<{ ok: true }>('/api/auth/logout', { method: 'POST' }),
  summary: () => call<Summary>('/api/home/summary'),
  devices: () => call<DevicesResp>('/api/home/devices'),
  timeline: (deviceId?: number) =>
    call<Timeline>('/api/home/timeline?range=day' + (deviceId != null ? `&deviceId=${deviceId}` : '')),
  forecast: (deviceId?: number) =>
    call<Forecast>('/api/home/forecast' + (deviceId != null ? `?deviceId=${deviceId}` : '')),
  insights: () => call<{ insights: Insight[] }>('/api/home/insights'),
  alerts: () => call<{ alerts: Alert[] }>('/api/home/alerts'),
  settings: () => call<Settings>('/api/home/settings'),
  tariffs: () => call<{ tariffs: Tariff[] }>('/api/home/tariffs'),
  saveSettings: (b: {
    displayName: string | null; monthlyBudgetVnd: number | null;
    alertPowerWatt: number | null; tariffId: number | null;
  }) => call<{ ok: true }>('/api/home/settings', { method: 'PUT', body: JSON.stringify(b) }),
  saveDevice: (id: number, b: { name: string; category: string; room: string | null; ratedWatt: number | null }) =>
    call<{ ok: true }>(`/api/home/devices/${id}`, { method: 'PUT', body: JSON.stringify(b) }),
  assistantStatus: () => call<AssistantStatus>('/api/home/assistant/status'),
  ask: (question: string) =>
    call<AssistantAnswer>('/api/home/assistant/ask', { method: 'POST', body: JSON.stringify({ question }) }),
};
