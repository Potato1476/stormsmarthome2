# Demo cảnh báo tại gateway — 2026-12-15 21:40:44

**Kết luận: ĐẠT** — 3/3 kịch bản đúng kỳ vọng.

Gateway gw-01, gw-02, gw-03, gw-04, gw-05, gw-06, gw-07, gw-08 · trần tuyệt đối 3500 W (ổ cắm 16 A) · 25 s dữ liệu nền rồi tạo sự kiện · 1 bản đo/giây/thiết bị.

| Kịch bản | Tình huống | Kỳ vọng | Gateway phát hiện | Bus `fog-alerts` | Slack | Sự kiện → Slack xác nhận | Kênh | Kết quả |
|---|---|---|---|---|---|---|---|---|
| A. Quá tải nguy hiểm | Bình nóng lạnh ~1500 W vọt lên 4000 W, giữ 10 s (vượt trần ổ 16 A) | CRITICAL | CRITICAL — reading 4022W exceeds absolute ceiling 3500W | fog-alerts/1 (+77 ms) | HTTP 200, 1 tin | 567 ms | kênh riêng nhà 1 (…nSxmn4) | ✅ |
| B. Thiết bị lớn chạy bình thường | Thiết bị ~2800 W chạy ổn định suốt phiên (như plug 0:0:11 trong DEBS) | không báo | không có (đúng kỳ vọng) | — | không gửi | — | kênh mặc định (…ffEAhg) | ✅ |
| C. Lệch thói quen | Tủ lạnh ~120 W bỗng vọt 720 W trong 1 nhịp (máy nén kẹt) | WARNING | WARNING — reading 720W is 232.2 sigma from baseline 120W | fog-alerts/3 (+119 ms) | HTTP 200, 1 tin | 1030 ms | kênh riêng nhà 3 (…PNKd4K) | ✅ |

## Metric Prometheus của gateway (trước → sau)

| Metric | Trước | Sau | Chênh |
|---|---|---|---|
| `fog_gateway_alerts_fired_total` | 578 | 580 | +2 |
| `fog_gateway_alerts_delivered_total` | 430 | 432 | +2 |
| `fog_gateway_alerts_delivery_failed_total` | 148 | 148 | +0 |
| `fog_gateway_alerts_suppressed_total` | 0 | 9 | +9 |

`alerts_suppressed_total` tăng ở kịch bản A: quá tải kéo dài 10 s nhưng chỉ gửi 1 tin (cooldown theo thiết bị), tránh spam kênh Slack.

## Bằng chứng thô

- `feed.csv`: toàn bộ bản đo đã phát (thời điểm, kịch bản, công suất).
- `local_bus.log`: bản tin JSON trên topic `fog-alerts/#` (cột 1 = unix time).
- `gateway.log`: dòng `ALERT` (phát hiện) và `[SlackNotifier] DELIVERED ... http=200` (Slack nhận).
- `metrics.json`: counter cảnh báo từng gateway trước và sau.
- Chụp kênh Slack tại thời điểm trên để đối chiếu nội dung tin nhắn.
