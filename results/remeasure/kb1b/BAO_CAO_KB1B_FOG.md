# BÁO CÁO KB1-B — SCALABILITY FOG 1 GATEWAY (RAMP 1→40 nhà, 4 run)

*Phiên đo: 2026-07-04 · **4 run** (thiếu run5; run1 đo lại 2 lần) · Đã kiểm định độc lập, thay bản Antigravity (xem §5 lỗi đã sửa)*

---

## 1. Bức tranh một đoạn

**Một gateway biên đơn lẻ gánh cả 40 nhà xử lý y hệt 8 gateway** — không mất dữ liệu, độ trễ phẳng,
CPU biên gần như không nhúc nhích. Ba luận điểm ROBUST:
- **Throughput lossless**: 1 gateway xử lý **248.8 msg/s** (property==1) ở 40 nhà — **bằng đúng 8 gateway (248.6)**, `fail_per_s=0` cả 4 run.
- **Độ trễ e2e phẳng** (sliceGap=1, run4): **12–20 giây, trần ~83s** mọi mức tải — gần như trùng KB1-A 8-GW (13–20s).
- **CPU biên cực nhàn**: `gwcap_max` chỉ **~1.1%** ở 40 nhà ⇒ còn thừa rất nhiều.

## 2. Bảng số liệu (mean, 4 run)

| Nấc | Tải danh nghĩa | `tup_per_s` (property==1) | `fail/s` | e2e sliceGap=1 (avg/max) | WAN (KB/phút) | `gwcap_max` (CPU biên) |
|---:|---:|---:|---:|---:|---:|---:|
| 1 nhà  | 10  | 6.7   | 0 | 19.8s / 82.9s | 15.4  | 0.07% |
| 5 nhà  | 50  | 32.8  | 0 | 14.9s / 82.4s | 51.6  | 0.16% |
| 10 nhà | 100 | 64.5  | 0 | 12.1s / 82.9s | 99.3  | 0.33% |
| 20 nhà | 200 | 125.6 | 0 | 13.6s / 83.0s | 189.4 | 0.69% |
| 40 nhà | 400 | 248.8 | 0 | 15.2s / 82.1s | 413.7 | **1.12%** |

## 3. Dự đoán TRẦN xử lý biên (Edge Ceiling)

`gwcap%` tuyến tính theo tải thực từ nấc 5 nhà lên: **gwcap% ≈ 0.00494 × tup(msg/s)**.

| Cách tính | Kết quả | Đánh giá |
|---|---|---|
| **Trần CPU-metric** (gwcap→100%, dùng tải THỰC 248.8) | **≈ 20.000 msg/s** (~2.000 nhà danh nghĩa / ~3.300 nhà thực) | **Cận trên lạc quan** — chỉ phản ánh CPU của bolt-ingest (cập nhật accumulator trong RAM, cực nhẹ) |
| Bản Antigravity | 40.000 msg/s (~4.000 nhà) | ❌ SAI: chia tải **danh nghĩa 400** cho 1% thay vì tải **thực 248.8** → phóng đại ~2× |

> ⚠️ **Trần 20.000 msg/s KHÔNG phải trần thật của Pi** — nó bỏ qua 3 giới hạn chạm trước:
> 1. **RAM**: JVM `-Xmx384m`; accumulator = số khoá `house×hh×plug×8_cửa_sổ×slice` — hàng nghìn nhà sẽ nổ heap trước khi CPU chạm 100%.
> 2. **MQTT ingest**: một subscriber đơn kéo từ broker — throughput có trần riêng.
> 3. **Phần cứng đo**: container chạy trên **CPU MacBook** (mạnh), KHÔNG phải Pi 3/5 thật → trần trên Pi thật **THẤP HƠN nhiều**.
>
> **Kết luận trung thực:** dữ liệu chỉ chứng minh chắc chắn rằng **40 nhà (~249 msg/s) mới dùng ~1% CPU biên**
> → một thiết bị biên giá rẻ **thừa sức gánh tải mục tiêu, còn headroom rất lớn** (ít nhất hàng trăm nhà).
> Con số "hàng nghìn nhà" là ước lượng CPU lý thuyết; muốn chốt trần thật cần đo thêm `HOUSES="80 120 200"`
> (chưa đo do hạn chế thời gian) và đo trên Pi thật.

## 4. So sánh 3 cấu hình (nấc 40 nhà)

| Chỉ số | Monolithic | Fog 1-GW | Fog 8-GW |
|---|---:|---:|---:|
| Throughput (msg/s) | bão hoà ~10 nhà | **248.8** | 248.6 |
| fail/s | ~905 | **0** | 0 |
| e2e p50 sliceGap=1 | 779s | **15.2s** | 18.6s |
| CPU biên (`gwcap_max`) | — | 1.12% | 0.25% |

- 1-GW và 8-GW **throughput & latency tương đương** → kiến trúc fog chống nghẽn dù gộp hay chia biên.
- Sharding 8-GW: mỗi gateway gánh 5 nhà → gwcap 0.25% vs 1-GW gánh 40 nhà → 1.12%. Tỉ lệ 4.4× cho 8× tải
  (sub-tuyến tính do overhead cố định) — **scale-out biên rất hiệu quả**.

## 5. Lỗi bản Antigravity đã sửa

1. **Trần 40.000 msg/s** — chia nhầm tải danh nghĩa 400 cho gwcap 1%; đúng phải chia tải thực 248.8 → ~20.000. Và bỏ hết caveat RAM/MQTT/Pi-thật.
2. **Latency "21.89s, p50 14.8s, 52.6× nhanh hơn"** — dùng ALL-windows (nhiễu bởi cửa sổ lớn). Số sạch sliceGap=1 = 12–20s (avg ~15s), trần 83s.
3. **"100% ở 400 msg/s"** — thực ~99% của tải property==1 thực (~249 msg/s) = ~62% danh nghĩa.
4. **WAN run1 = 435.6** trong báo cáo nhưng summary run1 thực = **352.3** (nhầm run1 đo lại); mean 413.65 thì đúng.
5. **"Giả lập Pi 3 (1 vCPU/1GB)"** gây hiểu nhầm — container chạy CPU MacBook, gwcap KHÔNG phản ánh Pi thật.
6. Chỉ **4 run** (nguyên tắc công bằng cần 5); run1 đo lại 2 lần. Nên đo bù run5 nếu có thời gian.

## 6. Chốt

KB1-B **hợp lệ, luận điểm mạnh** sau khi sửa: 1 gateway giá rẻ gánh trọn tải mục tiêu (~249 msg/s) với ~1%
CPU biên, latency phẳng, 0 mất dữ liệu — bằng 8 gateway. Trần thật chưa đo tới (headroom quá lớn), nên trình
bày dạng "40 nhà = ~1% CPU, còn dư địa rất lớn" thay vì con số tuyệt đối. Latency dùng sliceGap=1, tải ghi rõ
là property==1 (~249 msg/s), không phải 400.
