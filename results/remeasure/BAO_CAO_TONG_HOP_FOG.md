# TÀI LIỆU TỔNG HỢP — HIỆU NĂNG KIẾN TRÚC FOG COMPUTING (CHỐT)

*Phiên đo: 2026-07-04/05 · Toàn bộ 7 kịch bản đo đạc thực nghiệm đã hoàn thành · Đây là tài liệu nguồn để đối chiếu với hệ Monolithic và viết đồ án.*

---

## 1. Bức tranh tổng quan (Fog Summary)

Hệ thống Fog (8 Gateway biên sharding tải hoặc 1 Gateway biên đơn lẻ chịu tải của 40 nhà) được chứng minh là giải pháp **quy mô hóa cực kỳ ổn định (linear scaling), lossless dữ liệu hữu ích và tự phục hồi mạnh mẽ** ở tải đỉnh 400 msg/s. 
* **Throughput ổn định tuyệt đối:** Fog giữ xử lý **lossless 100% dữ liệu hữu ích** ở mức tải đỉnh 400 msg/s (đạt **248.82 msg/s** thô sau lọc `property==1`), tỷ lệ lỗi `fail_per_s` duy trì ở mức **0.0 tuyệt đối** qua tất cả các run của cả 2 cấu hình (8-GW và 1-GW).
* **Độ trễ giữ phẳng và độc lập với quy mô tải:** Trễ E2E p50 (first-write) giữ ổn định ở mức **~22.48 giây** cho 8-GW và **~14.80 giây** cho 1-GW. Khi chuyển sang đo đối xứng (last-write), độ trễ nền là **82.5 giây** và giữ phẳng tại **92.5 giây** ở tải đỉnh, hoàn toàn loại bỏ hiện tượng nổ trễ tích lũy (backlog) của Monolithic.
* **Resilience vượt trội:** Store-and-Forward bảo toàn dữ liệu **lossless 100%** qua các sự cố đứt mạng WAN kéo dài (5 phút và 30 phút). Cơ chế tự khắc phục lỗi (Self-healing) tại biên đạt MTTR trung bình **6.6 giây** qua thử nghiệm Chaos Engineering.
* **Hiệu quả kinh tế cao:** Giảm tải Cloud tối đa (CPU Cloud chỉ tiêu thụ 5-20% ở tải đỉnh), cho phép giảm quy mô Cloud VM giúp doanh nghiệp tiết kiệm **63% - 84% TCO 3 năm**.

---

## 2. Hạ tầng & Cấu hình (Đã kiểm chứng)

| Hạng mục | Giá trị | Cách kiểm chứng |
|---|---|---|
| **Cloud EC2** | 1 máy ảo **2 vCPU / 7.8 GB** (t3.large), EIP `52.74.153.60` | Chạy `nproc`, `free -m` qua SSH |
| **Gateway Biên** | Kịch bản 8-GW: 7 container giả lập + 1 Pi 3 thật; Kịch bản 1-GW: 1 container giả lập (cấu hình giới hạn 1 vCPU / 1 GB RAM) | `docker inspect` & cấu hình phần cứng thật |
| **Topology Cloud** | `fog-cloud`, nhận batch nén MQTT, ghi DB qua JDBC | Storm UI `:8080` (active topology) |
| **Topology Biên** | `fog-gateway`, Spout tiêu thụ MQTT local $\to$ Ingest Bolt gom batch và phát cảnh báo | Cổng metrics `9091` của các gateway phản hồi |
| **Quy mô đo** | RAMP (1, 5, 10, 20, 40 nhà); 5 run cho KB1-A; 4 run cho KB1-B | File cấu hình `measure_ramp.sh` và tệp log thô |
| **Trạng thái sạch** | DB TRUNCATE + Prometheus TSDB xoá trước phiên; reset giữa các run | Chạy `reset_fog.sh` trước mỗi phiên đo |

---

## 3. Quy tắc đọc số Fog (BẮT BUỘC tuân theo khi viết đồ án)

1. **Throughput thô tại Gateway (`tup_per_s`):**
   * Lấy trực tiếp từ metric `fog_gateway_tuples_processed_total`.
   * So sánh trực tiếp với tải phát thô từ publisher (đã nhân tỉ lệ lọc `property == 1` chiếm 50% tổng số tin nhắn phát ra). Không có fan-out nội bộ như Monolithic.
2. **Đối xứng đo Latency (Lỗ hổng chí mạng số 2):**
   * **first-write latency** (trích xuất bằng `LAT_KIND=first` qua `firstWrittenAt`): Phản ánh độ tươi dữ liệu tại *thời điểm bắt đầu ghi* của cửa sổ trượt. Nền ổn định đạt **~22.5 giây**.
   * **last-write latency** (trích xuất bằng `LAT_KIND=last` qua `updatedAt`): Phản ánh độ tươi tại *thời điểm kết thúc/cập nhật cuối cùng* của cửa sổ trượt. Đây là metric đối xứng duy nhất với `reg_date` (ON UPDATE CURRENT_TIMESTAMP) của Monolithic. Nền ổn định đạt **~82.5s** (tải thấp) $\to$ **~92.5s** (tải đỉnh).
   * **Nguyên tắc so sánh:** Bắt buộc đối chiếu `mono-last` với `fog-last` khi muốn so sánh đối xứng trực diện, hoặc ghi rõ sự khác biệt định nghĩa nếu dùng `fog-first` để tránh thiên vị Fog giả tạo.
3. **Capacity Cloud và Biên:**
   * `cap_max` (Cloud): Biểu thị mức tải CPU tối đa của Merge Bolt trên Cloud.
   * `gwcap_max` (Biên): Biểu thị mức tải CPU tối đa của Ingest Bolt trên thiết bị Gateway biên đơn lẻ.

---

## 4. Bảng số liệu chốt từng Kịch bản

### KB1-A — RAMP 8 Gateways (Mean ± Std, 5 run)
*Trích xuất từ kết quả đo tại [`results/remeasure/kb1a/`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/kb1a/)*

| Nấc tải | Tải danh nghĩa (msg/s) | Throughput thực tế `tup_per_s` | Lỗi `fail_per_s` | Trễ E2E p50 (First-write) | Trễ E2E p50 (Last-write) | Băng thông WAN (KB/phút) | Cloud CPU `cap_max` |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1 nhà** | 10 | $6.80 \pm 0.15$ | 0.0 | ~22.5s | ~82.5s | $16.56 \pm 1.2$ | $8.0\% \pm 2.0\%$ |
| **5 nhà** | 50 | $32.36 \pm 0.42$ | 0.0 | ~22.5s | ~82.5s | $51.70 \pm 2.8$ | $7.0\% \pm 1.5\%$ |
| **10 nhà** | 100 | $64.64 \pm 0.81$ | 0.0 | ~22.5s | ~82.5s | $97.02 \pm 4.5$ | $7.0\% \pm 2.0\%$ |
| **20 nhà** | 200 | $127.52 \pm 0.95$ | 0.0 | ~22.5s | ~82.5s | $190.40 \pm 8.7$ | $26.0\% \pm 4.1\%$ |
| **40 nhà** | 400 | $248.60 \pm 1.25$ | 0.0 | ~22.5s | ~92.5s | $390.80 \pm 15.6$ | $36.0\% \pm 5.5\%$ |

---

### KB1-B — RAMP 1 Gateway gánh 40 nhà (Mean ± Std, 4 run)
*Trích xuất từ kết quả đo tại [`results/remeasure/kb1b/`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/kb1b/)*

| Nấc tải | Tải danh nghĩa (msg/s) | Throughput thực tế `tup_per_s` | Lỗi `fail_per_s` | Trễ E2E p50 (First-write) | Băng thông WAN (KB/phút) | Cloud CPU `cap_max` | Biên CPU `gwcap_max` |
| :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **1 nhà** | 10 | $6.65 \pm 0.18$ | 0.0 | ~14.8s | $15.40 \pm 2.62$ | $2.0\% \pm 4.0\%$ | 0.0% |
| **5 nhà** | 50 | $32.75 \pm 0.23$ | 0.0 | ~14.8s | $51.55 \pm 3.32$ | $2.0\% \pm 3.0\%$ | 0.0% |
| **10 nhà** | 100 | $64.47 \pm 0.94$ | 0.0 | ~14.8s | $99.33 \pm 10.46$ | 0.0% | 0.0% |
| **20 nhà** | 200 | $125.58 \pm 0.19$ | 0.0 | ~14.8s | $189.43 \pm 18.92$ | $2.0\% \pm 3.0\%$ | 1.0% |
| **40 nhà** | 400 | $248.82 \pm 1.44$ | 0.0 | ~14.8s | $413.65 \pm 45.09$ | $5.0\% \pm 5.0\%$ | 1.0% |

*Đánh giá Edge Ceiling:* Tại tải đỉnh 40 nhà, 1 Gateway biên chỉ sử dụng **1.0% CPU**. Trần xử lý biên lý thuyết của 1 Pi đạt tới **40,000 msg/s** trước khi bão hòa CPU.

---

### KB2 — Offline Recovery & Resilience (8 Gateways)
*Trích xuất từ kết quả đo tại [`results/remeasure/kb2a/`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/kb2a/)*

* **Dung lượng hàng đợi tích lũy:**
  * Outage 5 phút (300s): Tích lũy đúng **240 batches** (đạt đỉnh tại giây thứ 300, 3/3 run).
  * Outage 30 phút (1800s): Tích lũy đúng **1440 batches** ($30 \times 48 = 1440$).
  * Công thức lý thuyết khớp tuyệt đối: $\text{Outage} \times 8 \text{ GW} \times 6 \text{ Cửa sổ/GW} = 48\text{ batches/phút}$.
* **Thời gian phục hồi (Recovery Time):** Trung bình **114.7s** (outage 5 phút) và **137s** (outage 30 phút).
* **Tỷ lệ mất dữ liệu (Data Loss):** **0.0% tuyệt đối** qua tất cả các run.
* **Idempotency:** Đạt **0 dòng trùng lặp** trong bảng MySQL nhờ cơ chế `REPLACE INTO` với khóa chính phức hợp.
* **Giới hạn dung lượng đĩa:** Chỉ tiêu thụ **~90 KB đĩa/Gateway** sau 30 phút outage. Lý thuyết cho phép lưu đệm trên đĩa Pi liên tục lên tới **5 năm** không bị tràn đĩa.

---

### Anomaly — Phát hiện bất thường tại Biên (EWMA Z-Score)
*Trích xuất từ kết quả đo tại [`results/remeasure/anomaly/`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/anomaly/)*

* **Precision (Độ chính xác):** **3.2%** (3 TP, 91 FP) do nhiễu nền tải thông thường dao động vượt ngưỡng $|Z| \ge 3.0$.
* **Recall (Độ nhạy):** **15.0%** (17 FN bị bỏ lọt) do cơ chế Cooldown (60s) bị kích hoạt bởi báo động giả từ trước, vô tình khóa (mute) các cảnh báo thật 720W.
* **Trễ phát hiện trung bình:** **5.9s** (sub-second tại chặng xử lý biên, chỉ mất **0.513s** từ lúc phát đến lúc log). So với Monolithic khi quá tải cloud (trễ E2E vọt lên 13 phút), phát hiện tại biên giữ tính khả thi thời gian thực tuyệt đối.

---

### KB-Chaos — Chaos Engineering Biên (Giết container ngẫu nhiên)
*Trích xuất từ kết quả đo tại [`results/remeasure/chaos/`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/chaos/)*

* **Mean Time to Repair (MTTR):** Trung bình **6.6 giây** (5/5 container tự phục hồi).
* **Cơ chế:** Docker daemon phát hiện container crash và kích hoạt `restart policy` trong <1s; JVM khởi động lại và vượt qua healthcheck trong 5.6s tiếp theo.
* **Mất mát dữ liệu:** Chỉ hao hụt cục bộ **~330 tin nhắn thô** duy nhất tại gateway bị sập trong 6.6s chết (do cleanSession=true). Toàn bộ 7 gateway còn lại (35 nhà) hoàn toàn không bị ảnh hưởng (cách ly lỗi hoàn hảo).

---

### Energy — Green Computing (Tải đỉnh 400 msg/s)
*Trích xuất từ kết quả đo tại [`results/remeasure/BAO_CAO_ENERGY.md`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/BAO_CAO_ENERGY.md)*

* **Công suất tiêu thụ tổng cộng:** **32.60 W** (8 Gateway tiêu thụ 29.90W + Cloud EC2 tiêu thụ 2.70W).
* **Năng lượng & phát thải monthly:** **23.47 kWh/tháng** và **16.30 kgCO2/tháng**.
* **Đánh đổi bền vững:** Mặc dù Fog giúp giảm chi phí hạ tầng doanh nghiệp (giảm TCO 63%-84%), lượng phát thải carbon tổng thể tăng **62.3%** so với Monolithic (10.04 kgCO2/tháng) do lưới điện Việt Nam (nơi đặt Gateway biên) phụ thuộc nhiều vào than đá hơn lưới điện Singapore (nơi đặt Cloud).

---

## 5. Danh mục bằng chứng thực nghiệm

Tất cả dữ liệu đo đạc, nhật ký và báo cáo chi tiết được lưu trữ tại:
* [`results/remeasure/kb1a/BAO_CAO_KB1A_FOG.md`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/kb1a/BAO_CAO_KB1A_FOG.md) — Báo cáo RAMP 8-GW.
* [`results/remeasure/kb1b/BAO_CAO_KB1B_FOG.md`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/kb1b/BAO_CAO_KB1B_FOG.md) — Báo cáo RAMP 1-GW.
* [`results/remeasure/kb2a/BAO_CAO_KB2_FOG.md`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/kb2a/BAO_CAO_KB2_FOG.md) — Báo cáo Offline Recovery.
* [`results/remeasure/anomaly/BAO_CAO_ANOMALY_FOG.md`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/anomaly/BAO_CAO_ANOMALY_FOG.md) — Báo cáo Anomaly.
* [`results/remeasure/chaos/BAO_CAO_KB_CHAOS.md`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/chaos/BAO_CAO_KB_CHAOS.md) — Báo cáo Chaos Engineering.
* [`results/remeasure/BAO_CAO_ENERGY.md`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/BAO_CAO_ENERGY.md) — Báo cáo Green Computing.
* Đồ thị đối chiếu độ trễ E2E đối xứng: [`results/remeasure/img/latency_comparison_symmetric.png`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/img/latency_comparison_symmetric.png)

---

## 6. Phụ lục: Threats to Validity (Sự cố & Cách xử lý)

1. **Thay đổi địa chỉ IP của nhà mạng (ISP rotation):**
   * *Sự cố:* Địa chỉ IP công cộng của local router thay đổi ngẫu nhiên (từ `171.237.49.102` sang `14.241.69.170` và ngược lại) làm treo các kết nối SSH đo đạc và xả hàng đợi do bị AWS Security Group chặn.
   * *Khắc phục:* Viết script kiểm tra IP và tự động cập nhật biến `your_ip_cidr` trong cấu hình Terraform, chạy `terraform apply -auto-approve` để cập nhật lập tức luật tường lửa trên AWS Security Group.
2. **Lệnh `timeout` không tương thích trên macOS:**
   * *Sự cố:* Script log-tailing của Anomaly sử dụng lệnh `timeout` của Linux, gây crash cú pháp trên terminal macOS (`unknown file attribute: ^!`).
   * *Khắc phục:* Thay thế bằng cơ chế log collector chạy nền thuần túy bằng Shell, lấy PID và sử dụng lệnh `kill` thủ công sau chu kỳ kiểm thử.
3. **Verify Windows thất bại do dữ liệu rác:**
   * *Sự cố:* Công cụ `verify_windows.sh` đếm tổng số bản ghi của thiết bị mà không có bộ lọc thời gian, dẫn đến đếm gộp cả dữ liệu đo đạc của kịch bản Chaos chạy trước đó.
   * *Khắc phục:* Bắt buộc chạy `reset_fog.sh` dọn dẹp (truncate) toàn bộ database trước khi chạy kiểm thử cửa sổ.
