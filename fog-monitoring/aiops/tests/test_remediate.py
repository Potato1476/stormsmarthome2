"""
Unit test vòng khắc phục gateway (remediate.py) — Docker và probe giả, đồng hồ
điều khiển được. Chạy:  .venv-aiops/bin/python -m pytest fog-monitoring/aiops/tests
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from aiops.placement import components
from aiops.remediate import (ESCALATED, HEALTHY, MAINTENANCE, REMEDIATING,
                             SUSPECT, GatewayRemediator, _parse_docker_ts)


class Clock:
    def __init__(self):
        self.t = 1_800_000_000.0   # 2027 — sau mọi StartedAt giả

    def __call__(self):
        return self.t


class FakeDocker:
    def __init__(self, status="running", health="healthy", started_at="2020-01-01T00:00:00Z",
                 exists=True, fail=False):
        self.c = {"status": status, "health": health, "started_at": started_at, "restart_count": 0,
                  "houses": [0, 1, 2, 3, 4]}
        self.exists, self.fail, self.available = exists, fail, True
        self.calls = []

    def inspect(self, name):
        return dict(self.c) if self.exists else None

    def _do(self, what, name):
        if self.fail:
            raise RuntimeError("daemon từ chối")
        self.calls.append((what, name))

    def restart(self, name):
        self._do("restart", name)

    def start(self, name):
        self._do("start", name)

    def unpause(self, name):
        self._do("unpause", name)


def fleet(up, gid="gw-03"):
    return {gid: {"up": up, "seen": True, "instance": f"{gid}:9091"}}


def make(docker, probe=False, **kw):
    clock = Clock()
    r = GatewayRemediator(docker=docker, probe=lambda inst: probe, clock=clock, **kw)
    return r, clock


def run_down(r, clock, seconds, step=5):
    evs = []
    for _ in range(int(seconds / step)):
        evs += r.step(fleet(0))
        clock.t += step
    return evs


# ── hành vi chính ────────────────────────────────────────────────────────────

def test_hung_gateway_is_restarted_after_confirmation_then_recovers():
    d = FakeDocker(status="running", health="healthy")   # treo: Docker vẫn báo healthy
    r, clock = make(d)
    evs = run_down(r, clock, 25)
    assert d.calls == [] and r.states()["gw-03"] == SUSPECT   # chưa đủ 30 s xác nhận
    evs = run_down(r, clock, 15)
    assert d.calls == [("restart", "gw-03")]
    assert [e["event"] for e in evs] == ["DOWN"] and "TREO" in evs[0]["diagnosis"]
    assert evs[0]["action"] == "restart" and evs[0]["houses"] == [0, 1, 2, 3, 4]
    assert r.states()["gw-03"] == REMEDIATING
    rec = r.step(fleet(1))
    assert rec[0]["event"] == "RECOVER" and rec[0]["healed_by"] == "aiops"
    assert rec[0]["notified"] is True
    assert r.states()["gw-03"] == HEALTHY


def test_no_action_when_l7_probe_healthy_monitoring_gap():
    """Prometheus đỏ nhưng gateway phục vụ được → KHÔNG restart, báo đứt giám sát."""
    d = FakeDocker()
    r, clock = make(d, probe=True)
    evs = run_down(r, clock, 70)
    assert d.calls == []
    assert [e["event"] for e in evs] == ["MONITORING_GAP"]
    assert r.states()["gw-03"] == ESCALATED


def test_yields_to_docker_restart_policy_when_container_just_restarted():
    """Crash → Docker (T1) vừa dựng lại container → engine nhường trong thời gian
    ân hạn; quá ân hạn mà vẫn không phục vụ thì mới can thiệp."""
    import time as _t
    clock = Clock()
    just_now = _t.strftime("%Y-%m-%dT%H:%M:%S.000000000Z", _t.gmtime(clock.t))
    d = FakeDocker(started_at=just_now, health="starting")
    r = GatewayRemediator(docker=d, probe=lambda i: False, clock=clock, docker_grace_sec=45)
    run_down(r, clock, 40)                       # 30 s xác nhận + 10 s, vẫn trong ân hạn
    assert d.calls == [] and "nhường" in r.snapshot()["gw-03"]["diagnosis"]
    assert r.step(fleet(1))[0]["event"] == "SELF_HEALED"

    clock2 = Clock()
    d2 = FakeDocker(started_at=_t.strftime("%Y-%m-%dT%H:%M:%S.000000000Z", _t.gmtime(clock2.t)))
    r2 = GatewayRemediator(docker=d2, probe=lambda i: False, clock=clock2, docker_grace_sec=45)
    run_down(r2, clock2, 60)
    assert d2.calls == [("restart", "gw-03")]


def test_budget_exhausted_escalates_once_and_stops_acting():
    d = FakeDocker()
    r, clock = make(d, max_attempts=3, verify_sec=60)
    evs = run_down(r, clock, 600)
    assert len(d.calls) == 3
    kinds = [e["event"] for e in evs]
    assert kinds.count("DOWN") == 1 and kinds.count("ACT") == 2 and kinds.count("ESCALATE") == 1
    assert kinds[-1] == "ESCALATE"
    run_down(r, clock, 600)
    assert len(d.calls) == 3                      # không đụng nữa sau khi giao cho người
    rec = r.step(fleet(1))
    assert rec[0]["event"] == "RECOVER" and rec[0]["healed_by"] == "người vận hành"


def test_missing_container_escalates_without_action():
    d = FakeDocker(exists=False)
    r, clock = make(d)
    evs = run_down(r, clock, 40)
    assert d.calls == [] and evs[-1]["event"] == "ESCALATE"
    assert "không tồn tại" in evs[-1]["diagnosis"]


def test_no_docker_socket_escalates():
    r, clock = make(None)
    evs = run_down(r, clock, 40)
    assert evs[-1]["event"] == "ESCALATE" and "không có quyền" in evs[-1]["diagnosis"]


def test_exited_container_is_started_paused_is_unpaused():
    d = FakeDocker(status="exited", health=None)
    r, clock = make(d)
    run_down(r, clock, 40)
    assert d.calls == [("start", "gw-03")]
    d2 = FakeDocker(status="paused")
    r2, clock2 = make(d2)
    run_down(r2, clock2, 40)
    assert d2.calls == [("unpause", "gw-03")]


def test_maintenance_list_is_respected(tmp_path):
    m = tmp_path / "maintenance"
    m.write_text("gw-03\n")
    d = FakeDocker()
    r, clock = make(d, maintenance_path=str(m))
    run_down(r, clock, 120)
    assert d.calls == [] and r.states()["gw-03"] == MAINTENANCE


def test_observe_only_mode_diagnoses_but_never_touches():
    d = FakeDocker()
    r, clock = make(d, enabled=False)
    evs = run_down(r, clock, 120)
    assert d.calls == [] and evs[-1]["event"] == "ESCALATE"
    assert "chỉ quan sát" in evs[-1]["diagnosis"]


def test_action_failure_escalates():
    d = FakeDocker(fail=True)
    r, clock = make(d)
    evs = run_down(r, clock, 40)
    assert evs[-1]["event"] == "ESCALATE" and "thất bại" in evs[-1]["diagnosis"]


def test_unseen_gateway_is_ignored():
    """Gateway thuộc profile không bật (chưa từng UP trong 15') không bị 'chữa'."""
    d = FakeDocker()
    r, clock = make(d)
    for _ in range(20):
        r.step({"gw-single": {"up": 0, "seen": False, "instance": "gw-single:9091"}})
        clock.t += 5
    assert d.calls == [] and "gw-single" not in {g for g, s in r.states().items() if s != HEALTHY}


def test_docker_timestamp_parsed_as_utc():
    assert _parse_docker_ts("1970-01-01T00:01:40.123456789Z") == 100.0
    assert _parse_docker_ts("0001-01-01T00:00:00Z") == 0.0


def test_dead_container_is_reported_immediately():
    """Container không còn chạy (restarting/exited) → báo DOWN ngay lần phát hiện
    đầu, không chờ 30 s."""
    d = FakeDocker(status="restarting", health=None)
    r, clock = make(d)
    evs = r.step(fleet(0))
    assert [e["event"] for e in evs] == ["DOWN"] and "restart policy" in evs[0]["diagnosis"]


def test_fresh_deploy_is_not_a_crash():
    """[REGRESSION 16/12] Engine khởi động ngay sau khi gateway vừa được triển khai
    lại (RestartCount=0, StartedAt rất mới) → KHÔNG báo 'crash'."""
    import time as _t
    clock = Clock()
    d = FakeDocker(started_at=_t.strftime("%Y-%m-%dT%H:%M:%S.0Z", _t.gmtime(clock.t - 9)),
                   health="starting")
    r = GatewayRemediator(docker=d, probe=lambda i: True, clock=clock)
    evs = r.step(fleet(0))
    clock.t += 5
    evs += r.step(fleet(1))
    assert all(e["event"] != "DOWN" for e in evs)
    assert all(not e.get("notified") for e in evs)


def test_single_scrape_blip_is_silent():
    """Gateway khoẻ lỡ một lần scrape: không bằng chứng chết → không báo ai."""
    d = FakeDocker()                                    # chạy từ lâu, healthy
    r, clock = make(d)
    assert r.step(fleet(0)) == []
    clock.t += 5
    evs = r.step(fleet(1))
    assert evs[0]["event"] == "SELF_HEALED" and evs[0]["notified"] is False


def test_notifiers_route_lifecycle_messages():
    from aiops.execute import HouseNotifier, SlackIncidentNotifier
    sent = []

    class Rec(SlackIncidentNotifier):
        def _post(self, text):
            sent.append((self.webhook_url, text))
            return True

    admin = Rec("admin")
    base = {"gateway_id": "gw-01", "houses": [0, 1, 2, 3], "down_for_sec": 3,
            "diagnosis": "crash", "budget": "0/3", "episode_actions": 0}
    assert admin.notify_remediation({**base, "event": "DOWN", "notified": False})
    assert admin.notify_remediation({**base, "event": "SELF_HEALED", "notified": True,
                                     "mttr_sec": 6, "healed_by": "Docker"})
    assert not admin.notify_remediation({**base, "event": "SELF_HEALED", "notified": False,
                                         "mttr_sec": 5, "healed_by": "Docker"})
    assert "NGỪNG PHỤC VỤ" in sent[0][1] and "HOẠT ĐỘNG LẠI" in sent[1][1]
    assert "nhà 0, 1, 2, 3" in sent[0][1]

    sent.clear()
    h = HouseNotifier(poster=Rec)
    h.routes = {1: "kenh-nha-1", 3: "kenh-nha-3", 9: "kenh-nha-9"}
    assert h.notify({**base, "event": "DOWN"}) == 2          # chỉ nhà 1, 3 của gw-01
    assert {u for u, _ in sent} == {"kenh-nha-1", "kenh-nha-3"}
    assert h.notify({**base, "event": "MONITORING_GAP"}) == 0  # gateway khoẻ: không làm phiền chủ nhà
    assert h.notify({**base, "event": "RECOVER", "notified": True, "mttr_sec": 49}) == 2


# ── trang phân bố ────────────────────────────────────────────────────────────

def _gw(scope, drain, gzip=6, mult=1):
    return {"up": 1, "window_scope": scope, "drain_normal_only": drain,
            "gzip_level": gzip, "flush_mult": mult, "queue": 12}


def test_placement_normal_fine_windows_in_cloud():
    c = {x["id"]: x for x in components({"gw-01": _gw(0, 0), "gw-02": _gw(0, 0)})}
    assert c["fine_windows"]["where"] == "cloud" and not c["fine_windows"]["moved"]
    assert c["drain"]["where"] == "cloud"
    assert c["ingest"]["where"] == "edge"


def test_placement_coarse_moves_fine_windows_to_edge_majority():
    gws = {"gw-01": _gw(1, 1, 9, 4), "gw-02": _gw(1, 1, 9, 4), "gw-03": _gw(0, 0)}
    c = {x["id"]: x for x in components(gws)}
    assert c["fine_windows"]["where"] == "edge" and c["fine_windows"]["moved"]
    assert "2/3 gateway" in c["fine_windows"]["detail"]
    assert c["drain"]["where"] == "edge" and "36 lô" in c["drain"]["detail"]
    assert c["merge"]["tuned"] and not c["merge"].get("moved") and "240 s" in c["merge"]["detail"]
    assert c["gzip"]["tuned"] and c["gzip"]["where"] == "edge"


def test_topology_aggregate_sums_rates_and_takes_majority_knobs():
    from aiops.topology import aggregate
    gws = {
        "gw-01": {"up": 1, "raw_in": 10, "accepted": 8, "queue": 2, "capacity": 0.1, "exec_ms": 0.2,
                  "flush_interval": 60, "mode": 0, "flush_mult": 1, "gzip_level": 6, "window_scope": 0, "drain_normal_only": 0},
        "gw-02": {"up": 1, "raw_in": 20, "accepted": 16, "queue": 3, "capacity": 0.3, "exec_ms": 0.4,
                  "flush_interval": 240, "mode": 2, "flush_mult": 4, "gzip_level": 9, "window_scope": 1, "drain_normal_only": 1},
        "gw-03": {"up": 1, "raw_in": 30, "accepted": 24, "queue": 0, "capacity": 0.2, "exec_ms": 0.3,
                  "flush_interval": 240, "mode": 2, "flush_mult": 4, "gzip_level": 9, "window_scope": 1, "drain_normal_only": 1},
        "gw-04": {"up": 0, "raw_in": 0, "queue": 5},
    }
    a = aggregate(gws)
    assert a["raw_in"] == 60 and a["accepted"] == 48 and a["queue"] == 10
    assert a["live"] == 3 and a["total"] == 4
    assert a["capacity"] == 0.3 and a["window_scope"] == 1 and a["gzip_level"] == 9
    one = aggregate(gws, "gw-01")
    assert one["raw_in"] == 10 and one["live"] == 1 and one["total"] == 1


def test_crash_invisible_to_prometheus_detected_via_docker_restart():
    """[REGRESSION 16/12] Docker dựng lại gateway trong ~6 s, lọt giữa 2 lần scrape:
    Prometheus luôn up=1 nhưng StartedAt đổi → vẫn phải báo DOWN rồi hồi phục."""
    import time as _t
    clock = Clock()
    ts = lambda t: _t.strftime("%Y-%m-%dT%H:%M:%S.0Z", _t.gmtime(t))
    d = FakeDocker(started_at=ts(clock.t - 3600))
    probe_ok = {"v": True}
    r = GatewayRemediator(docker=d, probe=lambda i: probe_ok["v"], clock=clock)
    assert r.step(fleet(1)) == []                       # ghi nhận StartedAt ban đầu
    clock.t += 5
    d.c.update(started_at=ts(clock.t - 1), finished_at=ts(clock.t - 3), restart_count=1)
    probe_ok["v"] = False                               # JVM đang khởi động
    evs = r.step(fleet(1))
    assert [e["event"] for e in evs] == ["DOWN"] and "crash" in evs[0]["diagnosis"]
    clock.t += 5
    probe_ok["v"] = True
    evs = r.step(fleet(1))
    assert evs[0]["event"] == "SELF_HEALED" and evs[0]["notified"] and evs[0]["mttr_sec"] == 8
    assert d.calls == []


def test_own_restart_is_not_mistaken_for_crash():
    import time as _t
    d = FakeDocker()
    r, clock = make(d)
    r.step(fleet(0))
    run_down(r, clock, 40)                              # engine restart gateway treo
    assert d.calls == [("restart", "gw-03")]
    d.c["started_at"] = _t.strftime("%Y-%m-%dT%H:%M:%S.0Z", _t.gmtime(clock.t))
    evs = r.step(fleet(0))
    assert all(e["event"] != "DOWN" for e in evs)
