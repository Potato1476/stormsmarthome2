"""
MONITOR — thu tín hiệu vận hành từ Prometheus local (fog-prometheus).

Khác biệt then chốt so với fog-controller v1: v1 theo dõi 2 metric cloud
KHÔNG BAO GIỜ phản hồi trong hệ fog khoẻ (topology_stats_failed = 0 cấu trúc
vì tuple không neo; capacity merge bolt ≈ 0 vì duty-cycle cực thấp — xem
BAO_CAO_KB_ADAPT.md). v2 chuyển sang tín hiệu PHÍA GATEWAY đã kiểm chứng là
có phản hồi bằng số đo thật:

  queue_depth      — KB2: 0 → 1440 batch khi WAN đứt, xả về 0 trong 137 s
  flush_latency_ms — tăng khi cloud MQTT chậm/nghẽn
  publish/ingest   — mất cân bằng khi gateway đẩy không kịp

Hai metric cloud của v1 vẫn giữ lại (một sự cố cloud thật vẫn nên được bắt
nếu chúng chịu nhói lên), nhưng không còn là tín hiệu duy nhất.
"""
import json
import urllib.parse
import urllib.request


class Signal:
    """Đặc tả một tín hiệu: truy vấn PromQL + rào tuyệt đối + có dự báo hay không."""

    def __init__(self, query, warn_abs=None, crit_abs=None,
                 forecastable=False, z_threshold=4.0, unit=""):
        self.query = query
        self.warn_abs = warn_abs        # vượt -> tối thiểu WARNING (None = tắt)
        self.crit_abs = crit_abs        # vượt -> CRITICAL (None = tắt)
        self.forecastable = forecastable  # bật Holt + leo thang dự phòng
        self.z_threshold = z_threshold  # ngưỡng z một phía (chỉ chiều tăng là xấu)
        self.unit = unit


# Rào tuyệt đối lấy từ số đo thực nghiệm 2026-07 (xem BAO_CAO_AIOPS.md):
#  - queue_depth: bình thường = 0 tuyệt đối; 30 batch ~ 40s tồn đọng (WARN),
#    300 batch ~ 6 phút tồn đọng (CRIT; KB2 đo max 1440 sau 30' outage).
#  - flush_latency_ms: nền ~ vài trăm ms; 5s là bất thường rõ, 15s là nghẽn nặng.
#  - cloud_capacity/cloud_fail_rate: ngưỡng kế thừa nguyên trạng từ v1.
SIGNALS = {
    "queue_depth": Signal(
        query="max(fog_gateway_store_queue_size)",
        warn_abs=30, crit_abs=300, forecastable=True, unit="batch"),
    "flush_latency_ms": Signal(
        query="max(fog_gateway_flush_latency_ms)",
        warn_abs=5000, crit_abs=15000, forecastable=True, unit="ms"),
    "publish_rate": Signal(
        query="sum(rate(fog_gateway_mqtt_published_total[2m]))", unit="msg/s"),
    "ingest_rate": Signal(
        query="sum(rate(fog_gateway_tuples_processed_total[2m]))", unit="tuple/s"),
    "cloud_capacity": Signal(
        query="max(bolts_process_latency)",  # = capacity thật, exporter tráo tên
        warn_abs=0.60, crit_abs=0.85),
    "cloud_fail_rate": Signal(
        query="sum(rate(topology_stats_failed[2m]))",
        warn_abs=5, crit_abs=50, unit="fail/s"),
}


class PrometheusMonitor:

    def __init__(self, prom_url, signals=None, timeout=8):
        self.prom_url = prom_url.rstrip("/")
        self.signals = signals or SIGNALS
        self.timeout = timeout

    def _scalar(self, expr):
        try:
            url = self.prom_url + "/api/v1/query?" + urllib.parse.urlencode({"query": expr})
            with urllib.request.urlopen(url, timeout=self.timeout) as r:
                res = json.load(r)["data"]["result"]
            return float(res[0]["value"][1]) if res else None
        except Exception as e:
            print(f"[aiops.monitor] prom query lỗi ({expr}): {e}", flush=True)
            return None

    def vector(self, expr):
        """Kết quả dạng vector (nhiều chuỗi, giữ nhãn) — [] nếu lỗi/không có."""
        try:
            url = self.prom_url + "/api/v1/query?" + urllib.parse.urlencode({"query": expr})
            with urllib.request.urlopen(url, timeout=self.timeout) as r:
                return json.load(r)["data"]["result"]
        except Exception as e:
            print(f"[aiops.monitor] prom query lỗi ({expr}): {e}", flush=True)
            return []

    def sample(self):
        """Một vòng poll: {tên tín hiệu: giá trị} — thiếu metric trả về None."""
        return {name: self._scalar(sig.query) for name, sig in self.signals.items()}
