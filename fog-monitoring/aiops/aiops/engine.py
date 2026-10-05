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

Chạy:  python -m aiops.engine
"""
import json
import os
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

from .analyze import Analyzer
from .correlate import IncidentManager
from .execute import MqttActuator, SlackIncidentNotifier
from .knowledge import KnowledgeStore
from .monitor import SIGNALS, PrometheusMonitor
from .plan import Planner
from .policy import make_policy

MODE_ORDINAL = {"NORMAL": 0, "DEGRADED": 1, "CRITICAL": 2}


class MetricsExporter:
    """Exporter Prometheus tối giản (stdlib) — tầng AIOps tự quan sát được."""

    def __init__(self, port=9109):
        self.state = {"mode": 0, "signals": {}, "incidents_total": 0,
                      "raw_events_total": 0}
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                body = outer.render()
                self.send_response(200)
                self.send_header("Content-Type", "text/plain; version=0.0.4")
                self.end_headers()
                self.wfile.write(body.encode())

            def log_message(self, *args):
                pass

        self.server = HTTPServer(("0.0.0.0", port), Handler)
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
        return "\n".join(lines) + "\n"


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
        actions = policy.decide(mode, assessments)       # Plan: quyết định phân bố

        abnormal = {n: a for n, a in assessments.items() if a.severity != "NONE"}
        reason = "; ".join(f"{a.name}: {a.detector} {a.detail}"
                           for a in abnormal.values()) or "tất cả tín hiệu trong baseline"
        actuator.apply(mode, reason, assessments, actions)  # Execute

        if changed:
            knowledge.record_decision(mode_before, mode, vote, assessments)
        for event, incident in incidents.observe(ts, mode, assessments):  # Correlate
            slack.notify(event, incident)
            if event == "RESOLVE":
                knowledge.record_incident(incident)

        exporter.state.update({
            "mode": MODE_ORDINAL[mode],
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
