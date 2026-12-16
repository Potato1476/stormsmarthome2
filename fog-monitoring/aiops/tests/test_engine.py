"""
Unit test cho các khối thuần logic của engine MAPE-K v2 (không cần Prometheus,
MQTT hay API key). Chạy:  .venv-aiops/bin/python -m pytest fog-monitoring/aiops/tests

Hai test hồi quy đánh dấu [REGRESSION] khoá lại 2 bug đã đo được trước đây:
  - CUSUM phải latched, nếu không hysteresis 2-phiếu không bao giờ leo thang;
  - crit_eta phải tính độc lập với severity, nếu không proactive ≡ reactive.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from aiops.analyze import (CRITICAL, NONE, PREDICTIVE, WARNING, Analyzer,
                           SignalAnalyzer, SignalAssessment, worst)
from aiops.baseline import Cusum, OnlineBaseline
from aiops.correlate import IncidentManager
from aiops.forecast import HoltForecaster
from aiops.monitor import SIGNALS, Signal
from aiops.plan import Planner
from aiops.policy import (NORMAL_ACTIONS, ProactivePolicy, ReactivePolicy,
                          make_policy)


def noisy(base, i, amp=1.0):
    """Nhiễu tất định quanh `base` (chu kỳ 3) để baseline có σ > 0."""
    return base + amp * ((i % 3) - 1)


def sa(name, severity, value=1.0, crit_eta=None):
    a = SignalAssessment(name, value, 0.0, severity, "", "")
    a.crit_eta = crit_eta
    return a


# ── baseline ─────────────────────────────────────────────────────────────────

def test_baseline_silent_during_warmup():
    b = OnlineBaseline(warmup=12)
    zs = [b.observe(noisy(100, i)) for i in range(12)]
    assert zs == [0.0] * 12
    assert b.ready


def test_baseline_scores_spike_against_pre_update_state():
    b = OnlineBaseline(warmup=12)
    for i in range(40):
        b.observe(noisy(100, i))
    mean_before = b.mean
    z = b.observe(150)
    assert z > 10
    assert b.mean > mean_before   # cập nhật SAU khi chấm điểm


def test_baseline_snapshot_roundtrip():
    b = OnlineBaseline()
    for i in range(20):
        b.observe(noisy(5, i))
    c = OnlineBaseline()
    c.restore(b.snapshot())
    assert (c.mean, c.variance, c.count) == (b.mean, b.variance, b.count)
    assert c.ready


def test_cusum_ignores_noise_inside_deadband():
    c = Cusum(k=0.5, h=8.0)
    assert not any(c.observe(noisy(10, i, amp=0.4), 10, 1.0) for i in range(200))


def test_cusum_latched_while_drift_persists():
    """[REGRESSION] reset ngay sau khi báo làm phiếu đứt quãng → mode không đổi."""
    c = Cusum(k=0.5, h=8.0, cap=3.0)
    fired = [c.observe(11.5, 10, 1.0) for _ in range(30)]   # lệch +1,5σ mỗi bước
    first = fired.index(True)
    assert all(fired[first:]), "CUSUM phải báo liên tục khi drift còn tiếp diễn"
    assert c.s <= c.cap * c.h


def test_cusum_self_clears_after_recovery():
    c = Cusum(k=0.5, h=8.0, cap=3.0)
    for _ in range(50):
        c.observe(12, 10, 1.0)
    recovered = [c.observe(10, 10, 1.0) for _ in range(60)]
    assert recovered[0] is True and recovered[-1] is False


# ── forecast ─────────────────────────────────────────────────────────────────

def test_holt_needs_three_samples_and_positive_trend():
    f = HoltForecaster()
    f.observe(0); f.observe(10)
    assert f.steps_to(100) is None          # < 3 mẫu
    g = HoltForecaster()
    for x in (100, 90, 80, 70):
        g.observe(x)
    assert g.steps_to(300) is None          # trend âm


def test_holt_eta_on_linear_ramp():
    f = HoltForecaster()
    for i in range(30):
        f.observe(10.0 * i)                 # +10/chu kỳ, hiện ở 290
    assert abs(f.trend - 10.0) < 0.5
    assert 0 < f.steps_to(400) < 15
    assert f.steps_to(100) == 0             # đã vượt


# ── analyze ──────────────────────────────────────────────────────────────────

def queue_analyzer(**kw):
    return SignalAnalyzer("queue_depth", SIGNALS["queue_depth"], **kw)


def test_guard_rail_fires_without_history():
    a = queue_analyzer()
    r = a.observe(500)                       # >= crit_abs 300, baseline chưa sẵn
    assert (r.severity, r.detector) == (CRITICAL, "GUARD")


def test_missing_metric_is_not_an_anomaly():
    r = queue_analyzer().observe(None)
    assert r.severity == NONE and r.detail == "no data"


def test_zscore_catches_spike_below_guard():
    spec = Signal("q", warn_abs=1000, crit_abs=5000, unit="ms")
    a = SignalAnalyzer("lat", spec)
    for i in range(30):
        assert a.observe(noisy(200, i, amp=10)).severity == NONE
    r = a.observe(400)                       # z lớn nhưng còn xa rào 1000
    assert (r.severity, r.detector) == (WARNING, "ZSCORE")


def test_cusum_layer_catches_slow_drift():
    spec = Signal("q", warn_abs=1e9, crit_abs=None, unit="ms")
    a = SignalAnalyzer("lat", spec)
    for i in range(40):
        a.observe(noisy(800, i, amp=20))
    detectors = set()
    x = 800.0
    for i in range(80):
        x *= 1.015                           # +1,5%/poll như kịch bản cloud degraded
        detectors.add(a.observe(x).detector)
    assert "CUSUM" in detectors


def test_crit_eta_set_even_when_severity_is_warning():
    """[REGRESSION] crit_eta phải tính độc lập với các lớp severity."""
    a = queue_analyzer()
    for _ in range(12):
        a.observe(0)
    results = [a.observe(25.0 * k) for k in range(1, 12)]   # WAN đứt: queue dốc lên
    pre_crit = [r for r in results if r.value < 300]
    assert any(r.severity == WARNING and r.crit_eta is not None for r in pre_crit)


def test_crit_eta_outside_horizon_is_dropped():
    a = queue_analyzer(horizon=2)
    for _ in range(12):
        a.observe(0)
    rs = [a.observe(float(k)) for k in range(1, 6)]          # +1/chu kỳ, còn ~295 chu kỳ
    assert all(r.crit_eta is None for r in rs)


def test_worst_and_vote():
    assert worst([NONE, PREDICTIVE, WARNING]) == WARNING
    assert worst([]) == NONE
    q, c = "queue_depth", "cloud_capacity"
    assert Analyzer.vote({q: sa(q, NONE), c: sa(c, NONE)}) == "NORMAL"
    assert Analyzer.vote({q: sa(q, WARNING)}) == "DEGRADED"
    assert Analyzer.vote({q: sa(q, CRITICAL)}) == "CRITICAL"
    assert Analyzer.vote({q: sa(q, PREDICTIVE)}, include_predictive=False) == "NORMAL"
    assert Analyzer.vote({q: sa(q, PREDICTIVE)}) == "DEGRADED"


def test_vote_proactive_escalates_on_crit_eta_reactive_does_not():
    q = "queue_depth"
    s = {q: sa(q, WARNING, crit_eta=3.0)}
    assert Analyzer.vote(s, include_predictive=True) == "CRITICAL"
    assert Analyzer.vote(s, include_predictive=False) == "DEGRADED"
    # crit_eta trên tín hiệu ĐANG bình thường không đủ để leo CRITICAL
    assert Analyzer.vote({q: sa(q, NONE, crit_eta=3.0)}) == "NORMAL"


def test_analyzer_snapshot_restore_ignores_unknown_signals():
    a = Analyzer(SIGNALS)
    for i in range(15):
        a.observe({"queue_depth": 0, "flush_latency_ms": noisy(300, i, 5)})
    b = Analyzer(SIGNALS)
    b.restore({**a.snapshot(), "removed_signal": {"mean": 1}})
    assert b.analyzers["flush_latency_ms"].baseline.ready


# ── plan ─────────────────────────────────────────────────────────────────────

def test_planner_escalates_after_two_votes():
    p = Planner()
    assert p.decide("DEGRADED") == ("NORMAL", False)
    assert p.decide("DEGRADED") == ("DEGRADED", True)


def test_planner_interrupted_votes_reset():
    p = Planner()
    p.decide("CRITICAL")
    p.decide("NORMAL")
    assert p.decide("CRITICAL") == ("NORMAL", False)


def test_planner_deescalates_one_level_after_eight_votes():
    p = Planner()
    p.decide("CRITICAL"); p.decide("CRITICAL")
    modes = [p.decide("NORMAL")[0] for _ in range(16)]
    assert modes[6] == "CRITICAL" and modes[7] == "DEGRADED"   # không nhảy thẳng NORMAL
    assert modes[15] == "NORMAL"


# ── correlate ────────────────────────────────────────────────────────────────

def test_incident_lifecycle_one_incident_many_events():
    m = IncidentManager()
    q = "queue_depth"
    assert m.observe(0, "NORMAL", {q: sa(q, NONE)}) == []
    opened = m.observe(15, "DEGRADED", {q: sa(q, WARNING, 40)})
    assert [k for k, _ in opened] == ["OPEN"]
    for t in range(30, 300, 15):
        assert m.observe(t, "CRITICAL", {q: sa(q, CRITICAL, 350 + t)}) == []
    # mode đã NORMAL nhưng tín hiệu còn bất thường → chưa đóng
    assert m.observe(300, "NORMAL", {q: sa(q, WARNING, 35)}) == []
    closed = m.observe(315, "NORMAL", {q: sa(q, NONE, 0)})
    assert [k for k, _ in closed] == ["RESOLVE"]
    inc = closed[0][1]
    assert inc.peak_mode == "CRITICAL"
    assert inc.peaks[q] == 350 + 285
    assert inc.duration_sec == 300
    assert m.incident_count == 1 and m.noise_reduction() == m.total_raw_events


def test_noise_reduction_infinite_without_incident():
    assert IncidentManager().noise_reduction() == float("inf")


# ── policy ───────────────────────────────────────────────────────────────────

def test_policy_normal_mode_returns_defaults():
    assert ReactivePolicy().decide("NORMAL", {}) == NORMAL_ACTIONS


def test_policy_wan_sick_moves_fine_windows_to_edge():
    q = "queue_depth"
    act = ReactivePolicy().decide("DEGRADED", {q: sa(q, WARNING)})
    assert act == {"flush_mult": 1, "gzip_level": 9, "windows": "coarse",
                   "drain": "normal_only"}
    assert ReactivePolicy().decide("CRITICAL", {q: sa(q, CRITICAL)})["flush_mult"] == 4


def test_policy_cloud_sick_only_stretches_flush():
    c = "cloud_capacity"
    act = ReactivePolicy().decide("DEGRADED", {c: sa(c, WARNING)})
    assert act == {**NORMAL_ACTIONS, "flush_mult": 2}


def test_policy_mode_held_by_hysteresis_applies_all_knobs():
    q = "queue_depth"
    act = ReactivePolicy().decide("DEGRADED", {q: sa(q, NONE)})
    assert act["windows"] == "coarse" and act["flush_mult"] == 2


def test_proactive_acts_on_predictive_reactive_does_not():
    q = "queue_depth"
    s = {q: sa(q, PREDICTIVE)}
    assert ProactivePolicy().decide("DEGRADED", s)["flush_mult"] == 1      # chỉ nhóm WAN
    assert ProactivePolicy().decide("DEGRADED", s)["windows"] == "coarse"
    # reactive không coi PREDICTIVE là ốm → rơi về nhánh "mặc định cả hai"
    assert ReactivePolicy().decide("DEGRADED", s)["flush_mult"] == 2


def test_make_policy_falls_back_to_proactive():
    assert make_policy("reactive").name == "reactive"
    assert make_policy("nonsense").name == "proactive"
