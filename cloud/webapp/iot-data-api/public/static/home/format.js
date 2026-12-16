/**
 * Định dạng số liệu theo quy ước Việt Nam.
 * Tách riêng để mọi chỗ hiển thị tiền/điện đều nhất quán — người dùng đối
 * chiếu con số giữa các màn hình, sai khác định dạng gây nghi ngờ dữ liệu.
 */
const nfVnd = new Intl.NumberFormat('vi-VN');
const nfKwh = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 1 });
const nfKwh2 = new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 });

export function vnd(n) {
  if (n == null || Number.isNaN(n)) return '—';
  return nfVnd.format(Math.round(n)) + ' đ';
}

/** Số tiền lớn rút gọn cho tiêu đề: 1.234.567 đ → "1,23 triệu". */
export function vndShort(n) {
  if (n == null || Number.isNaN(n)) return '—';
  if (Math.abs(n) >= 1_000_000) {
    return new Intl.NumberFormat('vi-VN', { maximumFractionDigits: 2 })
      .format(n / 1_000_000) + ' triệu';
  }
  return nfVnd.format(Math.round(n));
}

export function kwh(n, precise = false) {
  if (n == null || Number.isNaN(n)) return '—';
  return (precise ? nfKwh2 : nfKwh).format(n);
}

export function watt(n) {
  if (n == null || Number.isNaN(n)) return '—';
  return nfVnd.format(Math.round(n)) + ' W';
}

export function percent(n) {
  if (n == null || Number.isNaN(n)) return '—';
  return (n > 0 ? '+' : '') + n + '%';
}

/** Thời gian tương đối, tiếng Việt: "5 phút trước". */
export function timeAgo(input) {
  const t = input instanceof Date ? input : new Date(input);
  if (Number.isNaN(t.getTime())) return '';
  const s = Math.floor((Date.now() - t.getTime()) / 1000);
  if (s < 60) return 'vừa xong';
  if (s < 3600) return `${Math.floor(s / 60)} phút trước`;
  if (s < 86400) return `${Math.floor(s / 3600)} giờ trước`;
  if (s < 2592000) return `${Math.floor(s / 86400)} ngày trước`;
  return t.toLocaleDateString('vi-VN');
}

export function monthLabel(year, month) {
  return `Tháng ${month}/${year}`;
}

/** Chèn text an toàn — không bao giờ dựng HTML từ dữ liệu người dùng nhập. */
export function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v == null) continue;
    if (k === 'class') node.className = v;
    else if (k === 'text') node.textContent = v;
    else if (k.startsWith('on') && typeof v === 'function') {
      node.addEventListener(k.slice(2).toLowerCase(), v);
    } else node.setAttribute(k, v);
  }
  for (const c of [].concat(children)) {
    if (c == null) continue;
    node.append(typeof c === 'string' ? document.createTextNode(c) : c);
  }
  return node;
}

/** Icon SVG dựng bằng DOM (không dùng innerHTML). */
export function icon(paths, size = 16) {
  const ns = 'http://www.w3.org/2000/svg';
  const svg = document.createElementNS(ns, 'svg');
  svg.setAttribute('width', size);
  svg.setAttribute('height', size);
  svg.setAttribute('viewBox', '0 0 24 24');
  svg.setAttribute('fill', 'none');
  svg.setAttribute('stroke', 'currentColor');
  svg.setAttribute('stroke-width', '2');
  svg.setAttribute('stroke-linecap', 'round');
  svg.setAttribute('stroke-linejoin', 'round');
  svg.setAttribute('aria-hidden', 'true');
  for (const d of [].concat(paths)) {
    const p = document.createElementNS(ns, 'path');
    p.setAttribute('d', d);
    svg.append(p);
  }
  return svg;
}

export const ICONS = {
  bolt: 'M13 2 3 14h8l-1 8 10-12h-8z',
  alert: ['M12 9v4', 'M12 17h.01', 'M10.3 3.9 1.8 18a2 2 0 0 0 1.7 3h17a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z'],
  check: 'M20 6 9 17l-5-5',
  trend: ['M23 6l-9.5 9.5-5-5L1 18', 'M17 6h6v6'],
  plug: ['M9 2v6', 'M15 2v6', 'M6 8h12v4a6 6 0 0 1-12 0z', 'M12 18v4'],
  moon: 'M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z',
  empty: ['M3 7h18', 'M6 7v12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2V7', 'M9 3h6'],
};
