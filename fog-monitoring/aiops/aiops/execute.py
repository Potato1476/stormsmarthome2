"""
EXECUTE — hai actuator của vòng MAPE-K:

  1. MqttActuator — publish mode (retained) lên topic `fog-control` trên cloud
     MQTT. GIỮ NGUYÊN hợp đồng payload của v1 ({"mode": ...}) nên toàn bộ
     gateway (Spout_trigger + AdaptiveFlushState, ADAPTIVE_FLUSH_ENABLED=true)
     hoạt động không cần sửa: NORMAL=flush 60s, DEGRADED=120s, CRITICAL=240s.
     Retained ⇒ gateway khởi động lại nhận ngay mode hiện hành.
     Fail-safe ⇒ engine chết thì không ai đổi mode, hệ chạy như fog tĩnh.

  2. SlackIncidentNotifier — thông báo vòng đời incident (OPEN/RESOLVE) cho
     người vận hành: mỗi sự cố đúng 2 tin, không bão cảnh báo.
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
