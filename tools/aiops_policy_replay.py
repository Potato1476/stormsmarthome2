#!/usr/bin/env python3
"""
AIOPS-POLICY-REPLAY — so sánh định lượng 3 chiến lược phân bố Fog–Cloud trên
cùng chuỗi sự cố (tất định, tham số hoá bằng số đo thật):

  static     — fog tĩnh hiện trạng: flush 60 s, đủ 6 cửa sổ, drain mỗi flush
  reactive   — engine AIOps, hành động khi tín hiệu ĐÃ bất thường
  proactive  — reactive + lớp dự báo Holt (PREDICTIVE hành động như WARNING)

Mô hình tác động (đơn vị đo được, nguồn số: cấu hình GATEWAY_WINDOWS mặc định
6 cửa sổ (1,5,10,15,20,30'), coarse = >=15' -> 3 live + 3 hoãn; 8 gateway;
KB2: outage 30' tích 1440 batch, drain 137 s):

  wan_pressure   — số lượt publish/drain thử bắn vào WAN TRONG sự cố
                   (mỗi lượt vào WAN chết = 1 timeout MQTT + retry — chi phí thật)
  fine_staleness — độ trễ tối đa của dữ liệu cửa sổ TINH tại cloud (đánh đổi)
  backlog_at_crit— hàng đợi đã phình bao nhiêu TRƯỚC khi hành động CRITICAL
                   kích hoạt (proactive phải nhỏ hơn reactive)
  escalations    — số lần leo thang trong kịch bản lành (giá của sự nhạy)

4 kịch bản: wan_outage (KB2), wan_ramp (WAN suy thoái dần), cloud_degraded
(trôi chậm), healthy_blip (2 blip lành 30 s trong 1 giờ).

Chạy:  python3 tools/aiops_policy_replay.py
"""
import json
import os
import random
import sys
import zlib

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "fog-monitoring", "aiops"))

from aiops.analyze import Analyzer                     # noqa: E402
from aiops.monitor import Signal                       # noqa: E402
from aiops.plan import Planner                         # noqa: E402
from aiops.policy import NORMAL_ACTIONS, make_policy   # noqa: E402

SEED = 20260725
POLL = 15
GATEWAYS = 8
WINDOWS_ALL = 6          # GATEWAY_WINDOWS mặc định: 1,5,10,15,20,30 phút
WINDOWS_COARSE = 3       # >= COARSE_MIN_WINDOW(15): 15,20,30
BASE_FLUSH = 60

OPS_SIGNALS = {
    "queue_depth": Signal(query="", warn_abs=30, crit_abs=300,
                          forecastable=True, unit="batch"),
    "flush_latency_ms": Signal(query="", warn_abs=5000, crit_abs=15000,
                               forecastable=True, unit="ms"),
    "cloud_capacity": Signal(query="", warn_abs=0.60, crit_abs=0.85),
    "cloud_fail_rate": Signal(query="", warn_abs=5, crit_abs=50, unit="fail/s"),
}

SCENARIOS = {
    # (mô tả, tổng thời gian, cửa sổ sự cố [start,end), WAN chết trong sự cố?)
    "wan_outage":     ("WAN đứt hẳn 30' (KB2)",            3600, (900, 2700), True),
    "wan_ramp":       ("WAN suy thoái dần (queue +0,8/s)", 3600, (900, 2700), False),
    "cloud_degraded": ("Cloud trôi chậm 800ms→20s",        5400, (900, 5400), False),
    "healthy_blip":   ("1h lành + 2 blip 30s",             3600, None,        False),
}


def gen_trace(name):
    desc, total, fault, wan_dead = SCENARIOS[name]
    rng = random.Random(SEED + zlib.crc32(name.encode()) % 1000)
    trace, queue = [], 0.0
    for i in range(total // POLL):
        t = i * POLL
        flush = rng.gauss(800, 80)
        cap = max(0.0, rng.gauss(0.05, 0.01))
        in_fault = fault and fault[0] <= t < fault[1]
        if name in ("wan_outage", "wan_ramp"):
            if in_fault:
                queue += 0.8 * POLL          # KB2: +0,8 batch/s
            elif fault and t >= fault[1] and queue > 0:
                queue = max(0.0, queue - 10.5 * POLL)  # KB2: drain 10,5 batch/s
        elif name == "cloud_degraded" and in_fault:
            k = (t - fault[0]) / POLL
            flush = min(20000, 800 * (1.015 ** k)) * rng.uniform(0.95, 1.05)
        elif name == "healthy_blip" and t in (1200, 2400):
            queue = 20.0                     # blip lành: hiccup WAN 30 s
        elif name == "healthy_blip":
            queue = max(0.0, queue - 10.5 * POLL)
        trace.append({"t": t, "queue_depth": queue, "flush_latency_ms": flush,
                      "cloud_capacity": cap, "cloud_fail_rate": 0.0,
                      "wan_dead": wan_dead and bool(in_fault)})
    return trace


class ImpactModel:
    """Cộng dồn tác động phân bố của MỘT controller trên một trace."""

    def __init__(self):
        self.wan_attempts_in_fault = 0     # lượt publish/drain vào WAN đang sự cố
        self.fine_last_fresh = 0           # lần cuối cửa sổ tinh lên cloud (s)
        self.fine_staleness_max = 0
        self.deferred_batches = 0
        self.next_flush = BASE_FLUSH

    def step(self, t, actions, in_fault, wan_dead, queue_est):
        if t < self.next_flush:
            return
        self.next_flush = t + BASE_FLUSH * actions["flush_mult"]
        live = WINDOWS_ALL if actions["windows"] == "all" else WINDOWS_COARSE
        deferred = WINDOWS_ALL - live
        self.deferred_batches += deferred * GATEWAYS
        drain_now = actions["drain"] == "always"
        attempts = live * GATEWAYS
        if drain_now and queue_est > 0:
            attempts += min(queue_est, 50)  # mỗi flush thử drain một phần queue
        if in_fault:
            self.wan_attempts_in_fault += attempts
        if actions["windows"] == "all" and not wan_dead:
            self.fine_last_fresh = t
        self.fine_staleness_max = max(self.fine_staleness_max, t - self.fine_last_fresh)


def run_controller(kind, trace):
    """kind: static | reactive | proactive. Trả về metrics tác động."""
    analyzer = Analyzer(OPS_SIGNALS, warmup=12, horizon=8)
    planner = Planner()
    policy = make_policy(kind) if kind != "static" else None
    impact = ImpactModel()
    detect_t, crit_t, backlog_at_crit, escalations = None, None, None, 0
    fault = None
    for row in trace:
        t = row["t"]
        sample = {k: row[k] for k in OPS_SIGNALS}
        if kind == "static":
            actions, mode = dict(NORMAL_ACTIONS), "NORMAL"
        else:
            assessments = analyzer.observe(sample)
            vote = Analyzer.vote(assessments,
                                 include_predictive=(kind == "proactive"))
            prev = planner.mode
            mode, changed = planner.decide(vote)
            if changed and mode != "NORMAL" and prev == "NORMAL":
                escalations += 1
                if detect_t is None:
                    detect_t = t
            if mode == "CRITICAL" and crit_t is None:
                crit_t = t
                backlog_at_crit = row["queue_depth"]
            actions = policy.decide(mode, assessments)
        in_fault = row.get("wan_dead") or (fault_window and fault_window[0] <= t < fault_window[1])
        impact.step(t, actions, in_fault, row["wan_dead"], row["queue_depth"])
    return {"detect_t": detect_t, "crit_t": crit_t,
            "backlog_at_crit": backlog_at_crit, "escalations": escalations,
            "wan_attempts_in_fault": impact.wan_attempts_in_fault,
            "fine_staleness_max": impact.fine_staleness_max,
            "deferred_batches": impact.deferred_batches}


def main():
    out_dir = os.path.join(ROOT, "results/remeasure/aiops")
    os.makedirs(out_dir, exist_ok=True)
    global fault_window
    all_results = {}
    for name, (desc, total, fault, _) in SCENARIOS.items():
        fault_window = fault
        trace = gen_trace(name)
        rows = {}
        for kind in ("static", "reactive", "proactive"):
            rows[kind] = run_controller(kind, trace)
        all_results[name] = rows
        print(f"\n══════ {name} — {desc} (sự cố {fault}) ══════")
        hdr = f"{'':11s} {'phát hiện':>10s} {'CRITICAL':>9s} {'backlog@CRIT':>13s} " \
              f"{'WAN-attempts/sự cố':>19s} {'staleness tinh':>15s} {'leo thang':>10s}"
        print(hdr)
        for kind, r in rows.items():
            print(f"{kind:11s} "
                  f"{('t=' + str(r['detect_t'])) if r['detect_t'] is not None else '—':>10s} "
                  f"{('t=' + str(r['crit_t'])) if r['crit_t'] is not None else '—':>9s} "
                  f"{(str(int(r['backlog_at_crit'])) + ' batch') if r['backlog_at_crit'] is not None else '—':>13s} "
                  f"{int(r['wan_attempts_in_fault']):>19d} "
                  f"{str(r['fine_staleness_max']) + 's':>15s} "
                  f"{r['escalations']:>10d}")
    with open(os.path.join(out_dir, "policy_comparison.json"), "w") as f:
        json.dump(all_results, f, ensure_ascii=False, indent=1)
    print(f"\n📁 {out_dir}/policy_comparison.json")


if __name__ == "__main__":
    fault_window = None
    main()
