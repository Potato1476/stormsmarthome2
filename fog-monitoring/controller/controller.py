#!/usr/bin/env python3
"""
FOG-CONTROLLER — bộ não Monitor→Analyze→Plan của vòng điều khiển tự thích ứng
MAPE-K (Cải tiến 11). Chạy cạnh fog-prometheus (local), KHÔNG nằm trong data path.

  Monitor : poll Prometheus mỗi POLL_SEC — tuple fail rate + capacity cloud
            (metric tên bolts_process_latency = capacity THẬT, exporter tráo tên
             — xem BAO_CAO_TONG_HOP_MONOLITHIC §2.4, ĐỪNG "sửa" lại)
  Analyze : so ngưỡng (mặc định lấy từ số đo thực nghiệm 2026-07-03)
  Plan    : máy trạng thái có trễ (hysteresis) — leo thang nhanh (2 nhịp),
            hạ thang thận trọng (8 nhịp NORMAL liên tiếp ≈ 2 phút)
  Execute : publish mode (retained) lên MQTT topic `fog-control` trên cloud;
            các gateway (Spout_trigger, ADAPTIVE_FLUSH_ENABLED=true) tự giãn
            nhịp flush ×1/×2/×4.

Retained message ⇒ gateway khởi động lại nhận ngay mode hiện hành.
Fail-safe: controller chết → không ai đổi mode → gateway giữ mode cuối
(hoặc NORMAL) — hệ hoạt động như fog tĩnh bình thường.
"""
import json
import os
import time
import urllib.parse
import urllib.request

import paho.mqtt.client as mqtt

PROM = os.environ.get("PROM_URL", "http://fog-prometheus:9090")
MQTT_HOST = os.environ["CLOUD_MQTT_HOST"]
MQTT_PORT = int(os.environ.get("CLOUD_MQTT_PORT", "1883"))
TOPIC = os.environ.get("CONTROL_TOPIC", "fog-control")
POLL = float(os.environ.get("POLL_SEC", "15"))
# Ngưỡng từ số đo thật: mono tại điểm gãy fail ~346/s; capacity split 0.6-0.8 khi ngộp
FAIL_WARN = float(os.environ.get("FAIL_WARN", "5"))
FAIL_CRIT = float(os.environ.get("FAIL_CRIT", "50"))
CAP_WARN = float(os.environ.get("CAP_WARN", "0.60"))
CAP_CRIT = float(os.environ.get("CAP_CRIT", "0.85"))
ESCALATE_VOTES = int(os.environ.get("ESCALATE_VOTES", "2"))
DEESCALATE_VOTES = int(os.environ.get("DEESCALATE_VOTES", "8"))

LEVELS = ["NORMAL", "DEGRADED", "CRITICAL"]


def prom_scalar(expr):
    """Instant query → float đầu tiên, None nếu rỗng/lỗi (1 lần fail không giết vòng lặp)."""
    try:
        url = f"{PROM}/api/v1/query?" + urllib.parse.urlencode({"query": expr})
        with urllib.request.urlopen(url, timeout=8) as r:
            res = json.load(r)["data"]["result"]
        return float(res[0]["value"][1]) if res else None
    except Exception as e:
        print(f"[controller] prom query lỗi ({expr}): {e}", flush=True)
        return None


def vote():
    """Analyze: một 'phiếu' mức tải cloud tại thời điểm này."""
    fail = prom_scalar('sum(rate(topology_stats_failed[2m]))') or 0.0
    cap = prom_scalar('max(bolts_process_latency)') or 0.0  # capacity thật (tráo tên)
    if fail > FAIL_CRIT or cap > CAP_CRIT:
        level = "CRITICAL"
    elif fail > FAIL_WARN or cap > CAP_WARN:
        level = "DEGRADED"
    else:
        level = "NORMAL"
    return level, fail, cap


def main():
    client = mqtt.Client(client_id="fog-controller")
    client.reconnect_delay_set(1, 30)
    client.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
    client.loop_start()
    print(f"[controller] MAPE-K loop: prom={PROM} → mqtt {MQTT_HOST}:{MQTT_PORT}/{TOPIC} "
          f"(poll {POLL}s, ngưỡng fail {FAIL_WARN}/{FAIL_CRIT}, cap {CAP_WARN}/{CAP_CRIT})", flush=True)

    mode = "NORMAL"
    up_votes = 0     # số phiếu liên tiếp đòi mức CAO hơn mode hiện tại
    down_votes = 0   # số phiếu NORMAL liên tiếp (để hạ thang thận trọng)

    while True:
        level, fail, cap = vote()

        if LEVELS.index(level) > LEVELS.index(mode):
            up_votes += 1
            down_votes = 0
            if up_votes >= ESCALATE_VOTES:
                mode, up_votes = level, 0
        elif LEVELS.index(level) < LEVELS.index(mode):
            down_votes += 1
            up_votes = 0
            if down_votes >= DEESCALATE_VOTES:
                mode = LEVELS[LEVELS.index(mode) - 1]  # hạ TỪNG bậc, không rơi tự do
                down_votes = 0
        else:
            up_votes = down_votes = 0

        payload = json.dumps({"mode": mode, "fail_per_s": round(fail, 1),
                              "capacity": round(cap, 3), "ts": int(time.time())})
        client.publish(TOPIC, payload, qos=0, retain=True)
        print(f"[controller] vote={level} fail={fail:.1f}/s cap={cap:.2f} → mode={mode} "
              f"(up={up_votes} down={down_votes})", flush=True)
        time.sleep(POLL)


if __name__ == "__main__":
    main()
