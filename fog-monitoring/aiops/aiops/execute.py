"""
EXECUTE — hai actuator của vòng MAPE-K:

  1. MqttActuator — publish mode (retained) lên topic `fog-control` trên cloud
     MQTT. GIỮ NGUYÊN hợp đồng payload của v1 ({"mode": ...}) nên toàn bộ
     gateway (Spout_trigger + AdaptiveFlushState, ADAPTIVE_FLUSH_ENABLED=true)
     hoạt động không cần sửa: NORMAL=flush 60s, DEGRADED=120s, CRITICAL=240s.
     Retained ⇒ gateway khởi động lại nhận ngay mode hiện hành.
     Fail-safe ⇒ engine chết thì không ai đổi mode, hệ chạy như fog tĩnh.

  2. SlackIncidentNotifier — thông báo vòng đời incident (OPEN/RESOLVE) cho
     người vận hành: mỗi sự cố đúng 2 tin, không bão cảnh báo. Cùng kênh đó
     nhận vòng đời KHẮC PHỤC gateway (remediate.py): đã tự sửa gì, hồi phục
     sau bao lâu, hoặc leo thang khi cần người — tối đa 3 tin mỗi sự cố.
"""
import json
import time
import urllib.request


class MqttActuator:

    def __init__(self, host, port=1883, topic="fog-control", client_id="fog-aiops"):
        import paho.mqtt.client as mqtt
        self.topic = topic
        self.client = mqtt.Client(client_id=client_id)
        self.client.reconnect_delay_set(1, 30)
        self.client.connect(host, port, keepalive=30)
        self.client.loop_start()

    def apply(self, mode, reason, assessments, actions=None):
        payload = json.dumps({
            "mode": mode,                       # hợp đồng v1 — gateway cũ chỉ đọc trường này
            "actions": actions or {},           # hợp đồng v2 — quyết định phân bố 4 núm
            "reason": reason,                   # chuẩn AIOps: quyết định giải thích được
            "signals": {n: a.as_dict() for n, a in assessments.items()
                        if a.severity != "NONE"},
            "ts": int(time.time()),
        })
        self.client.publish(self.topic, payload, qos=0, retain=True)


class SlackIncidentNotifier:

    def __init__(self, webhook_url=None, timeout=8):
        self.webhook_url = webhook_url or None
        self.timeout = timeout

    def _post(self, text):
        if not self.webhook_url:
            return False
        try:
            req = urllib.request.Request(
                self.webhook_url,
                data=json.dumps({"text": text}).encode(),
                headers={"Content-Type": "application/json"})
            urllib.request.urlopen(req, timeout=self.timeout)
            return True
        except Exception as e:
            print(f"[aiops.execute] slack lỗi: {e}", flush=True)
            return False

    def notify(self, event, incident):
        if event == "OPEN":
            ev = "; ".join(f"{e['signal']}={e['value']} ({e['detector']}: {e['detail']})"
                           for e in incident.opening_evidence_short())
            return self._post(
                f":rotating_light: *[AIOps] MỞ incident {incident.id}* — mode "
                f"{incident.peak_mode}. Bằng chứng: {ev or 'leo thang theo phiếu'}")
        if event == "RESOLVE":
            peaks = ", ".join(f"{k} đỉnh {v:.1f}" for k, v in incident.peaks.items())
            return self._post(
                f":white_check_mark: *[AIOps] ĐÓNG incident {incident.id}* — kéo dài "
                f"{incident.duration_sec:.0f}s, mode đỉnh {incident.peak_mode}, "
                f"{incident.raw_events} sự kiện thô đã gom. {peaks}")
        return False

    def notify_remediation(self, ev):
        """Vòng đời sự cố gateway, mỗi sự cố tối đa 2 tin trên kênh vận hành:
        🔴 NGỪNG PHỤC VỤ (kèm chẩn đoán + cách xử lý) → 🟢 HOẠT ĐỘNG LẠI (kèm MTTR,
        tầng nào đã cứu). Hết cách thì 🚨 CẦN NGƯỜI. Lần restart thứ 2+ chỉ ghi
        tri thức. Chập chờn một lần scrape (chưa từng báo chết) thì im lặng."""
        gid, kind = ev["gateway_id"], ev["event"]
        houses = ev.get("houses") or []
        where = f" (phục vụ nhà {', '.join(map(str, houses))})" if houses else ""
        if kind == "DOWN":
            how = (f"AIOps `{ev['action']}` lần {ev['attempt']} (ngân sách {ev['budget']})"
                   if ev.get("action") else "Docker restart policy đang tự dựng lại — AIOps theo dõi")
            return self._post(
                f":red_circle: *[AIOps] {gid} NGỪNG PHỤC VỤ*{where} — mất tín hiệu {ev['down_for_sec']}s\n"
                f"Chẩn đoán: {ev['diagnosis']}\nXử lý: {how}")
        if kind in ("RECOVER", "SELF_HEALED") and ev.get("notified"):
            return self._post(
                f":large_green_circle: *[AIOps] {gid} ĐÃ HOẠT ĐỘNG LẠI* sau {ev['mttr_sec']}s{where}\n"
                f"Xử lý bởi: {ev['healed_by']} · AIOps can thiệp {ev['episode_actions']} lần")
        if kind in ("ESCALATE", "MONITORING_GAP"):
            icon = ":eyes:" if kind == "MONITORING_GAP" else ":rotating_light:"
            return self._post(
                f"{icon} *[AIOps] {gid} CẦN NGƯỜI VẬN HÀNH*{where} — mất tín hiệu {ev['down_for_sec']}s\n"
                f"Chẩn đoán: {ev['diagnosis']}\n"
                f"Đã thử: {ev['episode_actions']} lần · engine ngừng can thiệp gateway này "
                f"cho tới khi nó lên lại")
        return False


class HouseNotifier:
    """Báo CHỦ NHÀ khi gateway phục vụ nhà họ ngừng / hoạt động lại — cùng bảng
    định tuyến với cảnh báo bất thường của gateway (alert-routes.json: houseId →
    webhook kênh riêng của nhà). Nhà không có kênh riêng thì không gửi: kênh mặc
    định là kênh vận hành, đã nhận bản kỹ thuật."""

    def __init__(self, routes_file=None, poster=None):
        self.routes = {}
        if routes_file:
            try:
                with open(routes_file) as f:
                    self.routes = {int(k): v for k, v in
                                   (json.load(f).get("routes") or {}).items() if v}
            except (OSError, ValueError) as e:
                print(f"[aiops.execute] không đọc được bảng định tuyến nhà: {e}", flush=True)
        self.poster = poster or SlackIncidentNotifier

    def _post(self, house, text):
        url = self.routes.get(house)
        return bool(url) and self.poster(url)._post(text)

    def notify(self, ev):
        kind, sent = ev["event"], 0
        for h in ev.get("houses") or []:
            if h not in self.routes:
                continue
            if kind == "DOWN":
                text = (f":warning: *Nhà {h}: giám sát điện tạm gián đoạn*\n"
                        "Bộ xử lý tại khu vực của bạn vừa ngừng hoạt động. Hệ thống đang "
                        "tự khôi phục; trong lúc này cảnh báo bất thường có thể đến chậm.")
            elif kind == "ESCALATE":
                text = (f":hourglass_flowing_sand: *Nhà {h}: sự cố chưa tự khắc phục được*\n"
                        "Kỹ thuật viên đã được báo và đang xử lý. Chúng tôi sẽ báo lại khi xong.")
            elif kind in ("RECOVER", "SELF_HEALED") and ev.get("notified"):
                text = (f":white_check_mark: *Nhà {h}: giám sát điện đã hoạt động lại*\n"
                        f"Gián đoạn {ev['mttr_sec']} giây. Cảnh báo bất thường đã chạy bình thường trở lại.")
            else:
                continue
            sent += bool(self._post(h, text))
        return sent
