#!/usr/bin/env python3
"""Sinh 4 dashboard của hệ giám sát (JSON cho Grafana provisioning).

    python3 fog-monitoring/grafana/build_dashboards.py

Ghi vào provisioning/dashboards/json/ — Grafana tự nạp lại sau ~30 s.
Sửa dashboard thì sửa ở đây rồi chạy lại (không sửa tay JSON).

  fog-overview       Tổng quan vận hành (trang chủ)
  fog-containers     Container & máy chủ (biên + cloud)
  fog-logs           Log tập trung (Loki biên / Loki cloud)
  fog-observability  Hệ giám sát, cảnh báo & trace
"""
import json
from pathlib import Path

OUT = Path(__file__).parent / "provisioning" / "dashboards" / "json"
PROM = {"type": "prometheus", "uid": "FogPrometheus"}
LOKI_EDGE = {"type": "loki", "uid": "LokiEdge"}
LOKI_CLOUD = {"type": "loki", "uid": "LokiCloud"}
JAEGER = {"type": "jaeger", "uid": "JaegerCloud"}

_id = 0


def nid():
    global _id
    _id += 1
    return _id


def pos(x, y, w, h):
    return {"x": x, "y": y, "w": w, "h": h}


def prom(expr, legend="", instant=False, fmt=None, ref="A"):
    t = {"datasource": PROM, "expr": expr, "legendFormat": legend, "refId": ref,
         "range": not instant, "instant": instant}
    if fmt:
        t["format"] = fmt
    return t


def loki(expr, ds=LOKI_EDGE, ref="A", legend=""):
    return {"datasource": ds, "expr": expr, "refId": ref, "queryType": "range", "legendFormat": legend}


def row(title, y):
    return {"type": "row", "title": title, "id": nid(), "gridPos": pos(0, y, 24, 1),
            "collapsed": False, "panels": []}


def ts(title, targets, gp, unit="short", desc="", stack=False, bars=False, ds=PROM,
       minv=None, maxv=None, thresholds=None, legend_calcs=("lastNotNull", "max")):
    custom = {"drawStyle": "bars" if bars else "line", "lineWidth": 2,
              "fillOpacity": 70 if bars else 12, "gradientMode": "opacity",
              "showPoints": "never", "spanNulls": True,
              "stacking": {"mode": "normal" if stack else "none", "group": "A"}}
    defaults = {"unit": unit, "custom": custom}
    if minv is not None:
        defaults["min"] = minv
    if maxv is not None:
        defaults["max"] = maxv
    if thresholds:
        defaults["thresholds"] = {"mode": "absolute", "steps": thresholds}
        custom["thresholdsStyle"] = {"mode": "line+area" if len(thresholds) > 2 else "line"}
    return {"type": "timeseries", "title": title, "id": nid(), "gridPos": gp, "datasource": ds,
            "description": desc, "targets": targets,
            "fieldConfig": {"defaults": defaults, "overrides": []},
            "options": {"legend": {"displayMode": "table", "placement": "right",
                                   "calcs": list(legend_calcs)},
                        "tooltip": {"mode": "multi", "sort": "desc"}}}


def stat(title, expr, gp, unit="short", steps=None, desc="", mappings=None, decimals=None,
         color_mode="background", text=None):
    defaults = {"unit": unit, "color": {"mode": "thresholds"},
                "thresholds": {"mode": "absolute",
                               "steps": steps or [{"color": "green", "value": None}]}}
    if mappings:
        defaults["mappings"] = mappings
    if decimals is not None:
        defaults["decimals"] = decimals
    p = {"type": "stat", "title": title, "id": nid(), "gridPos": gp, "datasource": PROM,
         "description": desc, "targets": [prom(expr, instant=True)],
         "fieldConfig": {"defaults": defaults, "overrides": []},
         "options": {"colorMode": color_mode, "graphMode": "area", "justifyMode": "center",
                     "reduceOptions": {"calcs": ["lastNotNull"], "fields": "", "values": False},
                     "textMode": "value_and_name" if text else "value"}}
    return p


def table(title, targets, gp, desc="", overrides=None, organize=None, ds=PROM):
    p = {"type": "table", "title": title, "id": nid(), "gridPos": gp, "datasource": ds,
         "description": desc, "targets": targets,
         "fieldConfig": {"defaults": {"custom": {"align": "auto", "cellOptions": {"type": "auto"}}},
                         "overrides": overrides or []},
         "options": {"showHeader": True, "cellHeight": "sm", "footer": {"show": False}},
         "transformations": []}
    if organize:
        p["transformations"] = organize
    return p


def logs(title, expr, gp, ds=LOKI_EDGE, desc=""):
    return {"type": "logs", "title": title, "id": nid(), "gridPos": gp, "datasource": ds,
            "description": desc, "targets": [loki(expr, ds)],
            "options": {"showTime": True, "wrapLogMessage": True, "sortOrder": "Descending",
                        "enableLogDetails": True, "dedupStrategy": "none",
                        "prettifyLogMessage": False, "showLabels": False, "showCommonLabels": False}}


def text(title, md, gp):
    return {"type": "text", "title": title, "id": nid(), "gridPos": gp,
            "options": {"mode": "markdown", "content": md}}


def dashboard(uid, title, panels, templating=None, tags=(), refresh="10s", time_from="now-1h",
              links=True):
    d = {"uid": uid, "title": title, "tags": ["fog", *tags], "timezone": "browser",
         "schemaVersion": 39, "version": 1, "editable": True, "graphTooltip": 1,
         "refresh": refresh, "time": {"from": time_from, "to": "now"},
         "templating": {"list": templating or []}, "annotations": {"list": [
             {"builtIn": 1, "datasource": {"type": "grafana", "uid": "-- Grafana --"},
              "enable": True, "hide": True, "iconColor": "rgba(0, 211, 255, 1)",
              "name": "Annotations & Alerts", "type": "dashboard"}]},
         "panels": panels}
    if links:
        d["links"] = [{"title": "Dashboard Fog", "type": "dashboards", "tags": ["fog"],
                       "asDropdown": True, "includeVars": False, "keepTime": True}]
    return d


GREEN = {"color": "green", "value": None}


def steps(*pairs):
    return [GREEN if i == 0 and v is None else {"color": c, "value": v}
            for i, (c, v) in enumerate(pairs)]


# ═════════════════════════════ 1. TỔNG QUAN ═════════════════════════════════
def overview():
    global _id
    _id = 0
    P = []
    y = 0
    P.append(row("Sức khoẻ hệ thống", y)); y += 1
    P += [
        stat("Gateway đang chạy", 'sum(up{tier="gateway"}) or vector(0)', pos(0, y, 3, 4),
             steps=steps(("red", None), ("orange", 1), ("green", 8)),
             desc="Số gateway Prometheus scrape được (giả lập Pi 3, mỗi gateway phục vụ 5 nhà)."),
        stat("Kết nối cloud", 'max(up{job="cloud-storm-exporter"}) or vector(0)', pos(3, y, 3, 4),
             steps=steps(("red", None), ("green", 1)),
             mappings=[{"type": "value", "options": {"0": {"text": "MẤT"}, "1": {"text": "OK"}}}],
             desc="Prometheus local kéo được metric Storm trên EC2 (cổng 8000)."),
        stat("Bản tin thô / s", 'sum(rate(fog_gateway_tuples_processed_total[1m]))', pos(6, y, 3, 4),
             unit="short", decimals=1, color_mode="value",
             desc="Tổng bản tin cảm biến 8 gateway đang xử lý — bị DROP tại biên sau khi cộng vào (count, sum)."),
        stat("Lô gửi cloud / phút", 'sum(rate(fog_gateway_mqtt_published_total[5m])) * 60', pos(9, y, 3, 4),
             decimals=1, color_mode="value", desc="Số lô (count, sum) GZIP đi qua WAN mỗi phút."),
        stat("Hàng đợi offline", 'sum(fog_gateway_store_queue_size) or vector(0)', pos(12, y, 3, 4),
             steps=steps(("green", None), ("orange", 1), ("red", 50)),
             desc="Lô đang chờ trong store-and-forward (0 = WAN thông)."),
        stat("Bất thường (1 giờ)", 'sum(increase(fog_gateway_alerts_fired_total[1h])) or vector(0)',
             pos(15, y, 3, 4), decimals=0, steps=steps(("green", None), ("orange", 1), ("red", 50)),
             desc="Cảnh báo bất thường dữ liệu gateway đã phát (ceiling, z-score, stuck, silence)."),
        stat("Cảnh báo hạ tầng", 'count(ALERTS{alertstate="firing"}) or vector(0)', pos(18, y, 3, 4),
             steps=steps(("green", None), ("orange", 1), ("red", 3)),
             desc="Luật Prometheus đang bắn (Alertmanager → Slack kênh vận hành)."),
        stat("Lỗi SLO giao kịp (1h)", 'max(slo:sli_error:ratio_rate1h{slo="delivery"}) or vector(0)',
             pos(21, y, 3, 4), unit="percentunit", decimals=2,
             steps=steps(("green", None), ("orange", 0.001), ("red", 0.0144)),
             desc="Tỉ lệ lô KHÔNG giao được ngay trong cửa sổ của nó (SLO 99,9%)."),
    ]
    y += 4

    P.append(row("Luồng dữ liệu biên → cloud", y)); y += 1
    P += [
        ts("Bản tin thô xử lý / s theo gateway",
           [prom('sum by (gateway_id) (rate(fog_gateway_tuples_processed_total[1m]))', "{{gateway_id}}")],
           pos(0, y, 12, 8), unit="short", stack=True),
        ts("Hàng đợi store-and-forward (lô)",
           [prom('sum by (gateway_id) (fog_gateway_store_queue_size)', "{{gateway_id}}")],
           pos(12, y, 12, 8), unit="short", stack=True,
           desc="Tăng khi mất WAN, xả về 0 khi kết nối lại — dữ liệu không mất."),
    ]
    y += 8
    P += [
        ts("Bolt cloud: capacity",
           [prom('max by (BoltId) (bolts_capacity{job="cloud-storm-exporter"})', "{{BoltId}}")],
           pos(0, y, 8, 7), unit="percentunit", minv=0,
           thresholds=steps(("green", None), ("orange", 0.7), ("red", 1)),
           desc="Phần thời gian bolt-cloud-merge bận trong cửa sổ 10 phút của Storm UI (>1 = không theo kịp)."),
        ts("Bolt cloud: thời gian xử lý (ms)",
           [prom('max by (BoltId) (bolts_execute_latency{job="cloud-storm-exporter"})', "{{BoltId}}")],
           pos(8, y, 8, 7), unit="ms"),
        ts("Chu kỳ gửi lô (MAPE-K)",
           [prom('max by (gateway_id) (fog_gateway_flush_interval_effective_sec)', "{{gateway_id}}")],
           pos(16, y, 8, 7), unit="s", minv=0,
           desc="60 s ở chế độ NORMAL; 240 s khi bộ điều khiển phát CRITICAL lên fog-control."),
    ]
    y += 7

    P.append(row("Cảnh báo", y)); y += 1
    P += [
        ts("Cảnh báo bất thường theo kênh (đếm từ log)",
           [prom('sum by (alert_kind) (increase(loki_process_custom_gateway_anomaly_alerts_total[5m]))',
                 "{{alert_kind}}")],
           pos(0, y, 8, 8), bars=True, stack=True,
           desc="ceiling = vượt trần tuyệt đối · zscore = lệch thói quen EWMA · stuck = số đo đứng im · silence = thiết bị im lặng."),
        ts("Phát hiện → Slack xác nhận",
           [prom('histogram_quantile(0.5, sum by (le) (rate(loki_process_custom_slack_detect_to_ack_ms_bucket[15m])))', "p50"),
            prom('histogram_quantile(0.95, sum by (le) (rate(loki_process_custom_slack_detect_to_ack_ms_bucket[15m])))', "p95", ref="B")],
           pos(8, y, 8, 8), unit="ms", minv=0),
        table("Cảnh báo hạ tầng đang bắn",
              [prom('ALERTS{alertstate="firing"}', instant=True, fmt="table")], pos(16, y, 8, 8),
              organize=[{"id": "organize", "options": {
                  "excludeByName": {"Time": True, "Value": True, "__name__": True, "alertstate": True,
                                    "instance": True, "job": True, "legacy": True, "tier": True},
                  "indexByName": {"alertname": 0, "severity": 1}}}]),
    ]
    y += 8
    P.append(logs("Cảnh báo bất thường mới nhất (gateway → Slack)",
                  '{service=~"gw-.*", severity=~".+"} |~ "ALERT |SlackNotifier"', pos(0, y, 24, 8)))
    y += 8

    P.append(row("Tài nguyên", y)); y += 1
    P += [
        ts("CPU gateway (tỉ lệ 1 vCPU)",
           [prom('sum by (name) (rate(container_cpu_usage_seconds_total{site="edge", name=~"gw-.*"}[1m]))', "{{name}}")],
           pos(0, y, 12, 7), unit="percentunit", minv=0, maxv=1),
        ts("RAM gateway (giới hạn 1 GB)",
           [prom('max by (name) (container_memory_working_set_bytes{site="edge", name=~"gw-.*"})', "{{name}}")],
           pos(12, y, 12, 7), unit="bytes", minv=0,
           thresholds=steps(("green", None), ("red", 1073741824 * 0.85))),
    ]
    y += 7
    P += [
        ts("EC2: CPU & RAM",
           [prom('1 - avg(rate(node_cpu_seconds_total{site="cloud", mode="idle"}[2m]))', "CPU"),
            prom('1 - node_memory_MemAvailable_bytes{site="cloud"} / node_memory_MemTotal_bytes{site="cloud"}', "RAM", ref="B")],
           pos(0, y, 12, 7), unit="percentunit", minv=0, maxv=1),
        ts("RAM container trên EC2",
           [prom('max by (name) (container_memory_working_set_bytes{site="cloud", name!=""})', "{{name}}")],
           pos(12, y, 12, 7), unit="bytes", stack=True),
    ]
    y += 7

    P.append(row("Log lỗi / cảnh báo gần nhất", y)); y += 1
    P += [
        logs("Biên (máy local)", '{tier="edge", level=~"error|warn"}', pos(0, y, 12, 9)),
        logs("Cloud (EC2)", '{tier="cloud", level=~"error|warn"}', pos(12, y, 12, 9), ds=LOKI_CLOUD),
    ]
    return dashboard("fog-overview", "Fog IoT — Tổng quan vận hành", P, tags=("overview",))


# ═══════════════════════════ 2. CONTAINER & HOST ════════════════════════════
def containers():
    global _id
    _id = 0
    tpl = [
        {"name": "site", "label": "Nơi chạy", "type": "custom", "query": "edge,cloud",
         "current": {"text": "edge", "value": "edge"}, "multi": False, "includeAll": False,
         "options": [{"text": "edge", "value": "edge", "selected": True},
                     {"text": "cloud", "value": "cloud", "selected": False}]},
        {"name": "name", "label": "Container", "type": "query", "datasource": PROM,
         "query": {"query": 'label_values(container_memory_working_set_bytes{site="$site", name!=""}, name)',
                   "refId": "q"},
         "definition": 'label_values(container_memory_working_set_bytes{site="$site", name!=""}, name)',
         "refresh": 2, "multi": True, "includeAll": True,
         "current": {"text": "All", "value": "$__all"}, "sort": 1},
    ]
    sel = 'site="$site", name=~"$name"'
    P = []
    y = 0
    P.append(row("Container", y)); y += 1
    P.append(table("Tình trạng hiện tại", [
        prom(f'sum by (name) (rate(container_cpu_usage_seconds_total{{{sel}}}[1m]))', instant=True, fmt="table", ref="CPU"),
        prom(f'max by (name) (container_memory_working_set_bytes{{{sel}}})', instant=True, fmt="table", ref="RAM"),
        prom(f'max by (name) (container_spec_memory_limit_bytes{{{sel}}})', instant=True, fmt="table", ref="LIMIT"),
        prom(f'max by (name) (changes(container_start_time_seconds{{{sel}}}[24h]))', instant=True, fmt="table", ref="RESTART"),
        prom(f'max by (name) (time() - container_start_time_seconds{{{sel}}})', instant=True, fmt="table", ref="UPTIME"),
    ], pos(0, y, 24, 8), organize=[
        {"id": "merge", "options": {}},
        {"id": "organize", "options": {"excludeByName": {"Time": True},
                                       "renameByName": {"name": "Container", "Value #CPU": "CPU (lõi)",
                                                        "Value #RAM": "RAM", "Value #LIMIT": "Giới hạn RAM",
                                                        "Value #RESTART": "Khởi động lại (24h)",
                                                        "Value #UPTIME": "Đã chạy"}}}],
        overrides=[
            {"matcher": {"id": "byName", "options": "CPU (lõi)"},
             "properties": [{"id": "unit", "value": "percentunit"},
                            {"id": "custom.cellOptions", "value": {"type": "gauge", "mode": "basic"}},
                            {"id": "max", "value": 1}]},
            {"matcher": {"id": "byName", "options": "RAM"}, "properties": [{"id": "unit", "value": "bytes"}]},
            {"matcher": {"id": "byName", "options": "Giới hạn RAM"},
             "properties": [{"id": "unit", "value": "bytes"},
                            {"id": "mappings", "value": [{"type": "value", "options": {"0": {"text": "không giới hạn"}}}]}]},
            {"matcher": {"id": "byName", "options": "Đã chạy"}, "properties": [{"id": "unit", "value": "s"}]},
            {"matcher": {"id": "byName", "options": "Khởi động lại (24h)"},
             "properties": [{"id": "custom.cellOptions", "value": {"type": "color-background"}},
                            {"id": "thresholds", "value": {"mode": "absolute", "steps": steps(("transparent", None), ("orange", 1), ("red", 3))}}]},
        ]))
    y += 8
    P += [
        ts("CPU (lõi)", [prom(f'sum by (name) (rate(container_cpu_usage_seconds_total{{{sel}}}[1m]))', "{{name}}")],
           pos(0, y, 12, 8), unit="percentunit", minv=0),
        ts("RAM đang dùng", [prom(f'max by (name) (container_memory_working_set_bytes{{{sel}}})', "{{name}}")],
           pos(12, y, 12, 8), unit="bytes", minv=0),
    ]
    y += 8
    P += [
        ts("RAM / giới hạn", [prom(f'max by (name) (container_memory_working_set_bytes{{{sel}}}) / max by (name) (container_spec_memory_limit_bytes{{{sel}}} > 0)', "{{name}}")],
           pos(0, y, 8, 8), unit="percentunit", minv=0, maxv=1,
           thresholds=steps(("green", None), ("orange", 0.7), ("red", 0.85)),
           desc="Chỉ container có giới hạn (gateway 1 GB, Loki, Alloy)."),
        ts("CPU bị bóp (throttled)", [prom(f'sum by (name) (rate(container_cpu_cfs_throttled_periods_total{{{sel}}}[2m])) / sum by (name) (rate(container_cpu_cfs_periods_total{{{sel}}}[2m]))', "{{name}}")],
           pos(8, y, 8, 8), unit="percentunit", minv=0,
           desc="Tỉ lệ chu kỳ CFS container bị chặn vì chạm trần CPU (gateway = 1 vCPU)."),
        ts("Mạng vào / ra", [prom(f'sum by (name) (rate(container_network_receive_bytes_total{{{sel}}}[1m]))', "{{name}} ↓"),
                            prom(f'-sum by (name) (rate(container_network_transmit_bytes_total{{{sel}}}[1m]))', "{{name}} ↑", ref="B")],
           pos(16, y, 8, 8), unit="Bps"),
    ]
    y += 8
    P.append(row("Máy chủ ($site)", y)); y += 1
    h = 'site="$site"'
    P += [
        ts("CPU máy", [prom(f'1 - avg(rate(node_cpu_seconds_total{{{h}, mode="idle"}}[2m]))', "CPU dùng"),
                       prom(f'avg(rate(node_cpu_seconds_total{{{h}, mode="iowait"}}[2m]))', "iowait", ref="B")],
           pos(0, y, 8, 7), unit="percentunit", minv=0, maxv=1),
        ts("RAM máy", [prom(f'node_memory_MemTotal_bytes{{{h}}} - node_memory_MemAvailable_bytes{{{h}}}', "đang dùng"),
                       prom(f'node_memory_MemTotal_bytes{{{h}}}', "tổng", ref="B")],
           pos(8, y, 8, 7), unit="bytes", minv=0),
        ts("Tải trung bình", [prom(f'node_load1{{{h}}}', "1 phút"), prom(f'node_load5{{{h}}}', "5 phút", ref="B")],
           pos(16, y, 8, 7)),
    ]
    y += 7
    P += [
        ts("Ổ đĩa trống", [prom(f'node_filesystem_avail_bytes{{{h}, fstype!~"tmpfs|overlay|squashfs"}} / node_filesystem_size_bytes{{{h}, fstype!~"tmpfs|overlay|squashfs"}}', "{{mountpoint}}")],
           pos(0, y, 12, 7), unit="percentunit", minv=0, maxv=1,
           thresholds=steps(("red", None), ("orange", 0.15), ("green", 0.3))),
        ts("Mạng máy", [prom(f'sum(rate(node_network_receive_bytes_total{{{h}, device!~"lo|veth.*|br-.*|docker.*"}}[1m]))', "↓ vào"),
                        prom(f'-sum(rate(node_network_transmit_bytes_total{{{h}, device!~"lo|veth.*|br-.*|docker.*"}}[1m]))', "↑ ra", ref="B")],
           pos(12, y, 12, 7), unit="Bps"),
    ]
    return dashboard("fog-containers", "Fog IoT — Container & máy chủ", P, templating=tpl,
                     tags=("containers",), refresh="15s")


# ═════════════════════════════════ 3. LOG ═══════════════════════════════════
def logs_dash():
    global _id
    _id = 0
    tpl = [
        {"name": "loki", "label": "Nguồn log", "type": "datasource", "query": "loki",
         "current": {"text": "LokiEdge", "value": "LokiEdge"}, "regex": "", "refresh": 1},
        {"name": "service", "label": "Service", "type": "query",
         "datasource": {"type": "loki", "uid": "${loki}"},
         "query": {"label": "service", "refId": "LokiVariableQueryEditor-VariableQuery", "stream": "", "type": 1},
         "definition": "label_values(service)", "refresh": 2, "multi": True, "includeAll": True,
         "current": {"text": "All", "value": "$__all"}, "sort": 1},
        {"name": "level", "label": "Mức", "type": "custom", "query": "error,warn,info,debug",
         "multi": True, "includeAll": True, "current": {"text": ["error", "warn"], "value": ["error", "warn"]},
         "options": []},
        {"name": "search", "label": "Tìm (chuỗi / regex)", "type": "textbox", "query": "",
         "current": {"text": "", "value": ""}},
    ]
    ds = {"type": "loki", "uid": "${loki}"}
    sel = '{service=~"$service", level=~"$level"} |~ "(?i)$search"'
    P = []
    y = 0
    P.append(ts("Số dòng log theo mức", [loki(f'sum by (level) (count_over_time({sel} [$__auto]))', ds, legend="{{level}}")],
                pos(0, y, 12, 7), bars=True, stack=True, ds=ds, legend_calcs=("sum",)))
    P.append(ts("Số dòng log theo service", [loki(f'sum by (service) (count_over_time({sel} [$__auto]))', ds, legend="{{service}}")],
                pos(12, y, 12, 7), bars=True, stack=True, ds=ds, legend_calcs=("sum",)))
    y += 7
    P.append(logs("Log", sel, pos(0, y, 24, 16), ds=ds,
                  desc="Bấm một dòng để xem nhãn và structured metadata (house, plug, topology, worker_port...)."))
    y += 16
    P.append(row("Cảnh báo bất thường tại gateway (chỉ nguồn LokiEdge)", y)); y += 1
    P.append(table("Cảnh báo theo nhà / thiết bị trong khoảng thời gian đang xem", [
        loki('sum by (severity, alert_kind, house, plug) (count_over_time({service=~"gw-.*", severity=~".+"} |= "ALERT " [$__range]))', LOKI_EDGE)
    ], pos(0, y, 12, 10), ds=LOKI_EDGE, organize=[
        {"id": "merge", "options": {}},
        {"id": "organize", "options": {"excludeByName": {"Time": True},
                                       "indexByName": {"severity": 0, "alert_kind": 1, "house": 2, "plug": 3},
                                       "renameByName": {"severity": "Mức", "alert_kind": "Kênh", "house": "Nhà",
                                                        "plug": "Thiết bị", "Value #A": "Số cảnh báo", "Value": "Số cảnh báo"}}},
        {"id": "sortBy", "options": {"sort": [{"field": "Số cảnh báo", "desc": True}]}},
    ]))
    P[-1]["targets"][0]["queryType"] = "instant"
    P.append(logs("Kết quả giao Slack", '{service=~"gw-.*", delivery=~".+"}', pos(12, y, 12, 10), ds=LOKI_EDGE))
    y += 10
    P.append(row("Storm trên cloud (chỉ nguồn LokiCloud)", y)); y += 1
    P.append(logs("Worker topology fog-cloud (Bolt_cloudMerge, Spout_aggregated)",
                  '{service="cloud-supervisor", component="worker"} |~ "(?i)$search"', pos(0, y, 24, 10), ds=LOKI_CLOUD))
    return dashboard("fog-logs", "Fog IoT — Log tập trung", P, templating=tpl, tags=("logs",),
                     refresh="30s", time_from="now-30m")


# ═══════════════════════ 4. HỆ GIÁM SÁT & TRACE ═════════════════════════════
def observability():
    global _id
    _id = 0
    P = []
    y = 0
    P.append(table("Mục tiêu thu thập (Prometheus)", [
        prom('up', instant=True, fmt="table")], pos(0, y, 10, 12),
        organize=[{"id": "organize", "options": {
            "excludeByName": {"Time": True, "__name__": True, "gateway_id": True},
            "indexByName": {"job": 0, "site": 1, "tier": 2, "instance": 3, "Value": 4},
            "renameByName": {"Value": "UP"}}},
            {"id": "sortBy", "options": {"sort": [{"field": "UP"}]}}],
        overrides=[{"matcher": {"id": "byName", "options": "UP"}, "properties": [
            {"id": "custom.cellOptions", "value": {"type": "color-background"}},
            {"id": "mappings", "value": [{"type": "value", "options": {"0": {"text": "DOWN", "color": "red"},
                                                                           "1": {"text": "UP", "color": "green"}}}]}]}]))
    P.append(table("Cảnh báo đang bắn", [prom('ALERTS', instant=True, fmt="table")], pos(10, y, 14, 6),
                   organize=[{"id": "organize", "options": {
                       "excludeByName": {"Time": True, "Value": True, "__name__": True, "instance": True,
                                         "job": True, "tier": True}}}]))
    P.append(ts("Alertmanager: thông báo gửi đi",
                [prom('sum(increase(alertmanager_notifications_total{integration="slack"}[10m]))', "đã gửi Slack"),
                 prom('sum(increase(alertmanager_notifications_failed_total{integration="slack"}[10m]))', "lỗi gửi Slack", ref="B")],
                pos(10, y + 6, 14, 6), bars=True))
    y += 12
    P.append(row("Đường log: Alloy → Loki (biên 24 giờ) + Loki cloud → S3 (90 ngày)", y)); y += 1
    P += [
        ts("Dòng log nhận / s theo service (sau lọc)",
           [prom('sum by (site, service) (rate(loki_process_custom_log_lines_total[2m]))', "{{site}} · {{service}}")],
           pos(0, y, 12, 8), stack=True),
        ts("Nhiễu đã lọc tại Alloy biên (dòng / s)",
           [prom('sum by (reason) (rate(loki_process_dropped_lines_total{site="edge"}[2m]))', "{{reason}}")],
           pos(12, y, 12, 8), stack=True,
           desc="storm_internal_info = INFO nội bộ Storm/ZooKeeper của LocalCluster trong gateway (~650 dòng/phút/gateway)."),
    ]
    y += 8
    P += [
        ts("Alloy → Loki: gửi / thử lại / rơi (dòng/s)",
           [prom('sum by (site, component_id) (rate(loki_write_sent_entries_total[2m]))', "gửi {{site}} · {{component_id}}"),
            prom('sum by (site, component_id) (rate(loki_write_batch_retries_total[2m]))', "thử lại {{site}} · {{component_id}}", ref="B"),
            prom('sum by (site, component_id) (rate(loki_write_dropped_entries_total[2m]))', "rơi {{site}} · {{component_id}}", ref="C")],
           pos(0, y, 12, 7),
           desc="loki.write.cloud có WAL trên đĩa: mất WAN thì 'thử lại' tăng, 'gửi' về 0, rồi bù lại khi có kết nối — 'rơi' phải luôn 0."),
        ts("Loki nhận (byte / s)",
           [prom('sum by (site) (rate(loki_distributor_bytes_received_total[2m]))', "{{site}}")],
           pos(12, y, 12, 7), unit="Bps"),
    ]
    y += 7
    P += [
        ts("Loki cloud → S3: yêu cầu / s (theo thao tác, mã trả về)",
           [prom('sum by (operation, status_code) (rate(loki_s3_request_duration_seconds_count{site="cloud"}[5m]))',
                 "{{operation}} {{status_code}}")],
           pos(0, y, 12, 7), stack=True,
           desc="PutObject = đẩy khối log/chỉ mục lên S3 (IAM role, không key). GetObject 500 lúc khởi động = file chưa tồn tại (NoSuchKey), không phải lỗi."),
        ts("Dữ liệu log đã cất lên S3 (byte / phút)",
           [prom('sum(rate(loki_chunk_store_stored_chunk_bytes_total{site="cloud"}[10m])) * 60', "khối log nén")],
           pos(12, y, 12, 7), unit="bytes"),
    ]
    y += 7
    P.append(row("Đường trace: gateway → Alloy (đệm đĩa) → Jaeger cloud", y)); y += 1
    P += [
        ts("Span gửi lên Jaeger / s",
           [prom('sum(rate(otelcol_exporter_sent_spans_total{site="edge"}[2m]))', "đã gửi"),
            prom('sum(rate(otelcol_exporter_send_failed_spans_total{site="edge"}[2m])) or vector(0)', "lỗi", ref="B"),
            prom('sum(rate(otelcol_receiver_accepted_spans_total{site="edge"}[2m]))', "nhận từ gateway", ref="C")],
           pos(0, y, 12, 7)),
        ts("Hàng đợi span trên đĩa",
           [prom('max(otelcol_exporter_queue_size{site="edge"})', "đang chờ"),
            prom('max(otelcol_exporter_queue_capacity{site="edge"})', "sức chứa", ref="B")],
           pos(12, y, 12, 7), desc="Tăng khi WAN/Jaeger đứt — span không mất, gửi tiếp khi kết nối lại."),
    ]
    y += 7
    jt = {"datasource": JAEGER, "refId": "A", "queryType": "search", "service": "fog-gateway", "limit": 20}
    P.append({"type": "table", "title": "Trace gần nhất của gateway (Jaeger cloud) — bấm Trace ID để mở",
              "id": nid(), "gridPos": pos(0, y, 24, 9), "datasource": JAEGER, "targets": [jt],
              "fieldConfig": {"defaults": {}, "overrides": []}, "options": {"showHeader": True}})
    y += 9
    P.append(text("Đường tắt", """
| | |
|---|---|
| Prometheus | <http://localhost:9090> · luật: <http://localhost:9090/alerts> |
| Alertmanager | <http://localhost:9193> |
| Alloy (pipeline biên) | <http://localhost:12345> |
| Explore log | Grafana → Explore → **LokiEdge** (24 giờ, xem được khi mất WAN) / **LokiCloud** (S3, 90 ngày, cả biên lẫn cloud) |
| Explore trace | Grafana → Explore → **JaegerCloud** → service `fog-gateway` / `fog-cloud` |
""", pos(0, y, 24, 6)))
    return dashboard("fog-observability", "Fog IoT — Hệ giám sát, cảnh báo & trace", P,
                     tags=("observability",), refresh="30s")


if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name, d in [("fog-overview", overview()), ("fog-containers", containers()),
                    ("fog-logs", logs_dash()), ("fog-observability", observability())]:
        (OUT / f"{name}.json").write_text(json.dumps(d, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"  {name}.json  ({len(d['panels'])} panel)")
