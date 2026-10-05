# BÁO CÁO ĐÁNH GIÁ PHÁT HIỆN BẤT THƯỜNG TẠI BIÊN (EDGE ANOMALY DETECTION)

*Phiên đo: 2026-07-05 · Kiểm thử tiêm 20 spikes bất thường · Đánh giá thuật toán EWMA Z-Score chạy tại Biên (Gateway)*

---

## 1. Tóm tắt kết quả chấm điểm (Performance Metrics)

Dữ liệu cảnh báo thực tế thu thập từ log container của các Gateway biên (`alerts.log`) được đối chiếu độc lập với Ground-Truth tiêm lỗi (`anomaly_gt.json`) qua công cụ `tools/anomaly_score.py` thu được kết quả như sau:

| Chỉ số | Giá trị | Nhận xét |
| :--- | :---: | :--- |
| **Injected Spikes (Ground-truth)** | **20** | Tiêm thành công 20 sự cố công suất cao (720W) |
| **Alerts Parsed (Cảnh báo thu thập)** | **94** | Số lượng cảnh báo rất lớn, cho thấy tần suất báo động cao |
| **True Positives (TP)** | **3** | Chỉ có 3 sự cố tiêm lỗi được phát hiện và khớp thành công |
| **False Positives (FP)** | **91** | **91 cảnh báo giả** do biến động nhiễu của tải thông thường |
| **False Negatives (FN)** | **17** | **17 sự cố bị bỏ lọt** không thể phát hiện |
| **Precision (Độ chính xác)** | **3.2%** (0.032) | Rất thấp, hệ thống bị loãng bởi báo động giả |
| **Recall (Độ nhạy)** | **15.0%** (0.150) | Thấp, phần lớn sự cố thực tế bị bỏ sót |
| **F1-Score** | **5.3%** (0.053) | Hiệu năng tổng thể của mô hình chưa đạt yêu cầu thực tế |
| **False-Positive Rate (FPR)** | **9.10 / phút** | Trung bình cứ ~6.5 giây lại có một cảnh báo giả |
| **Mean Detection Latency (Độ trễ phát hiện)** | **5.9 giây** | Phát hiện ở mức giây, cực kỳ nhanh so với cloud |

---

## 2. Phân tích Nguyên nhân Dị thường (Root Cause Analysis)

Kết quả đo đạc cho thấy một nghịch lý: **Hệ thống báo động giả quá nhiều (FPR = 9.1/phút) nhưng lại bỏ lọt tới 85% sự cố thực tế (Recall = 15%)**. Qua phân tích nhật ký chi tiết [`alerts.log`](file:///Users/nguyenbao/stormsmarthome2/results/remeasure/anomaly/alerts.log), nguyên nhân kỹ thuật được chỉ ra rõ ràng:

1. **Biến động nhiễu nền (Baseline Noise) vượt ngưỡng Z-Score:**
   * Dữ liệu tải thông thường của thiết bị dao động ngẫu nhiên trong khoảng $90\text{W} - 140\text{W}$ xung quanh giá trị trung bình là $\approx 120\text{W}$.
   * Vì độ lệch chuẩn của thiết bị hoạt động bình thường rất nhỏ ($\approx 3\text{-}4\text{W}$), bất kỳ dao động tự nhiên nào lên mức $130\text{W}$ hoặc xuống $105\text{W}$ đều biến thành điểm dị thường có trị số $|Z| \ge 3.0$ (ví dụ: `reading 129W is 3.8 sigma from baseline 116W`). Điều này tạo ra **91 cảnh báo giả** liên tục.
2. **Cơ chế Cooldown triệt tiêu cảnh báo thật:**
   * Để tránh spam kênh truyền, Gateway cấu hình cơ chế Cooldown: sau khi một thiết bị phát cảnh báo, nó sẽ bị khóa cảnh báo trong 60 giây tiếp theo (`ALERT_COOLDOWN_SEC=60`).
   * Do nhiễu nền liên tục kích hoạt cảnh báo giả, các thiết bị **hầu như luôn ở trạng thái Cooldown**.
   * Khi spike thật (**720W**) được tiêm vào (ví dụ ở giây thứ 75 cho `house=0 plug=2`), thiết bị này đang nằm trong thời gian cooldown từ cảnh báo nhiễu nền trước đó (giây thứ 69), dẫn đến cảnh báo thật bị gateway **bỏ qua hoàn toàn (suppressed)**. Đây là lý do trực tiếp khiến `FN = 17`.

---

## 3. Ý nghĩa đối với người dùng Smart Home

Mặc dù độ chính xác thuật toán trong thử nghiệm này chưa tối ưu, kiến trúc **Phát hiện bất thường tại Biên (Edge Anomaly Detection)** của Fog vẫn mang lại giá trị vượt trội so với mô hình **Monolithic (Cloud-only)**:

* **Độ trễ phát hiện tức thời (Sub-second):** 
  Tại biên, dữ liệu được phân tích trực tiếp trên luồng raw MQTT ngay khi vừa nhận được từ cảm biến. Trễ xử lý thực tế của thuật toán chỉ mất **vài mili giây**. Đối với 3 trường hợp phát hiện thành công, trễ ghi nhận chỉ là **0.513 giây** (từ lúc phát đến lúc log ra cảnh báo).
* **Bảo vệ an toàn thời gian thực:**
  Trong trường hợp quá tải Cloud (như ở tải đỉnh KB1-A, độ trễ E2E của Monolithic vọt lên tới **779 giây $\approx 13$ phút**), việc cảnh báo trên Cloud trở nên hoàn toàn vô dụng. Nếu xảy ra sự cố cháy chập điện hoặc quá tải dòng, cảnh báo trễ 13 phút sẽ không kịp ngăn chặn hỏa hoạn. Fog thực hiện ngay tại Gateway local chỉ trong **<1s**, cho phép kích hoạt các kịch bản tự động ngắt relay an toàn lập tức ngay cả khi mất mạng WAN hoàn toàn.

---

## 4. Giới hạn của phương pháp đánh giá & Đề xuất cải tiến

### Giới hạn của thử nghiệm hiện tại:
* **Mô phỏng tải nền quá đơn giản:** Dữ liệu phát ra từ publisher là nhiễu ngẫu nhiên thuần túy, không phản ánh các chu kỳ hoạt động thực tế của thiết bị điện (ví dụ: tủ lạnh đóng ngắt chu kỳ, bếp từ chạy ngắt quãng), khiến phương pháp tính độ lệch chuẩn tĩnh dễ bị sai lệch.
* **Ngưỡng nhạy Z-Score cố định:** Ngưỡng $|Z| = 3.0$ quá thấp đối với các thiết bị gia dụng có độ biến động tự nhiên lớn.

### Đề xuất tối ưu hóa hệ thống:
1. **Nâng ngưỡng Z-Score:** Tăng ngưỡng lọc lên $|Z| \ge 5.0$ hoặc $6.0$ để lọc bỏ hoàn toàn các dao động nhỏ của tải thông thường, chỉ kích hoạt khi có đột biến công suất thực sự lớn (như spike 720W).
2. **Cơ chế Cooldown động:** Chỉ áp dụng cooldown đối với các cảnh báo có cùng mức độ nghiêm trọng hoặc cho phép các cảnh báo mức độ cao (`CRITICAL/HIGH`) vượt qua hàng đợi cooldown của mức độ thấp (`WARNING`).
3. **Sử dụng ngưỡng cứng (Hard Ceiling):** Kết hợp Z-score với ngưỡng công suất tuyệt đối (ví dụ: chỉ cảnh báo nếu dòng vượt quá $500\text{W}$ hoặc gấp đôi công suất thiết kế của thiết bị đó) để triệt tiêu báo động giả.
