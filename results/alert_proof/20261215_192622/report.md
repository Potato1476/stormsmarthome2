# Chứng minh cảnh báo tại gateway — 2026-12-15 19:26:29

**Kết luận: ĐẠT** — 3/3 spike đi đủ 3 chặng (phát hiện → bus cục bộ → Slack xác nhận).

Gateway: gw-01, gw-02, gw-03, gw-04, gw-05, gw-06, gw-07, gw-08 · trần công suất 2500 W · spike dùng plugId ≥ 90.

| Nhà | Plug | Giá trị | Gateway phát hiện | Bus `fog-alerts` (từ lúc tiêm) | Slack | Tiêm → Slack xác nhận | Thời gian POST | Kênh đích |
|---|---|---|---|---|---|---|---|---|
| 0 | 90 | 3001 W | gw-01 · CRITICAL | fog-alerts/0 (+370 ms) | HTTP 200 | 1011 ms | 640 ms | kênh mặc định (…ffEAhg) |
| 1 | 91 | 3002 W | gw-01 · CRITICAL | fog-alerts/1 (+107 ms) | HTTP 200 | 1051 ms | 401 ms | kênh riêng nhà 1 (…nSxmn4) |
| 3 | 92 | 3003 W | gw-01 · CRITICAL | fog-alerts/3 (+48 ms) | HTTP 200 | 1093 ms | 407 ms | kênh riêng nhà 3 (…PNKd4K) |

## Metric Prometheus của gateway (trước → sau)

| Metric | Trước | Sau | Chênh |
|---|---|---|---|
| `fog_gateway_alerts_fired_total` | 0 | 3 | +3 |
| `fog_gateway_alerts_delivered_total` | 0 | 3 | +3 |
| `fog_gateway_alerts_delivery_failed_total` | 0 | 0 | +0 |

Slack xác nhận thêm 3 cảnh báo, lỗi 0.

## Bằng chứng thô

- `local_bus.log`: bản tin JSON bắt được trên topic `fog-alerts/#` (cột 1 = unix time).
- `gateway.log`: dòng `ALERT` (phát hiện) và `[SlackNotifier] DELIVERED ... http=200` (Slack nhận).
- `metrics.json`: counter cảnh báo của từng gateway trước và sau khi tiêm.
- Chụp màn hình kênh Slack tại thời điểm trên để đối chiếu nội dung tin nhắn.
