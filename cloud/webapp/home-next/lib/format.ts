const nf = new Intl.NumberFormat('vi-VN');
const nf1 = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 1 });
const nf2 = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 });

export const vnd = (n: number | null | undefined) => (n == null ? '—' : `${nf.format(Math.round(n))} đ`);
export const num = (n: number) => nf.format(Math.round(n));
export const kwh = (n: number | null | undefined, precise = false) =>
  n == null ? '—' : (precise ? nf2 : nf1).format(n);
export const watt = (n: number | null | undefined) => (n == null ? '—' : `${nf.format(Math.round(n))} W`);

/** "5 phút trước" từ thời điểm ISO. */
export function timeAgo(iso: string): string {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return 'vừa xong';
  if (s < 3600) return `${Math.floor(s / 60)} phút trước`;
  if (s < 86400) return `${Math.floor(s / 3600)} giờ trước`;
  return `${Math.floor(s / 86400)} ngày trước`;
}

/** Chữ cái đầu cho avatar: "Chủ hộ 0-0" → "C0". */
export function initials(name: string): string {
  const parts = name.trim().split(/\s+/).filter(Boolean);
  if (!parts.length) return '?';
  return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : '')).toUpperCase();
}

export const CATEGORIES: { value: string; label: string }[] = [
  { value: 'dieu-hoa', label: 'Điều hoà' },
  { value: 'tu-lanh', label: 'Tủ lạnh' },
  { value: 'may-giat', label: 'Máy giặt' },
  { value: 'binh-nong-lanh', label: 'Bình nóng lạnh' },
  { value: 'bep', label: 'Bếp' },
  { value: 'chieu-sang', label: 'Chiếu sáng' },
  { value: 'giai-tri', label: 'TV, máy tính' },
  { value: 'khac', label: 'Khác' },
];
export const categoryLabel = (v: string) => CATEGORIES.find(c => c.value === v)?.label ?? 'Khác';
