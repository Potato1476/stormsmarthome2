"""
Tầng AIOps của hệ Fog — vòng MAPE-K hoàn chỉnh với baseline học động,
dự báo xu hướng và tương quan sự kiện.

  monitor    : thu tín hiệu vận hành từ Prometheus (tín hiệu CÓ PHẢN HỒI:
               queue depth, flush latency — thay cho metric chết của v1)
  baseline   : EWMA mean/var (West 1979, cùng thuật toán với detector Java
               tại biên) + CUSUM phát hiện trôi chậm
  forecast   : Holt double exponential smoothing — cảnh báo TRƯỚC khi nghẽn
  plan       : máy trạng thái hysteresis NORMAL/DEGRADED/CRITICAL
  correlate  : gom sự kiện thô thành incident — chống bão cảnh báo
  execute    : actuator MQTT (fog-control, retained) + thông báo Slack
  knowledge  : lưu baseline, quyết định, incident (JSONL) — chữ K của MAPE-K
  engine     : vòng lặp chính, chạy `python -m aiops.engine`
  edge_detector : bản Python đối chiếu của AnomalyDetector v2 (Java) cho
               replay/đánh giá offline — cùng công thức, cùng tham số
"""

__version__ = "1.0.0"
