"""
FOG-AIOPS ENGINE — vòng MAPE-K hoàn chỉnh, thay thế fog-controller v1.

  Monitor   : poll Prometheus mỗi POLL_SEC — tín hiệu gateway CÓ PHẢN HỒI
              (queue depth, flush latency) + 2 metric cloud kế thừa v1
  Analyze   : baseline EWMA học động + CUSUM + rào tuyệt đối (4 lớp)
  Plan      : hysteresis 2 phiếu leo thang / 8 phiếu hạ thang (kế thừa v1)
  Execute   : mode retained lên `fog-control` (hợp đồng v1, gateway không đổi)
              + Slack incident lifecycle (OPEN/RESOLVE)
  Knowledge : baseline + quyết định + incident ghi xuống /data (JSONL)

Kèm exporter /metrics (cổng 9109) để Prometheus giám sát ngược lại chính
tầng AIOps: mode hiện hành, giá trị & z-score từng tín hiệu, số incident.

Vòng thứ hai (remediate.py, luồng riêng, REMEDIATE_POLL_SEC): theo dõi TỪNG
gateway, đối chiếu Prometheus + probe HTTP + Docker, tự khắc phục gateway treo
có ngân sách, leo thang Slack khi cần người.

Cùng cổng 9109: /topology (= /placement) — luồng xử lý biên→WAN→mây theo kiểu
Storm UI: bản tin bị loại / gộp / nén / hoãn ở đâu, số liệu từng spout/bolt.

Điều khiển phân bố (env AIOPS_PLACEMENT):
  auto     engine gửi quyết định lên fog-control mỗi vòng (hành vi mặc định)
  observe  engine tính và HIỂN THỊ đề xuất nhưng không gửi lệnh
Ghi đè của người vận hành: ghi NORMAL|DEGRADED|CRITICAL vào /data/override_mode
→ engine áp mode đó bất kể tín hiệu (human-in-the-loop); xoá file để trả quyền.

Chạy:  python -m aiops.engine
"""
import collections
import json
import os
import threading
import time
import traceback
from http.server import BaseHTTPRequestHandler, HTTPServer

from .analyze import Analyzer
from .correlate import IncidentManager
from .execute import HouseNotifier, MqttActuator, SlackIncidentNotifier
from .knowledge import KnowledgeStore
from .monitor import SIGNALS, PrometheusMonitor
from .placement import PlacementView
from .topology import PAGE as TOPOLOGY_PAGE, TopologyView
from .plan import LEVELS, Planner
from .policy import make_policy
from .remediate import (STATE_NAMES, DockerClient, GatewayRemediator,
                        fleet_from_prometheus)

MODE_ORDINAL = {"NORMAL": 0, "DEGRADED": 1, "CRITICAL": 2}


class MetricsExporter:
    """Exporter Prometheus tối giản (stdlib) — tầng AIOps tự quan sát được."""

    def __init__(self, port=9109):
        self.state = {"mode": 0, "signals": {}, "incidents_total": 0,
                      "raw_events_total": 0, "gateway_states": {},
                      "remediation_actions": {}, "escalations_total": 0,
                      "override": 0}
        self.placement = None          # PlacementView, engine gắn vào sau
        self.topology = None           # TopologyView
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                path, _, query = self.path.partition("?")
                path = path.rstrip("/")
                if path in ("/placement", "/topology", ""):
                    body, ctype = TOPOLOGY_PAGE, "text/html; charset=utf-8"
                elif path == "/api/topology" and outer.topology:
                    from urllib.parse import parse_qs
                    gw = (parse_qs(query).get("gw") or ["all"])[0]
                    try:
                        body = json.dumps(outer.topology.build(gw), ensure_ascii=False)
                    except Exception as e:
                        body = json.dumps({"error": str(e)})
                    ctype = "application/json; charset=utf-8"
                elif path == "/api/placement" and outer.placement:
                    try:
                        body = json.dumps(outer.placement.build(), ensure_ascii=False)
                    except Exception as e:
                        body = json.dumps({"error": str(e)})
                    ctype = "application/json; charset=utf-8"
                else:
                    body, ctype = outer.render(), "text/plain; version=0.0.4"
                data = body.encode()
                self.send_response(200)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        from http.server import ThreadingHTTPServer
        self.server = ThreadingHTTPServer(("0.0.0.0", port), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def render(self):
        lines = [
            "# TYPE fog_aiops_mode gauge",
            f"fog_aiops_mode {self.state['mode']}",
            "# TYPE fog_aiops_incidents_total counter",
            f"fog_aiops_incidents_total {self.state['incidents_total']}",
            "# TYPE fog_aiops_raw_events_total counter",
            f"fog_aiops_raw_events_total {self.state['raw_events_total']}",
            "# TYPE fog_aiops_signal_value gauge",
        ]
        for name, (value, z) in self.state["signals"].items():
            if value is not None:
                lines.append(f'fog_aiops_signal_value{{signal="{name}"}} {value}')
        lines.append("# TYPE fog_aiops_signal_z gauge")
        for name, (value, z) in self.state["signals"].items():
            lines.append(f'fog_aiops_signal_z{{signal="{name}"}} {z}')
        # Vòng khắc phục: 0=HEALTHY 1=SUSPECT 2=REMEDIATING 3=ESCALATED 4=MAINTENANCE.
        # Alertmanager dùng gauge này để NÍN luật GatewayDown khi engine đang xử lý
        # (engine chết → gauge biến mất → GatewayDown tự báo lại: lưới an toàn).
        lines.append("# TYPE fog_aiops_gateway_state gauge")
        for gid, st in self.state["gateway_states"].items():
            lines.append(f'fog_aiops_gateway_state{{gateway_id="{gid}"}} {st}')
        lines.append("# TYPE fog_aiops_remediation_actions_total counter")
        for gid, n in self.state["remediation_actions"].items():
            lines.append(f'fog_aiops_remediation_actions_total{{gateway_id="{gid}"}} {n}')
        lines += ["# TYPE fog_aiops_escalations_total counter",
                  f"fog_aiops_escalations_total {self.state['escalations_total']}",
                  "# TYPE fog_aiops_override_active gauge",
                  f"fog_aiops_override_active {self.state['override']}"]
        return "\n".join(lines) + "\n"


def read_override(data_dir):
    """Mode người vận hành ghi đè (None = để engine tự quyết)."""
    try:
        with open(os.path.join(data_dir, "override_mode")) as f:
            m = f.read().strip().upper()
        return m if m in LEVELS else None
    except OSError:
        return None


def remediation_loop(monitor, remediator, exporter, slack, houses, knowledge, shared, poll):
    """Vòng khắc phục — luồng riêng, nhịp nhanh hơn vòng phân bố (MTTR) và
    không để lỗi ở đây làm chết vòng chính."""
    while True:
        try:
            events = remediator.step(fleet_from_prometheus(monitor))
            for ev in events:
                knowledge.record_remediation(ev)
                admin = slack.notify_remediation(ev)
                n_house = houses.notify(ev)
                shared["events"].append(ev)
                print(f"[aiops.remediate] {ev['event']} {ev['gateway_id']} "
                      f"{ev.get('action', '')} — {ev['diagnosis']}"
                      + (f" | Slack: vận hành{'' if admin else ' (không gửi)'}, {n_house} kênh nhà"
                         if admin or n_house else ""), flush=True)
            exporter.state["gateway_states"] = remediator.states()
            exporter.state["remediation_actions"] = dict(remediator.actions_total)
            exporter.state["escalations_total"] = remediator.escalations_total
            shared["remediation"] = remediator.snapshot()
        except Exception:
            traceback.print_exc()
        time.sleep(poll)


def main():
    prom = os.environ.get("PROM_URL", "http://fog-prometheus:9090")
    poll = float(os.environ.get("POLL_SEC", "15"))
    data_dir = os.environ.get("DATA_DIR", "/data")
    horizon = int(os.environ.get("FORECAST_HORIZON", "8"))
    z_warmup = int(os.environ.get("BASELINE_WARMUP", "12"))

    monitor = PrometheusMonitor(prom)
    analyzer = Analyzer(SIGNALS, warmup=z_warmup, horizon=horizon)
    planner = Planner(
        escalate_votes=int(os.environ.get("ESCALATE_VOTES", "2")),
        deescalate_votes=int(os.environ.get("DEESCALATE_VOTES", "8")))
    policy = make_policy(os.environ.get("POLICY", "proactive"))
    incidents = IncidentManager()
    knowledge = KnowledgeStore(data_dir)
    exporter = MetricsExporter(int(os.environ.get("METRICS_PORT", "9109")))
    actuator = MqttActuator(
        host=os.environ["CLOUD_MQTT_HOST"],
        port=int(os.environ.get("CLOUD_MQTT_PORT", "1883")),
        topic=os.environ.get("CONTROL_TOPIC", "fog-control"))
    slack = SlackIncidentNotifier(os.environ.get("SLACK_WEBHOOK_URL", ""))
    placement_mode = os.environ.get("AIOPS_PLACEMENT", "auto").lower()

    # Trạng thái chia sẻ cho trang /placement (đọc từ luồng HTTP)
    shared = {"mode": "NORMAL", "actions": {}, "reason": "", "policy": policy.name,
              "placement_mode": placement_mode, "override": None,
              "remediation": {}, "events": collections.deque(maxlen=50)}
    exporter.placement = PlacementView(monitor, shared)
    exporter.topology = TopologyView(monitor, shared)

    if os.environ.get("REMEDIATION", "on").lower() != "off":
        remediator = GatewayRemediator(
            docker=DockerClient(os.environ.get("DOCKER_SOCK", "/var/run/docker.sock")),
            confirm_sec=float(os.environ.get("REMEDIATE_CONFIRM_SEC", "30")),
            verify_sec=float(os.environ.get("REMEDIATE_VERIFY_SEC", "60")),
            max_attempts=int(os.environ.get("REMEDIATE_MAX_ATTEMPTS", "3")),
            window_sec=int(os.environ.get("REMEDIATE_WINDOW_SEC", "3600")),
            maintenance_path=os.path.join(data_dir, "maintenance"),
            enabled=os.environ.get("REMEDIATION", "on").lower() == "on")
        threading.Thread(target=remediation_loop, daemon=True, args=(
            monitor, remediator, exporter, slack,
            HouseNotifier(os.environ.get("ALERT_ROUTES_FILE", "/config/alert-routes.json")),
            knowledge, shared,
            float(os.environ.get("REMEDIATE_POLL_SEC", "5")))).start()
        print(f"[aiops] vòng khắc phục bật: docker={'có' if remediator.docker.available else 'KHÔNG có socket → chỉ leo thang'}"
              f" tự sửa={'có' if remediator.enabled else 'không (observe)'}", flush=True)

    analyzer.restore(knowledge.load_baselines())  # không học lại từ đầu sau restart
    print(f"[aiops] engine start: prom={prom} poll={poll}s horizon={horizon} "
          f"signals={list(SIGNALS)}", flush=True)

    last_saved = 0.0
    while True:
        ts = time.time()
        sample = monitor.sample()                        # Monitor
        assessments = analyzer.observe(sample)           # Analyze
        vote = Analyzer.vote(assessments,
                             include_predictive=(policy.name == "proactive"))
        mode_before = planner.mode
        mode, changed = planner.decide(vote)             # Plan
        override = read_override(data_dir)
        effective = override or mode
        actions = policy.decide(effective, assessments)  # Plan: quyết định phân bố

        abnormal = {n: a for n, a in assessments.items() if a.severity != "NONE"}
        reason = "; ".join(f"{a.name}: {a.detector} {a.detail}"
                           for a in abnormal.values()) or "tất cả tín hiệu trong baseline"
        if override:
            reason = f"người vận hành ghi đè mode {override} (engine tự đánh giá: {mode}; {reason})"
        if override != shared["override"]:
            shared["events"].append({"ts": int(ts), "event": "OVERRIDE",
                                     "text": f"ghi đè → {override}" if override else "trả quyền cho engine"})
        if override or placement_mode == "auto":
            actuator.apply(effective, reason, assessments, actions)  # Execute
        elif shared["override"]:
            # vừa bỏ ghi đè trong chế độ observe: trả gateway về NORMAL đúng một lần
            actuator.apply("NORMAL", "hết ghi đè — chế độ chỉ quan sát", assessments,
                           policy.decide("NORMAL", assessments))
        if changed:
            shared["events"].append({"ts": int(ts), "event": "MODE",
                                     "text": f"{mode_before} → {mode}: {reason}"})
        shared.update({"mode": effective, "actions": actions, "reason": reason,
                       "override": override})
        exporter.state["override"] = 1 if override else 0

        if changed:
            knowledge.record_decision(mode_before, mode, vote, assessments)
        for event, incident in incidents.observe(ts, mode, assessments):  # Correlate
            slack.notify(event, incident)
            if event == "RESOLVE":
                knowledge.record_incident(incident)

        exporter.state.update({
            "mode": MODE_ORDINAL[effective],
            "signals": {n: (a.value, a.z) for n, a in assessments.items()},
            "incidents_total": incidents.incident_count,
            "raw_events_total": incidents.total_raw_events})

        if ts - last_saved > 300:                        # Knowledge: baseline 5'/lần
            knowledge.save_baselines(analyzer.snapshot())
            last_saved = ts

        print(f"[aiops] vote={vote} mode={mode}"
              + (f" (đổi từ {mode_before})" if changed else "")
              + f" | " + json.dumps({n: (round(a.value, 1) if a.value is not None else None)
                                     for n, a in assessments.items()})
              + (f" | ⚠ {reason}" if abnormal else ""), flush=True)
        time.sleep(poll)


if __name__ == "__main__":
    main()
