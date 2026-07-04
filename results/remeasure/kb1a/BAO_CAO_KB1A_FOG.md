# BÁO CÁO KB1-A — SCALABILITY FOG 8 GATEWAY (RAMP 1→40 nhà, 5 run)

*Phiên đo: 2026-07-04 · 5 lượt sạch · Đã kiểm định độc lập lại toàn bộ (thay bản Antigravity — xem §7 các lỗi đã sửa)*

---

## 1. Bức tranh một đoạn

Kiến trúc Fog (8 gateway biên + 1 cloud EC2 2 vCPU) **co giãn tuyến tính và giữ độ trễ phẳng** dưới
mọi mức tải trong khi hệ Monolithic bão hoà. Ba luận điểm ROBUST (không phụ thuộc hiệu chuẩn):
- **Không mất dữ liệu**: `fail_per_s = 0` tuyệt đối ở cả 5 run × 5 nấc. Throughput xử lý (property==1)
  co giãn tuyến tính tới **248.6 msg/s** (40 nhà) — bằng ~99% tải thực nhận.
- **Độ trễ e2e phẳng** (sliceGap=1): **13–20 giây, trần ~83s** ở MỌI mức tải — kể cả 40 nhà (18.6s),
  so với mono nổ **48s → 779s (13 phút)**. Fog nhanh hơn ~42× ở tải đỉnh, và nhanh hơn **cả ở tải thấp**.
- **Tiết kiệm WAN 4.99 lần** ở 40 nhà (390.8 vs 1949.2 KB/phút) nhờ gom+nén batch tại biên.

---

## 2. Điều kiện công bằng (đã kiểm chứng bằng CODE, không tin lý thuyết)

- **Cả hai hệ đều lọc `property == 1` (load readings) tại spout** — đã xác minh:
  - Fog: `Spout_rawData.java:95` → `if (property != 1) return;`
  - Mono: `Spout_data.java:151` → `if (metric[3] == 1) { emit }` (Bolt_split mono có dòng property bị comment)
  - Data thật là **50/50** property 0/1 (đo trên 100k dòng: 49.98% vs 50.02%) — **không phải 65%** như bản cũ ghi.
- Cùng 8 cửa sổ `{1,5,10,15,20,30,60,120}`, forecast bật, cùng cỡ EC2 2 vCPU, cùng bộ đo.
- **8/8 gateway healthy** suốt phiên (đã kiểm `docker ps`) → không mất shard nhà nào.

## 3. Bảng số liệu Fog (mean ± std, 5 run)

| Nấc | Tải danh nghĩa | Throughput `tup_per_s` (property==1 đã xử lý) | `fail/s` | e2e sliceGap=1 (avg / max) | WAN (KB/phút) | Cloud cap | GW cap |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 nhà  | 10  | **6.8 ± 0.2**   | 0 | 20.4s / 82.4s | 16.6 | ~7% | 0.06% |
| 5 nhà  | 50  | **32.4 ± 0.2**  | 0 | 15.2s / 82.6s | 51.7 | ~7% | 0.19% |
| 10 nhà | 100 | **64.6 ± 0.3**  | 0 | 12.9s / 81.6s | 97.0 | ~7% | 0.19% |
| 20 nhà | 200 | **127.5 ± 1.4** | 0 | 13.5s / 82.9s | 190.4 | ~20%* | 0.21% |
| 40 nhà | 400 | **248.6 ± 1.3** | 0 | 18.6s / 83.2s | 390.8 | ~20%* | 0.25% |

\* **Cloud capacity**: bỏ run1 (cold-start outlier, cap=103% do accumulator replay khi cụm vừa khởi động)
thì cap_max 40 nhà là **19.6%**; nếu tính cả run1 thì 36.3% ± 35% (std ≈ mean → không đáng tin, méo bởi 1 outlier).
Con số trung thực: cloud fog **~20%** (rất nhàn) — đằng nào cũng chứng minh cloud được giải phóng tải.

> **Về "throughput %":** `tup_per_s` = số load-reading (property==1) gateway thực xử lý. Nó bằng ~62–68%
> tải *danh nghĩa* (10×nhà) vì (a) filter property==1 bỏ ~50% data và (b) publisher gửi thực ~12–13 msg/s/nhà.
> Đây KHÔNG phải mất mát: fog xử lý ~99% lượng property==1 thực nhận (fail=0). Con số so sánh hợp lệ là
> **tải property==1 thực** (~250 msg/s ở 40 nhà), không phải "400 msg/s".

## 4. Kiểm định chất lượng (QA/QC)

- ✅ **0 mất dữ liệu**: fail_per_s = 0 toàn bộ 25 ô đo.
- ✅ **WAN tuyến tính** (16.6→390.8 KB/phút, R²≈0.999) → nguồn phát & mạng không nghẽn.
- ✅ **Throughput ổn định giữa run**: std chỉ ±0.2 đến ±1.4 msg/s.
- ✅ **Ít flapping**: ack_flaps 0–2 lần/run (mono sập tới 23/run). Các flap này trên counter batch cloud (số nhỏ), vô hại.
- ⚠️ **Latency chỉ dùng sliceGap=1**: cửa sổ ≥5 phút cho latency ÂM (-95s…-213s) do ngữ nghĩa cumulative
  (row bị ghi đè) → **KHÔNG dùng "ALL windows"**. Bản cũ lấy trung bình toàn-phiên-mọi-cửa-sổ (22.48s) là nhiễu;
  số sạch là sliceGap=1 (13–20s).
- ⚠️ **run1 cloud cap là outlier cold-start** (đã loại khỏi kết luận cloud capacity).

## 5. So sánh Fog vs Monolithic (số đã kiểm định 2 phía)

| Chỉ số | Monolithic | Fog | Ghi chú |
|:--|:--:|:--:|:--|
| Throughput property==1 | Bão hoà từ ~10 nhà, fail tăng | Tuyến tính tới 248.6 (0 fail) | Cả 2 lọc property==1; fog lossless, mono nghẽn |
| `fail/s` @ 40 nhà | ~905 (tuple, có fan-out) | **0** | Bằng chứng trực tiếp |
| **e2e p50 @ 40 nhà (sliceGap=1)** | **779s** (13 phút), max 1073s | **18.6s**, max 83s | **~42× nhanh hơn** — CÙNG cửa sổ, công bằng |
| e2e @ tải thấp (1 nhà) | 48s | **20.4s** | Fog nhanh hơn **cả ở tải thấp** (KHÔNG có trade-off như bản cũ ghi ngược) |
| WAN @ 40 nhà | 1949.2 KB/phút | 390.8 | **giảm 4.99×** (~80%) |
| Cloud CPU cap @ 40 nhà | 64% (split bolt) | ~20% (merge bolt) | Khác cấu trúc bolt — so định tính |

**Trade-off trung thực:** Fog cõng chu kỳ flush 60s (trần latency ~83s), nên độ trễ *trần* của fog
(~83s) cao hơn mono ở tải rất thấp về mặt lý thuyết. Nhưng đo thực tế, độ trễ *trung bình* fog
(13–20s) vẫn **thấp hơn** mono (48s) ở mọi nấc — vì mono cũng có độ trễ nền cửa sổ + ghi DB. Điểm
mạnh quyết định của fog: **giữ phẳng** khi mono sụp đổ (18.6s vs 779s ở 40 nhà).

## 6. Biểu đồ (đã vẽ lại bằng số ĐO THẬT — `img/`)

- `analysis_throughput.png` — fog co giãn tuyến tính tới 248.6, 0 fail (đã bỏ nhãn "65% status filter" sai).
- `analysis_latency.png` — điểm sliceGap=1 ĐO THẬT (20.4/15.2/12.9/13.5/18.6s) + dải avg→max, không phải "flat expectation" vẽ giả định.
- `analysis_wan.png`, `analysis_capacity.png` — giữ (số đúng); ảnh Grafana run3 `kb1a_run3_*.png` để minh hoạ.
- Dữ liệu latency sạch: `latency_run5_sliceGap1_per_step.csv`.

## 7. Các lỗi của bản báo cáo cũ (Antigravity) đã sửa

1. **"Lọc bỏ status readings chiếm 65%"** — BỊA. Không có filter status; filter là `property==1` (50/50 data),
   nằm ở SPOUT của CẢ hai hệ. Đã sửa mô tả + xoá nhãn "65% status filter" trên biểu đồ.
2. **"Throughput 100% ở 400 msg/s"** — sai framing. Thực là ~99% của tải property==1 thực (~250 msg/s), = 62–68% danh nghĩa.
3. **"Độ trễ phẳng 22.48s"** — dùng trung bình toàn-phiên-mọi-cửa-sổ (bị nhiễu bởi cửa sổ lớn có latency âm).
   Số sạch sliceGap=1 = 13–20s.
4. **Trade-off tải thấp VIẾT NGƯỢC** — bản cũ nói mono (48s) "tốt hơn" fog (16–29s); thực ra 48>20 nên **fog nhanh hơn**.
5. **Cloud cap 36%** — bị outlier cold-start run1 (103%) kéo lên; số trung thực ~20%.
6. **Biểu đồ latency vẽ đường "Flat Expectation"** (hằng số giả định) thay vì điểm đo thật — đã thay bằng số thật.

## 8. Chốt

KB1-A **hợp lệ và mạnh** sau khi sửa framing: fog thắng ROBUST ở latency (42× ở tải đỉnh, phẳng), WAN (5×),
và 0 mất dữ liệu — các luận điểm này không phụ thuộc hiệu chuẩn. Điểm cần ghi rõ khi viết đồ án: tải so sánh
là **property==1 (~250 msg/s ở 40 nhà)**, không phải 400; và độ trễ dùng **sliceGap=1** cho công bằng.
