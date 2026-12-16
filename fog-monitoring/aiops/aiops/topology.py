"""
TOPOLOGY VIEW — luồng xử lý Fog–Cloud thời gian thực, theo kiểu Storm UI.

Một bản tin đi qua hệ thế nào, bị loại / gộp / nén / hoãn ở đâu, và mỗi thành
phần đang chạy ở biên hay ở mây:

  BIÊN   thiết bị ─▶ spout-rawdata ─▶ bolt-ingest ─▶ GZIP ─▶ MQTT publish ─╮
                     │ loại bản tin     │ gộp (count,sum),   │               │ WAN
                     ▼ không phải W     ▼ bản tin thô dừng   ╰▶ hàng đợi     │
                                          tại biên; phát       lưu tạm ─────┤
                                          hiện bất thường                    │
  MÂY    cloud-mqtt ─▶ spout-aggregated ─▶ bolt-cloud-merge ─▶ MySQL ─▶ Web ◀╯

Số liệu biên: counter Prometheus của từng gateway (cả đội hoặc một gateway).
Số liệu mây: REST API của Storm UI (cùng số người dùng thấy trên Storm UI,
cửa sổ 10 phút). Núm phân bố đang áp dụng tô lên chính các cạnh của đồ thị:
COARSE ⇒ cạnh "cửa sổ tinh → hàng đợi" sáng; drain=normal_only ⇒ cạnh xả bị chặn.

GET /topology (trang), GET /api/topology?gw=all|gw-01 (JSON).
"""
import json
import os
import time
import urllib.request

from .placement import MODE_DEFAULTS, MODE_NAMES

RATE = "[2m]"
SLOW = "[5m]"   # bộ đếm tăng theo nhịp flush (60–240 s): cần cửa sổ dài hơn

# tên → biểu thức theo từng gateway (sum by gateway_id)
GW_SERIES = {
    "up": 'up{tier="gateway"}',
    "raw_in": f"rate(fog_gateway_raw_messages_in_total{RATE})",
    "shard_drop": f"rate(fog_gateway_shard_dropped_total{RATE})",
    "own_in": f"rate(fog_gateway_own_messages_total{RATE})",
    "own_bytes": f"rate(fog_gateway_own_bytes_total{RATE})",
    "prop_drop": f"rate(fog_gateway_property_dropped_total{RATE})",
    "accepted": f"rate(fog_gateway_tuples_processed_total{RATE})",
    "records_out": f"rate(fog_gateway_records_sent_total{SLOW})",
    "json_bytes": f"rate(fog_gateway_payload_json_bytes_total{SLOW})",
    "gzip_bytes": f"rate(fog_gateway_payload_gzip_bytes_total{SLOW})",
    "batches": f"rate(fog_gateway_mqtt_published_total{SLOW})",
    "enqueued": f"rate(fog_gateway_queue_enqueued_total{SLOW})",
    "deferred": f"rate(fog_gateway_windows_deferred_total{SLOW})",
    "drained": f"rate(fog_gateway_queue_drained_total{SLOW})",
    "queue": "fog_gateway_store_queue_size",
    "alerts": f"rate(fog_gateway_alerts_fired_total{SLOW})",
    "flushes": f"rate(fog_gateway_flush_total{SLOW})",
    "capacity": "fog_gateway_bolt_capacity",
    "exec_ms": "fog_gateway_bolt_execute_latency_ms",
    "flush_ms": "fog_gateway_flush_latency_ms",
    "mode": "fog_gateway_adaptive_mode",
    "flush_interval": "fog_gateway_flush_interval_effective_sec",
    "flush_mult": "fog_gateway_placement_flush_mult",
    "gzip_level": "fog_gateway_placement_gzip_level",
    "window_scope": "fog_gateway_placement_window_scope",
    "drain_normal_only": "fog_gateway_placement_drain_normal_only",
}
SUMMED = ("raw_in", "shard_drop", "own_in", "own_bytes", "prop_drop", "accepted", "records_out", "json_bytes", "gzip_bytes",
          "batches", "enqueued", "deferred", "drained", "queue", "alerts", "flushes")
KNOBS = ("flush_mult", "gzip_level", "window_scope", "drain_normal_only")


def collect_edge(prom):
    seen = {s["metric"].get("gateway_id")
            for s in prom.vector('max_over_time(up{tier="gateway"}[15m]) == 1')}
    gws = {g: {} for g in seen if g}
    for key, q in GW_SERIES.items():
        for s in prom.vector(q):
            gid = s["metric"].get("gateway_id")
            if gid in gws:
                try:
                    gws[gid][key] = float(s["value"][1])
                except (TypeError, ValueError):
                    pass
    for g in gws.values():
        mode = int(g.get("mode", 0))
        g["mode_name"] = MODE_NAMES.get(mode, "?")
        for k, v in MODE_DEFAULTS.get(mode, MODE_DEFAULTS[0]).items():
            g.setdefault(k, v)
        for k in KNOBS:
            g[k] = int(g[k])
    return gws


def aggregate(gws, which="all"):
    """Một gateway, hoặc cả đội: cộng các tốc độ, trung bình/max các chỉ số còn lại."""
    if which != "all":
        g = dict(gws.get(which, {}))
        g["live"], g["total"] = int(g.get("up", 0)), 1
        return g
    live = [g for g in gws.values() if g.get("up") == 1]
    out = {k: sum(g.get(k, 0.0) for g in gws.values()) for k in SUMMED}
    out["live"], out["total"] = len(live), len(gws)
    out["capacity"] = max((g.get("capacity", 0) for g in live), default=0)
    out["exec_ms"] = (sum(g.get("exec_ms", 0) for g in live) / len(live)) if live else 0
    out["flush_ms"] = max((g.get("flush_ms", 0) for g in live), default=0)
    out["flush_interval"] = max((g.get("flush_interval", 0) for g in live), default=0)
    for k in KNOBS + ("mode",):
        vals = [g[k] for g in live if k in g]
        out[k] = max(set(vals), key=vals.count) if vals else 0
    out["mode_name"] = MODE_NAMES.get(int(out["mode"]), "?")
    return out


class StormUI:
    """Đọc REST API Storm UI của cloud (cache vì đi qua WAN)."""

    def __init__(self, base_url, cache_sec=10, timeout=6):
        self.base = base_url.rstrip("/") if base_url else None
        self.cache_sec, self.timeout = cache_sec, timeout
        self._cache = (0.0, None)

    def _get(self, path):
        with urllib.request.urlopen(self.base + path, timeout=self.timeout) as r:
            return json.load(r)

    def topology(self, name="fog-cloud"):
        now = time.time()
        if self._cache[1] is not None and now - self._cache[0] < self.cache_sec:
            return self._cache[1]
        out = {"reachable": False}
        if self.base:
            try:
                summ = self._get("/api/v1/topology/summary")
                topo = next((t for t in summ.get("topologies", []) if t.get("name") == name), None)
                out = {"reachable": True, "found": topo is not None}
                if topo:
                    d = self._get(f"/api/v1/topology/{topo['id']}?window=600")
                    out.update({
                        "id": topo["id"], "name": d.get("name"), "status": d.get("status"),
                        "uptime": d.get("uptime"), "workers": d.get("workersTotal"),
                        "executors": d.get("executorsTotal"), "tasks": d.get("tasksTotal"),
                        "spouts": [{k: s.get(k) for k in ("spoutId", "executors", "tasks", "emitted",
                                                           "transferred", "completeLatency", "acked", "failed")}
                                   for s in d.get("spouts", [])],
                        "bolts": [{k: b.get(k) for k in ("boltId", "executors", "tasks", "emitted", "executed",
                                                          "executeLatency", "processLatency", "capacity",
                                                          "acked", "failed")}
                                  for b in d.get("bolts", [])],
                        "window": "10 phút",
                    })
            except Exception as e:
                out = {"reachable": False, "error": str(e)[:160]}
        self._cache = (now, out)
        return out


class TopologyView:

    def __init__(self, prom, engine_state, storm_ui=None, cache_sec=2.0):
        self.prom = prom
        self.engine_state = engine_state
        self.storm = storm_ui or StormUI(os.environ.get("STORM_UI_URL") or (
            f"http://{os.environ['CLOUD_MQTT_HOST']}:8080" if os.environ.get("CLOUD_MQTT_HOST") else None))
        self.cache_sec = cache_sec
        self._cache = {}

    def build(self, which="all"):
        now = time.time()
        hit = self._cache.get(which)
        if hit and now - hit[0] < self.cache_sec:
            return hit[1]
        gws = collect_edge(self.prom)
        rem = self.engine_state.get("remediation", {})
        fleet = {}
        for gid, g in sorted(gws.items()):
            r = rem.get(gid) or {}
            fleet[gid] = {"up": g.get("up", 0), "health": r.get("state", "HEALTHY" if g.get("up") == 1 else "DOWN"),
                          "diagnosis": r.get("diagnosis", ""), "mode": g.get("mode_name"),
                          "raw_in": g.get("own_in", 0), "queue": g.get("queue", 0)}
        cloud_up = self.prom.vector('max(up{job="cloud-storm-exporter"})')
        data = {
            "ts": int(now), "selected": which if which in gws else "all",
            "edge": aggregate(gws, which if which in gws else "all"),
            "fleet": fleet,
            "cloud": self.storm.topology(),
            "cloud_exporter_up": float(cloud_up[0]["value"][1]) if cloud_up else 0,
            "engine": {k: self.engine_state.get(k) for k in
                       ("mode", "actions", "reason", "placement_mode", "override", "policy")},
            "events": list(self.engine_state.get("events", []))[-14:],
        }
        self._cache[which] = (now, data)
        return data


PAGE = r"""<!DOCTYPE html>
<html lang="vi"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>Fog–Cloud Topology · AIOps</title>
<style>
:root{--bg:#0d1014;--panel:#151a20;--panel2:#1b2129;--line:#29313b;--text:#e4e8ee;--mute:#8692a2;
--edge:#3fb47c;--cloud:#4a90d9;--flow:#6db3f2;--warn:#e0a82e;--crit:#e5534b;--drop:#9b6b6b}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--text);font:13px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace}
header{display:flex;align-items:center;gap:18px;flex-wrap:wrap;padding:10px 18px;background:#11161c;border-bottom:1px solid var(--line)}
header h1{font-size:15px;margin:0;font-weight:650;letter-spacing:.2px}
.pill{padding:2px 9px;border-radius:5px;font-weight:700;font-size:11.5px}
.m-NORMAL{background:#163a28;color:#6fe0a8}.m-DEGRADED{background:#3d3214;color:#f3c75b}.m-CRITICAL{background:#421b1b;color:#ff8c8c}
.hm{color:var(--mute)}.hm b{color:var(--text);font-weight:600}
select{background:var(--panel2);color:var(--text);border:1px solid var(--line);border-radius:6px;padding:4px 8px;font:inherit}
main{padding:14px 18px;display:grid;gap:14px}
.kpis{display:grid;grid-template-columns:repeat(6,1fr);gap:10px}
.kpi{background:var(--panel);border:1px solid var(--line);border-radius:8px;padding:9px 12px}
.kpi .v{font-size:20px;font-weight:700}.kpi .l{color:var(--mute);font-size:11.5px}
.kpi .s{color:var(--mute);font-size:11.5px;margin-top:1px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:10px}
.card h2{margin:0;padding:9px 14px;font-size:12px;letter-spacing:.7px;text-transform:uppercase;color:var(--mute);border-bottom:1px solid var(--line);display:flex;justify-content:space-between}
svg text{font-family:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.flow{stroke-dasharray:6 7;animation:dash linear infinite}
@keyframes dash{to{stroke-dashoffset:-26}}
.fleet{display:flex;gap:6px;flex-wrap:wrap;padding:10px 14px}
.chip{border:1px solid var(--line);border-radius:6px;padding:5px 9px;background:var(--panel2);cursor:pointer;min-width:118px}
.chip .t{display:flex;justify-content:space-between;gap:8px;font-weight:700}
.chip .d{color:var(--mute);font-size:11px}
.chip.sel{outline:2px solid var(--flow)}
.st{font-size:10px;font-weight:800;padding:1px 5px;border-radius:4px}
.st-HEALTHY{background:#163a28;color:#6fe0a8}.st-SUSPECT{background:#3d3214;color:#f3c75b}.st-REMEDIATING{background:#13304a;color:#8cc8ff}
.st-ESCALATED,.st-DOWN{background:#421b1b;color:#ff8c8c}.st-MAINTENANCE{background:#2a2a35;color:#b8b8d0}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:14px}
table{width:100%;border-collapse:collapse;font-size:12.5px}
th{background:#1d3550;color:#cfe3f7;text-align:right;font-weight:600;padding:6px 9px;white-space:nowrap}
th:first-child,td:first-child{text-align:left}
td{padding:6px 9px;border-top:1px solid var(--line);text-align:right;white-space:nowrap}
tr.edge th{background:#1c3b2c;color:#cdeedd}
.sub{padding:8px 14px;color:var(--mute);font-size:12px;border-top:1px solid var(--line)}
.ev{max-height:230px;overflow:auto;padding:6px 14px;font-size:12px}
.ev div{padding:3px 0;border-bottom:1px dashed #222a33}.ev .t{color:var(--mute)}
.ev .k-DOWN,.ev .k-ESCALATE{color:#ff8c8c}.ev .k-RECOVER,.ev .k-SELF_HEALED{color:#6fe0a8}.ev .k-ACT{color:#8cc8ff}.ev .k-OVERRIDE,.ev .k-MODE{color:#f3c75b}
@media(max-width:1100px){.kpis{grid-template-columns:repeat(3,1fr)}.grid2{grid-template-columns:1fr}}
</style></head><body>
<header>
  <h1>Fog–Cloud Topology</h1>
  <span id="mode" class="pill">…</span>
  <span class="hm">Điều khiển: <b id="pmode">…</b></span>
  <span class="hm">Xem: <select id="sel"><option value="all">Cả đội gateway</option></select></span>
  <span class="hm" id="upd" style="margin-left:auto"></span>
</header>
<main>
  <div class="kpis" id="kpis"></div>
  <div class="card"><h2><span>Luồng xử lý — dữ liệu chạy qua từng thành phần</span><span id="reason" style="text-transform:none;letter-spacing:0"></span></h2>
    <svg id="topo" viewBox="0 0 1400 470" width="100%"></svg></div>
  <div class="card"><h2><span>Gateway — trạng thái sống/chết (AIOps theo dõi từng gateway)</span><span>bấm để xem riêng</span></h2><div class="fleet" id="fleet"></div></div>
  <div class="grid2">
    <div class="card"><h2><span id="edgeTitle">Topology biên</span><span>Storm LocalCluster</span></h2><table id="edgeT"></table>
      <div class="sub" id="edgeSub"></div></div>
    <div class="card"><h2><span id="cloudTitle">Topology mây · fog-cloud</span><span id="cloudWin"></span></h2><table id="cloudT"></table>
      <div class="sub" id="cloudSub"></div></div>
  </div>
  <div class="card"><h2><span>Nhật ký AIOps</span><span>phát hiện · khắc phục · đổi chế độ</span></h2><div class="ev mono" id="events"></div></div>
</main>
<script>
const $=id=>document.getElementById(id), esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const n=(v,d=1)=>v==null||isNaN(v)?"–":Number(v).toLocaleString("vi-VN",{maximumFractionDigits:d,minimumFractionDigits:0});
const kb=b=>b>=1048576?n(b/1048576,2)+" MB":b>=1024?n(b/1024,1)+" KB":n(b,0)+" B";
let SEL=new URLSearchParams(location.search).get("gw")||"all";

// ── đồ thị: node = hộp thành phần, link = cạnh có dòng chảy ──────────────
function box(x,y,w,h,title,impl,lines,opt={}){
  const c=opt.color||"#2a3440", f=opt.fill||"#18202a";
  let s=`<g><rect x="${x}" y="${y}" width="${w}" height="${h}" rx="8" fill="${f}" stroke="${c}" stroke-width="${opt.bold?2.2:1.3}" ${opt.dash?'stroke-dasharray="5 4"':""}/>`;
  s+=`<text x="${x+10}" y="${y+18}" fill="#e8edf3" font-size="13" font-weight="700">${esc(title)}</text>`;
  if(impl)s+=`<text x="${x+10}" y="${y+33}" fill="#7d8a9b" font-size="10.5" class="mono">${esc(impl)}</text>`;
  lines.forEach((l,i)=>{s+=`<text x="${x+10}" y="${y+(impl?51:38)+i*15}" fill="${l[1]||"#c3ccd8"}" font-size="11.5">${esc(l[0]??l)}</text>`});
  if(opt.badge)s+=`<rect x="${x+w-opt.badge.length*6.4-16}" y="${y+7}" width="${opt.badge.length*6.4+10}" height="16" rx="4" fill="${opt.badgeBg||"#3d3214"}"/><text x="${x+w-opt.badge.length*6.4-11}" y="${y+19}" fill="${opt.badgeFg||"#f3c75b"}" font-size="10" font-weight="800">${esc(opt.badge)}</text>`;
  return s+"</g>";
}
function link(pts,rate,label,opt={}){
  const d="M"+pts.map(p=>p.join(",")).join(" L");
  const on=rate>0, col=opt.color||(on?"#6db3f2":"#3a434e"), w=opt.w||(on?2.4:1.4);
  const dur=on?Math.max(.35,Math.min(3,1.6/Math.log10(10+rate))):0;
  let s=`<path d="${d}" fill="none" stroke="${col}" stroke-width="${w}" ${opt.blocked?'stroke-dasharray="3 5"':""} class="${on&&!opt.blocked?"flow":""}" style="animation-duration:${dur}s" marker-end="url(#ar${opt.blocked?"x":on?"":"o"})"/>`;
  if(label){const m=opt.at||pts[Math.floor(pts.length/2)-(pts.length%2?0:1)];
    s+=`<text x="${m[0]+(opt.dx||0)}" y="${m[1]+(opt.dy??-7)}" fill="${opt.lc||(on?"#a9cdf0":"#6c7785")}" font-size="11" text-anchor="${opt.anchor||"middle"}">${esc(label)}</text>`}
  return s;
}
function draw(d){
  const e=d.edge, c=d.cloud, coarse=e.window_scope==1, hold=e.drain_normal_only==1;
  const pct=(a,b)=>b>0?Math.max(0,100*(1-a/b)):null;
  const filtered=e.prop_drop||0, shard=e.shard_drop||0;
  const gz=pct(e.gzip_bytes,e.json_bytes), wanCut=pct(e.gzip_bytes,e.own_bytes);
  const sp=k=>(c.spouts||[]).find(s=>s.spoutId===k)||{}, bo=k=>(c.bolts||[]).find(b=>b.boltId===k)||{};
  const ag=sp("spout-aggregated"), tr=sp("spout-trigger"), mg=bo("bolt-cloud-merge");
  const cloudOk=c.reachable&&c.found&&c.status==="ACTIVE", edgeOk=e.live>0;
  let s=`<defs>${["","o","x"].map(k=>`<marker id="ar${k}" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="${k==="o"?"#3a434e":k==="x"?"#e0a82e":"#6db3f2"}"/></marker>`).join("")}</defs>`;
  // vùng
  s+=`<rect x="6" y="6" width="742" height="458" rx="12" fill="#0f1a14" stroke="#1f4a36"/><text x="20" y="28" fill="#6fe0a8" font-size="12" font-weight="800" letter-spacing="1">BIÊN · ${e.total>1?e.live+"/"+e.total+" GATEWAY":esc(d.selected).toUpperCase()} · Pi 3 / Storm LocalCluster</text>`;
  s+=`<rect x="852" y="6" width="542" height="458" rx="12" fill="#0f1622" stroke="#1e3d5e"/><text x="866" y="28" fill="#7fb6ea" font-size="12" font-weight="800" letter-spacing="1">ĐÁM MÂY · EC2 · Storm ${esc(c.name||"fog-cloud")} ${cloudOk?"· "+esc(c.uptime):""}</text>`;
  s+=`<text x="800" y="130" fill="#8692a2" font-size="12" text-anchor="middle" font-weight="800" letter-spacing="1">WAN</text><text x="800" y="145" fill="#6c7785" font-size="10.5" text-anchor="middle">MQTT QoS1</text>`;
  // node biên
  s+=box(20,170,120,92,"Thiết bị","ổ cắm · MQTT local",[[n(e.own_in,0)+" bản tin/s"],[kb(e.own_bytes)+"/s"]]);
  s+=box(175,170,150,92,"spout-rawdata","Spout_rawData",[["nhận "+n(e.own_in,0)+"/s của nhà mình"],["phát "+n(e.accepted,0)+" tuple/s"]],{color:edgeOk?"#2f6b4f":"#6b2f2f",bold:true});
  if(shard>0)s+=`<text x="250" y="146" fill="#6c7785" font-size="10.5" text-anchor="middle">+ bỏ ${n(shard,0)}/s của nhà gateway khác</text><text x="250" y="160" fill="#56606c" font-size="10" text-anchor="middle">(giả lập: 8 gateway chung 1 broker)</text>`;
  s+=box(360,150,175,132,"bolt-ingest","Bolt_ingest · gộp (count,sum)",[["thực thi "+n(e.accepted,0)+" tuple/s"],["ra "+n((e.records_out||0)*60,0)+" bản ghi/phút"],["capacity "+n(e.capacity,3)+" · "+n(e.exec_ms,3)+" ms"],["bản tin thô dừng tại đây",'#6fe0a8']],{color:edgeOk?"#2f6b4f":"#6b2f2f",bold:true});
  s+=box(360,46,175,70,"Phát hiện bất thường","EWMA · STUCK · SILENCE",[[n((e.alerts||0)*3600,0)+" cảnh báo/giờ → Slack nhà"]]);
  s+=box(570,150,160,92,"GZIP mức "+e.gzip_level,"nén lô gửi mây",[[kb(e.json_bytes*60)+" → "+kb(e.gzip_bytes*60)+"/ph"],["giảm "+(gz==null?"–":n(gz,0)+"%")]],{badge:e.gzip_level>6?"AIOps chỉnh":"",badgeBg:"#13304a",badgeFg:"#8cc8ff"});
  s+=box(570,318,160,104,"Hàng đợi lưu tạm","đĩa · store-and-forward",[[n(e.queue,0)+" lô đang giữ",e.queue>0?"#f3c75b":null],[(hold?"giữ tới khi NORMAL":"xả ngay khi có WAN"),hold?"#f3c75b":null],["hoãn "+n((e.deferred||0)*60,1)+" cửa sổ tinh/ph"]],{color:coarse||hold||e.queue>0?"#e0a82e":"#2a3440",badge:coarse?"AIOps dời về biên":""});
  // node mây
  s+=box(866,170,130,92,"cloud-mqtt","Mosquitto",[[n(e.batches*60,1)+" lô/phút vào"],[kb(e.gzip_bytes*60)+"/phút"]],{color:d.cloud_exporter_up?"#2b4e75":"#6b2f2f"});
  s+=box(1026,170,150,92,"spout-aggregated","Spout_aggregated",[["phát "+n(ag.emitted,0)],["ack "+n(ag.acked,0)+" · fail "+n(ag.failed,0),ag.failed>0?"#ff8c8c":null]],{color:cloudOk?"#2b4e75":"#6b2f2f",bold:true});
  s+=box(1026,330,150,70,"spout-trigger","Spout_trigger · nhịp gộp",[["phát "+n(tr.emitted,0)+" tick"]]);
  s+=box(1206,150,175,112,"bolt-cloud-merge","Bolt_cloudMerge",[["thực thi "+n(mg.executed,0)],["capacity "+(mg.capacity??"–")+" · "+(mg.executeLatency??"–")+" ms"],["gộp mỗi "+n(e.flush_interval,0)+" s"]],{color:cloudOk?"#2b4e75":"#6b2f2f",bold:true,badge:e.flush_mult>1?"AIOps giãn ×"+e.flush_mult:"",badgeBg:"#13304a",badgeFg:"#8cc8ff"});
  s+=box(1206,300,175,56,"MySQL","REPLACE INTO lũy đẳng",[["ack "+n(mg.acked,0)+" lô (10 phút)"]]);
  s+=box(1206,380,175,56,"Web chủ nhà + API","home-web · iot-data-api",[["đọc dữ liệu đã gộp"]]);
  // cạnh
  s+=link([[140,216],[175,216]],e.raw_in,"",{});
  s+=link([[250,262],[250,330]],filtered,"",{color:filtered>0?"#9b6b6b":null});
  s+=`<text x="250" y="348" fill="#c79a9a" font-size="11" text-anchor="middle">⨯ bỏ ${n(filtered,0)}/s số đo tích luỹ kWh</text><text x="250" y="363" fill="#8a6f6f" font-size="10.5" text-anchor="middle">(property≠1, chỉ gộp công suất W)</text>`;
  s+=link([[325,216],[360,216]],e.accepted,"",{});
  s+=link([[447,150],[447,116]],e.alerts,"",{});
  s+=link([[535,200],[570,200]],e.records_out,"",{});
  s+=link([[535,250],[552,250],[552,370],[570,370]],coarse?Math.max(e.deferred,1e-3):0,coarse?"cửa sổ tinh 1/5/10' → hoãn":"",{color:coarse?"#e0a82e":null,at:[552,300],anchor:"end",dx:-6,lc:"#f3c75b"});
  s+=link([[730,196],[866,196]],e.batches,n(e.batches*60,1)+" lô/ph · "+kb(e.gzip_bytes*60)+"/ph",{at:[798,196],dy:-10});
  s+=link([[730,370],[800,370],[800,236],[866,236]],hold?0:e.drained,hold?"xả bị giữ (AIOps)":(e.drained>0?"xả "+n(e.drained*60,1)+" lô/ph":""),{blocked:hold&&e.queue>0,color:hold?"#e0a82e":null,at:[800,300],dx:8,anchor:"start",lc:hold?"#f3c75b":null});
  s+=link([[996,216],[1026,216]],e.batches,"",{});
  s+=link([[1176,216],[1206,216]],ag.emitted||0,"",{});
  s+=link([[1101,330],[1101,286],[1222,286],[1222,262]],tr.emitted||0,"tick",{at:[1160,286],dy:-5});
  s+=link([[1293,262],[1293,300]],mg.executed||0,"",{});
  s+=link([[1293,356],[1293,380]],1,"",{});
  if(!cloudOk)s+=`<text x="1123" y="450" fill="#ff8c8c" font-size="12" text-anchor="middle">${esc(c.reachable?"topology fog-cloud không ACTIVE":"không đọc được Storm UI: "+(c.error||""))}</text>`;
  $("topo").innerHTML=s;
  // KPI
  $("kpis").innerHTML=[
    ["Bản tin từ thiết bị",n(e.own_in,0)+"/s",kb(e.own_bytes)+"/s — "+(e.total>1?"40 nhà":"5 nhà của "+d.selected)],
    ["Bị loại tại biên",n(filtered,0)+"/s",(e.own_in>0?n(100*filtered/e.own_in,1):"–")+"% là số đo tích luỹ kWh"],
    ["Bản ghi (count,sum) gửi mây",n(e.records_out*60,0)+"/ph","mỗi thiết bị × 6 cửa sổ, thay bản tin thô"],
    ["Byte qua WAN",kb(e.gzip_bytes*60)+"/ph",wanCut==null?"–":"giảm "+n(wanCut,2)+"% so với gửi thô"],
    ["GZIP",gz==null?"–":"−"+n(gz,0)+"%","mức "+e.gzip_level+" · "+kb(e.json_bytes*60)+"/ph trước nén"],
    ["Hàng đợi tại biên",n(e.queue,0)+" lô",hold?"đang giữ tới NORMAL":"xả ngay khi có WAN"],
  ].map(k=>`<div class="kpi"><div class="l">${k[0]}</div><div class="v">${k[1]}</div><div class="s">${esc(k[2])}</div></div>`).join("");
}
function tables(d){
  const e=d.edge,c=d.cloud;
  $("edgeTitle").textContent="Topology biên · "+(d.selected==="all"?"cả đội ("+e.live+"/"+e.total+" sống)":d.selected);
  $("edgeT").innerHTML=`<tr class="edge"><th>Spout / Bolt</th><th>Executors</th><th>Phát/s</th><th>Thực thi/s</th><th>Capacity</th><th>Latency (ms)</th><th>Ra</th></tr>
  <tr><td class="mono">spout-rawdata</td><td>${e.live}</td><td>${n(e.accepted,1)}</td><td>–</td><td>–</td><td>–</td><td>bỏ ${n(e.prop_drop,1)}/s kWh</td></tr>
  <tr><td class="mono">spout-trigger</td><td>${e.live}</td><td>${n(e.flushes*60,2)}/ph</td><td>–</td><td>–</td><td>–</td><td>tick mỗi ${n(e.flush_interval,0)} s</td></tr>
  <tr><td class="mono">bolt-ingest</td><td>${e.live}</td><td>–</td><td>${n(e.accepted,1)}</td><td>${n(e.capacity,3)}</td><td>${n(e.exec_ms,3)}</td><td>${n(e.records_out*60,0)} bản ghi/ph</td></tr>
  <tr><td class="mono">↳ flush → MQTT</td><td>${e.live}</td><td>${n(e.batches*60,1)} lô/ph</td><td>–</td><td>–</td><td>${n(e.flush_ms,0)}</td><td>${kb(e.gzip_bytes*60)}/ph</td></tr>`;
  $("edgeSub").textContent=`Chế độ ${e.mode_name} · núm đang áp dụng: cửa sổ tinh ${e.window_scope?"GIỮ TẠI BIÊN":"lên mây"} · xả hàng đợi ${e.drain_normal_only?"giữ tới NORMAL":"ngay"} · gzip ${e.gzip_level} · gửi lô mỗi ${n(e.flush_interval,0)} s`;
  if(c.reachable&&c.found){
    $("cloudWin").textContent="cửa sổ "+c.window+" · "+c.status;
    $("cloudT").innerHTML=`<tr><th>Spout / Bolt</th><th>Executors</th><th>Phát</th><th>Thực thi</th><th>Capacity</th><th>Latency (ms)</th><th>Ack</th><th>Fail</th></tr>`+
     (c.spouts||[]).map(s=>`<tr><td class="mono">${esc(s.spoutId)}</td><td>${s.executors}</td><td>${n(s.emitted,0)}</td><td>–</td><td>–</td><td>${n(s.completeLatency,0)}</td><td>${n(s.acked,0)}</td><td>${n(s.failed,0)}</td></tr>`).join("")+
     (c.bolts||[]).map(b=>`<tr><td class="mono">${esc(b.boltId)}</td><td>${b.executors}</td><td>${n(b.emitted,0)}</td><td>${n(b.executed,0)}</td><td>${esc(b.capacity)}</td><td>${esc(b.executeLatency)}</td><td>${n(b.acked,0)}</td><td>${n(b.failed,0)}</td></tr>`).join("");
    $("cloudSub").textContent=`${c.workers} worker · ${c.executors} executor · ${c.tasks} task · uptime ${c.uptime} · nguồn: Storm UI REST API`;
  } else {$("cloudT").innerHTML="";$("cloudSub").textContent="Không đọc được Storm UI: "+(c.error||"topology fog-cloud không tồn tại");}
}
function fleet(d){
  const ids=Object.keys(d.fleet);
  if($("sel").options.length!==ids.length+1){$("sel").innerHTML='<option value="all">Cả đội gateway</option>'+ids.map(i=>`<option>${i}</option>`).join("")}
  $("sel").value=d.selected;
  $("fleet").innerHTML=ids.map(i=>{const g=d.fleet[i];return `<div class="chip ${d.selected===i?"sel":""}" onclick="pick('${i}')" title="${esc(g.diagnosis)}">
   <div class="t"><span class="mono">${i}</span><span class="st st-${g.health}">${g.health}</span></div>
   <div class="d">${g.up==1?n(g.raw_in,0)+" msg/s · "+esc(g.mode):esc(g.diagnosis||"không phản hồi").slice(0,46)}</div></div>`}).join("");
}
function events(d){
  $("events").innerHTML=d.events.slice().reverse().map(e=>`<div><span class="t">${new Date(e.ts*1000).toLocaleTimeString("vi-VN")}</span> <b class="k-${e.event}">${esc(e.event)}</b> ${esc(e.gateway_id||"")} ${esc(e.action||"")} — ${esc(e.text||e.diagnosis||"")}${e.mttr_sec!=null?" · MTTR "+e.mttr_sec+" s":""}</div>`).join("")||'<span class="t">chưa có sự kiện</span>';
}
function pick(g){SEL=SEL===g?"all":g;history.replaceState(null,"","?gw="+SEL);tick()}
$("sel").onchange=e=>pick(e.target.value);
async function tick(){
  try{
    const d=await (await fetch("api/topology?gw="+encodeURIComponent(SEL),{cache:"no-store"})).json();
    const m=d.engine.mode||"NORMAL"; $("mode").className="pill m-"+m; $("mode").textContent=m;
    $("pmode").textContent=d.engine.override?"NGƯỜI VẬN HÀNH GHI ĐÈ → "+d.engine.override:({auto:"AIOps tự động",observe:"AIOps chỉ đề xuất"}[d.engine.placement_mode]||"–");
    $("reason").textContent=d.engine.reason?"AIOps: "+d.engine.reason:"";
    draw(d);tables(d);fleet(d);events(d);
    $("upd").textContent="cập nhật "+new Date(d.ts*1000).toLocaleTimeString("vi-VN");
  }catch(err){$("upd").textContent="mất kết nối engine: "+err}
}
tick();setInterval(tick,3000);
</script></body></html>
"""
