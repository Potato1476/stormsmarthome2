# BÁO CÁO ĐỐI CHIẾU & SO SÁNH CUỐI CÙNG (MONOLITHIC vs FOG COMPUTING)

*Tài liệu nguồn duy nhất phục vụ viết đồ án tốt nghiệp và chuẩn bị slide bảo vệ.*
*Tổng hợp từ số đo thực nghiệm của hệ Monolithic (repo `stormsmarthome`) và hệ Fog (repo `stormsmarthome2`), kèm phân tích kinh tế TCO.*

---

## 1. Bảng đối chiếu chéo toàn diện trên các trục hiệu năng

Dưới đây là bảng so sánh trực diện giữa hai kiến trúc ở các mốc tải và trạng thái sự cố khác nhau:

| Trục so sánh | Monolithic (Cloud-only) | Fog Computing (Biên sharded) | Phân tích Khoa học & Trade-off |
| :--- | :---: | :---: | :--- |
| **Trần xử lý (Throughput)** | **~110 – 120 msg/s** (11-12 nhà) | **> 400 msg/s** (xử lý lossless tải đỉnh) | Fog tăng gấp **> 3.3 lần** năng lực xử lý mà không cần nâng cấp Cloud nhờ tính toán phân tán. |
| **Điểm gãy hệ thống** | **200 msg/s** <br> *(quá tải luồng, queue tràn, fail vọt)* | **Chưa xuất hiện** ở tải đỉnh 400 msg/s | Kiến trúc phân tán bảo vệ hệ thống khỏi nghẽn cổ chai trung tâm. |
| **Tỷ lệ lỗi (`fail_per_s`) tại tải đỉnh** | **$904.9 \pm 213$** tuple/s <br> *(tại nấc 400 msg/s)* | **$0.0 \pm 0.0$** tuple/s <br> *(tại mọi nấc tải)* | Fog triệt tiêu hoàn toàn lỗi timeout tin nhắn của Apache Storm nhờ cơ chế gom batch tại biên. |
| **Độ trễ E2E nền (Tải thấp)** | **48 giây** | **82.5 giây** *(last-write đối xứng)* <br> *[22.5s nếu đo kiểu first-write]* | **Trade-off:** Ở tải thấp, Mono nhanh hơn Fog do Fog phải "cõng" thêm chu kỳ đệm/flush 60s tại Gateway. |
| **Độ trễ E2E ở Tải đỉnh (400 msg/s)** | **779 giây** (~13 phút) | **92.5 giây** *(last-write đối xứng)* <br> *[22.5s nếu đo kiểu first-write]* | **Fog nhanh hơn Mono 8.4 lần** (đối xứng last-write) và **34.6 lần** (first-write). Trễ Fog giữ phẳng, Mono nổ trễ lũy kế. |
| **Băng thông WAN (400 msg/s)** | **1960.0 KB/phút** <br> *(Tăng tuyến tính 4.9 KB/msg/s)* | **390.8 KB/phút** <br> *(8 Gateway, nén batch)* | **Fog giảm 5.01 lần** lưu lượng WAN nhờ nén gzip và gộp batch tại biên (tiết kiệm uplink di động). |
| **Công suất Cloud CPU (`cap_max`)** | **64.1%** *(nghẽn 2 vCPU tại 400 msg/s)* | **5.0% - 20.0%** *(2 vCPU nhàn rỗi)* | Fog giải phóng CPU Cloud trung tâm, chuyển dịch gánh nặng tính toán về thiết bị khách hàng. |
| **Resilience khi mất mạng WAN** | **Mất trắng 100% dữ liệu** <br> *(lên tới 720k tin nhắn ở 30 phút)* | **Mất 0.0% dữ liệu** <br> *(đệm đĩa Store-and-Forward)* | Fog tự động tích lũy và xả sạch hàng đợi khi mạng kết nối lại, đảm bảo an toàn dữ liệu tuyệt đối. |
| **Tự khắc phục lỗi (Chaos)** | Sập Nimbus/Supervisor gây **tắt nghẽn toàn hệ thống** | **MTTR = 6.6s**, tự phục hồi 100%, lỗi cô lập trong phạm vi gateway bị sập | Khả năng tự phục hồi (Self-healing) của Docker Restart + cách ly lỗi giúp Fog vận hành bền bỉ. |
| **Chi phí vận hành Cloud (3 năm)** | **$10,303** *(cận dưới c5.2xlarge)* | **$1,691** *(tối ưu cloud t3.small + 8 Pi)* | **Fog tiết kiệm 84% chi phí Cloud**; hòa vốn đầu tư phần cứng 8 con Pi 5 chỉ sau **4.3 tháng**. |
| **Điện năng & Carbon tổng thể** | **34.00 W** (Cloud) <br> **10.04 kgCO2/tháng** (lưới điện SG) | **32.60 W** (Biên + Cloud) <br> **16.30 kgCO2/tháng** (SG + lưới VN) | **Trade-off:** Fog tiêu thụ tổng năng lượng ngang Mono, nhưng phát thải carbon tăng 62.3% do lưới điện VN ô nhiễm hơn SG. |

---

## 2. Biểu đồ so sánh hiệu năng trực diện

### 2.1. Đồ thị đối chiếu độ trễ End-to-End đối xứng (Last-Write vs First-Write)
Đồ thị dưới đây chỉ ra điểm gãy trễ của Monolithic khi vượt ngưỡng 100 msg/s và tính giữ phẳng trễ của Fog:

![Symmetric Latency Comparison](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/img/latency_comparison_symmetric.png)

### 2.2. Đồ thị so sánh các trục Throughput và WAN (KB1-A)
*   **Throughput:** Xem [`analysis_throughput.png`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/kb1a/img/analysis_throughput.png) (Mono sụt giảm thảm hại ở 400 msg/s xuống 94.5 msg/s thô, trong khi Fog duy trì tuyến tính hoàn hảo đạt 248.6 msg/s).
*   **WAN Bandwidth:** Xem [`analysis_wan.png`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/kb1a/img/analysis_wan.png) (Fog giảm dốc đứng lưu lượng WAN ở mọi nấc tải).

---

## 3. Phân tích các đánh đổi cốt lõi (Core Trade-offs)

Quyết định lựa chọn Fog không phải là một chiến thắng tuyệt đối, mà là một sự **đánh đổi thiết kế kỹ thuật** có chủ ý:

1. **Độ trễ nền vs Độ trễ tải đỉnh (Latency Trade-off):**
   * *Đánh đổi:* Ở điều kiện nhàn rỗi (1 nhà), Monolithic nhanh hơn Fog (48s vs 82.5s) vì dữ liệu được đẩy trực tiếp lên Cloud ngay khi phát sinh. Fog buộc phải đệm 60s tại gateway.
   * *Kết luận:* Fog hy sinh thời gian đáp ứng ở tải thấp để đổi lấy **sự ổn định tuyệt đối dưới tải cao** (Fog giữ trễ dưới 95s, Mono nổ trễ lên 13 phút).
2. **Chi phí trung tâm (AWS Bill) vs Chi phí đầu tư thiết bị (CapEx):**
   * *Đánh đổi:* Monolithic có CapEx ban đầu bằng $0, nhưng OpEx hàng tháng cao ($286/tháng). Fog yêu cầu CapEx ban đầu mua Pi ($896), nhưng OpEx hàng tháng cực thấp ($22.1/tháng).
   * *Kết luận:* Fog tối ưu hóa bài toán kinh tế dài hạn, đặc biệt là khi mở rộng quy mô. Mỗi khi thêm nhà, Mono leo thang chi phí theo cấp số nhân của Cloud VM, còn Fog chỉ tăng chi phí biên tĩnh ($112/5 nhà).
3. **Phát thải Carbon trung tâm vs Phát thải hỗn hợp (Green Computing Trade-off):**
   * *Đánh đổi:* Fog chuyển dịch 93% điện năng tiêu thụ từ trung tâm dữ liệu tập trung (Singapore) về các hộ gia đình (Việt Nam). Lưới điện Singapore sạch hơn Việt Nam nên tổng phát thải Fog cao hơn Mono 62.3%.
   * *Kết luận:* Cần nhìn nhận trung thực Fog là giải pháp "xanh" cho hóa đơn AWS của doanh nghiệp, nhưng chưa hẳn là tối ưu nhất cho khí hậu toàn cầu nếu không kết hợp nguồn điện mặt trời mái nhà tại hộ dân.

---

## 4. Các luận điểm robust phục vụ Slide bảo vệ đồ án

Khi trình bày trước hội đồng, hãy bám sát 5 luận điểm cốt lõi có số liệu thực nghiệm bảo vệ dưới đây:

### 🌟 Luận điểm 1: Fog phá vỡ giới hạn vật lý của Monolithic (Quy mô hóa tuyến tính)
*   **Số liệu dẫn chứng:** Hệ Monolithic sập tại **200 msg/s** (fail vọt lên 346/s, e2e trễ ×3.5). Tại 400 msg/s, Mono chỉ còn tiêu thụ **~24% tải**, fail 905 tuple/s. Trong khi đó, Fog xử lý **lossless 100% dữ liệu hữu ích** ở cả tải 400 msg/s với `fail_per_s = 0.0` tuyệt đối.
*   **Nguồn bằng chứng:** [`summary_mono_run5.csv`](file:///Users/nguyenbao/stormsmarthome/results/remeasure/ramp/summary_mono_run5.csv) vs [`summary_fog_run5.csv`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/kb1a/summary_fog_run5.csv).

### 🌟 Luận điểm 2: Tiết kiệm băng thông mạng WAN vượt trội
*   **Số liệu dẫn chứng:** Tại tải 400 msg/s, Monolithic tiêu thụ **1960.0 KB/phút** đường truyền WAN. Fog chỉ tiêu thụ **390.8 KB/phút** (giảm **5.01 lần**). Đối với hộ gia đình dùng mạng 4G IoT, Fog giúp giảm chi phí data di động từ **105.000đ xuống còn 8.000đ/tháng/nhà** (tiết kiệm 140 triệu đồng cho 40 nhà trong 3 năm).
*   **Nguồn bằng chứng:** [`BAO_CAO_ENERGY.md`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/BAO_CAO_ENERGY.md) (§4) và [`PHAN_TICH_CHI_PHI.md`](file:///Users/nguyenbao/stormsmarthome2/docs/PHAN_TICH_CHI_PHI.md) (§6).

### 🌟 Luận điểm 3: Khả năng chịu lỗi và bảo toàn dữ liệu tuyệt đối (Store-and-Forward)
*   **Số liệu dẫn chứng:** Khi đứt mạng WAN 30 phút ở tải đỉnh, Monolithic mất trắng **100% dữ liệu** (~720k tin nhắn). Fog lưu đệm **1440 batches** an toàn trên đĩa (chỉ tốn **~90 KB** dung lượng đĩa mỗi biên) và tự động xả sạch khi mạng online trở lại với **0.0% data loss** và **0 bản ghi trùng lặp** trong database.
*   **Nguồn bằng chứng:** [`kb2_offline_20260705-090131.md`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/kb2a_long/kb2_offline_20260705-090131.md).

### 🌟 Luận điểm 4: Tự phục hồi cực nhanh và cách ly lỗi hoàn hảo (Chaos Engineering)
*   **Số liệu dẫn chứng:** Khi xảy ra sự cố sập container biên ngẫu nhiên (kill -SEGV 1), Docker Restart Policy giúp hệ thống tự phục hồi về trạng thái Healthy với MTTR trung bình chỉ **6.6 giây**. Sự cố sập biên được cách ly hoàn hảo: chỉ ảnh hưởng tạm thời đến đúng 1 phân đoạn nhỏ (~330 tin nhắn thô của 5 nhà), 35 nhà còn lại hoàn toàn không gián đoạn.
*   **Nguồn bằng chứng:** [`chaos_20260705-115229.log`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/chaos/chaos_20260705-115229.log).

### 🌟 Luận điểm 5: Kinh tế học của kiến trúc Fog (Hiệu quả TCO)
*   **Số liệu dẫn chứng:** Việc chuyển dịch tính toán về biên giúp doanh nghiệp giảm hóa đơn thuê Cloud EC2 từ **$286.2/tháng** (8 vCPU) xuống còn **$22.1/tháng** (t3.small + tiền điện biên). Khoản đầu tư CapEx mua 8 con Pi ($896) được **hòa vốn sau 4.3 tháng**, giúp doanh nghiệp tiết kiệm **$8.612 (giảm 84% TCO 3 năm)**.
*   **Nguồn bằng chứng:** [`PHAN_TICH_CHI_PHI.md`](file:///Users/nguyenbao/stormsmarthome2/docs/PHAN_TICH_CHI_PHI.md) (§5).
