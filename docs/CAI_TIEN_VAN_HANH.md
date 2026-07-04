# CẢI TIẾN 7 — VẬN HÀNH TIN CẬY (DevOps / AIOps) CHO KIẾN TRÚC FOG

*Bổ sung 2026-07-03 · Thay thế "Cải tiến 7 — TagAwareScheduler" cũ (đã loại bỏ — xem §4)*

## Vì sao cần

Một hệ biên thực tế gồm nhiều gateway đặt tại hộ dân, **chạy không người giám sát**. Các đồ án
IoT thuần mô phỏng thường dừng ở "chạy được"; giá trị thực tế nằm ở chỗ hệ **tự sống sót**:
tiến trình treo phải tự dậy, hạ tầng hỏng phải tự báo, code đổi phải tự kiểm chứng. Ba lớp dưới
đây tốn ~0 chi phí hạ tầng (tận dụng Docker/Prometheus/GitHub sẵn có) — đúng tinh thần tiết
kiệm của fog.

## Lớp 1 — Tự phục hồi (self-healing)

- **Ở đâu**: `docker-compose.gateway.yml` → `x-gateway-base` (áp cho cả 8 gateway + gw-single).
- **Cơ chế**: `healthcheck` mở TCP tới cổng metrics 9091 mỗi 15s (dùng `bash /dev/tcp` vì image
  JRE không có curl); 3 lần fail liên tiếp → container `unhealthy` → `restart: unless-stopped`
  kéo dậy trong vài giây.
- **Vì sao an toàn với dữ liệu**: kết hợp Store-and-Forward (Cải tiến 4) — trong lúc container
  restart, broker local giữ kết nối publisher; sau khi dậy gateway đọc tiếp; batch chưa đẩy nằm
  trong `queue.jsonl` trên volume, không mất.
- **MTTR**: từ "khi nào người dùng nhận ra dashboard đứng" (phút→giờ) xuống **≤45 giây**
  (3×15s check + start).

## Lớp 2 — Giám sát hạ tầng chủ động (AIOps)

- **Ở đâu**: `fog-monitoring/prometheus/alert-rules.yml` (mount vào fog-prometheus, xem
  http://localhost:9090/alerts).
- **4 luật**, ngưỡng lấy từ số đo thực nghiệm (không bịa):

| Luật | Điều kiện | Ý nghĩa |
|---|---|---|
| `GatewayDown` | `up{tier="gateway"}==0` 30s | Gateway rơi khỏi lưới (container chết đến mức healthcheck không cứu nổi, Pi mất điện, WiFi đứt) |
| `OfflineQueueGrowing` | queue >10 batch trong 2' | Mất WAN/cloud — dữ liệu ĐANG được giữ an toàn nhưng cần người xử lý đường truyền |
| `CloudTupleFailures` | fail >50 tuple/s 5' | Cloud quá tải thật (mono tại điểm gãy đo được ~346/s — ngưỡng 50 là chuông sớm) |
| `CloudExporterDown` | exporter cloud mất 1' | Mù giám sát tầng cloud |

- **Quan hệ với cảnh báo sẵn có**: Cải tiến 5 (EWMA z-score → Slack) cảnh báo bất thường
  **dữ liệu** (thiết bị điện bất thường của người dùng); lớp này cảnh báo sức khoẻ **hạ tầng**
  (của người vận hành). Hai kênh độc lập, không dẫm nhau.

## Lớp 3 — CI/CD (DevOps)

- **Ở đâu**: `.github/workflows/ci.yml`.
- Mỗi push/PR: build + chạy **18 unit test** fog-gateway (alert routing, Slack notifier,
  anomaly detector), build jar fog-cloud, build image gateway, và validate cả 2 file compose.
- Ý nghĩa: mọi thay đổi vào nhánh chính đều qua kiểm chứng máy — chuẩn công nghiệp mà đồ án
  demo thường bỏ qua; cũng là bằng chứng "reproducible build" cho hội đồng.

## §4. Ghi chú: vì sao LOẠI BỎ TagAwareScheduler (cải tiến 7 cũ)

Bộ lập lịch tuỳ biến gán executor theo nhãn tầng chỉ có ý nghĩa khi biên + cloud **chung một
cụm Storm**. Kiến trúc đề xuất đã tách hẳn 2 hệ Storm độc lập vật lý: mỗi gateway tự chạy
Storm instance của mình; cụm cloud chỉ còn **1 supervisor đồng nhất + 1 bolt hợp nhất** —
scheduler tuỳ biến không thể ra quyết định nào khác scheduler mặc định. Loại bỏ nó = bớt một
thành phần bảo trì, bớt một rủi ro tương thích khi nâng cấp Storm, và phân bổ topology vẫn
tất định vì chỉ còn một cách đặt chỗ. (Đã gỡ khỏi: `CloudMainTopo`, `nimbus.yaml`,
`supervisor.yaml`, compose mount, Dockerfile, module `tagawarescheduler/`.)

## Ảnh hưởng đến phép đo: KHÔNG

Cả 3 lớp đều nằm NGOÀI data path (healthcheck mở 1 TCP connect/15s; alert rules chạy trong
Prometheus sẵn có; CI chạy trên GitHub) — không đổi bất kỳ logic xử lý hay metric đo nào,
giữ nguyên tính công bằng khi so sánh với Monolithic.

## Hướng phát triển tiếp (đưa vào chương "hướng phát triển" của đồ án)

- **MLOps cho forecast**: theo dõi sai số dự báo (MAE) như một metric Prometheus, tự cảnh báo
  khi model drift; retrain định kỳ tại cloud, đẩy hệ số xuống gateway qua MQTT topic cấu hình.
- **OTA update đội gateway**: rolling restart 8 gateway theo lô kèm healthcheck gate — nâng cấp
  phần mềm biên không downtime.
- ~~Autoscaling/điều tiết theo cảnh báo~~ → **ĐÃ HIỆN THỰC (Cải tiến 11)**: vòng điều khiển
  MAPE-K khép kín — `fog-controller` đọc Prometheus, phát mode qua MQTT `fog-control`,
  gateway giãn nhịp flush ×1/×2/×4. Xem THESIS.tex Cải tiến 11 + DO_DAC mục KB-ADAPT.
