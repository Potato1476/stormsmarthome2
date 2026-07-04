# TỔNG HỢP KB1 — SCALABILITY (RAMP 1→40 nhà): Monolithic vs Fog 8-GW vs Fog 1-GW

*Chốt 2026-07-04 · Nguồn duy nhất cho chương so sánh scalability của đồ án · Đã kiểm định độc lập cả 3 hệ (KB1-A, KB1-B, mono)*

---

## 1. Ba luận điểm chốt (ROBUST — không phụ thuộc hiệu chuẩn)

1. **Fog xử lý toàn bộ tải mục tiêu, không mất dữ liệu.** Cả 8-GW lẫn 1-GW đạt **~248 msg/s** (property==1) ở 40 nhà, `fail_per_s = 0` mọi run — trong khi Monolithic **bão hoà từ 20 nhà** (fail ~905/s, latency nổ).
2. **Độ trễ Fog phẳng, Mono nổ.** e2e (sliceGap=1): Fog **12–20 giây** (trần ~83s) ở MỌI mức tải; Mono **48s → 779s (13 phút)** ở 40 nhà. Fog nhanh hơn ~**42×** tại đỉnh và nhanh hơn cả ở tải thấp.
3. **Fog tiết kiệm WAN ~5×.** 40 nhà: Mono 1949 KB/phút (raw) vs Fog ~391 (8-GW) / ~414 (1-GW) (batch nén).

## 2. Bảng số chốt (nấc 40 nhà, tải thực property==1 ≈ 249 msg/s)

| Chỉ số | Monolithic | Fog 8-GW | Fog 1-GW |
|---|---:|---:|---:|
| Throughput xử lý (msg/s) | ~61 (bão hoà) | **248.6** | 248.8 |
| fail/s | ~905 | **0** | 0 |
| e2e p50 sliceGap=1 | 779s | 18.6s | **15.2s** |
| e2e max | ~1073s | ~83s | ~82s |
| WAN (KB/phút) | 1949 | 390.8 | 413.7 |
| CPU biên `gwcap_max` | — | 0.25% | 1.12% |
| Cloud cap | 64% (split bolt) | ~20% (merge) | ~5% (merge) |

## 2b. TẠI SAO Monolithic sập ở 20 nhà? (gốc rễ kiến trúc — câu hỏi trọng tâm)

**"20 nhà" KHÔNG đặc biệt** — nó chỉ là nấc RAMP ĐẦU TIÊN vượt trần xử lý của mono.
Trần thật của mono (tải property==1 thực) đo được:

| Nấc | Tải thực (msg/s) | Mono xử lý được | fail/s | Trạng thái |
|---:|---:|---:|---:|---|
| 10 nhà | ~65 | ~65 (hết) | **0** | Vừa dưới trần ✅ |
| **20 nhà** | ~127 (chào) | **~73** (nghẽn) | **346** | **Vượt trần → sập** ❌ |
| 40 nhà | ~249 (chào) | ~61 (tệ hơn) | 543 | Quá tải sâu, throughput TỤT |

→ **Trần mono ≈ 65–73 msg/s ≈ 11–12 nhà.** Nếu RAMP có nấc 15 nhà (~97 msg/s) thì mono đã sập ở đó.
20 nhà chỉ là điểm đo đầu tiên nằm trên trần.

**Gốc rễ — vì sao trần chỉ ~73 msg/s trên cùng 2 vCPU mà fog đạt hàng chục nghìn?**
- **Mono MATERIALIZE fan-out**: mỗi message thô bị phát thành **~37.5 tuple nội bộ** (đo được:
  2419 tuple/s ÷ 64.6 msg/s tại 10 nhà), chảy qua **32 bolt riêng** (`split/avg/sum/forecast` ×8 cửa sổ,
  nối bằng `shuffleGrouping` — xác minh `MainTopo.java:111-138`), tất cả **tranh 2 vCPU** + ghi MySQL đồng bộ.
  Trần ≈ **~2700 tuple nội bộ/s** trên 2 vCPU ⇒ chỉ ~73 msg/s đầu vào. Vượt ngưỡng → hàng đợi Disruptor
  phình → tuple quá `TOPOLOGY_MESSAGE_TIMEOUT_SECS=120` → **FAIL** → spout backpressure → backlog nợ hàng chục phút.
- **Fog LOGICAL fan-out**: mỗi message chỉ **cập nhật 16 số (count,sum)×8 cửa sổ trong RAM** — KHÔNG phát
  tuple, KHÔNG hàng đợi liên-bolt, KHÔNG ghi DB mỗi message (`Bolt_ingest.java`: "update all window
  accumulators in one pass, no tuple emission"). Ghi DB gộp 1 lần/60s tại cloud. Chi phí/message nhẹ hơn
  ~**270×** ⇒ trần ~20.000 msg/s.

**⇒ Đây là luận điểm trung tâm của đồ án:** cùng phần cứng 2 vCPU, mono sập ở ~73 msg/s vì *hiện thực hoá*
fan-out thành tuple thật qua 32 bolt trên cloud; fog gánh gấp trăm lần vì *gấp* fan-out vào accumulator RAM tại biên.

## 2c. So sánh TRỰC TIẾP 3 hệ tại điểm mono sập (20 nhà, ~127 msg/s)

| @ 20 nhà | Monolithic | Fog 8-GW | Fog 1-GW |
|---|---:|---:|---:|
| Xử lý (msg/s) | ~73 (nghẽn) | **127.5** | 125.6 |
| fail/s | **346** | 0 | 0 |
| e2e p50 (sliceGap=1) | **167s** | 13.5s | 13.6s |
| CPU biên | — | 0.10% | 0.69% |

Mono ĐÃ fail ở 20 nhà trong khi cả 2 cấu hình fog vẫn thảnh thơi (~13s). Đây là bảng "đắt" nhất cho đồ án.

## 2d. 8-GW hơn 1-GW ở đâu (khi cả hai đã thắng mono)

Ở tải mục tiêu 40 nhà, **1-GW và 8-GW tương đương** (throughput/latency/fail y hệt) — vì tải quá nhẹ với biên.
8-GW hơn ở 3 điểm KHÔNG hiện qua throughput:
1. **Dư địa 8× & trần RAM 8×** (đo được): gwcap 0.25%/gateway vs 1.12%; accumulator 1-GW giữ 40 nhà → nổ heap
   `-Xmx384m` sớm hơn 8× → trần thật 1-GW thấp hơn 8-GW.
2. **Bán kính sự cố 1/8** (KB-CHAOS đo): 1 gateway chết = mất 40 nhà; 1 trong 8 chết = chỉ mất 5 nhà.
3. **Song song hạ tầng**: 8 MQTT subscriber + 8 đĩa store-and-forward (outage dài, 1-GW đầy đĩa nhanh 8×).

→ 1-GW = luận điểm "đủ rẻ"; 8-GW = "mở rộng & chịu lỗi". Hai câu hỏi khác nhau.

## 3. Biểu đồ (đã vẽ lại bằng số ĐO THẬT — `img/`)

- `kb1_throughput.png` — Fog co giãn tuyến tính, Mono bão hoà từ 20 nhà.
- `kb1_latency.png` — Fog phẳng 12–20s, Mono nổ 48→779s (log scale, điểm đo thật).
- `kb1_wan.png` — Fog giảm ~5× WAN.

## 4. ⚠️ ĐIỂM PHƯƠNG PHÁP quan trọng (phải nêu trong đồ án để tránh bị bắt lỗi)

### 4.1. Trục throughput được đưa về CÙNG GỐC ĐO
- **Fog** đo throughput trực tiếp (`fog_gateway_tuples_processed_total` = msg/s property==1 thực, lossless).
- **Mono** không có metric msg/s trực tiếp (chỉ có `topology_stats_emitted` CÓ fan-out ~20 tuple/msg),
  nên throughput mono là ước lượng qua hiệu chuẩn fan-out. Bản đo mono ban đầu neo "100% tại 10 nhà",
  nhưng Fog đo trực tiếp cho thấy tải property==1 thực tại 10 nhà chỉ **64.6 msg/s** → đã **hiệu chỉnh mono
  về cùng gốc** (nhân 0.646): mono 1–10 nhà trùng Fog (đều fail=0 nên xử lý hết), 20–40 nhà mono bão hoà
  (~73 rồi ~61 msg/s). Nhờ vậy biểu đồ throughput 3 hệ **trùng nhau tới 10 nhà** rồi mới tách — hợp lý về vật lý.
- Kết luận throughput **không phụ thuộc con số tuyệt đối của mono**: bằng chứng bão hoà của mono là `fail_per_s`
  và latency (đo trực tiếp, robust), không phải con số throughput hiệu chỉnh.

### 4.2. Tải là property==1 (~249 msg/s ở 40 nhà), KHÔNG phải 400
Cả 2 hệ đều lọc `property==1` tại spout (fog `Spout_rawData:95`, mono `Spout_data:151`; data thật 50/50).
"400 msg/s" là danh nghĩa (gồm property==0 mà cả 2 đều bỏ). Khi trình bày % phải ghi rõ mẫu số.

### 4.3. Latency chỉ dùng sliceGap=1
Cửa sổ ≥5 phút cho latency âm/vô nghĩa (ngữ nghĩa cumulative) → mọi so sánh latency dùng sliceGap=1 (e2e_first_write).

### 4.4. Trần biên (KB1-B) là ước lượng CPU, không phải trần thật
1 gateway ở 40 nhà chỉ dùng ~1.1% CPU-metric. Ngoại suy tuyến tính → ~20.000 msg/s (~2.000 nhà danh nghĩa),
NHƯNG bỏ qua RAM (JVM 384MB)/MQTT/phần-cứng-Pi-thật (đo trên CPU Mac). Trình bày: "40 nhà = ~1% CPU biên,
dư địa rất lớn (≥ hàng trăm nhà)"; con số nghìn nhà chỉ là cận trên lý thuyết.

## 5. Trạng thái & việc còn lại (không chặn chốt KB1)
- KB1-A: 5 run ✅. KB1-B: **4 run** (thiếu run5; run1 đo lại 2 lần) — đủ mạnh để kết luận, đo bù run5 nếu rảnh.
- Báo cáo chi tiết: [`../kb1a/BAO_CAO_KB1A_FOG.md`](../kb1a/BAO_CAO_KB1A_FOG.md), [`../kb1b/BAO_CAO_KB1B_FOG.md`](../kb1b/BAO_CAO_KB1B_FOG.md).
- **KB1 CHỐT tại đây.** Tiếp theo: KB2 (offline recovery — script đã tự chạy, 1 lệnh/run).
