#!/usr/bin/env python3
"""
AIOPS-BENCHMARK — bộ chấm điểm phát hiện bất thường trên DỮ LIỆU DEBS THẬT.

Khác aiops_replay.py (nền Gaussian tự sinh — đủ cho ablation nhanh nhưng dễ bị
phản biện "tự chấm trên nhiễu tự giả định"), benchmark này lấy trace công suất
THẬT từ dataset DEBS smart plugs (~/iot-data-publisher/data-file, cùng nguồn
với publisher của mọi phiên đo) — gồm cả chu kỳ đóng/ngắt tủ lạnh, bếp chạy
ngắt quãng — rồi tiêm 4 LOẠI LỖI có nhãn theo khoảng thời gian:

  spike    — xung công suất đột biến (chập/quá dòng): K mẫu liên tiếp ở mức
             max(600 W, 4×p99 của chính thiết bị)
  stuck    — cảm biến kẹt giá trị (sensor failure): đóng băng M phút
  drift    — trôi hiệu chuẩn: nhân dần 1,0 → 2,5 trong M phút
  dropout  — mất tín hiệu: xoá mẫu trong M phút

Hai loại sau CỐ TÌNH nằm ngoài tầm với của z-score điểm đơn — benchmark phải
đo được cả cái detector KHÔNG thấy, không chỉ cái nó thấy.

Chấm điểm mức SỰ KIỆN (event-based): một lỗi được phát hiện nếu có >=1 cảnh
báo cho đúng thiết bị trong [start, end + tol]; cảnh báo ngoài mọi cửa sổ lỗi
của thiết bị là FP. Lưu ý trung thực: phần "nền" là dữ liệu thật chưa gán
nhãn — có thể chứa bất thường tự nhiên, nên FP ở đây là CẬN TRÊN.

Dùng:
  python3 tools/aiops_benchmark.py build   # trích trace + tiêm lỗi (tất định)
  python3 tools/aiops_benchmark.py eval    # chấm detector EWMA v1/v2
  python3 tools/aiops_benchmark.py all     # cả hai (mặc định)
"""
import argparse
import csv
import gzip
import json
import os
import random
import sys
from collections import defaultdict

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "fog-monitoring", "aiops"))

from aiops.edge_detector import CooldownGate, EdgeAnomalyDetector  # noqa: E402

SEED = 20260725
DEBS_DIR = os.environ.get("DEBS_DIR",
                          os.path.expanduser("~/iot-data-publisher/data-file"))
DEFAULT_OUT = os.path.join(ROOT, "results/remeasure/aiops/benchmark")

# Tham số trích chọn
HOUSES = [1, 2, 3, 4, 5, 6, 7, 8]   # 8 nhà = đúng quy mô 8 gateway của KB1-A
DURATION = 7200                      # 2 giờ trace / thiết bị
MAX_DEVICES = 40
MIN_MEAN_W = 5.0                     # loại thiết bị tắt suốt cửa sổ
MIN_STD_W = 1.0                      # loại thiết bị phẳng tuyệt đối

# Tham số tiêm lỗi (tất định theo SEED)
N_PER_TYPE = 12
SPIKE_SAMPLES = 3
STUCK_SEC = 600
DRIFT_SEC = 900
DROPOUT_SEC = 600
MATCH_TOL = 60.0                     # s sau khi lỗi kết thúc vẫn tính là phát hiện


# ─────────────────────────────── BUILD ────────────────────────────────────────

def load_house_devices(house_id):
    """Đọc house-<id>.csv → {device_key: [(t_epoch, watt)]} (property=1, load)."""
    path = os.path.join(DEBS_DIR, f"house-{house_id}.csv")
    series = defaultdict(list)
    with open(path) as f:
        for row in csv.reader(f):
            if row[3] != "1":
                continue
            ts, val = int(row[1]), float(row[2])
            key = f"{row[6]}:{row[5]}:{row[4]}"  # house:household:plug
            series[key].append((ts, val))
    return series


def pick_window(points, duration):
    """Chọn cửa sổ `duration` giây HOẠT ĐỘNG nhất (tổng công suất lớn nhất),
    quét theo bước 30 phút — tránh vùng thiết bị tắt suốt."""
    if not points:
        return None
    t0, t1 = points[0][0], points[-1][0]
    if t1 - t0 < duration:
        return None
    best, best_sum = None, -1.0
    step = 1800
    idx = 0
    for start in range(t0, t1 - duration + 1, step):
        end = start + duration
        while idx < len(points) and points[idx][0] < start:
            idx += 1
        s, j = 0.0, idx
        while j < len(points) and points[j][0] < end:
            s += points[j][1]
            j += 1
        if s > best_sum:
            best_sum, best = s, start
    return best


def build(out_dir):
    rng = random.Random(SEED)
    os.makedirs(out_dir, exist_ok=True)
    devices = {}  # key -> list[(t_rel, watt)]
    print(f"[build] đọc DEBS từ {DEBS_DIR} (nhà {HOUSES})...")
    for h in HOUSES:
        series = load_house_devices(h)
        for key, pts in sorted(series.items()):
            pts.sort()
            start = pick_window(pts, DURATION)
            if start is None:
                continue
            win = [(t - start, v) for t, v in pts if start <= t < start + DURATION]
            if len(win) < DURATION / 10:
                continue
            vals = [v for _, v in win]
            mean = sum(vals) / len(vals)
            std = (sum((v - mean) ** 2 for v in vals) / len(vals)) ** 0.5
            if mean < MIN_MEAN_W or std < MIN_STD_W:
                continue
            devices[key] = win
            if len(devices) >= MAX_DEVICES:
                break
        if len(devices) >= MAX_DEVICES:
            break
    print(f"[build] chọn {len(devices)} thiết bị hoạt động, {DURATION}s/thiết bị")

    # Tiêm lỗi: mỗi loại N_PER_TYPE sự kiện, rải đều thiết bị, không chồng lấn
    labels = []
    busy = defaultdict(list)  # device -> [(start,end)] đã chiếm

    def free_slot(dev, dur_sec):
        for _ in range(50):
            s = rng.randint(600, DURATION - dur_sec - 60)
            if all(not (s < e2 + 120 and s + dur_sec + 120 > s2)
                   for s2, e2 in busy[dev]):
                busy[dev].append((s, s + dur_sec))
                return s
        return None

    keys = sorted(devices)

    def p99(dev):
        vals = sorted(v for _, v in devices[dev])
        return vals[int(0.99 * (len(vals) - 1))]

    for ftype in ("spike", "stuck", "drift", "dropout"):
        for _ in range(N_PER_TYPE):
            dev = rng.choice(keys)
            if ftype == "spike":
                s = free_slot(dev, 10)
                if s is None:
                    continue
                level = max(600.0, 4.0 * p99(dev))
                pts = devices[dev]
                n = 0
                for i, (t, v) in enumerate(pts):
                    if t >= s and n < SPIKE_SAMPLES:
                        pts[i] = (t, level)
                        n += 1
                    elif n >= SPIKE_SAMPLES:
                        break
                labels.append({"type": "spike", "device": dev, "start": s,
                               "end": s + 10, "level": round(level, 1)})
            elif ftype == "stuck":
                s = free_slot(dev, STUCK_SEC)
                if s is None:
                    continue
                pts = devices[dev]
                frozen = None
                for i, (t, v) in enumerate(pts):
                    if s <= t < s + STUCK_SEC:
                        if frozen is None:
                            frozen = v
                        pts[i] = (t, frozen)
                labels.append({"type": "stuck", "device": dev, "start": s,
                               "end": s + STUCK_SEC})
            elif ftype == "drift":
                s = free_slot(dev, DRIFT_SEC)
                if s is None:
                    continue
                pts = devices[dev]
                for i, (t, v) in enumerate(pts):
                    if s <= t < s + DRIFT_SEC:
                        k = 1.0 + 1.5 * (t - s) / DRIFT_SEC
                        pts[i] = (t, v * k)
                labels.append({"type": "drift", "device": dev, "start": s,
                               "end": s + DRIFT_SEC})
            elif ftype == "dropout":
                s = free_slot(dev, DROPOUT_SEC)
                if s is None:
                    continue
                devices[dev] = [(t, v) for t, v in devices[dev]
                                if not (s <= t < s + DROPOUT_SEC)]
                labels.append({"type": "dropout", "device": dev, "start": s,
                               "end": s + DROPOUT_SEC})

    # Ghi trace (gộp, sort theo thời gian) + nhãn
    trace_path = os.path.join(out_dir, "trace.csv.gz")
    rows = [(t, dev, v) for dev, pts in devices.items() for t, v in pts]
    rows.sort()
    with gzip.open(trace_path, "wt", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t_rel", "device", "watt"])
        for t, dev, v in rows:
            w.writerow([t, dev, round(v, 3)])
    with open(os.path.join(out_dir, "labels.json"), "w") as f:
        json.dump({"seed": SEED, "duration": DURATION, "houses": HOUSES,
                   "n_devices": len(devices), "faults": labels}, f, indent=1)
    by_type = defaultdict(int)
    for lb in labels:
        by_type[lb["type"]] += 1
    print(f"[build] {len(rows)} mẫu, {len(labels)} lỗi tiêm: {dict(by_type)}")
    print(f"[build] → {trace_path}, labels.json")


# ─────────────────────────────── EVAL ─────────────────────────────────────────

def load_benchmark(out_dir):
    with open(os.path.join(out_dir, "labels.json")) as f:
        meta = json.load(f)
    rows = []
    with gzip.open(os.path.join(out_dir, "trace.csv.gz"), "rt") as f:
        for r in csv.DictReader(f):
            rows.append((int(r["t_rel"]), r["device"], float(r["watt"])))
    return meta, rows


def score_events(alerts, faults):
    """Event-based: lỗi được phát hiện nếu có alert đúng thiết bị trong
    [start, end+tol]. Alert ngoài mọi cửa sổ lỗi (của thiết bị đó) là FP."""
    per_type = defaultdict(lambda: {"n": 0, "hit": 0})
    detected_lat = []
    windows = defaultdict(list)
    for fb in faults:
        windows[fb["device"]].append(fb)
        per_type[fb["type"]]["n"] += 1
    for fb in faults:
        hits = [t for t, dev in alerts
                if dev == fb["device"] and fb["start"] <= t <= fb["end"] + MATCH_TOL]
        if hits:
            per_type[fb["type"]]["hit"] += 1
            detected_lat.append(min(hits) - fb["start"])
    fp = sum(1 for t, dev in alerts
             if not any(fb["start"] <= t <= fb["end"] + MATCH_TOL
                        for fb in windows[dev]))
    tp = sum(v["hit"] for v in per_type.values())
    fn = sum(v["n"] - v["hit"] for v in per_type.values())
    prec = tp / (tp + fp) if tp + fp else float("nan")
    rec = tp / (tp + fn) if tp + fn else float("nan")
    return {"tp": tp, "fp": fp, "fn": fn, "precision": prec, "recall": rec,
            "f1": (2 * prec * rec / (prec + rec)) if prec + rec else 0.0,
            "mean_latency": (sum(detected_lat) / len(detected_lat))
                            if detected_lat else float("nan"),
            "per_type": {k: f"{v['hit']}/{v['n']}" for k, v in sorted(per_type.items())}}


DETECTORS = [
    ("EWMA v1 (z=3.0, cooldown mù)",
     dict(z=3.0, floor=0.0, ceiling=2500.0, sev_aware=False)),
    ("EWMA v2 (z=4.5, floor=150W, cooldown phân cấp)",
     dict(z=4.5, floor=150.0, ceiling=2500.0, sev_aware=True)),
]


def eval_detectors(out_dir):
    meta, rows = load_benchmark(out_dir)
    faults = meta["faults"]
    duration_min = meta["duration"] / 60.0
    results = []
    for label, cfg in DETECTORS:
        det = EdgeAnomalyDetector(alpha=0.3, z_threshold=cfg["z"],
                                  hard_ceiling=cfg["ceiling"], warmup=20,
                                  spike_floor_w=cfg["floor"])
        gate = CooldownGate(cooldown_sec=60, severity_aware=cfg["sev_aware"])
        alerts = []
        for t, dev, v in rows:
            r = det.update(dev, v)
            if r.anomaly and gate.admit(dev, t, r.severity):
                alerts.append((t, dev))
        sc = score_events(alerts, faults)
        sc["alerts"] = len(alerts)
        sc["fp_per_min"] = sc["fp"] / duration_min
        results.append({"detector": label, **sc})

    print(f"\n══════ BENCHMARK DEBS THẬT — {meta['n_devices']} thiết bị, "
          f"{len(faults)} lỗi ({meta['duration']}s) ══════")
    for r in results:
        print(f"\n▶ {r['detector']}")
        print(f"  alerts={r['alerts']}  TP={r['tp']} FP={r['fp']} FN={r['fn']}"
              f"  precision={r['precision']:.3f} recall={r['recall']:.3f}"
              f" F1={r['f1']:.3f}  FP/phút={r['fp_per_min']:.2f}")
        print(f"  recall theo loại lỗi: {r['per_type']}"
              f"  | trễ phát hiện TB: {r['mean_latency']:.1f}s"
              if r['mean_latency'] == r['mean_latency'] else
              f"  recall theo loại lỗi: {r['per_type']}")
    with open(os.path.join(out_dir, "eval_ewma.json"), "w") as f:
        json.dump(results, f, ensure_ascii=False, indent=1)
    print(f"\n📁 {out_dir}/eval_ewma.json")
    return results


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", nargs="?", default="all",
                    choices=["build", "eval", "all"])
    ap.add_argument("--out", default=DEFAULT_OUT)
    args = ap.parse_args()
    if args.cmd in ("build", "all"):
        build(args.out)
    if args.cmd in ("eval", "all"):
        eval_detectors(args.out)


if __name__ == "__main__":
    main()
