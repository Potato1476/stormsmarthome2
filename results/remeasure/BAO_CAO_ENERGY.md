# BÁO CÁO PHÂN TÍCH ĐIỆN NĂNG & PHÁT THẢI CARBON (GREEN COMPUTING)

*Phiên đo: 2026-07-05 · Đọc mẫu thực tế từ `docker stats` (local) và `top` (Cloud) ở tải đỉnh 400 msg/s · Kết hợp với PHÂN TÍCH CHI PHÍ (TCO)*

---

## 1. Tóm tắt số liệu đo đạc thực nghiệm (Energy Metrics)

Dữ liệu được thu thập liên tục trong 300 giây với chu kỳ 5 giây bằng công cụ [`energy_report.sh`](file:///Users/nguyenbao/stormsmarthome2/tools/energy_report.sh) khi hệ thống Fog 8 Gateway đang chịu tải ổn định ở mức 400 msg/s (40 ngôi nhà). Tệp số liệu thô được lưu tại [`energy_20260705-122558.csv`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/energy_20260705-122558.csv).

Kết quả thống kê trung bình (Mean):

| Tầng | Số lượng | CPU Utilization (%) | Công suất tiêu thụ trung bình (W) | Điện năng tiêu thụ (kWh/tháng) | Phát thải Carbon (kgCO2/tháng) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Gateway Biên** | 8 | $103.52\%$ (tổng 8 GW) <br> $\approx 12.94\%$/Gateway | **29.90 W** (tổng 8 GW) <br> $\approx 3.74\text{ W}$/Gateway | **21.53 kWh** | **15.50 kgCO2** <br> *(Lưới điện VN: 0.72 kgCO2/kWh)* |
| **Cloud EC2** | 1 (t3.large) | $12.90\%$ | **2.70 W** | **1.94 kWh** | **0.80 kgCO2** <br> *(Lưới điện Singapore: 0.41 kgCO2/kWh)* |
| **Tổng Hệ Thống** | - | - | **32.60 W** | **23.47 kWh** | **16.30 kgCO2** |

---

## 2. Mô hình quy đổi công suất (Power Estimation Model)

Mô hình tính toán năng lượng được xây dựng dựa trên các nghiên cứu thực nghiệm và thông số phần cứng công khai:

1. **Gateway Biên (Raspberry Pi 5):**
   Công suất tiêu thụ của một Gateway biên ($P_{edge}$) được tính tuyến tính theo mức sử dụng CPU:
   $$P_{edge} = P_{idle} + \frac{CPU_{gw}\%}{100.0} \times (P_{max} - P_{idle})$$
   *Trong đó:*
   * $P_{idle} = 2.7\text{ W}$ (công suất chạy không tải của Pi 5).
   * $P_{max} = 11.6\text{ W}$ (công suất chạy tải tối đa của Pi 5 - đo bởi *raspberry.tips* / *Jeff Geerling* 2026).
   * Với CPU thực tế của mỗi Gateway là $12.94\%$, công suất trung bình mỗi biên là **$3.74\text{ W}$**.
2. **Cloud EC2 (t3.large - share của host vật lý):**
   * Ước tính công suất tối đa của 2 vCPU trên Cloud là $17\text{ W}$ (tương đương $8.5\text{ W}$/vCPU theo ước lượng public-cloud power).
   * Công suất tiêu thụ thực tế: $P_{cloud} = \frac{CPU_{host}\%}{100.0} \times 17\text{ W}$. Với CPU trung bình $12.90\%$, công suất Cloud tiêu thụ là **$2.70\text{ W}$**.
3. **Hệ số phát thải Carbon (Grid Emission Factor):**
   * Lưới điện Việt Nam (cho Gateway biên): **$0.72\text{ kgCO2/kWh}$** (theo công bố mới của Bộ TN&MT).
   * Lưới điện Singapore (cho AWS EC2 region `ap-southeast-1`): **$0.41\text{ kgCO2/kWh}$** (nguồn: Energy Market Authority Singapore).

---

## 3. Đối chiếu so sánh: Monolithic vs Fog

Để xử lý tải đỉnh 400 msg/s, hệ Monolithic buộc phải Scale-up máy ảo lên cấu hình tối thiểu là **EC2 c5.2xlarge (8 vCPU)**. Bảng dưới đây đối chiếu hiệu năng năng lượng và phát thải giữa 2 kiến trúc:

| Chỉ số | Monolithic (Cloud-only) | Fog Computing | Đánh giá & Phân tích |
| :--- | :---: | :---: | :--- |
| **Cấu hình phần cứng** | EC2 c5.2xlarge (8 vCPU) | EC2 t3.large (2 vCPU) + 8 Raspberry Pi 5 | Fog chuyển dịch năng lực tính toán từ trung tâm về biên. |
| **Công suất Cloud VM (W)** | **34.00 W** <br> *(Giả định 50% CPU của 8 vCPU)* | **2.70 W** <br> *(Đo thực tế: 12.9% CPU)* | **Fog giảm 12.6 lần** công suất tiêu thụ tại Cloud VM, giảm tải hạ tầng trung tâm. |
| **Công suất Biên (W)** | 0.0 W | **29.90 W** (tổng 8 GW) | Fog gánh thêm chi phí năng lượng của thiết bị biên chạy 24/7. |
| **Tổng Công Suất (W)** | **34.00 W** | **32.60 W** | Tổng công suất 2 hệ thống **tương đương nhau** (~32.6W vs 34W). |
| **Điện năng tiêu thụ (kWh/tháng)** | **24.48 kWh** | **23.47 kWh** | Chênh lệch điện năng tiêu thụ tổng thể không đáng kể (<4%). |
| **Lượng phát thải Carbon (kgCO2/tháng)** | **10.04 kgCO2** <br> *(Lưới điện SG: 0.41 kgCO2/kWh)* | **16.30 kgCO2** <br> *(Hỗn hợp SG + VN)* | **Fog tăng 62.3% phát thải carbon** do lưới điện Việt Nam (biên) sử dụng nhiều than đá hơn lưới điện Singapore (cloud). |

---

## 4. Bức tranh tài chính & bền vững (TCO + Carbon)

Khi kết hợp số liệu năng lượng với [`PHAN_TICH_CHI_PHI.md`](file:///Users/nguyenbao/stormsmarthome2/docs/PHAN_TICH_CHI_PHI.md), ta có một cái nhìn toàn diện về bài toán đánh đổi (trade-off) giữa tài chính và môi trường trong đồ án:

1. **Hiệu quả kinh tế cho Doanh nghiệp:**
   * **Chi phí vận hành Cloud:** Monolithic tiêu tốn **$286.2/tháng** tiền thuê EC2 c5.2xlarge. Fog chỉ tiêu tốn **$77.1/tháng** (t3.large) hoặc **$19.3/tháng** (nếu scale-down xuống t3.small).
   * **Chi phí tiền điện biên:** Doanh nghiệp vận hành hệ thống smart home không phải trả tiền điện biên. Tiền điện của mỗi Gateway đặt tại hộ dân chỉ khoảng **9.000đ/Pi/tháng** ($0.35/tháng) do chủ hộ chi trả.
   * **Điểm hòa vốn:** Khoản đầu tư mua 8 con Pi ($896) được hoàn vốn sau **4.3 tháng** nhờ tiết kiệm tiền thuê Cloud VM. Sau 3 năm, doanh nghiệp tiết kiệm được **$6.531 (giảm 63% TCO)**.
2. **Đánh đổi về Môi trường (Green Trade-off):**
   * Mặc dù Fog giúp doanh nghiệp giảm mạnh hóa đơn AWS và phân tán chi phí vận hành, về mặt sinh thái học, Fog tăng lượng carbon phát thải toàn cầu từ **10.04 kgCO2 lên 16.30 kgCO2/tháng** (chênh lệch +6.26 kgCO2/tháng).
   * Nguyên nhân là do dịch chuyển tính toán từ Singapore (nơi có lưới điện sạch hơn, ít carbon) về Việt Nam (nơi lưới điện phụ thuộc nhiều vào nhiệt điện than).

---

## 5. Giới hạn của mô hình quy đổi (Threats to Validity)

Khi đưa các số liệu này vào đồ án, cần nêu rõ các giới hạn giả định để bảo đảm tính khoa học và trung thực:

* **Ước lượng CPU của Monolithic:** Công suất của Monolithic ($34.0\text{ W}$) được tính dựa trên giả định hệ thống chạy ổn định ở mức 50% CPU của máy 8 core (c5.2xlarge). Trong thực tế, nếu Monolithic gặp các pha leo thang hoặc deadlock, CPU có thể chạm ngưỡng 100%, làm công suất vọt lên sát TDP tối đa ($68\text{ W}$), khi đó tổng năng lượng của Monolithic sẽ vượt xa Fog.
* **Hệ số phát thải tĩnh:** Hệ số carbon của lưới điện ($0.72$ và $0.41$) được lấy theo giá trị trung bình năm. Trong thực tế, hệ số này thay đổi theo thời gian trong ngày (tùy thuộc tỷ lệ năng lượng mặt trời/gió hòa lưới tại thời điểm đó).
* **Bỏ qua năng lượng truyền thông mạng:** Mô hình chưa tính lượng điện tiêu thụ của các thiết bị mạng trung gian (routers, base stations di động) trên đường truyền WAN. Tuy nhiên, vì Fog giảm lưu lượng WAN tới 13 lần so với Monolithic, năng lượng mạng của Fog chắc chắn sẽ thấp hơn đáng kể so với Monolithic.
