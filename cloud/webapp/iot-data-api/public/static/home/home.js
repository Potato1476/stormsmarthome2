/**
 * Trang chủ nhà.
 *
 * Không dùng framework, nhưng vẫn tách vai trò rõ: api.js lo mạng, chart.js lo
 * vẽ, format.js lo hiển thị, file này chỉ điều phối. Mỗi vùng màn hình có một
 * hàm render tự lo đủ ba trạng thái: đang tải, rỗng, lỗi.
 *
 * Phạm vi dữ liệu không còn nằm ở phía trình duyệt: máy chủ lấy mã nhà từ
 * phiên đăng nhập, nên ở đây không có (và không được có) khái niệm "chọn hộ".
 */
import { api, ApiError } from './api.js';
import { drawAreaChart, renderTable } from './chart.js';
import { el, icon, ICONS, kwh, timeAgo, vnd, vndShort, watt } from './format.js';

const THEME_KEY = 'dien-nha-toi:theme';

const state = { range: 'day', asking: false, assistant: null };
const $ = s => document.querySelector(s);
const say = msg => { $('#live').textContent = msg; };

initTheme();
boot().catch(showFatal);

async function boot() {
  // Chưa đăng nhập thì về thẳng trang đăng nhập — không hiện khung rỗng.
  let me;
  try {
    me = await api.me();
  } catch {
    location.replace('/login.html');
    return;
  }
  if (!me.account) { location.replace('/login.html'); return; }

  $('#who').append(
    el('b', { text: me.account.fullName || me.account.username }),
    el('span', { text: `Nhà ${me.account.scope.houseId} · Hộ ${me.account.scope.householdId}` }),
  );

  $('#logout-btn').addEventListener('click', async () => {
    await api.logout().catch(() => {});
    location.replace('/login.html');
  });

  document.querySelectorAll('.seg button').forEach(btn => {
    btn.addEventListener('click', () => {
      state.range = btn.dataset.range;
      document.querySelectorAll('.seg button').forEach(b =>
        b.setAttribute('aria-pressed', String(b === btn)));
      loadPlot();
    });
  });

  wireSettings();
  wireDeviceDialog();
  wireAssistant();
  connectLive();
  window.addEventListener('resize', debounce(loadPlot, 200));

  await loadAll();
}

function initTheme() {
  const saved = localStorage.getItem(THEME_KEY);
  if (saved) document.documentElement.dataset.theme = saved;
  $('#theme-btn').addEventListener('click', () => {
    const now = document.documentElement.dataset.theme
      || (matchMedia('(prefers-color-scheme: dark)').matches ? 'dark' : 'light');
    const next = now === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    localStorage.setItem(THEME_KEY, next);
    say(next === 'dark' ? 'Đã chuyển giao diện tối' : 'Đã chuyển giao diện sáng');
    loadPlot();   // vẽ lại để lấy màu mới từ biến CSS
  });
}

async function loadAll() {
  await Promise.all([loadBill(), loadPlot(), loadDevices(), loadTips(), loadAlerts(), loadAssistant()]);
}

// ── Hoá đơn ─────────────────────────────────────────────────────────────────

async function loadBill() {
  const box = $('#bill');
  try {
    const s = await api.summary();
    renderBill(box, s);
    renderFacts(s);
  } catch (err) {
    box.textContent = '';
    box.append(errorBlock(err, loadBill));
    $('#facts').textContent = '';
  }
}

function renderBill(box, s) {
  const big = s.month.bill.total >= 1e6;
  const facts = el('div', { class: 'bill-facts' }, [
    el('span', {}, ['Đã dùng ', el('b', { text: `${kwh(s.month.kwh)} kWh` })]),
    el('span', {}, ['Dự báo cả tháng ', el('b', { text: vnd(s.projection.bill.total) })]),
  ]);
  if (s.comparison.percent != null) {
    const up = s.comparison.percent > 0;
    facts.append(el('span', { class: `tag ${up ? 'tag-warn' : 'tag-good'}` }, [
      icon(up ? ICONS.trend : ICONS.check, 12),
      `${up ? 'Cao hơn' : 'Thấp hơn'} tháng trước ${Math.abs(s.comparison.percent)}%`,
    ]));
  }

  const rows = [
    el('div', { class: 'bill-eyebrow', text: `Tiền điện tháng ${s.period.month} tới hôm nay` }),
    el('div', { class: 'bill-figure' }, [
      el('span', { class: 'bill-amount', text: big ? vndShort(s.month.bill.total).replace(' triệu', '') : vndShort(s.month.bill.total) }),
      el('span', { class: 'bill-unit', text: big ? 'triệu đồng' : 'đồng' }),
    ]),
    facts,
  ];

  if (s.budget) {
    // Vẽ cả phần vượt mục tiêu thay vì cắt cụt ở 100% — người dùng thấy được
    // mình vượt bao nhiêu, không chỉ thấy thanh đầy.
    const pct = s.budget.projectedPercent;
    const used = Math.min(pct, 100);
    const over = Math.max(0, Math.min(pct - 100, 40));
    rows.push(el('div', { class: 'goal' }, [
      el('div', { class: 'goal-rail' }, [
        el('i', { class: 'goal-used', style: `width:${(used / 140) * 100}%` }),
        over ? el('i', { class: 'goal-over', style: `width:${(over / 140) * 100}%` }) : null,
      ]),
      el('div', { class: 'goal-legend' }, [
        el('span', { text: `Dự báo đạt ${pct}% mục tiêu` }),
        el('span', { text: `Mục tiêu ${vnd(s.budget.amount)}` }),
      ]),
    ]));
  }

  box.textContent = '';
  box.append(el('div', { class: 'bill' }, rows));
}

function renderFacts(s) {
  const wrap = $('#facts');
  wrap.textContent = '';
  const items = [
    // today.kwh = null khi hôm nay chưa có số đo nào — khác 0 kWh
    s.today.kwh == null
      ? { k: 'Hôm nay', v: '—', u: '', n: 'chưa có số đo' }
      : { k: 'Hôm nay', v: kwh(s.today.kwh), u: 'kWh',
          n: `≈ ${vnd(s.today.vnd)}` },
    { k: 'Trung bình ngày', v: kwh(s.projection.avgPerDay), u: 'kWh',
      n: `còn ${s.projection.daysLeft} ngày` },
    { k: 'Giá mỗi kWh', v: new Intl.NumberFormat('vi-VN').format(s.month.bill.marginalPrice),
      u: 'đ', n: 'bậc hiện tại' },
    s.nextTier
      ? { k: 'Tới bậc sau', v: kwh(s.nextTier.kwhToNext), u: 'kWh',
          n: `rồi lên ${new Intl.NumberFormat('vi-VN').format(s.nextTier.nextPrice)} đ` }
      : { k: 'Bậc giá', v: 'Cao nhất', u: '', n: 'đã ở bậc cuối' },
  ];
  items.forEach((it, i) => {
    wrap.append(el('div', { class: 'fact', style: `--i:${i}` }, [
      el('div', { class: 'fact-k', text: it.k }),
      el('div', { class: 'fact-v' }, [it.v, it.u ? el('small', { text: ' ' + it.u }) : null]),
      el('div', { class: 'fact-n', text: it.n }),
    ]));
  });
}

// ── Biểu đồ ─────────────────────────────────────────────────────────────────

async function loadPlot() {
  const canvas = $('#plot');
  if (!canvas) return;
  try {
    const isDay = state.range === 'day';
    // Dự báo chỉ có theo từng lát trong ngày; lỗi dự báo không được làm hỏng
    // biểu đồ thực đo, nên bắt riêng và coi như không có.
    const [data, fc] = await Promise.all([
      api.timeline(state.range),
      isDay ? api.forecast().catch(() => null) : null,
    ]);
    const labels = isDay
      ? data.points.map(p => `${p.hour}h`)
      : data.points.map(p => String(p.day));
    const values = data.points.map(p => p.kwh);
    const ghost = fc?.available ? fc.points.map(p => p.forecastKwh) : undefined;

    drawAreaChart(canvas, { labels, values, ghost });
    canvas.setAttribute('aria-label', state.range === 'day'
      ? 'Biểu đồ điện dùng theo giờ trong hôm nay'
      : 'Biểu đồ điện dùng theo ngày trong tháng này');
    renderTable($('#plot-table'),
      state.range === 'day' ? 'Điện dùng theo giờ hôm nay' : 'Điện dùng theo ngày tháng này',
      labels, values, 'kWh', v => kwh(v, true));

    // null = không có số đo ở điểm đó: không cộng vào tổng, không xét làm đỉnh
    const known = values.filter(v => v != null);
    const total = known.reduce((a, b) => a + b, 0);
    const peak = values.indexOf(Math.max(...known));
    const foot = $('#plot-foot');
    foot.textContent = '';
    // append() đổi null thành chữ "null" nên lọc trước
    foot.append(...[
      known.length
        ? el('span', {}, [el('i', { class: 'chip-line' }), `Tổng ${kwh(total)} kWh`])
        : null,
      known.some(v => v > 0) ? el('span', { text: isDay ? `Cao nhất lúc ${labels[peak]}` : `Cao nhất ngày ${labels[peak]}` }) : null,
      known.length && known.length < values.length
        ? el('span', { text: `${values.length - known.length} ${isDay ? 'giờ' : 'ngày'} không có số đo` })
        : null,
      ghost ? el('span', { title: fc.note, text: 'nét đứt: dự báo' }) : null,
    ].filter(Boolean));
  } catch (err) {
    const foot = $('#plot-foot');
    foot.textContent = '';
    foot.append(el('span', { text: err.message }));
  }
}

// ── Thiết bị ────────────────────────────────────────────────────────────────

async function loadDevices() {
  const list = $('#devs');
  list.textContent = '';
  list.append(boneRows(4));
  try {
    const data = await api.devices();
    list.textContent = '';
    if (!data.devices.length) {
      list.append(el('li', {}, [emptyBlock(
        'Chưa có dữ liệu thiết bị',
        'Khi các ổ cắm bắt đầu gửi số đo, thiết bị sẽ hiện ở đây.')]));
      $('#devs-note').textContent = '';
      return;
    }
    data.devices.slice(0, 8).forEach((d, i) => list.append(deviceRow(d, i)));
    $('#devs-note').textContent = data.costAllocation;
  } catch (err) {
    list.textContent = '';
    list.append(el('li', {}, [errorBlock(err, loadDevices)]));
  }
}

function deviceRow(d, i) {
  const top = el('div', { class: 'dev-top' }, [el('span', { class: 'dev-name', text: d.name })]);
  if (!d.isNamed) top.append(el('span', { class: 'tag tag-mute', text: 'chưa đặt tên' }));
  if (d.ratedWatt && d.peakWatt > d.ratedWatt * 1.3) {
    top.append(el('span', { class: 'tag tag-warn' }, [icon(ICONS.alert, 11), 'vượt định mức']));
  }
  top.append(el('button', {
    class: 'link-btn', type: 'button',
    'aria-label': `${d.isNamed ? 'Sửa tên' : 'Đặt tên'} cho ${d.name}`,
    onClick: () => openDeviceDialog(d),
  }, [d.isNamed ? 'sửa' : 'đặt tên']));

  // Thiết bị có trong danh mục nhưng tháng này chưa báo số nào: nói thẳng là
  // chưa có số, không hiện "0 kWh" như thể nó không dùng điện.
  const meta = d.hasDataInPeriod
    ? [
        el('span', { text: `${kwh(d.kwh)} kWh` }),
        el('span', { text: `${d.sharePercent}% tổng` }),
        d.peakWatt ? el('span', { text: `đỉnh ${watt(d.peakWatt)}` }) : null,
      ]
    : [el('span', { text: 'chưa có số đo tháng này' })];
  if (d.currentWatt != null) {
    meta.unshift(el('span', { text: `đang ${watt(d.currentWatt)}`, title: `số đo lúc ${d.currentAt}` }));
  }
  if (d.room) meta.push(el('span', { text: d.room }));

  return el('li', { class: 'dev', style: `--i:${i}` }, [
    top,
    el('div', { class: 'dev-meta' }, meta),
    el('div', { class: 'dev-cost', text: vnd(d.cost) }),
    el('div', { class: 'dev-bar' }, [el('i', { style: `width:${d.sharePercent ?? 0}%` })]),
  ]);
}

// ── Gợi ý ───────────────────────────────────────────────────────────────────

async function loadTips() {
  const wrap = $('#tips');
  wrap.textContent = '';
  wrap.append(el('div', { class: 'bone', style: 'height:84px' }));
  try {
    const { insights } = await api.insights();
    wrap.textContent = '';
    if (!insights.length) {
      wrap.append(emptyBlock('Mọi thứ đang ổn',
        'Chưa phát hiện điều gì bất thường trong cách dùng điện của gia đình bạn.'));
      return;
    }
    insights.forEach((it, i) => {
      wrap.append(el('article', { class: 'tip', 'data-sev': it.severity, style: `--i:${i}` }, [
        el('div', { class: 'tip-head' }, [
          el('span', { class: 'tip-title', text: it.title }),
          it.savingVnd ? el('span', { class: 'tip-save', text: vnd(it.savingVnd) }) : null,
        ]),
        el('p', { class: 'tip-body', text: it.body }),
        it.action ? el('p', { class: 'tip-do', text: it.action }) : null,
      ]));
    });
  } catch (err) {
    wrap.textContent = '';
    wrap.append(errorBlock(err, loadTips));
  }
}

// ── Cảnh báo ────────────────────────────────────────────────────────────────

async function loadAlerts() {
  const list = $('#alerts');
  list.textContent = '';
  list.append(boneRows(3));
  try {
    const { alerts } = await api.alerts();
    list.textContent = '';
    if (!alerts.length) {
      list.append(el('li', {}, [emptyBlock('Không có cảnh báo nào',
        'Hệ thống chưa ghi nhận sự cố an toàn điện nào cho nhà bạn.')]));
      return;
    }
    for (const a of alerts.slice(0, 8)) {
      const text = a.message || a.content || a.description || 'Cảnh báo thiết bị';
      const when = a.reg_date || a.created_at || a.time;
      list.append(el('li', { class: 'alert', 'data-sev': severityOf(a) }, [
        el('i'),
        el('span', { text }),
        when ? el('time', { text: timeAgo(when) }) : null,
      ]));
    }
  } catch (err) {
    list.textContent = '';
    list.append(el('li', {}, [errorBlock(err, loadAlerts)]));
  }
}

function severityOf(a) {
  const s = String(a.severity || a.level || '').toUpperCase();
  if (s.includes('CRIT')) return 'bad';
  if (s.includes('WARN')) return 'warn';
  return 'info';
}

// ── Trợ lý ──────────────────────────────────────────────────────────────────

async function loadAssistant() {
  const sec = $('#chat-sec');
  try {
    const s = await api.assistantStatus();
    if (!s.available) { sec.hidden = true; return; }
    sec.hidden = false;
    state.assistant = s;
    renderQuota(s.quota);
    const asks = $('#asks');
    asks.textContent = '';
    for (const q of s.suggestions || []) {
      asks.append(el('button', {
        type: 'button', text: q,
        onClick: () => { $('#ask-input').value = q; submitAsk(); },
      }));
    }
  } catch {
    sec.hidden = true;   // hỏi trạng thái lỗi thì ẩn, không làm phiền
  }
}

function renderQuota(q) {
  if (!q) return;
  $('#chat-quota').textContent = q.remaining > 0
    ? `còn ${q.remaining}/${q.limit} lượt hôm nay`
    : 'hết lượt hôm nay';
}

function wireAssistant() {
  $('#ask-form').addEventListener('submit', ev => { ev.preventDefault(); submitAsk(); });
}

async function submitAsk() {
  const input = $('#ask-input');
  const question = input.value.trim();
  if (!question || state.asking) return;

  state.asking = true;
  const btn = $('#ask-btn');
  btn.disabled = true;
  $('#ask-btn-text').textContent = 'Đang hỏi…';
  input.value = '';

  addTurn('you', question);
  const wait = addWaiting();
  $('#asks').textContent = '';

  try {
    const res = await api.assistantAsk(question);
    wait.remove();
    addTurn('bot', res.answer, { fromCache: res.fromCache, tools: res.toolsUsed });
    renderQuota(res.quota);
    say('Trợ lý đã trả lời: ' + res.answer.slice(0, 120));
  } catch (err) {
    wait.remove();
    addTurn('bot', err.message, { error: true });
    if (err.status === 429) renderQuota({ remaining: 0, limit: state.assistant?.quota?.limit ?? 0 });
  } finally {
    state.asking = false;
    btn.disabled = false;
    $('#ask-btn-text').textContent = 'Hỏi';
    input.focus();
  }
}

function addTurn(who, text, meta = {}) {
  const log = $('#chat-log');
  const parts = [el('div', { class: 'turn-say', text })];
  if (who === 'bot' && !meta.error) {
    const bits = [];
    if (meta.fromCache) bits.push('trả lời đã lưu trong hôm nay');
    else if (meta.tools?.length) bits.push(`đã tra ${meta.tools.length} nguồn số liệu của nhà bạn`);
    if (bits.length) parts.push(el('div', { class: 'turn-note', text: bits.join(' · ') }));
  }
  const node = el('div', {
    class: `turn turn-${who}`, ...(meta.error ? { 'data-error': 'true' } : {}),
  }, parts);
  log.append(node);
  log.scrollTop = log.scrollHeight;
  return node;
}

function addWaiting() {
  const log = $('#chat-log');
  const node = el('div', { class: 'turn turn-bot' }, [
    el('div', { class: 'turn-say' }, [
      el('span', { class: 'dots', 'aria-label': 'Trợ lý đang tra dữ liệu' },
        [el('i'), el('i'), el('i')]),
    ]),
  ]);
  log.append(node);
  log.scrollTop = log.scrollHeight;
  return node;
}

// ── Cảnh báo trực tiếp ──────────────────────────────────────────────────────

function connectLive() {
  if (typeof io !== 'function') return;
  const socket = io();
  socket.on('connect', () => { $('#live-dot').textContent = 'đang theo dõi trực tiếp'; });
  socket.on('disconnect', () => { $('#live-dot').textContent = 'mất kết nối trực tiếp'; });
  socket.on('notification', raw => {
    let text = String(raw);
    try {
      const o = JSON.parse(raw);
      text = o.reason || o.message || text;
    } catch { /* thông điệp dạng chuỗi thuần */ }
    flash(text);
    say('Cảnh báo mới: ' + text);
    loadAlerts();
  });
}

function flash(text) {
  document.querySelector('.flash')?.remove();
  const node = el('div', { class: 'flash', role: 'alert' }, [
    icon(ICONS.alert, 17),
    el('span', { text }),
    el('button', { type: 'button', text: 'Đóng', onClick: () => node.remove() }),
  ]);
  document.body.append(node);
  setTimeout(() => node.remove(), 12000);
}

// ── Hộp thoại thiết bị ──────────────────────────────────────────────────────

function wireDeviceDialog() {
  const dlg = $('#dev-dlg');
  $('#dev-cancel').addEventListener('click', () => dlg.close());
  $('#dev-form').addEventListener('submit', async ev => {
    ev.preventDefault();
    const name = $('#dev-name').value.trim();
    const err = $('#dev-name-err');
    if (!name) {
      err.textContent = 'Vui lòng nhập tên thiết bị.';
      err.hidden = false;
      $('#dev-name').setAttribute('aria-invalid', 'true');
      $('#dev-name').focus();
      return;
    }
    err.hidden = true;
    $('#dev-name').removeAttribute('aria-invalid');

    const btn = $('#dev-save');
    btn.disabled = true; btn.textContent = 'Đang lưu…';
    try {
      const w = $('#dev-watt').value;
      await api.renameDevice(dlg.dataset.deviceId, {
        name, category: $('#dev-cat').value,
        room: $('#dev-room').value.trim() || null,
        ratedWatt: w === '' ? null : Number(w),
      });
      dlg.close();
      say(`Đã lưu tên thiết bị: ${name}`);
      await Promise.all([loadDevices(), loadTips()]);
    } catch (e) {
      err.textContent = e.message; err.hidden = false;
    } finally {
      btn.disabled = false; btn.textContent = 'Lưu';
    }
  });
}

function openDeviceDialog(d) {
  const dlg = $('#dev-dlg');
  dlg.dataset.deviceId = d.deviceId;
  $('#dev-dlg-t').textContent = d.isNamed ? `Sửa ${d.name}` : `Đặt tên cho thiết bị ${d.deviceId}`;
  $('#dev-name').value = d.isNamed ? d.name : '';
  $('#dev-cat').value = d.category || 'khac';
  $('#dev-room').value = d.room || '';
  $('#dev-watt').value = d.ratedWatt || '';
  $('#dev-name-err').hidden = true;
  dlg.showModal();
  $('#dev-name').focus();
}

// ── Hộp thoại cài đặt ───────────────────────────────────────────────────────

function wireSettings() {
  const dlg = $('#set-dlg');
  $('#settings-btn').addEventListener('click', async () => {
    try {
      const [{ setting, tariff }, { tariffs }] = await Promise.all([api.settings(), api.tariffs()]);
      $('#set-name').value = setting.display_name || '';
      $('#set-budget').value = setting.monthly_budget_vnd || '';
      $('#set-watt').value = setting.alert_power_watt || '';
      // Danh sách lấy từ bảng tariff; dòng đầu giữ nguyên "Mặc định"
      const sel = $('#set-tariff');
      sel.length = 1;
      for (const t of tariffs) {
        sel.append(el('option', { value: String(t.tariff_id),
          text: `${t.name} — hiệu lực từ ${String(t.effective_from).slice(0, 10)}` }));
      }
      sel.value = setting.tariff_id ? String(setting.tariff_id) : '';
      $('#tariff-note').textContent = tariff
        ? `Đang áp dụng biểu giá "${tariff.name}"`
          + (tariff.authority_ref ? ` (${tariff.authority_ref})` : '')
          + `, VAT ${tariff.vat_percent}%.`
        : '';
      dlg.showModal();
      $('#set-name').focus();
    } catch (err) { say(err.message); }
  });
  $('#set-cancel').addEventListener('click', () => dlg.close());
  $('#set-form').addEventListener('submit', async ev => {
    ev.preventDefault();
    const b = $('#set-budget').value, w = $('#set-watt').value;
    try {
      const t = $('#set-tariff').value;
      await api.saveSettings({
        displayName: $('#set-name').value.trim() || null,
        monthlyBudgetVnd: b === '' ? null : Number(b),
        alertPowerWatt: w === '' ? null : Number(w),
        // Luôn gửi lựa chọn hiện tại: thiếu trường này máy chủ coi là "mặc định"
        tariffId: t === '' ? null : Number(t),
      });
      dlg.close();
      say('Đã lưu cài đặt');
      // Ngưỡng và biểu giá đổi thì tiền, thiết bị, gợi ý lẫn cảnh báo đều đổi theo
      await Promise.all([loadBill(), loadDevices(), loadTips(), loadAlerts()]);
    } catch (err) { say(err.message); }
  });
}

// ── Mảnh dùng chung ─────────────────────────────────────────────────────────

function boneRows(n) {
  const frag = document.createDocumentFragment();
  for (let i = 0; i < n; i++) {
    frag.append(el('li', { style: 'padding:var(--s4) 0' }, [
      el('div', { class: 'bone', style: 'height:15px;width:62%' }),
    ]));
  }
  return frag;
}

function emptyBlock(title, body) {
  return el('div', { class: 'blank', role: 'status' }, [
    el('h3', { text: title }),
    el('p', { text: body }),
  ]);
}

function errorBlock(err, retry) {
  const msg = err instanceof ApiError || err instanceof Error ? err.message : 'Đã có lỗi xảy ra.';
  const node = el('div', { class: 'blank', role: 'alert' }, [
    el('h3', { text: 'Không tải được dữ liệu' }),
    el('p', { text: msg }),
  ]);
  if (retry) node.append(el('button', { class: 'btn', type: 'button', text: 'Thử lại', onClick: retry }));
  return node;
}

function showFatal(err) {
  const main = $('#main');
  main.textContent = '';
  main.append(errorBlock(err, () => location.reload()));
}

function debounce(fn, ms) {
  let t;
  return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); };
}
