#!/usr/bin/env python3
"""
SLO-REPLAY — so luật burn-rate (slo-rules.yml) với luật ngưỡng thô legacy
(alert-rules.yml) trên CÙNG các kịch bản ops_*.csv, bằng CHÍNH bộ đánh giá
PromQL của Prometheus. Không viết lại công thức bằng Python: biểu thức và `for`
của từng luật lấy từ /api/v1/rules của một Prometheus đã nạp đúng hai file luật.

NGUỒN DỮ LIỆU — nói rõ để không ai đọc nhầm:
  ops_*.csv là kịch bản THAM SỐ HOÁ do tools/aiops_replay.py sinh (seed 20260705,
  ghi ngày 2026-10-05) từ số đo thật (KB2: hàng đợi 0→1440 batch trong 30', xả
  137 s). KHÔNG phải chuỗi ghi trực tiếp từ Prometheus. Chúng có trước luật
  burn-rate, nên không thể đã bị nắn cho có lợi cho luật này.

Biến đổi CSV → metric (giả định ghi rõ):
  queue_depth      → fog_gateway_store_queue_size, CHIA ĐỀU cho 8 gateway gw-01..08.
                     1440 của KB2 là TỔNG cả cụm, còn luật legacy xét TỪNG gateway
                     (sum by gateway_id) — đặt nguyên vào một gateway sẽ làm luật
                     legacy vượt ngưỡng nhanh gấp 8 lần thực tế.
  cloud_fail_rate  → counter topology_stats_failed = tích luỹ rate × 15 s
  Đệm 6 giờ hàng đợi rỗng trước t = 0 — đúng giả định "hệ khoẻ trước sự cố" của
  chính kịch bản — để cửa sổ 6h có đủ lịch sử.

KHÔNG đánh giá được (thiếu metric trong CSV, không bịa thêm):
  SLO delivery (không có fog_gateway_flush_total), GatewayDown và
  CloudExporterDown (không có metric up).

Chạy (cần Docker):
  python3 tools/slo_replay.py                         # SLO freshness 99% như slo-rules.yml
  python3 tools/slo_replay.py --freshness-objective 0.999
"""
import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RULES_DIR = os.path.join(ROOT, "fog-monitoring", "prometheus")
DATA_DIR = os.path.join(ROOT, "results", "remeasure", "aiops")
IMAGE = "prom/prometheus:v2.53.1"          # đúng image đang chạy trong docker-compose.gateway.yml
CONTAINER = "slo-replay-prom"
PORT = 19090
STEP = 15                                   # giây — nhịp scrape gateway và nhịp đánh giá luật
PAD = 6 * 3600                              # đệm lịch sử khoẻ cho cửa sổ 6h
GAP = 24 * 3600                             # cách các kịch bản đủ xa để cửa sổ không chồng
BASE = 1767225600                           # 2026-01-01T00:00Z — mốc tuỳ ý, cố định để tái lập
N_GW = 8
SCENARIOS = [  # (tên, file, fault_start giây — lấy từ summary.json của aiops_replay)
    ("healthy", "ops_healthy.csv", None),
    ("wan_outage", "ops_wan_outage.csv", 900),
    ("cloud_degraded", "ops_cloud_degraded.csv", 900),
]
LEGACY_NOT_EVALUABLE = {"GatewayDown", "CloudExporterDown"}


def sh(*args, check=True):
    return subprocess.run(args, check=check, capture_output=True, text=True)


def write_openmetrics(path):
    """CSV → OpenMetrics. Trả {tên kịch bản: (t0 epoch, t_cuối epoch, fault epoch|None)}."""
    windows = {}
    series = {f"gw-{i:02d}": [] for i in range(1, N_GW + 1)}
    failed = []
    fail_acc = 0.0
    for k, (name, fname, fault) in enumerate(SCENARIOS):
        rows = list(csv.DictReader(open(os.path.join(DATA_DIR, fname))))
        t0 = BASE + k * GAP + PAD
        for t in range(t0 - PAD, t0, STEP):                     # đệm: hệ khoẻ
            for gw in series:
                series[gw].append((t, 0.0))
            failed.append((t, fail_acc))
        for r in rows:
            t = t0 + int(float(r["t"]))
            q = float(r["queue_depth"]) / N_GW
            for gw in series:
                series[gw].append((t, q))
            fail_acc += float(r["cloud_fail_rate"]) * STEP
            failed.append((t, fail_acc))
        windows[name] = (t0, t0 + int(float(rows[-1]["t"])), None if fault is None else t0 + fault)
    with open(path, "w") as f:
        f.write("# TYPE fog_gateway_store_queue_size gauge\n")
        for gw, pts in series.items():
            for t, v in pts:
                f.write(f'fog_gateway_store_queue_size{{gateway_id="{gw}"}} {v} {t}\n')
        f.write("# TYPE topology_stats_failed counter\n")
        for t, v in failed:
            f.write(f"topology_stats_failed_total {v} {t}\n")
        f.write("# EOF\n")
    return windows


def api(path, **params):
    url = f"http://127.0.0.1:{PORT}{path}?{urllib.parse.urlencode(params)}"
    with urllib.request.urlopen(url, timeout=60) as r:
        return json.load(r)


def wait_ready(timeout=60):
    for _ in range(timeout):
        try:
            urllib.request.urlopen(f"http://127.0.0.1:{PORT}/-/ready", timeout=2)
            return
        except Exception:
            time.sleep(1)
    raise SystemExit("Prometheus tạm không lên — xem: docker logs " + CONTAINER)


def firing_episodes(points, for_sec):
    """Các đợt cảnh báo theo đúng ngữ nghĩa `for`: điều kiện đúng LIÊN TỤC ≥ for_sec.
    points: danh sách epoch mà biểu thức cảnh báo có kết quả (tức điều kiện đúng).
    Trả [(lúc bắt đầu firing, lúc hết)]."""
    eps, run = [], []
    for t in sorted(points):
        if run and t - run[-1] > STEP + 1:
            eps.append(run); run = []
        run.append(t)
    if run:
        eps.append(run)
    out = []
    for r in eps:
        if r[-1] - r[0] >= for_sec:
            out.append((r[0] + for_sec, r[-1]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--freshness-objective", type=float, default=None,
                    help="ghi đè mục tiêu SLO freshness (mặc định: giá trị trong slo-rules.yml)")
    ap.add_argument("--out", default=os.path.join(DATA_DIR, "slo"))
    ap.add_argument("--keep", action="store_true", help="giữ thư mục làm việc để xem lại")
    a = ap.parse_args()

    work = tempfile.mkdtemp(prefix="slo-replay-")
    os.chmod(work, 0o777)
    rules = os.path.join(work, "rules"); os.makedirs(rules)
    shutil.copy(os.path.join(RULES_DIR, "alert-rules.yml"), rules)
    slo_text = open(os.path.join(RULES_DIR, "slo-rules.yml")).read()
    marker = "labels: { slo: freshness }\n        expr: vector(0.99)"
    objective = 0.99
    if a.freshness_objective is not None:
        if marker not in slo_text:
            raise SystemExit("Không tìm thấy mục tiêu freshness trong slo-rules.yml để ghi đè.")
        slo_text = slo_text.replace(marker, f"labels: {{ slo: freshness }}\n        expr: vector({a.freshness_objective})")
        objective = a.freshness_objective
    open(os.path.join(rules, "slo-rules.yml"), "w").write(slo_text)
    open(os.path.join(work, "prometheus.yml"), "w").write(
        "global:\n  scrape_interval: 15s\n  evaluation_interval: 15s\n"
        "rule_files:\n  - /w/rules/alert-rules.yml\n  - /w/rules/slo-rules.yml\n")

    print(f"[slo-replay] thư mục làm việc: {work}")
    windows = write_openmetrics(os.path.join(work, "in.om"))
    sh("docker", "rm", "-f", CONTAINER, check=False)
    try:
        print("[slo-replay] 1/4 CSV → TSDB (promtool create-blocks-from openmetrics)")
        sh("docker", "run", "--rm", "--user", "root", "-v", f"{work}:/w", "--entrypoint", "promtool",
           IMAGE, "tsdb", "create-blocks-from", "openmetrics", "/w/in.om", "/w/data")

        print("[slo-replay] 2/4 Prometheus tạm nạp TSDB + 2 file luật")
        sh("docker", "run", "-d", "--user", "root", "--name", CONTAINER, "-p", f"127.0.0.1:{PORT}:9090",
           "-v", f"{work}:/w", IMAGE, "--config.file=/w/prometheus.yml",
           "--storage.tsdb.path=/w/data", "--storage.tsdb.retention.time=100y")
        wait_ready()

        start = BASE - 60
        end = BASE + (len(SCENARIOS) - 1) * GAP + PAD + 2 * 3600
        print("[slo-replay] 3/4 backfill recording rule SLO (promtool create-blocks-from rules)")
        sh("docker", "run", "--rm", "--user", "root", "--network", f"container:{CONTAINER}",
           "-v", f"{work}:/w", "--entrypoint", "promtool", IMAGE, "tsdb", "create-blocks-from", "rules",
           f"--start={start}", f"--end={end}", "--eval-interval=15s",
           "--url=http://localhost:9090", "--output-dir=/w/rec", "/w/rules/slo-rules.yml")
        sh("docker", "stop", CONTAINER)
        for blk in os.listdir(os.path.join(work, "rec")):
            shutil.move(os.path.join(work, "rec", blk), os.path.join(work, "data", blk))
        sh("docker", "start", CONTAINER)
        wait_ready()

        print("[slo-replay] 4/4 đánh giá từng luật cảnh báo trên từng kịch bản")
        groups = api("/api/v1/rules", type="alert")["data"]["groups"]
        alerts = [r for g in groups for r in g["rules"]]
        results = []
        for name, (t0, t1, fault) in windows.items():
            for r in alerts:
                kind = "legacy" if r.get("labels", {}).get("legacy") == "true" else "slo"
                row = {"scenario": name, "rule": r["name"], "kind": kind, "for_sec": int(r["duration"])}
                if r["name"] in LEGACY_NOT_EVALUABLE:
                    row.update(evaluable=False, episodes=None, first_fire_s=None, ttd_s=None, series=None)
                    results.append(row); continue
                q = api("/api/v1/query_range", query=r["query"], start=t0 - 60, end=t1 + 3600, step=STEP)
                eps_all = []
                for s in q["data"]["result"]:
                    pts = [int(float(v[0])) for v in s["values"]]
                    for e in firing_episodes(pts, row["for_sec"]):
                        eps_all.append((e, s["metric"].get("slo") or s["metric"].get("gateway_id") or ""))
                first = min((e[0][0] for e in eps_all), default=None)
                row.update(evaluable=True, episodes=len(eps_all),
                           series=sorted({lbl for _, lbl in eps_all}),
                           first_fire_s=None if first is None else first - t0,
                           ttd_s=None if (first is None or fault is None) else first - fault)
                results.append(row)
    finally:
        sh("docker", "rm", "-f", CONTAINER, check=False)
        if not a.keep:
            shutil.rmtree(work, ignore_errors=True)

    os.makedirs(a.out, exist_ok=True)
    tag = f"freshness{str(objective).replace('.', '')}"
    jpath = os.path.join(a.out, f"slo_replay_{tag}.json")
    json.dump({"freshness_objective": objective, "results": results}, open(jpath, "w"),
              ensure_ascii=False, indent=1)
    print(f"\nSLO freshness = {objective}")
    print(f"{'kịch bản':15} {'luật':20} {'loại':7} {'đợt':>4} {'phát sau sự cố':>16}")
    for r in results:
        if not r["evaluable"]:
            ttd = "không đánh giá được"
        elif r["episodes"] == 0:
            ttd = "—"
        elif r["ttd_s"] is None:
            ttd = f"BÁO GIẢ ({r['episodes']} đợt)"
        else:
            ttd = f"{r['ttd_s']} s"
        eps = "" if r["episodes"] is None else r["episodes"]
        print(f"{r['scenario']:15} {r['rule']:20} {r['kind']:7} {eps!s:>4} {ttd:>16}")
    print(f"\n→ {jpath}")


if __name__ == "__main__":
    sys.exit(main())
