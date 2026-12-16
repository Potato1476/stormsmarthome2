#!/usr/bin/env python3
"""
AIOPS-REPLAY — đánh giá tầng AIOps bằng replay tất định (không cần EC2).

Hai phần, dùng CHUNG mã nguồn với hệ chạy thật (import từ fog-monitoring/aiops):

  A. EDGE — quét cấu hình detector biên trên đúng kịch bản đã đo 2026-07-05
     (20 spike 720 W tiêm theo lịch thật trong anomaly_gt.json, nền 40 nhà
     ~120 W dao động 90-140 W, σ≈3-4 W như log alerts.log ghi nhận).
     So v1 (z=3.0, cooldown mù) với từng sửa đổi cộng dồn → precision/recall.

  B. OPS — phát lại 3 kịch bản hạ tầng tham số hoá bằng SỐ ĐO THẬT:
       wan_outage    : queue 0→1440 batch trong 30' (KB2), xả 137 s
       cloud_degraded: flush latency trôi chậm 800 ms → 20 s
       healthy       : 1 giờ vận hành khoẻ (đếm báo động giả)
     So fog-controller v1 (ngưỡng tĩnh trên metric chết) với engine AIOps v2
     (baseline động + CUSUM + dự báo Holt) → thời gian phát hiện, lead time,
     số lần leo thang sai, tỉ lệ nén cảnh báo thành incident.

Chạy:  python3 tools/aiops_replay.py [--out results/remeasure/aiops]
"""
import argparse
import csv
import json
import os
import random
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "fog-monitoring", "aiops"))

from aiops.analyze import Analyzer                       # noqa: E402
from aiops.edge_detector import (CooldownGate, EdgeAnomalyDetector,  # noqa: E402
                                 SEV_CRITICAL)
from aiops.monitor import Signal                         # noqa: E402
from aiops.plan import Planner                           # noqa: E402

SEED = 20260705  # ngày phiên đo gốc — thay đổi seed là thay đổi thí nghiệm


# ═══════════════════════════ PHẦN A — EDGE DETECTOR ═══════════════════════════

# Cấu hình quét: mỗi dòng thêm đúng MỘT sửa đổi so với dòng trước (ablation).
EDGE_CONFIGS = [
    ("v1: z=3.0, cooldown mù (như phiên đo 2026-07-05)",
     dict(z=3.0, floor=0.0, ceiling=2500.0, sev_aware=False)),
    ("+ nâng z lên 4.5",
     dict(z=4.5, floor=0.0, ceiling=2500.0, sev_aware=False)),
    ("+ sàn tuyệt đối 150 W (spike floor)",
     dict(z=4.5, floor=150.0, ceiling=2500.0, sev_aware=False)),
    ("+ cooldown phân cấp severity (v2 mặc định)",
     dict(z=4.5, floor=150.0, ceiling=2500.0, sev_aware=True)),
    ("v2 + hard ceiling 500 W (biết công suất danh định)",
     dict(z=4.5, floor=150.0, ceiling=500.0, sev_aware=True)),
]

DURATION = 600          # s — trùng phiên đo gốc
N_HOUSES = 40           # trùng publisher send_all.sh
PLUGS_PER_HOUSE = 3
BASE_W = 120.0          # nền ~120 W (BAO_CAO_ANOMALY_FOG §2)
NOISE_STD = 4.0         # σ nhiễu nền 3-4 W
EXCURSION_P = 0.03      # xác suất dao động tự nhiên ±10-20 W (90-140 W envelope)
SPIKE_W = 720.0
MATCH_TOL = 30.0        # s — cửa sổ khớp cảnh báo ↔ ground-truth


def load_gt_schedule():
    """Lịch spike THẬT từ phiên đo (thời điểm tương đối + thiết bị)."""
    with open(os.path.join(ROOT, "results/remeasure/anomaly/anomaly_gt.json")) as f:
        gt = json.load(f)
    t0 = gt["start"]
    return [(s["ts"] - t0, f'{s["houseId"]}:{s["householdId"]}:{s["plugId"]}')
            for s in gt["spikes"]]


def simulate_stream(schedule):
    """Sinh luồng đọc tất định: [(t, device_key, watt)] — 1 Hz mỗi thiết bị."""
    rng = random.Random(SEED)
    spikes_at = {}
    for t_rel, dev in schedule:
        spikes_at.setdefault((int(t_rel), dev), SPIKE_W)
    stream = []
    devices = [f"{h}:0:{p}" for h in range(N_HOUSES) for p in range(PLUGS_PER_HOUSE)]
    for t in range(DURATION):
        for dev in devices:
            v = spikes_at.get((t, dev))
            if v is None:
                v = BASE_W + rng.gauss(0, NOISE_STD)
                if rng.random() < EXCURSION_P:
                    v += rng.choice([-1, 1]) * rng.uniform(10, 20)
            stream.append((t, dev, v))
    return stream


def score_edge(alerts, schedule):
    """Chấm điểm đúng logic tools/anomaly_score.py (khớp thiết bị ± MATCH_TOL)."""
    alerts = [dict(a, used=False) for a in alerts]
    tp, fn, lat = 0, 0, []
    for t_rel, dev in schedule:
        cand = [a for a in alerts
                if not a["used"] and a["dev"] == dev and abs(a["t"] - t_rel) <= MATCH_TOL]
        if cand:
            cand.sort(key=lambda a: abs(a["t"] - t_rel))
            cand[0]["used"] = True
            tp += 1
            lat.append(cand[0]["t"] - t_rel)
        else:
            fn += 1
    fp = sum(1 for a in alerts if not a["used"])
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    f1 = (2 * prec * rec / (prec + rec)) if prec + rec else 0.0
    return dict(alerts=len(alerts), tp=tp, fp=fp, fn=fn,
                precision=prec, recall=rec, f1=f1,
                fpr_per_min=fp / (DURATION / 60.0),
                mean_latency=(sum(lat) / len(lat)) if lat else float("nan"))


def run_edge_sweep(out_dir):
    schedule = load_gt_schedule()
    stream = simulate_stream(schedule)
    rows = []
    for label, cfg in EDGE_CONFIGS:
        det = EdgeAnomalyDetector(alpha=0.3, z_threshold=cfg["z"],
                                  hard_ceiling=cfg["ceiling"], warmup=20,
                                  spike_floor_w=cfg["floor"])
        gate = CooldownGate(cooldown_sec=60, severity_aware=cfg["sev_aware"])
        alerts = []
        for t, dev, v in stream:
            r = det.update(dev, v)
            if r.anomaly and gate.admit(dev, t, r.severity):
                alerts.append({"t": t, "dev": dev,
                               "sev": "CRIT" if r.severity == SEV_CRITICAL else "WARN"})
        rows.append({"config": label, **score_edge(alerts, schedule)})

    with open(os.path.join(out_dir, "edge_sweep.csv"), "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)

    print("\n══════ A. EDGE DETECTOR — quét cấu hình (20 spike thật, nền 120 nhà·plug) ══════")
    print(f"{'cấu hình':58s} {'alerts':>6} {'TP':>3} {'FP':>4} {'FN':>3} "
          f"{'prec':>6} {'recall':>6} {'F1':>6} {'FP/phút':>8}")
    for r in rows:
        print(f"{r['config']:58s} {r['alerts']:6d} {r['tp']:3d} {r['fp']:4d} {r['fn']:3d} "
              f"{r['precision']:6.3f} {r['recall']:6.3f} {r['f1']:6.3f} {r['fpr_per_min']:8.2f}")
    return rows


# ═══════════════════════════ PHẦN B — OPS / MAPE-K ════════════════════════════

POLL = 15  # s — trùng POLL_SEC production

# Tín hiệu rút gọn cho replay (đặc tả trùng aiops.monitor.SIGNALS)
OPS_SIGNALS = {
    "queue_depth": Signal(query="", warn_abs=30, crit_abs=300,
                          forecastable=True, unit="batch"),
    "flush_latency_ms": Signal(query="", warn_abs=5000, crit_abs=15000,
                               forecastable=True, unit="ms"),
    "cloud_capacity": Signal(query="", warn_abs=0.60, crit_abs=0.85),
    "cloud_fail_rate": Signal(query="", warn_abs=5, crit_abs=50, unit="fail/s"),
}


def gen_trace(scenario, total=3600):
    """Chuỗi mẫu poll 15s: mỗi phần tử {signal: value}. Tham số từ số đo thật:
    KB2: queue +0,8 batch/s khi WAN đứt (1440/1800 s), xả 10,5 batch/s (137 s)."""
    rng = random.Random(SEED + zlib.crc32(scenario.encode()) % 1000)
    trace, queue = [], 0.0
    fault_start = 900
    for i in range(total // POLL):
        t = i * POLL
        flush = rng.gauss(800, 80)
        cap = max(0.0, rng.gauss(0.05, 0.01))   # cloud fog nhàn rỗi (KB1 đo 5-20%)
        if scenario == "wan_outage":
            if fault_start <= t < fault_start + 1800:
                queue += 0.8 * POLL
                flush = rng.gauss(800, 80)       # flush timeout->queue, latency không đổi
            elif t >= fault_start + 1800 and queue > 0:
                queue = max(0.0, queue - 10.5 * POLL)
        elif scenario == "cloud_degraded":
            if t >= fault_start:
                k = (t - fault_start) / POLL
                flush = min(20000, 800 * (1.015 ** k)) * rng.uniform(0.95, 1.05)
        trace.append({"queue_depth": queue, "flush_latency_ms": flush,
                      "cloud_capacity": cap, "cloud_fail_rate": 0.0,
                      "publish_rate": rng.gauss(2.2, 0.2),
                      "ingest_rate": rng.gauss(240, 10)})
    return trace


def v1_vote(sample):
    """Analyze của fog-controller v1: ngưỡng tĩnh trên 2 metric cloud (nguyên trạng)."""
    fail, cap = sample["cloud_fail_rate"], sample["cloud_capacity"]
    if fail > 50 or cap > 0.85:
        return "CRITICAL"
    if fail > 5 or cap > 0.60:
        return "DEGRADED"
    return "NORMAL"


def run_ops_scenario(scenario, out_dir):
    # cloud_degraded cần 90' để flush latency trôi tới ngưỡng nguy hiểm 15 s
    trace = gen_trace(scenario, total=5400 if scenario == "cloud_degraded" else 3600)
    fault_start = 900 if scenario != "healthy" else None

    # v1: ngưỡng tĩnh + hysteresis
    p1, v1_first = Planner(), None
    # v2: engine AIOps (cùng mã với production)
    analyzer = Analyzer(OPS_SIGNALS, warmup=12, horizon=8)
    p2 = Planner()
    from aiops.correlate import IncidentManager
    inc = IncidentManager()
    v2_first, v2_first_detector = None, None
    crit_cross = None
    timeline = []

    for i, sample in enumerate(trace):
        t = i * POLL
        m1, _ = p1.decide(v1_vote(sample))
        if v1_first is None and m1 != "NORMAL":
            v1_first = t

        assessments = analyzer.observe(sample)
        m2, _ = p2.decide(Analyzer.vote(assessments))
        inc.observe(t, m2, assessments)
        if v2_first is None and m2 != "NORMAL":
            v2_first = t
            fired = [a for a in assessments.values() if a.severity != "NONE"]
            v2_first_detector = fired[0].detector if fired else "?"
        if crit_cross is None and (sample["queue_depth"] >= 300
                                   or sample["flush_latency_ms"] >= 15000):
            crit_cross = t
        timeline.append({"t": t, **{k: round(v, 1) for k, v in sample.items()},
                         "mode_v1": m1, "mode_v2": m2})

    path = os.path.join(out_dir, f"ops_{scenario}.csv")
    with open(path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=timeline[0].keys())
        w.writeheader()
        w.writerows(timeline)

    return {"scenario": scenario, "fault_start": fault_start,
            "v1_detect": v1_first, "v2_detect": v2_first,
            "v2_detector": v2_first_detector, "crit_cross": crit_cross,
            "v2_ttd": (v2_first - fault_start) if (v2_first is not None and fault_start) else None,
            "v2_lead": (crit_cross - v2_first) if (v2_first is not None and crit_cross) else None,
            "raw_events": inc.total_raw_events, "incidents": inc.incident_count,
            "timeline": timeline}


def run_ops(out_dir):
    print("\n══════ B. VÒNG MAPE-K — v1 (ngưỡng tĩnh, metric chết) vs v2 (AIOps) ══════")
    results = []
    for sc in ("wan_outage", "cloud_degraded", "healthy"):
        r = run_ops_scenario(sc, out_dir)
        results.append(r)
        if sc == "healthy":
            print(f"{sc:16s}  v1 leo thang sai: {'CÓ' if r['v1_detect'] is not None else '0'}"
                  f" | v2 leo thang sai: {'CÓ lúc t=' + str(r['v2_detect']) if r['v2_detect'] is not None else '0'}"
                  f" | incident: {r['incidents']}")
        else:
            print(f"{sc:16s}  sự cố t={r['fault_start']}s"
                  f" | v1 phát hiện: {('t=' + str(r['v1_detect']) + 's') if r['v1_detect'] is not None else 'KHÔNG BAO GIỜ'}"
                  f" | v2 phát hiện: t={r['v2_detect']}s ({r['v2_detector']},"
                  f" TTD {r['v2_ttd']}s, lead {r['v2_lead']}s trước ngưỡng nguy hiểm)"
                  f" | {r['raw_events']} sự kiện thô → {r['incidents']} incident")
    return results


# ═══════════════════════════════ ĐỒ THỊ ═══════════════════════════════════════

def plot_ops(results, out_dir):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("(bỏ qua đồ thị: không có matplotlib)")
        return
    mode_ord = {"NORMAL": 0, "DEGRADED": 1, "CRITICAL": 2}
    for r in results:
        if r["scenario"] == "healthy":
            continue
        tl = r["timeline"]
        t = [row["t"] / 60 for row in tl]
        sig = "queue_depth" if r["scenario"] == "wan_outage" else "flush_latency_ms"
        fig, ax1 = plt.subplots(figsize=(9, 4.2))
        ax1.plot(t, [row[sig] for row in tl], color="#1f77b4", lw=1.6,
                 label=f"{sig} (tín hiệu)")
        ax1.set_xlabel("phút")
        ax1.set_ylabel(sig)
        ax2 = ax1.twinx()
        ax2.step(t, [mode_ord[row["mode_v2"]] for row in tl], where="post",
                 color="#d62728", lw=1.8, label="mode v2 (AIOps)")
        ax2.step(t, [mode_ord[row["mode_v1"]] for row in tl], where="post",
                 color="#7f7f7f", lw=1.4, ls="--", label="mode v1 (tĩnh)")
        ax2.set_yticks([0, 1, 2], ["NORMAL", "DEGRADED", "CRITICAL"])
        ax2.set_ylim(-0.15, 2.6)
        if r["fault_start"]:
            ax1.axvline(r["fault_start"] / 60, color="k", ls=":", lw=1)
            ax1.text(r["fault_start"] / 60, ax1.get_ylim()[1] * 0.95, " sự cố",
                     va="top", fontsize=8)
        h1, l1 = ax1.get_legend_handles_labels()
        h2, l2 = ax2.get_legend_handles_labels()
        ax1.legend(h1 + h2, l1 + l2, loc="upper left", fontsize=8)
        ax1.set_title(f"AIOps replay — {r['scenario']}: v2 phát hiện t+{r['v2_ttd']}s "
                      f"({r['v2_detector']}), v1 không phát hiện")
        fig.tight_layout()
        p = os.path.join(out_dir, "img", f"aiops_{r['scenario']}.png")
        fig.savefig(p, dpi=130)
        plt.close(fig)
        print(f"📈 {p}")


def plot_edge(rows, out_dir):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return
    labels = [f"C{i+1}" for i in range(len(rows))]
    x = range(len(rows))
    fig, ax = plt.subplots(figsize=(9, 4.2))
    w = 0.27
    ax.bar([i - w for i in x], [r["precision"] for r in rows], w, label="Precision",
           color="#1f77b4")
    ax.bar(list(x), [r["recall"] for r in rows], w, label="Recall", color="#2ca02c")
    ax.bar([i + w for i in x], [r["f1"] for r in rows], w, label="F1", color="#d62728")
    ax.set_xticks(list(x), labels)
    ax.set_ylim(0, 1.05)
    ax.set_title("Detector biên: v1 → v2 (ablation từng sửa đổi cộng dồn)")
    ax.legend()
    for i, r in enumerate(rows):
        ax.text(i, max(r["precision"], r["recall"], r["f1"]) + 0.03,
                f"FP={r['fp']}", ha="center", fontsize=8)
    fig.tight_layout()
    p = os.path.join(out_dir, "img", "aiops_edge_sweep.png")
    fig.savefig(p, dpi=130)
    plt.close(fig)
    print(f"📈 {p}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="results/remeasure/aiops")
    args = ap.parse_args()
    out_dir = os.path.join(ROOT, args.out)
    os.makedirs(os.path.join(out_dir, "img"), exist_ok=True)

    edge_rows = run_edge_sweep(out_dir)
    ops_results = run_ops(out_dir)
    plot_edge(edge_rows, out_dir)
    plot_ops(ops_results, out_dir)

    summary = {"edge": edge_rows,
               "ops": [{k: v for k, v in r.items() if k != "timeline"}
                       for r in ops_results]}
    with open(os.path.join(out_dir, "summary.json"), "w") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    print(f"\n📁 Kết quả: {out_dir} (edge_sweep.csv, ops_*.csv, summary.json, img/)")


if __name__ == "__main__":
    main()
