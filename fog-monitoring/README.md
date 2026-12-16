# Hệ giám sát Fog IoT — metric, log, trace, cảnh báo

```
                 MÁY LOCAL (sau NAT)                                          EC2 (cloud)
 ┌───────────────────────────────────────────────────────┐      ┌────────────────────────────────────────┐
 │ gw-01..gw-08 ──:9091 metric──────────┐                │      │ Storm nimbus/supervisor/worker (FILE)  │
 │      │  stdout log ─┐  OTLP span ─┐  │                │      │ MySQL · MQTT · web · Jaeger (stdout)   │
 │      ▼              ▼             ▼  ▼                │      │          │                             │
 │ fog-alloy ── lọc nhiễu, tách trường ──┬─► fog-loki    │      │     cloud-alloy                        │
 │   cAdvisor/node · span → đệm đĩa      │   (24 giờ)    │      │          ▼                             │
 │                                       │               │ WAN  │  cloud-loki-gateway :3100 (Basic auth) │
 │                                       └─ WAL trên đĩa ┼─────►│          ▼                             │
 │                                                       │      │     cloud-loki ── IAM role ──► S3      │
 │ fog-prometheus ── kéo :8000 / :12345 / :3100/metrics ─┼─────►│     (90 ngày, không access key)        │
 │ fog-alertmanager ─► Slack (kênh vận hành)             │      │ Jaeger :4317 ◄── span (đệm đĩa ở biên) │
 │ fog-grafana :3000 ── đọc LokiCloud / JaegerCloud ─────┼─────►│                                        │
 └───────────────────────────────────────────────────────┘      └────────────────────────────────────────┘
```

Nguyên tắc giữ từ đồ án: **giám sát đặt ở máy local và KÉO metric cloud về**
(máy local sau NAT, cloud không gọi ngược vào được). Riêng **log** đi theo chiều
ngược lại — Alloy biên đẩy RA cloud (kết nối đi ra nên không vướng NAT) — để mọi
log, của cả hai tầng, về một kho dài hạn trên S3.

**Alloy → Loki → S3.** Alloy thu và xử lý, Loki đánh chỉ mục và nén, S3 là nơi cất.
Alloy biên gửi mỗi dòng log tới **hai** nơi:

| Đích | Giữ | Để làm gì |
|---|---|---|
| fog-loki (local) | 24 giờ | xem nhanh, xem được cả khi mất WAN |
| cloud-loki → S3 | 90 ngày | kho dài hạn, bền (mất laptop/EC2 không mất log) |

Đường lên cloud có **WAL trên đĩa** (`loki.write` + `wal`): mất WAN thì log chờ ở
biên, có WAN thì gửi tiếp — đã thử cắt Loki cloud 62 s: 315/315 dòng phát trong lúc
mất đều có mặt trên S3, khớp từng service.

**Xác thực S3 bằng IAM role, không user/key.** Terraform (`infrastructure/terraform/logs.tf`)
tạo bucket (chặn public, SSE-S3, chỉ TLS, lifecycle 120 ngày làm lưới an toàn), role
`fog-cloud-node-role` với quyền tối thiểu trên đúng bucket đó, và gắn instance profile
vào EC2 (IMDSv2, hop limit 2 để container lấy được credential). Container Loki chỉ có
`LOKI_S3_BUCKET` và `AWS_REGION`; credential tạm thời do AWS SDK lấy từ IMDS.

Mật khẩu `LOKI_CLOUD_PASSWORD` (trong `.env.gateway`/`.env.cloud`, không commit) chỉ
bảo vệ **đầu vào** Loki cloud qua nginx — Loki không tự xác thực, và cổng 3100 nằm
trên Internet.

## Thành phần

| Container | Ở đâu | Vai trò | Cổng |
|---|---|---|---|
| fog-prometheus | local | metric 30 ngày, luật cảnh báo | 9090 |
| fog-alertmanager | local | gom nhóm, chống lặp, gửi Slack kênh admin | 9193 |
| fog-loki | local | log biên nóng, giữ 24 giờ | 3100 |
| fog-alloy | local | thu log container → fog-loki + Loki cloud (WAL); cAdvisor, node; span OTLP → Jaeger (đệm đĩa) | 12345 (UI), 4318 (OTLP) |
| fog-grafana | local | 5 dashboard, 5 datasource | 3000 |
| cloud-loki-gateway | EC2 | nginx: Basic auth cho ghi/đọc, mở /metrics | 3100 |
| cloud-loki | EC2 | kho log dài hạn của CẢ HAI tầng, lưu trên S3, giữ 90 ngày | (nội bộ) |
| cloud-alloy | EC2 | log container + file log Storm; cAdvisor, node | 12345 |
| jaeger | EC2 | trace (có sẵn từ Phase P5) | 16686, 4317 |

## Dashboard (Grafana → thư mục *Fog Computing*)

| uid | Tên | Nội dung |
|---|---|---|
| fog-overview | Tổng quan vận hành *(trang chủ)* | sức khoẻ, luồng biên→cloud, MAPE-K, cảnh báo, tài nguyên, log lỗi |
| fog-containers | Container & máy chủ | CPU/RAM/mạng/throttle từng container, máy local và EC2 |
| fog-logs | Log tập trung | chọn Loki biên/cloud, lọc service/mức/chuỗi; bảng cảnh báo theo nhà; log worker Storm |
| fog-observability | Hệ giám sát, cảnh báo & trace | target, alert, đường log, đường trace, danh sách trace |
| fog-vs-mono-001 | Fog vs Monolithic | dashboard đo đạc của đồ án (giữ nguyên) |

Sửa dashboard: sửa `grafana/build_dashboards.py` rồi `python3 fog-monitoring/grafana/build_dashboards.py`
(Grafana tự nạp sau ~30 s). Không sửa tay file JSON.

## Log

- Nhãn (index): `tier` (edge/cloud), `service`, `container`, `gateway_id`, `level`, `component`,
  với cảnh báo thêm `severity`, `alert_kind` (ceiling/zscore/stuck/silence), `delivery`.
- Structured metadata (không index, lọc được): `house`, `household`, `plug`, `http`,
  `topology`, `worker_port`.
- **Lọc nhiễu tại Alloy biên**: Storm LocalCluster trong mỗi gateway in ~650 dòng INFO/phút
  (Curator/ZooKeeper nối lại liên tục). Alloy bỏ các dòng INFO của `o.a.s.*` và vài WARN vô hại
  đã biết, giữ WARN/ERROR và mọi dòng ứng dụng `[Component-gw-xx] ...`. Còn ~3 dòng/phút/gateway.
  Lượng đã bỏ: dashboard *Hệ giám sát* → "Nhiễu đã lọc".
- Metric sinh từ log (Prometheus): `loki_process_custom_log_lines_total{service,level}`,
  `loki_process_custom_gateway_anomaly_alerts_total{severity,alert_kind}`,
  `loki_process_custom_slack_detect_to_ack_ms_bucket`.

Ví dụ LogQL:

```logql
{service=~"gw-.*", severity="CRITICAL"}                       # mọi cảnh báo nguy hiểm
{service=~"gw-.*", alert_kind="silence"} | house="3"          # thiết bị im lặng của nhà 3
{service="cloud-supervisor", component="worker"} |= "Bolt_cloudMerge"
sum by (level) (count_over_time({tier="edge"}[5m]))
```

## Trace

Gateway (`OTEL_ENABLED=true`, lấy mẫu 5% lô) → `fog-alloy:4318` → hàng đợi trên đĩa
(`otelcol.storage.file`, thử lại vô hạn) → Jaeger cloud. Cloud worker gửi thẳng Jaeger. Một trace
gồm `gateway.flush_batch` → `cloud.receive` → `cloud.merge` (→ `cloud.db_write`).
Từ span trong Grafana bấm **Logs for this span** để nhảy sang log đúng gateway.

otel-collector cũ (Phase P5) vẫn giữ: `--profile otelcol-legacy` + `OTEL_GATEWAY_ENDPOINT=http://otel-collector:4318`.

## Cảnh báo hạ tầng (Prometheus → Alertmanager → Slack)

| File | Luật |
|---|---|
| `prometheus/alert-rules.yml` | GatewayDown, OfflineQueueGrowing*, CloudTupleFailures, CloudExporterDown |
| `prometheus/slo-rules.yml` | SLOFastBurn, SLOSlowBurn (burn-rate đa cửa sổ) |
| `prometheus/observability-rules.yml` | GatewayMemoryNearLimit, GatewayCpuSaturated, ContainerRestartLoop, CloudHostMemoryLow, CloudDiskFilling, LogErrorBurst, SlackDeliveryFailing, ObservabilityComponentDown, LogShippingFailing, LokiS3WriteFailing, TraceExportBacklog |

\* OfflineQueueGrowing chỉ hiện trên UI (trùng SLO freshness), không gửi Slack.
Khác với cảnh báo **bất thường dữ liệu** (gateway gửi thẳng Slack theo từng nhà), luồng này dành cho
người vận hành và đi kênh admin `SLACK_WEBHOOK_URL`.

Sửa luật xong: `curl -X POST localhost:9090/-/reload`.

## Lưu ý bảo mật

Loki cloud có Basic auth (nginx) cho ghi/đọc log. Alloy cloud (12345), Storm UI, Jaeger
**không có xác thực**; security group chỉ nên mở cho IP của bạn (`your_ip_cidr` trong
`infrastructure/terraform/terraform.tfvars`). S3 bucket không bao giờ công khai, chỉ role
của EC2 đọc/ghi được.

Alloy biên chạy `--stability.level=experimental` vì WAL của `loki.write` còn ở mức thử nghiệm.
