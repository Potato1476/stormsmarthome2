/**
 * Biểu đồ vùng vẽ bằng Canvas.
 *
 * Tự vẽ thay vì nạp Chart.js từ CDN: trang này chạy trên điện thoại và trong
 * mạng nội bộ (nơi CDN có thể không với tới được), lại chỉ cần đúng một loại
 * biểu đồ. Tự vẽ cho phép màu lấy thẳng từ design token, kể cả khi người dùng
 * đổi giữa sáng và tối.
 *
 * Khả năng tiếp cận: canvas là hình ảnh với trình đọc màn hình, nên mỗi biểu
 * đồ đi kèm một bảng dữ liệu ẩn (renderTable) — người dùng trình đọc màn hình
 * đọc được đúng các con số thay vì chỉ nghe "hình ảnh".
 */

function token(name) {
  return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

/**
 * Chia chuỗi thành các đoạn liền: mỗi đoạn là dãy chỉ số liên tiếp có giá trị.
 * `null` là "không có số đo" — đường phải NGẮT ở đó, không được nối qua hay
 * kéo xuống 0, vì 0 là một số đo thật (thiết bị tắt).
 */
function segments(values) {
  const out = [];
  let cur = [];
  values.forEach((v, i) => {
    if (v == null) { if (cur.length) out.push(cur); cur = []; }
    else cur.push(i);
  });
  if (cur.length) out.push(cur);
  return out;
}

/**
 * @param {HTMLCanvasElement} canvas
 * @param {{labels: string[], values: (number|null)[], ghost?: number[]}} data
 *        values: null = không có số đo (ngắt đường), 0 = số đo bằng 0
 * @param {{valueFormat?: (n:number)=>string, highlightLast?: boolean}} opts
 */
export function drawAreaChart(canvas, data, opts = {}) {
  const { labels, values, ghost } = data;
  const dpr = window.devicePixelRatio || 1;
  const cssW = canvas.clientWidth || 320;
  const cssH = canvas.clientHeight || 180;
  canvas.width = Math.round(cssW * dpr);
  canvas.height = Math.round(cssH * dpr);

  const ctx = canvas.getContext('2d');
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, cssW, cssH);

  // Chỉ "không có dữ liệu" khi KHÔNG có điểm nào đo được. Một chuỗi toàn 0 là
  // dữ liệu thật (cả nhà tắt hết) và vẫn phải vẽ thành đường nằm sát đáy.
  if (!values.length || values.every(v => v == null)) {
    ctx.fillStyle = token('--c-ink-3');
    ctx.font = `13px ${token('--f-ui') || 'sans-serif'}`;
    ctx.textAlign = 'center';
    ctx.fillText('Chưa có dữ liệu cho khoảng thời gian này', cssW / 2, cssH / 2);
    return;
  }

  const padL = 8, padR = 8, padT = 12, padB = 22;
  const w = cssW - padL - padR;
  const h = cssH - padT - padB;
  const known = values.filter(v => v != null);
  const max = Math.max(...known, ...(ghost || []).filter(v => v != null), 0) * 1.15 || 1;
  const x = i => padL + (values.length === 1 ? w / 2 : (i / (values.length - 1)) * w);
  const y = v => padT + h - (v / max) * h;

  // lưới ngang
  ctx.strokeStyle = token('--c-plot-grid');
  ctx.lineWidth = 1;
  for (let g = 0; g <= 2; g++) {
    const gy = Math.round(padT + (h / 2) * g) + .5;
    ctx.beginPath();
    ctx.moveTo(padL, gy);
    ctx.lineTo(padL + w, gy);
    ctx.stroke();
  }

  // đường so sánh nét đứt (dự báo, kỳ trước) — cũng ngắt ở chỗ không có số
  if (ghost && ghost.length === values.length) {
    ctx.strokeStyle = token('--c-plot-ghost');
    ctx.lineWidth = 1.5;
    ctx.setLineDash([4, 4]);
    for (const seg of segments(ghost)) {
      ctx.beginPath();
      seg.forEach((i, k) => (k ? ctx.lineTo(x(i), y(ghost[i])) : ctx.moveTo(x(i), y(ghost[i]))));
      ctx.stroke();
    }
    ctx.setLineDash([]);
    // dự báo đứng riêng một điểm: vòng tròn rỗng, phân biệt với chấm thực đo
    for (const seg of segments(ghost)) {
      if (seg.length !== 1) continue;
      ctx.beginPath();
      ctx.arc(x(seg[0]), y(ghost[seg[0]]), 4, 0, Math.PI * 2);
      ctx.stroke();
    }
  }

  const segs = segments(values);

  // vùng tô — mỗi đoạn liền một vùng riêng, khoảng trống giữa các đoạn để trắng
  ctx.fillStyle = token('--c-plot-fill');
  for (const seg of segs) {
    ctx.beginPath();
    ctx.moveTo(x(seg[0]), padT + h);
    seg.forEach(i => ctx.lineTo(x(i), y(values[i])));
    ctx.lineTo(x(seg[seg.length - 1]), padT + h);
    ctx.closePath();
    ctx.fill();
  }

  // đường chính — ngắt ở chỗ không có số đo
  ctx.strokeStyle = token('--c-plot');
  ctx.lineWidth = 2;
  ctx.lineJoin = 'round';
  for (const seg of segs) {
    ctx.beginPath();
    seg.forEach((i, k) => (k ? ctx.lineTo(x(i), y(values[i])) : ctx.moveTo(x(i), y(values[i]))));
    ctx.stroke();
    // Điểm đứng riêng (hai bên đều không có số đo): đường không vẽ được gì, nên
    // chấm tròn. Bản trước vẽ một nét 0,5 px — gần như vô hình khi dữ liệu thưa.
    if (seg.length === 1) {
      ctx.beginPath();
      ctx.arc(x(seg[0]), y(values[seg[0]]), 3, 0, Math.PI * 2);
      ctx.fillStyle = token('--c-plot');
      ctx.fill();
    }
  }

  // nhấn điểm đo CUỐI CÙNG — giá trị hiện tại là thứ người dùng tìm trước tiên
  if (opts.highlightLast !== false) {
    const li = segs[segs.length - 1].slice(-1)[0];
    ctx.beginPath();
    ctx.arc(x(li), y(values[li]), 3.5, 0, Math.PI * 2);
    ctx.fillStyle = token('--c-plot');
    ctx.fill();
    ctx.strokeStyle = token('--c-surface');
    ctx.lineWidth = 2;
    ctx.stroke();
  }

  // nhãn trục X — chỉ vài mốc để không rối trên điện thoại
  ctx.fillStyle = token('--c-ink-3');
  ctx.font = `11px ${token('--f-ui') || 'sans-serif'}`;
  ctx.textAlign = 'center';
  const step = Math.max(1, Math.ceil(labels.length / 6));
  labels.forEach((lb, i) => {
    if (i % step === 0 || i === labels.length - 1) {
      // nhãn cuối căn phải để không bị mép canvas cắt mất ("23h" thành "23")
      ctx.textAlign = i === labels.length - 1 ? 'right' : 'center';
      ctx.fillText(lb, i === labels.length - 1 ? Math.min(x(i) + 8, cssW) : x(i), cssH - 6);
    }
  });
}

/** Bảng dữ liệu tương đương cho trình đọc màn hình. */
export function renderTable(container, caption, labels, values, unit, formatter) {
  container.textContent = '';
  const table = document.createElement('table');
  const cap = document.createElement('caption');
  cap.textContent = caption;
  table.append(cap);
  const thead = document.createElement('thead');
  const trh = document.createElement('tr');
  for (const t of ['Thời điểm', unit]) {
    const th = document.createElement('th');
    th.scope = 'col';
    th.textContent = t;
    trh.append(th);
  }
  thead.append(trh);
  table.append(thead);
  const tbody = document.createElement('tbody');
  labels.forEach((lb, i) => {
    const tr = document.createElement('tr');
    const th = document.createElement('th');
    th.scope = 'row';
    th.textContent = lb;
    const td = document.createElement('td');
    td.textContent = values[i] == null
      ? 'không có số đo'
      : (formatter ? formatter(values[i]) : String(values[i]));
    tr.append(th, td);
    tbody.append(tr);
  });
  table.append(tbody);
  container.append(table);
}
