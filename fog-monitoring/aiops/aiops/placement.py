"""
PLACEMENT VIEW — thành phần xử lý nào đang chạy ở đâu (biên / mây), theo thời gian thực.

Nguồn sự thật là GATEWAY, không phải controller: mỗi gateway xuất 4 gauge
fog_gateway_placement_* phản ánh núm nó ĐANG áp dụng. Quyết định của engine
hiện song song ("đề xuất"), nên lệch giữa đề xuất và thực tế (gateway chưa
nhận lệnh, bản image cũ, chế độ chỉ quan sát) nhìn thấy được ngay.

Gateway image cũ chưa có gauge placement → suy từ fog_gateway_adaptive_mode
theo bảng mặc định của AdaptiveFlushState (đánh dấu "suy từ mode").

Phục vụ tại engine: GET /placement (trang), GET /api/placement (JSON).
"""
import os
import time
from collections import Counter

# Mặc định theo mode — sao y AdaptiveFlushState.applyModeDefaults (Java)
MODE_DEFAULTS = {
    0: {"flush_mult": 1, "gzip_level": 6, "window_scope": 0, "drain_normal_only": 0},
    1: {"flush_mult": 2, "gzip_level": 9, "window_scope": 1, "drain_normal_only": 1},
    2: {"flush_mult": 4, "gzip_level": 9, "window_scope": 1, "drain_normal_only": 1},
}
MODE_NAMES = {0: "NORMAL", 1: "DEGRADED", 2: "CRITICAL"}

GW_QUERIES = {
    "up": 'up{tier="gateway"}',
    "mode": "fog_gateway_adaptive_mode",
    "flush_mult": "fog_gateway_placement_flush_mult",
    "gzip_level": "fog_gateway_placement_gzip_level",
    "window_scope": "fog_gateway_placement_window_scope",
    "drain_normal_only": "fog_gateway_placement_drain_normal_only",
    "flush_interval": "fog_gateway_flush_interval_effective_sec",
    "queue": "fog_gateway_store_queue_size",
    "ingest_rate": "rate(fog_gateway_tuples_processed_total[1m])",
    "publish_rate": "rate(fog_gateway_mqtt_published_total[2m])",
    "deferred_rate": "rate(fog_gateway_windows_deferred_total[2m])",
}
SCALAR_QUERIES = {
    "cloud_up": 'max(up{job="cloud-storm-exporter"})',
    "cloud_capacity": "max(bolts_process_latency)",
    "cloud_fail_rate": "sum(rate(topology_stats_failed[2m]))",
}


def _windows():
    wins = [int(w) for w in os.environ.get("GATEWAY_WINDOWS", "1,5,10,15,20,30").split(",") if w.strip()]
    cmin = int(os.environ.get("COARSE_MIN_WINDOW", "15"))
    return [w for w in wins if w < cmin], [w for w in wins if w >= cmin]


def collect_gateways(prom):
    """{gateway_id: {...}} — chỉ gateway có mặt trong lưới giám sát 15 phút qua."""
    seen = {s["metric"].get("gateway_id")
            for s in prom.vector('max_over_time(up{tier="gateway"}[15m]) == 1')}
    gws = {}
    for key, q in GW_QUERIES.items():
        for s in prom.vector(q):
            gid = s["metric"].get("gateway_id")
            if gid in seen:
                try:
                    gws.setdefault(gid, {})[key] = float(s["value"][1])
                except (TypeError, ValueError):
                    pass
    for gid, g in gws.items():
        mode = int(g.get("mode", 0))
        g["mode_name"] = MODE_NAMES.get(mode, "?")
        g["knobs_source"] = "gateway" if "window_scope" in g else "suy từ mode"
        for k, v in MODE_DEFAULTS.get(mode, MODE_DEFAULTS[0]).items():
            g.setdefault(k, v)
        for k in ("flush_mult", "gzip_level", "window_scope", "drain_normal_only"):
            g[k] = int(g[k])
    return gws


def _majority(gws, key):
    vals = [g[key] for g in gws.values() if g.get("up") == 1 and key in g]
    if not vals:
        return None, 0, 0
    v, n = Counter(vals).most_common(1)[0]
    return v, n, len(vals)


def components(gws, base_flush_sec=60):
    """Danh sách thành phần xử lý + nơi đang chạy. `where`: edge|cloud.
    `moved`=True khi thành phần đang ở vị trí KHÁC mặc định (AIOps dời biên↔mây);
    `tuned`=True khi vẫn ở chỗ cũ nhưng AIOps đổi tham số (gzip, nhịp gộp)."""
    fine, coarse = _windows()
    scope, n_scope, n_live = _majority(gws, "window_scope")
    drain, _, _ = _majority(gws, "drain_normal_only")
    gzip, _, _ = _majority(gws, "gzip_level")
    fmult, _, _ = _majority(gws, "flush_mult")
    queue = int(sum(g.get("queue", 0) for g in gws.values()))
    fleet = f"{n_scope}/{n_live} gateway" if n_live else "không có gateway sống"
    fine_s = "/".join(map(str, fine)) + " phút"
    coarse_s = "/".join(map(str, coarse)) + " phút"
    flush_sec = base_flush_sec * (fmult or 1)

    return [
        {"id": "ingest", "name": "Thu nhận bản tin thô", "impl": "Spout_rawData · MQTT local",
         "where": "edge", "detail": "bản tin thô không bao giờ rời biên"},
        {"id": "aggregate", "name": "Gộp cửa sổ (count, sum)", "impl": "Bolt_ingest",
         "where": "edge", "detail": f"mọi cửa sổ {'/'.join(map(str, fine + coarse))} phút tính tại biên"},
        {"id": "anomaly", "name": "Phát hiện bất thường + cảnh báo", "impl": "EWMA z-score · STUCK · SILENCE",
         "where": "edge", "detail": "Slack theo từng nhà, không cần mây"},
        {"id": "gzip", "name": "Nén lô gửi mây", "impl": "GZIP",
         "where": "edge", "tuned": gzip is not None and gzip > 6,
         "detail": f"mức {gzip if gzip is not None else '?'}"
                   + (" — đổi CPU biên lấy byte WAN" if gzip and gzip > 6 else "")},
        {"id": "fine_windows", "name": f"Phục vụ cửa sổ tinh {fine_s}", "impl": "AIOps núm windows",
         "where": "edge" if scope == 1 else "cloud", "moved": scope == 1,
         "detail": (f"GIỮ TẠI BIÊN ({fleet}) — đồng bộ lên mây sau sự cố, không mất"
                    if scope == 1 else "gửi trực tiếp lên mây mỗi lô")},
        {"id": "coarse_windows", "name": f"Phục vụ cửa sổ thô {coarse_s}", "impl": "Bolt_cloudMerge",
         "where": "cloud", "detail": "luôn gửi trực tiếp — đủ tươi cho chủ nhà"},
        {"id": "drain", "name": "Dữ liệu trong hàng đợi lưu tạm", "impl": "AIOps núm drain",
         "where": "edge" if drain == 1 else "cloud", "moved": drain == 1,
         "detail": (f"GIỮ {queue} lô tại biên cho tới khi hệ về NORMAL — không bơm vào WAN ốm"
                    if drain == 1 else f"xả lên mây ngay khi có WAN (đang chờ: {queue} lô)")},
        {"id": "merge", "name": "Gộp liên-gateway", "impl": "Bolt_cloudMerge",
         "where": "cloud", "tuned": (fmult or 1) > 1,
         "detail": f"mỗi {flush_sec} s" + (f" (giãn ×{fmult} để giảm tải mây)" if (fmult or 1) > 1 else "")},
        {"id": "store", "name": "Ghi CSDL lũy đẳng", "impl": "MySQL REPLACE INTO",
         "where": "cloud", "detail": "lô gửi lại không nhân đôi dữ liệu"},
        {"id": "web", "name": "Web chủ nhà + API", "impl": "home-web · iot-data-api",
         "where": "cloud", "detail": "đọc dữ liệu đã gộp"},
    ]


class PlacementView:
    """Ghép dữ liệu Prometheus + trạng thái engine thành JSON cho trang."""

    def __init__(self, prom, engine_state, cache_sec=2.0):
        self.prom = prom
        self.engine_state = engine_state     # dict do engine cập nhật mỗi vòng
        self.cache_sec = cache_sec
        self._cache = (0.0, None)

    def build(self):
        now = time.time()
        if self._cache[1] is not None and now - self._cache[0] < self.cache_sec:
            return self._cache[1]
        gws = collect_gateways(self.prom)
        rem = self.engine_state.get("remediation", {})
        for gid, g in gws.items():
            g["health"] = (rem.get(gid) or {}).get("state", "HEALTHY" if g.get("up") == 1 else "DOWN")
            g["diagnosis"] = (rem.get(gid) or {}).get("diagnosis", "")
        scal = {}
        for k, q in SCALAR_QUERIES.items():
            r = self.prom.vector(q)
            scal[k] = float(r[0]["value"][1]) if r else None
        wan = {
            "publish_rate": round(sum(g.get("publish_rate", 0) for g in gws.values()), 2),
            "deferred_rate": round(sum(g.get("deferred_rate", 0) for g in gws.values()), 3),
            "queue": int(sum(g.get("queue", 0) for g in gws.values())),
        }
        data = {
            "ts": int(now),
            "engine": {k: self.engine_state.get(k) for k in
                       ("mode", "actions", "reason", "placement_mode", "override", "policy")},
            "components": components(gws),
            "gateways": dict(sorted(gws.items())),
            "wan": wan,
            "cloud": scal,
            "events": list(self.engine_state.get("events", []))[-12:],
        }
        self._cache = (now, data)
        return data


PAGE = r"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Phân bố xử lý Fog–Cloud · AIOps</title>
<style>
:root{--bg:#0f1216;--panel:#171b21;--line:#2a313a;--text:#e6e9ee;--mute:#8b95a3;
--edge:#2f9e6e;--edge-bg:#12261d;--cloud:#3b82c4;--cloud-bg:#122235;--warn:#d6a02a;--crit:#e05252;--moved:#d6a02a}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);
font:14px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
header{display:flex;flex-wrap:wrap;gap:12px 24px;align-items:center;padding:14px 22px;border-bottom:1px solid var(--line)}
h1{font-size:17px;margin:0;font-weight:600}
.pill{padding:3px 10px;border-radius:999px;font-weight:600;font-size:12px;letter-spacing:.3px}
.m-NORMAL{background:#173a2a;color:#6fe0a8}.m-DEGRADED{background:#3d3214;color:#f3c75b}.m-CRITICAL{background:#401a1a;color:#ff8c8c}
.meta{color:var(--mute);font-size:13px}.meta b{color:var(--text);font-weight:600}
main{padding:18px 22px;display:grid;gap:18px}
.stage{display:grid;grid-template-columns:1fr 210px 1fr;gap:0;align-items:stretch}
.col{border-radius:12px;padding:14px;min-height:300px}
.col.edge{background:var(--edge-bg);border:1px solid #1f4a36}.col.cloud{background:var(--cloud-bg);border:1px solid #1e3d5e}
.col h2{margin:0 0 4px;font-size:13px;text-transform:uppercase;letter-spacing:.8px}
.col.edge h2{color:#6fe0a8}.col.cloud h2{color:#7fb6ea}
.col .sub{color:var(--mute);font-size:12px;margin-bottom:12px}
.comp{background:var(--panel);border:1px solid var(--line);border-radius:9px;padding:9px 11px;margin-bottom:8px;
transition:border-color .4s,box-shadow .4s}
.comp .n{font-weight:600}.comp .i{color:var(--mute);font-size:11.5px;font-family:ui-monospace,Menlo,monospace}
.comp .d{font-size:12.5px;color:#c3cad4;margin-top:2px}
.comp.moved{border-color:var(--moved);box-shadow:0 0 0 1px var(--moved) inset}
.comp.moved .n::after{content:"  ↔ AIOps dời về đây";color:var(--moved);font-size:11px;font-weight:600}
.comp.tuned{border-color:#5b6b80;border-style:dashed}
.comp.tuned .n::after{content:"  ⚙ AIOps chỉnh tham số";color:#9fb3cc;font-size:11px;font-weight:600}
.wan{display:flex;flex-direction:column;justify-content:center;align-items:center;gap:10px;padding:0 10px;text-align:center}
.pipe{width:100%;height:10px;border-radius:5px;background:#222a33;position:relative;overflow:hidden}
.pipe i{position:absolute;inset:0;background:repeating-linear-gradient(90deg,transparent 0 14px,#5aa6e8 14px 24px);
animation:flow 1.1s linear infinite}.pipe.dead i{background:#4a2a2a;animation:none}
.pipe.slow i{animation-duration:3.5s}
@keyframes flow{from{transform:translateX(-24px)}to{transform:translateX(0)}}
.wan .k{font-size:22px;font-weight:700}.wan .l{color:var(--mute);font-size:12px}
.grid8{display:grid;grid-template-columns:repeat(auto-fill,minmax(170px,1fr));gap:10px}
.gw{background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.gw .top{display:flex;justify-content:space-between;align-items:center}
.gw .id{font-weight:700;font-family:ui-monospace,Menlo,monospace}
.st{font-size:11px;font-weight:700;padding:2px 7px;border-radius:6px}
.st-HEALTHY{background:#173a2a;color:#6fe0a8}.st-SUSPECT{background:#3d3214;color:#f3c75b}
.st-REMEDIATING{background:#13304a;color:#8cc8ff}.st-ESCALATED,.st-DOWN{background:#401a1a;color:#ff8c8c}
.st-MAINTENANCE{background:#2a2a35;color:#b8b8d0}
.gw .k{font-size:12px;color:#c3cad4;margin-top:6px;display:grid;grid-template-columns:auto 1fr;gap:1px 8px}
.gw .k span:nth-child(odd){color:var(--mute)}
.gw .dg{font-size:11.5px;color:#f3c75b;margin-top:6px}
.gw.REMEDIATING{border-color:#3b82c4}.gw.ESCALATED,.gw.DOWN{border-color:var(--crit)}.gw.SUSPECT{border-color:var(--warn)}
section h3{margin:0 0 10px;font-size:13px;text-transform:uppercase;letter-spacing:.8px;color:var(--mute)}
.ev{font-size:12.5px;font-family:ui-monospace,Menlo,monospace;color:#c3cad4;max-height:220px;overflow:auto;
background:var(--panel);border:1px solid var(--line);border-radius:10px;padding:10px 12px}
.ev div{padding:2px 0;border-bottom:1px dashed #222a33}.ev .t{color:var(--mute)}
.ctl{display:flex;gap:10px;flex-wrap:wrap;color:var(--mute);font-size:12px}
.ctl span{background:var(--panel);border:1px solid var(--line);border-radius:7px;padding:4px 9px}
.reason{color:#c3cad4;font-size:12.5px;max-width:900px}
@media (max-width:900px){.stage{grid-template-columns:1fr}.wan{padding:12px 0}}
</style></head><body>
<header>
  <h1>Phân bố thành phần xử lý · Fog ↔ Cloud</h1>
  <span id="mode" class="pill">…</span>
  <span class="meta">Chế độ điều khiển: <b id="pmode">…</b></span>
  <span class="meta">Chính sách: <b id="policy">…</b></span>
  <span class="meta" id="upd"></span>
</header>
<main>
  <div class="reason" id="reason"></div>
  <div class="stage">
    <div class="col edge"><h2>Biên · gateway (Pi 3)</h2><div class="sub" id="edgesub"></div><div id="edge"></div></div>
    <div class="wan">
      <div class="l">WAN · MQTT lên mây</div>
      <div class="pipe" id="pipe"><i></i></div>
      <div><div class="k" id="pub">–</div><div class="l">lô/s gửi lên mây</div></div>
      <div><div class="k" id="queue">–</div><div class="l">lô đang giữ tại biên</div></div>
      <div><div class="k" id="def">–</div><div class="l">cửa sổ tinh/phút bị hoãn</div></div>
    </div>
    <div class="col cloud"><h2>Đám mây · EC2</h2><div class="sub" id="cloudsub"></div><div id="cloud"></div></div>
  </div>
  <section><h3>Từng gateway — trạng thái sống/chết và núm đang áp dụng</h3><div class="grid8" id="gws"></div></section>
  <section><h3>Mặt phẳng điều khiển (tại site biên)</h3>
    <div class="ctl"><span>Prometheus · thu số đo 5 s</span><span>AIOps engine · MAPE-K</span>
    <span>Alertmanager · lưới an toàn khi engine chết</span><span>RCA agent → LLM API trên mây (chỉ đọc)</span></div></section>
  <section><h3>Nhật ký AIOps gần nhất</h3><div class="ev" id="events"></div></section>
</main>
<script>
const $=id=>document.getElementById(id);
const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const fmt=(v,d=1)=>v==null?"–":Number(v).toFixed(d);
function comp(c){return `<div class="comp ${c.moved?"moved":c.tuned?"tuned":""}"><div class="n">${esc(c.name)}</div>
<div class="i">${esc(c.impl)}</div><div class="d">${esc(c.detail)}</div></div>`}
function gw(id,g){const h=g.health||"HEALTHY";
return `<div class="gw ${h}"><div class="top"><span class="id">${esc(id)}</span><span class="st st-${h}">${h}</span></div>
<div class="k"><span>mode</span><span>${esc(g.mode_name)}</span>
<span>cửa sổ tinh</span><span>${g.window_scope?"giữ tại biên":"lên mây"}</span>
<span>xả hàng đợi</span><span>${g.drain_normal_only?"giữ đến NORMAL":"ngay"}</span>
<span>gửi lô</span><span>${fmt(g.flush_interval,0)} s · gzip ${g.gzip_level}</span>
<span>hàng đợi</span><span>${fmt(g.queue,0)} lô</span></div>
${g.diagnosis?`<div class="dg">${esc(g.diagnosis)}</div>`:""}</div>`}
function ev(e){const t=new Date(e.ts*1000).toLocaleTimeString("vi-VN");
return `<div><span class="t">${t}</span> ${esc(e.event)} ${esc(e.gateway_id||"")} ${esc(e.action||"")} ${esc(e.text||e.diagnosis||"")}</div>`}
async function tick(){
  try{
    const d=await (await fetch("api/placement",{cache:"no-store"})).json();
    const m=d.engine.mode||"NORMAL"; $("mode").className="pill m-"+m; $("mode").textContent=m;
    const pm={auto:"tự động (engine điều khiển)",observe:"chỉ quan sát (engine đề xuất, không gửi lệnh)"}[d.engine.placement_mode]||d.engine.placement_mode;
    $("pmode").textContent=d.engine.override?("NGƯỜI VẬN HÀNH GHI ĐÈ → "+d.engine.override):pm;
    $("policy").textContent=d.engine.policy||"–";
    $("reason").textContent="Lý do quyết định: "+(d.engine.reason||"–");
    $("edge").innerHTML=d.components.filter(c=>c.where==="edge").map(comp).join("");
    $("cloud").innerHTML=d.components.filter(c=>c.where==="cloud").map(comp).join("");
    const ids=Object.keys(d.gateways), live=ids.filter(i=>d.gateways[i].up==1).length;
    $("edgesub").textContent=`${live}/${ids.length} gateway đang phục vụ`;
    const cu=d.cloud.cloud_up; $("cloudsub").textContent=cu==1?`exporter sống · capacity ${fmt(d.cloud.cloud_capacity,2)} · fail ${fmt(d.cloud.cloud_fail_rate,1)}/s`:"MẤT TÍN HIỆU ĐÁM MÂY";
    $("pub").textContent=fmt(d.wan.publish_rate,2); $("queue").textContent=d.wan.queue;
    $("def").textContent=fmt(d.wan.deferred_rate*60,1);
    $("pipe").className="pipe "+(cu!=1||d.wan.publish_rate<0.01?"dead":(d.wan.queue>0?"slow":""));
    $("gws").innerHTML=ids.map(i=>gw(i,d.gateways[i])).join("")||'<span class="meta">Chưa có gateway nào trong lưới giám sát</span>';
    $("events").innerHTML=d.events.slice().reverse().map(ev).join("")||'<span class="t">chưa có sự kiện</span>';
    $("upd").textContent="cập nhật "+new Date(d.ts*1000).toLocaleTimeString("vi-VN");
  }catch(e){$("upd").textContent="mất kết nối engine: "+e}
}
tick(); setInterval(tick,3000);
</script></body></html>
"""
