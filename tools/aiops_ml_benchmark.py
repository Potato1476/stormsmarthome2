#!/usr/bin/env python3
"""
AIOPS-ML-BENCHMARK — so sánh CÓ ĐỐI CHỨNG các họ phát hiện bất thường trên
benchmark DEBS thật (tools/aiops_benchmark.py build trước).

Câu hỏi phản biện cần trả lời bằng số: "chọn thống kê nhẹ (EWMA) cho biên là
quyết định có căn cứ hay là làm cho có?" — nên so 4 ứng viên trên CÙNG dữ
liệu, CÙNG cách chấm event-based, kèm CHI PHÍ tài nguyên mỗi mẫu (điều quyết
định tính khả thi trên Raspberry Pi):

  1. EWMA v2         — z-score + spike floor + cooldown phân cấp (đang chạy ở biên)
  2. EWMA v2.1       — v2 + 2 kênh rẻ nhắm đúng lớp lỗi v2 mù:
                         STUCK  : giá trị đóng băng (run-length) trên thiết bị
                                  vốn biến thiên
                         SILENCE: thiết bị im lặng bất thường (phát hiện dropout)
  3. IsolationForest — sklearn, học batch trên 30' đầu (giả định sạch) rồi
                       chấm streaming; đặc trưng [watt, |Δ|, mean5', std5', gap]
  4. Half-SpaceTrees — streaming AD thuần online (Tan 2011), cùng đặc trưng

Chấm: event-based (điểm nằm trong cửa sổ lỗi ±60 s), quét ngưỡng → đường
precision–recall; bảng điểm vận hành tại ngưỡng làm việc + µs/mẫu + RAM.

Chạy:  .venv-aiops/bin/python tools/aiops_ml_benchmark.py
"""
import json
import os
import random
import sys
import time
import tracemalloc
from collections import defaultdict, deque

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "fog-monitoring", "aiops"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from aiops.edge_detector import CooldownGate, EdgeAnomalyDetector  # noqa: E402
from aiops_benchmark import DEFAULT_OUT, MATCH_TOL, load_benchmark, score_events  # noqa: E402

SEED = 20260725
TRAIN_SEC = 1800          # 30' đầu mỗi thiết bị: giả định sạch để IForest học
ROLL_SEC = 300            # cửa sổ đặc trưng trượt 5'
STUCK_MIN_SEC = 240       # đóng băng >= 4' trên thiết bị vốn biến thiên -> STUCK
STUCK_EPS = 0.01          # |Δ| < eps coi là "giá trị y hệt"
SILENCE_FACTOR = 8        # im lặng > 8× median inter-arrival -> SILENCE
SILENCE_MIN_SEC = 120


# ─────────────────────────── đặc trưng chung ─────────────────────────────────

class FeatureState:
    """Đặc trưng trượt cho MỘT thiết bị: [watt, |Δ|, mean5', std5', gap_sec]."""

    def __init__(self):
        self.window = deque()   # (t, watt)
        self.sum = 0.0
        self.sumsq = 0.0
        self.last_t = None
        self.last_v = None

    def update(self, t, v):
        gap = 0.0 if self.last_t is None else t - self.last_t
        delta = 0.0 if self.last_v is None else abs(v - self.last_v)
        self.window.append((t, v))
        self.sum += v
        self.sumsq += v * v
        while self.window and self.window[0][0] < t - ROLL_SEC:
            _, old = self.window.popleft()
            self.sum -= old
            self.sumsq -= old * old
        n = len(self.window)
        mean = self.sum / n
        var = max(self.sumsq / n - mean * mean, 0.0)
        self.last_t, self.last_v = t, v
        return [v, delta, mean, var ** 0.5, gap]


# ─────────────────────── kênh STUCK + SILENCE (v2.1) ─────────────────────────

class StuckChannel:
    """Run-length giá trị y hệt trên thiết bị vốn biến thiên (std nền > 1 W).

    Thiết bị TẮT (0 W hằng) là bình thường — không báo khi giá trị đóng băng ở 0.
    Điều kiện "vốn biến thiên" phải chốt bằng std TẠI LÚC BẮT ĐẦU đóng băng:
    sau vài phút giá trị y hệt, EWMA variance đã co về 0 nên kiểm tra std hiện
    tại sẽ luôn trượt (lỗi đã đo được: recall stuck 0/6 trước khi sửa)."""

    def __init__(self):
        self.freeze_start = None
        self.frozen_v = None
        self.std_at_freeze = 0.0
        self.fired = False

    def update(self, t, v, baseline_std):
        if self.frozen_v is not None and abs(v - self.frozen_v) < STUCK_EPS:
            if (not self.fired and v > STUCK_EPS and self.std_at_freeze > 1.0
                    and t - self.freeze_start >= STUCK_MIN_SEC):
                self.fired = True
                return True
        else:
            self.freeze_start, self.frozen_v, self.fired = t, v, False
            self.std_at_freeze = baseline_std
        return False


class SilenceChannel:
    """Thiết bị im lặng > max(SILENCE_MIN_SEC, 8× nhịp phát median).

    Kiểm theo đồng hồ (mỗi tick), không theo mẫu đến — vì lỗi chính là KHÔNG
    có mẫu đến. Ở gateway Java tick này là trigger flush."""

    def __init__(self):
        self.gaps = deque(maxlen=64)
        self.last_t = None
        self.fired = False

    def on_sample(self, t):
        if self.last_t is not None:
            self.gaps.append(t - self.last_t)
        self.last_t = t
        self.fired = False

    def check(self, now):
        if self.fired or self.last_t is None or len(self.gaps) < 10:
            return False
        med = sorted(self.gaps)[len(self.gaps) // 2]
        if now - self.last_t > max(SILENCE_MIN_SEC, SILENCE_FACTOR * med):
            self.fired = True
            return True
        return False


# ─────────────────────────── Half-Space Trees ────────────────────────────────

class HalfSpaceTrees:
    """Streaming anomaly detection (Tan, Ting, Liu — IJCAI 2011), thuần Python.

    Rừng cây chia đôi không gian đặc trưng đã chuẩn hoá [0,1]^d; mỗi node đếm
    khối lượng (mass) của cửa sổ tham chiếu và cửa sổ hiện tại; điểm rơi vào
    vùng mass thấp là bất thường. Online hoàn toàn: không cần pha train."""

    def __init__(self, n_trees=25, depth=8, window=250, n_features=5, seed=SEED):
        self.rng = random.Random(seed)
        self.depth = depth
        self.window = window
        self.n_features = n_features
        self.count = 0
        self.trees = [self._build(0) for _ in range(n_trees)]
        self.mins = [float("inf")] * n_features
        self.maxs = [float("-inf")] * n_features

    def _build(self, d):
        if d >= self.depth:
            return {"leaf": True, "r": 0, "l": 0}
        q = self.rng.random()
        return {"leaf": False, "f": self.rng.randrange(self.n_features), "q": q,
                "r": 0, "l": 0,
                "lo": self._build(d + 1), "hi": self._build(d + 1)}

    def _norm(self, x):
        z = []
        for i, v in enumerate(x):
            self.mins[i] = min(self.mins[i], v)
            self.maxs[i] = max(self.maxs[i], v)
            rng = self.maxs[i] - self.mins[i]
            z.append(0.5 if rng <= 0 else (v - self.mins[i]) / rng)
        return z

    def score_and_learn(self, x):
        """Điểm bất thường (cao = lạ) rồi học mẫu. Trả về score chuẩn hoá ~[0,1]."""
        z = self._norm(x)
        total = 0.0
        for tree in self.trees:
            node, depth = tree, 0
            while not node["leaf"]:
                node = node["lo"] if z[node["f"]] < node["q"] else node["hi"]
                depth += 1
            total += node["r"] * (2 ** depth)  # mass tham chiếu, bù theo độ sâu
            node["l"] += 1
        self.count += 1
        if self.count % self.window == 0:  # hết cửa sổ: latest -> reference
            for tree in self.trees:
                stack = [tree]
                while stack:
                    n = stack.pop()
                    n["r"], n["l"] = n["l"], 0
                    if not n["leaf"]:
                        stack.extend((n["lo"], n["hi"]))
        max_mass = self.window * (2 ** self.depth) * len(self.trees)
        return 1.0 - min(total / max_mass, 1.0)  # mass thấp -> score cao


# ─────────────────────────────── detectors ───────────────────────────────────

def run_ewma(rows, z, floor, sev_aware, extra_channels=False):
    det = EdgeAnomalyDetector(alpha=0.3, z_threshold=z, hard_ceiling=2500.0,
                              warmup=20, spike_floor_w=floor)
    gate = CooldownGate(cooldown_sec=60, severity_aware=sev_aware)
    stuck = defaultdict(StuckChannel)
    silence = defaultdict(SilenceChannel)
    alerts = []
    devices_seen = set()
    next_tick = 60
    for t, dev, v in rows:
        devices_seen.add(dev)
        if extra_channels:
            silence[dev].on_sample(t)
        r = det.update(dev, v)
        fired = r.anomaly
        if extra_channels and not fired:
            std = max(det.states[dev][1], 0.0) ** 0.5
            fired = stuck[dev].update(t, v, std)
        if fired and gate.admit(dev, t, max(r.severity, 1)):
            alerts.append((t, dev))
        if extra_channels and t >= next_tick:  # tick 60 s như trigger flush
            for d in devices_seen:
                if silence[d].check(t):
                    alerts.append((t, d))
            next_tick += 60
    return alerts


def run_iforest(rows, quantile):
    from sklearn.ensemble import IsolationForest
    feats = defaultdict(FeatureState)
    train = defaultdict(list)
    stream = defaultdict(list)  # dev -> [(t, feature)] sau pha train
    for t, dev, v in rows:
        f = feats[dev].update(t, v)
        (train if t < TRAIN_SEC else stream)[dev].append((t, f))
    alerts = []
    for dev, tr in train.items():
        if len(tr) < 50 or dev not in stream:
            continue
        X = np.array([f for _, f in tr])
        clf = IsolationForest(n_estimators=100, random_state=SEED).fit(X)
        thr = np.quantile(clf.score_samples(X), quantile)  # đuôi thấp của train
        S = np.array([f for _, f in stream[dev]])
        scores = clf.score_samples(S)
        cooldown_until = -1
        for (t, _), s in zip(stream[dev], scores):
            if s < thr and t > cooldown_until:
                alerts.append((t, dev))
                cooldown_until = t + 60
    return alerts


def run_hst(rows, threshold):
    feats = defaultdict(FeatureState)
    models = defaultdict(HalfSpaceTrees)
    alerts = []
    cooldown = {}
    for t, dev, v in rows:
        f = feats[dev].update(t, v)
        s = models[dev].score_and_learn(f)
        if t < TRAIN_SEC:            # cùng lượng warmup với IForest cho công bằng
            continue
        if s >= threshold and t > cooldown.get(dev, -1):
            alerts.append((t, dev))
            cooldown[dev] = t + 60
    return alerts


# ─────────────────────────── chi phí tài nguyên ──────────────────────────────

def measure_cost(rows_small):
    """µs/mẫu và peak-RAM của từng detector trên cùng đoạn stream."""
    out = {}

    def timed(name, fn):
        tracemalloc.start()
        t0 = time.perf_counter()
        fn()
        dt = time.perf_counter() - t0
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        out[name] = {"us_per_sample": dt / len(rows_small) * 1e6,
                     "peak_mem_mb": peak / 1e6}

    timed("EWMA v2.1", lambda: run_ewma(rows_small, 4.5, 150.0, True, True))
    timed("IsolationForest", lambda: run_iforest(rows_small, 0.005))
    timed("Half-SpaceTrees", lambda: run_hst(rows_small, 0.90))
    return out


# ─────────────────────────────────── main ────────────────────────────────────

def main():
    out_dir = DEFAULT_OUT
    meta, rows = load_benchmark(out_dir)
    faults = meta["faults"]
    dur_min = meta["duration"] / 60.0
    print(f"[ml] benchmark: {meta['n_devices']} thiết bị, {len(rows)} mẫu, "
          f"{len(faults)} lỗi | train {TRAIN_SEC}s đầu (IForest/HST)")
    # Chấm sự kiện chỉ trên vùng sau train để công bằng giữa các họ
    eval_faults = [fb for fb in faults if fb["start"] >= TRAIN_SEC]

    # Quét ngưỡng -> đường PR cho từng họ
    sweeps = {
        "EWMA v2 (điểm đơn)": [("z=%.1f" % z, lambda z=z: run_ewma(rows, z, 150.0, True, False))
                                for z in (3.0, 3.5, 4.0, 4.5, 5.5, 7.0)],
        "EWMA v2.1 (+stuck+silence)": [("z=%.1f" % z, lambda z=z: run_ewma(rows, z, 150.0, True, True))
                                        for z in (3.0, 3.5, 4.0, 4.5, 5.5, 7.0)],
        "IsolationForest": [("q=%.3f" % q, lambda q=q: run_iforest(rows, q))
                            for q in (0.05, 0.02, 0.01, 0.005, 0.002)],
        "Half-SpaceTrees": [("thr=%.2f" % th, lambda th=th: run_hst(rows, th))
                            for th in (0.80, 0.85, 0.90, 0.95, 0.98)],
    }
    curves = {}
    for family, points in sweeps.items():
        pts = []
        for label, fn in points:
            alerts = [(t, d) for t, d in fn() if t >= TRAIN_SEC]
            sc = score_events(alerts, eval_faults)
            sc.update({"param": label, "alerts": len(alerts),
                       "fp_per_min": sc["fp"] / dur_min})
            pts.append(sc)
            print(f"  {family:28s} {label:9s} P={sc['precision']:.3f} R={sc['recall']:.3f} "
                  f"F1={sc['f1']:.3f} FP/phút={sc['fp_per_min']:.2f} {sc['per_type']}")
        curves[family] = pts

    # Điểm làm việc tốt nhất theo F1 của mỗi họ
    best = {fam: max(pts, key=lambda p: p["f1"]) for fam, pts in curves.items()}
    print("\n══════ ĐIỂM LÀM VIỆC TỐT NHẤT (theo F1, event-based) ══════")
    for fam, b in best.items():
        print(f"{fam:28s} {b['param']:9s} P={b['precision']:.3f} R={b['recall']:.3f} "
              f"F1={b['f1']:.3f} | recall theo lỗi: {b['per_type']}")

    print("\n══════ CHI PHÍ MỖI MẪU (proxy máy dev — chạy lại trên Pi để chốt) ══════")
    cost = measure_cost(rows[: len(rows) // 4])
    for name, c in cost.items():
        print(f"{name:20s} {c['us_per_sample']:8.1f} µs/mẫu   peak RAM {c['peak_mem_mb']:.1f} MB")

    with open(os.path.join(out_dir, "eval_ml.json"), "w") as f:
        json.dump({"curves": curves, "best": best, "cost": cost,
                   "train_sec": TRAIN_SEC}, f, ensure_ascii=False, indent=1,
                  default=float)

    # Đường PR
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        fig, ax = plt.subplots(figsize=(7.5, 5.2))
        for (fam, pts), mk in zip(curves.items(), "osD^"):
            pts_s = sorted(pts, key=lambda p: p["recall"])
            ax.plot([p["recall"] for p in pts_s], [p["precision"] for p in pts_s],
                    marker=mk, lw=1.6, label=fam)
        ax.set_xlabel("Recall (event-based)")
        ax.set_ylabel("Precision")
        ax.set_xlim(0, 1.02)
        ax.set_ylim(0, 1.05)
        ax.grid(alpha=0.3)
        ax.legend(fontsize=8)
        ax.set_title("So sánh đối chứng trên benchmark DEBS thật (48 lỗi, 4 loại)")
        fig.tight_layout()
        p = os.path.join(out_dir, "..", "img", "aiops_ml_pr.png")
        fig.savefig(p, dpi=130)
        print(f"\n📈 {os.path.normpath(p)}")
    except ImportError:
        pass
    print(f"📁 {out_dir}/eval_ml.json")


if __name__ == "__main__":
    main()
