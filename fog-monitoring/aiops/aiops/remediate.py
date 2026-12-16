"""
REMEDIATE — vòng MAPE-K thứ hai: HỎNG THÀNH PHẦN (một gateway chết/treo).

Vòng chính (engine.py) xử lý QUÁ TẢI bằng cách dời việc giữa biên và mây.
Nó gộp tín hiệu bằng max()/sum() trên cả đội gateway nên gần như mù trước
MỘT gateway rơi: ingest chỉ tụt 1/8, queue max không đổi. Module này theo dõi
TỪNG gateway và khép vòng tới hành động khắc phục.

Ba tầng phục hồi, mỗi tầng xử lý đúng loại lỗi tầng dưới không xử lý được:

  T1  Docker restart policy — tiến trình THOÁT (crash, OOM): vài giây.
  T2  Module này           — tiến trình TREO (sống nhưng không phục vụ).
      Docker không bao giờ restart container treo: restart policy chỉ xét exit,
      và healthcheck TCP vẫn qua vì kernel tự bắt tay hộ tiến trình bị đóng băng
      (đo 16/12/2026: gw-08 SIGSTOP 60 s → Docker "running/healthy" suốt 60 s,
      Prometheus up=0 ngay từ giây thứ 10).
  T3  Con người            — hết ngân sách restart, container biến mất, gateway
      ở máy khác (Pi) mà engine không có quyền: leo thang Slack ĐÚNG MỘT LẦN,
      kèm chẩn đoán và những gì đã thử.

Không hành động trên một nguồn bằng chứng duy nhất. Trước khi restart, engine
đối chiếu ba nguồn độc lập:
  (1) Prometheus up{tier="gateway"}       — lớp giám sát thấy gì
  (2) probe HTTP trực tiếp /metrics (L7)  — tiến trình có phục vụ thật không
  (3) Docker Engine API                   — trạng thái container
(1) đỏ mà (2) xanh ⇒ đứt ĐƯỜNG GIÁM SÁT, gateway vẫn khoẻ ⇒ KHÔNG restart
(restart một gateway khoẻ = tự gây sự cố), chỉ báo người vận hành.

Rào chắn: chờ xác nhận CONFIRM_SEC, nhường T1 nếu Docker vừa tự dựng lại
container, tối đa MAX_ATTEMPTS lần mỗi WINDOW_SEC cho một gateway, cách nhau
ít nhất VERIFY_SEC, và tôn trọng danh sách bảo trì (/data/maintenance).
"""
import calendar
import http.client
import json
import os
import socket
import time
import urllib.parse
import urllib.request

# Trạng thái — giá trị số dùng cho gauge Prometheus và màu trên trang phân bố
HEALTHY, SUSPECT, REMEDIATING, ESCALATED, MAINTENANCE = range(5)
STATE_NAMES = {HEALTHY: "HEALTHY", SUSPECT: "SUSPECT", REMEDIATING: "REMEDIATING",
               ESCALATED: "ESCALATED", MAINTENANCE: "MAINTENANCE"}


# ── Docker Engine API qua unix socket (stdlib, không thêm dependency) ────────

class _UnixHTTPConnection(http.client.HTTPConnection):
    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self._path = path

    def connect(self):
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(self.timeout)
        s.connect(self._path)
        self.sock = s


class DockerError(Exception):
    pass


class DockerClient:
    """Đúng 4 thao tác engine cần: inspect, restart, start, unpause."""

    def __init__(self, sock_path="/var/run/docker.sock", timeout=30):
        self.sock_path = sock_path
        self.timeout = timeout

    @property
    def available(self):
        return os.path.exists(self.sock_path)

    def _req(self, method, path):
        conn = _UnixHTTPConnection(self.sock_path, self.timeout)
        try:
            conn.request(method, path)
            r = conn.getresponse()
            body = r.read()
            return r.status, (json.loads(body) if body else None)
        finally:
            conn.close()

    def inspect(self, name):
        """dict trạng thái container, None nếu không tồn tại trên máy này."""
        status, body = self._req("GET", f"/containers/{urllib.parse.quote(name)}/json")
        if status == 404:
            return None
        if status != 200:
            raise DockerError(f"inspect {name}: HTTP {status} {body}")
        st = body.get("State") or {}
        return {
            "status": st.get("Status"),                       # running|paused|exited|restarting|dead|created
            "health": (st.get("Health") or {}).get("Status"),  # healthy|unhealthy|starting|None
            "started_at": st.get("StartedAt"),
            "finished_at": st.get("FinishedAt"),
            "restart_count": body.get("RestartCount", 0),
            "houses": _houses_from_env((body.get("Config") or {}).get("Env") or []),
        }

    def _post(self, path, ok=(204, 304)):
        status, body = self._req("POST", path)
        if status not in ok:
            raise DockerError(f"POST {path}: HTTP {status} {body}")

    def restart(self, name, stop_timeout=5):
        # stop_timeout ngắn: tiến trình đang treo sẽ không bao giờ tự dừng khi nhận
        # SIGTERM; SIGKILL sau 5 s vẫn tác dụng lên tiến trình bị đóng băng.
        self._post(f"/containers/{urllib.parse.quote(name)}/restart?t={stop_timeout}")

    def start(self, name):
        self._post(f"/containers/{urllib.parse.quote(name)}/start")

    def unpause(self, name):
        self._post(f"/containers/{urllib.parse.quote(name)}/unpause")


def _houses_from_env(env):
    """HOUSE_IDS=0,1,2 trong env container → [0, 1, 2] (nhà mà gateway phục vụ)."""
    for kv in env:
        if kv.startswith("HOUSE_IDS="):
            return [int(x) for x in kv.split("=", 1)[1].split(",") if x.strip().isdigit()]
    return []


def _parse_docker_ts(ts):
    """'2026-12-16T13:05:01.123456789Z' → epoch giây (bỏ phần lẻ nano)."""
    if not ts or ts.startswith("0001-"):
        return 0.0
    try:
        base = ts.split(".")[0].rstrip("Z")
        return float(calendar.timegm(time.strptime(base, "%Y-%m-%dT%H:%M:%S")))
    except ValueError:
        return 0.0


def http_probe(instance, timeout=3.0):
    """Probe L7: GET http://<instance>/metrics trả 200 trong `timeout` giây."""
    try:
        with urllib.request.urlopen(f"http://{instance}/metrics", timeout=timeout) as r:
            return r.status == 200
    except Exception:
        return False


# ── Bằng chứng từ Prometheus cho TỪNG gateway ───────────────────────────────

def fleet_from_prometheus(prom):
    """{gateway_id: {"up": 0|1, "seen": bool, "instance": "host:port"}}.

    seen = từng UP trong 15 phút gần nhất — cùng điều kiện với luật GatewayDown,
    để gateway thuộc profile không bật (gw-single khi chạy multi) không bị coi là
    chết và không bị "chữa".
    """
    fleet = {}
    for s in prom.vector('up{tier="gateway"}'):
        gid = s["metric"].get("gateway_id")
        if gid:
            fleet[gid] = {"up": int(float(s["value"][1])), "seen": False,
                          "instance": s["metric"].get("instance", f"{gid}:9091")}
    for s in prom.vector('max_over_time(up{tier="gateway"}[15m])'):
        gid = s["metric"].get("gateway_id")
        if gid in fleet:
            fleet[gid]["seen"] = float(s["value"][1]) >= 1
    return fleet


# ── Máy trạng thái khắc phục ─────────────────────────────────────────────────

class _GwState:
    def __init__(self):
        self.state = HEALTHY
        self.down_since = None
        self.attempts = []          # epoch các lần hành động (cửa sổ trượt ngân sách)
        self.episode_actions = 0    # số hành động trong sự cố hiện tại
        self.last_action_at = 0.0
        self.diagnosis = ""
        self.last_docker = None
        self.probe_ok_since = None  # probe L7 xanh liên tục từ lúc nào (khi Prometheus vẫn đỏ)
        self.notified = False       # đã báo "gateway ngừng phục vụ" cho sự cố này chưa
        self.houses = []            # nhà gateway phục vụ (từ HOUSE_IDS của container)
        self.last_started = None    # RestartCount Docker lần trước — tăng = restart policy vừa cứu một crash
        self.crash = False          # sự cố hiện tại là crash Docker đã tự dựng lại


class GatewayRemediator:

    def __init__(self, docker=None, probe=http_probe, confirm_sec=30, verify_sec=60,
                 max_attempts=3, window_sec=3600, docker_grace_sec=45,
                 maintenance_path=None, enabled=True, clock=time.time):
        self.docker = docker
        self.probe = probe
        self.confirm_sec = confirm_sec
        self.verify_sec = verify_sec
        self.max_attempts = max_attempts
        self.window_sec = window_sec
        self.docker_grace_sec = docker_grace_sec
        self.maintenance_path = maintenance_path
        self.enabled = enabled       # False = chỉ phát hiện + chẩn đoán + báo, không đụng tay
        self.clock = clock
        self.gws = {}
        self.actions_total = {}      # gateway_id -> số hành động đã làm
        self.escalations_total = 0

    # -- tiện ích --------------------------------------------------------------

    def _maintenance(self):
        if not self.maintenance_path:
            return set()
        try:
            with open(self.maintenance_path) as f:
                return {ln.strip() for ln in f if ln.strip() and not ln.startswith("#")}
        except OSError:
            return set()

    def states(self):
        return {g: s.state for g, s in self.gws.items()}

    def snapshot(self):
        """Trạng thái cho trang phân bố / API."""
        now = self.clock()
        return {g: {"state": STATE_NAMES[s.state],
                    "down_for_sec": round(now - s.down_since) if s.down_since else 0,
                    "episode_actions": s.episode_actions,
                    "diagnosis": s.diagnosis,
                    "docker": s.last_docker}
                for g, s in sorted(self.gws.items())}

    def _event(self, kind, gid, st, now, **extra):
        ev = {"ts": int(now), "event": kind, "gateway_id": gid,
              "state": STATE_NAMES[st.state], "diagnosis": st.diagnosis,
              "down_for_sec": round(now - st.down_since) if st.down_since else 0,
              "episode_actions": st.episode_actions,
              "budget": f"{len(st.attempts)}/{self.max_attempts} trong {self.window_sec // 60} phút",
              "docker": st.last_docker, "houses": st.houses, "notified": st.notified}
        ev.update(extra)
        return ev

    def _escalate(self, gid, st, now, why):
        st.state = ESCALATED
        st.diagnosis = why
        self.escalations_total += 1
        ev = self._event("ESCALATE", gid, st, now)
        st.notified = True
        return ev

    # -- một vòng --------------------------------------------------------------

    def step(self, fleet):
        """fleet: kết quả fleet_from_prometheus. Trả về danh sách sự kiện
        (ACT | ESCALATE | RECOVER | SELF_HEALED | MONITORING_GAP) cho notifier/knowledge."""
        now = self.clock()
        maint = self._maintenance()
        events = []
        for gid, info in fleet.items():
            st = self.gws.get(gid)
            if not info.get("seen") and (st is None or st.state == HEALTHY):
                continue                                   # không thuộc đội đang chạy
            st = st or self.gws.setdefault(gid, _GwState())
            st.attempts = [t for t in st.attempts if now - t < self.window_sec]

            # ── crash ngắn (Docker dựng lại trong vài giây) có thể lọt giữa hai lần
            # Prometheus scrape: bằng chứng chắc chắn là StartedAt đổi, hỏi thẳng Docker.
            ev = self._watch_restart(gid, st, now)
            if ev:
                events.append(ev)
            if st.crash:
                if self.probe(info.get("instance", f"{gid}:9091")):
                    events.append(self._event(
                        "SELF_HEALED", gid, st, now, mttr_sec=round(now - st.down_since),
                        healed_by="Docker restart policy (tầng 1)"))
                    st.state, st.down_since, st.diagnosis = HEALTHY, None, ""
                    st.episode_actions, st.probe_ok_since, st.notified, st.crash = 0, None, False, False
                    continue
                if now - st.down_since < self.docker_grace_sec:
                    continue                               # JVM đang khởi động — nhường Docker
                st.crash = False                           # quá ân hạn vẫn chưa phục vụ → vòng thường xử lý

            if info["up"] == 1:
                if st.state in (REMEDIATING, ESCALATED):
                    events.append(self._event(
                        "RECOVER", gid, st, now,
                        mttr_sec=round(now - st.down_since) if st.down_since else 0,
                        healed_by="aiops" if st.state == REMEDIATING else "người vận hành"))
                elif st.state == SUSPECT and st.down_since:
                    # rơi ngắn rồi tự lên: T1 (Docker) — báo hồi phục nếu đã báo chết,
                    # còn chập chờn một lần scrape thì chỉ ghi tri thức
                    events.append(self._event("SELF_HEALED", gid, st, now,
                                              mttr_sec=round(now - st.down_since),
                                              healed_by="Docker restart policy (tầng 1)"))
                st.state, st.down_since, st.diagnosis = HEALTHY, None, ""
                st.episode_actions, st.probe_ok_since, st.notified = 0, None, False
                continue

            # ── gateway DOWN theo Prometheus ──
            if gid in maint:
                st.state, st.diagnosis = MAINTENANCE, "đang bảo trì — engine không can thiệp"
                st.down_since = st.down_since or now
                continue
            if st.state in (HEALTHY, MAINTENANCE):
                st.state, st.down_since = SUSPECT, now
                st.diagnosis = "Prometheus không scrape được — chờ xác nhận"
                ev = self._crash_evidence(gid, st, now)
                if ev:
                    events.append(ev)
                continue
            if st.state == ESCALATED:
                continue                                   # đã giao cho người, không đụng nữa
            if now - st.down_since < self.confirm_sec:
                continue
            if st.state == REMEDIATING and now - st.last_action_at < self.verify_sec:
                continue                                   # chờ lần restart trước có hiệu lực

            ev = self._diagnose_and_act(gid, st, info, now)
            if ev:
                events.append(ev)
        return events

    def _diagnose_and_act(self, gid, st, info, now):
        # (2) probe L7 trực tiếp — nguồn độc lập với Prometheus
        if self.probe(info.get("instance", f"{gid}:9091")):
            # Gateway phục vụ được. Có thể nó vừa tự lên (Prometheus chưa kịp scrape
            # lại) — chỉ kết luận đứt đường giám sát khi tình trạng này KÉO DÀI.
            st.probe_ok_since = st.probe_ok_since or now
            st.diagnosis = ("gateway trả /metrics bình thường nhưng Prometheus báo down "
                            "→ nghi đứt đường giám sát, KHÔNG restart gateway khoẻ")
            if st.episode_actions or now - st.probe_ok_since < self.confirm_sec:
                return None
            ev = self._escalate(gid, st, now, st.diagnosis)
            ev["event"] = "MONITORING_GAP"
            return ev
        st.probe_ok_since = None

        # (3) Docker
        if self.docker is None or not self.docker.available:
            return self._escalate(gid, st, now,
                                  "gateway không phục vụ /metrics; engine không có quyền điều khiển "
                                  "Docker trên máy chạy gateway (vd Pi ở xa) → cần người")
        try:
            d = self.docker.inspect(gid)
        except Exception as e:
            return self._escalate(gid, st, now, f"không hỏi được Docker: {e}")
        st.last_docker = d
        if d is not None:
            st.houses = d.get("houses") or st.houses
        if d is None:
            return self._escalate(gid, st, now,
                                  f"container {gid} không tồn tại trên máy này (bị xoá, hoặc "
                                  "gateway chạy ở máy khác) → cần người")
        status, health = d["status"], d["health"]
        started = _parse_docker_ts(d["started_at"])
        if status == "restarting" or (status == "running" and started
                                      and now - started < self.docker_grace_sec
                                      and st.episode_actions == 0):
            st.diagnosis = "Docker đang tự dựng lại container (T1) — nhường, chưa can thiệp"
            return None

        if len(st.attempts) >= self.max_attempts:
            return self._escalate(
                gid, st, now,
                f"đã restart {st.episode_actions} lần mà gateway vẫn không phục vụ "
                f"(Docker: {status}/{health}) → hỏng tầng máy/cấu hình, cần người")

        if status == "paused":
            action, why = "unpause", "container bị pause"
        elif status in ("exited", "dead", "created"):
            action, why = "start", f"container {status} và Docker không tự dựng lại"
        else:
            action = "restart"
            why = (f"tiến trình sống nhưng không phục vụ /metrics (Docker: {status}/{health}) "
                   "— TREO; restart policy của Docker không xử lý trường hợp này")
        st.diagnosis = why
        if not self.enabled:
            return self._escalate(gid, st, now, why + " — chế độ chỉ quan sát, không tự sửa")

        try:
            if action == "unpause":
                self.docker.unpause(gid)
            elif action == "start":
                self.docker.start(gid)
            else:
                self.docker.restart(gid)
        except Exception as e:
            return self._escalate(gid, st, now, f"{action} thất bại: {e}")

        st.attempts.append(now)
        st.episode_actions += 1
        st.last_action_at = now
        st.state = REMEDIATING
        self.actions_total[gid] = self.actions_total.get(gid, 0) + 1
        ev = self._event("DOWN" if not st.notified else "ACT", gid, st, now,
                         action=action, attempt=st.episode_actions)
        st.notified = True
        return ev

    def _watch_restart(self, gid, st, now):
        if self.docker is None or not self.docker.available:
            return None
        try:
            d = self.docker.inspect(gid)
        except Exception:
            return None
        if d is None:
            return None
        prev, st.last_started = st.last_started, d.get("restart_count", 0)
        st.houses = d.get("houses") or st.houses
        # Crash = restart POLICY vừa ra tay (RestartCount tăng). Container được triển
        # khai lại (compose up / recreate) có RestartCount về 0, `docker restart` của
        # người vận hành không tăng bộ đếm: cả hai KHÔNG phải sự cố, không báo ai.
        if prev is None or d.get("restart_count", 0) <= prev:
            return None
        if st.last_action_at and now - st.last_action_at < self.verify_sec:
            return None                                    # do chính engine restart
        if st.state not in (HEALTHY, SUSPECT) or st.crash:
            return None
        st.last_docker = d
        died = _parse_docker_ts(d.get("finished_at"))
        st.state, st.crash = SUSPECT, True
        st.down_since = min(st.down_since or now, died if died and died <= now else now)
        st.diagnosis = (f"tiến trình gateway đã chết (crash) và được Docker restart policy "
                        f"khởi động lại — lần thứ {d.get('restart_count', '?')} (tầng 1)")
        if st.notified:
            return None
        ev = self._event("DOWN", gid, st, now, cause="crash")
        st.notified = True
        return ev

    def _crash_evidence(self, gid, st, now):
        """Ngay lúc phát hiện: container KHÔNG còn chạy là bằng chứng chắc chắn
        gateway đã chết → báo ngay, không chờ 30 s. Đang chạy thì crash đã do
        _watch_restart bắt (RestartCount tăng); còn lại có thể là treo hoặc lỡ một
        lần scrape → để vòng xác nhận quyết định."""
        if self.docker is None or not self.docker.available:
            return None
        try:
            d = self.docker.inspect(gid)
        except Exception:
            return None
        st.last_docker = d
        if d is None:
            return None
        st.houses = d.get("houses") or st.houses
        if d["status"] in ("exited", "dead", "restarting"):
            st.diagnosis = (f"tiến trình gateway đã chết (container {d['status']}) — "
                            + ("Docker restart policy đang tự dựng lại (tầng 1)"
                               if d["status"] == "restarting" else "Docker sẽ không tự dựng lại"))
        else:
            return None
        ev = self._event("DOWN", gid, st, now, cause="crash")
        st.notified = True
        return ev
