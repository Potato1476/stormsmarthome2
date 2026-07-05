# BÁO CÁO ANOMALY — Phát hiện bất thường tại Biên (EWMA z-score)

*Phiên đo: 2026-07-05 · 20 spike tiêm có nhãn, baseline 120±8W, spike 720W (6×), z-threshold=3.0, cooldown=60s*

---

## 1. Kết quả chấm điểm (z=3.0, cấu hình mặc định)

| Chỉ số | Giá trị |
|---|---:|
| Spike tiêm (ground-truth) | 20 |
| Alert bắn (fired) | 94 |
| Alert bị cooldown chặn (suppressed) | **187** |
| TP / FP / FN | 16 / 78 / 4 |
| **Precision** | **0.17** |
| **Recall** | **0.80** |
| F1 | 0.28 |
| FPR | 7.8 /phút |
| **Độ trễ phát hiện** | **9.4s** |

## 2. Phát hiện chính (trung thực — đây là kết quả VALIDITY, không phải lỗi đo)

**Cơ chế phát hiện HOẠT ĐỘNG:** spike 720W luôn có z=60–131 σ (khổng lồ), detector bắt được với
độ trễ **9.4s** — nhanh, đúng bản chất "cảnh báo tại biên tức thời". Recall 0.80.

**NHƯNG z=3.0 quá nhạy cho baseline nhiễu này → 2 hệ quả xấu:**
1. **Bão báo động giả (precision 0.17):** 78/94 alert là trên đọc số nền bình thường (103–141W) ở
   z=3.1–3.8. Nguyên nhân: EWMA sigma hội tụ về **~4W** trong khi nhiễu thật là **8W** (ước lượng
   phương sai EWMA thấp hơn thực) → z bị thổi phồng ~2× → đọc số nền ±2σ-thực hiện thành ±4σ-detector.
2. **Cooldown nuốt spike thật (4 FN + recall chưa tối ưu):** vì báo giả liên tục, một thiết bị gần
   như luôn trong cooldown 60s. Khi spike 720W thật tới, nó bị **suppressed** (187 lần suppressed).
   ⇒ chính bão báo giả làm MẤT một số spike thật.

## 3. Đường cong tuning (lọc offline theo |sigma| — CHỈ đúng cho precision)

| Ngưỡng z | Precision | Recall | Lưu ý |
|---:|---:|---:|---|
| ≥3.0 | 0.17 | 0.80 | mặc định |
| ≥4.0 | 0.30 | 0.40 | recall giảm là ẢO ¹ |
| ≥5.0 | 0.67 | 0.30 | recall giảm là ẢO ¹ |
| ≥10.0 | 0.83 | 0.25 | recall giảm là ẢO ¹ |

¹ **Recall trong bảng này bị UNDERESTIMATE:** đây là lọc lại các alert ĐÃ bắn ở z=3.0, nên các spike
bị cooldown nuốt (do bão báo giả) không xuất hiện để giữ. **Chạy lại THẬT với z=5** sẽ giảm bão báo
giả → cooldown ít chặn → recall thực cao hơn nhiều bảng này. Precision thì lọc offline phản ánh đúng
(tăng mạnh: 0.17 → 0.67 ở z=5).

## 4. Khuyến nghị (đưa vào đồ án — parameter sensitivity)

- **z=3.0 là mistuned** cho tín hiệu nhiễu 6.7% CV: high recall nhưng precision sập.
- **Nên đo lại với `ALERT_Z_THRESHOLD=5.0`** (và có thể `ALERT_COOLDOWN_SEC` ngắn hơn) để có điểm
  cân bằng thật. Dự kiến: precision ~0.7+ và recall hồi lại nhờ ít cooldown-suppression.
- Hoặc cải thiện estimator phương sai (dùng std cửa sổ trượt thay EWMA-variance) để σ khớp nhiễu thật.
- Baseline synthetic 120±8W có thể nhiễu hơn thực tế (điện thiết bị nền thường ổn định hơn) → detector
  bị "oan" một phần; nêu rõ giới hạn của bộ sinh dữ liệu đánh giá.

## 5. Chốt

Kịch bản HỢP LỆ và cho một **kết quả trung thực có giá trị**: cơ chế EWMA z-score phát hiện anomaly
nhanh (9.4s) tại biên — điều mono không làm được real-time khi quá tải (cảnh báo phải chờ dữ liệu lên
cloud, mà cloud trễ hàng phút lúc quá tải). Nhưng tuning z=3.0 gây bão báo giả → cần đo lại z=5.0 để
báo cáo cặp precision/recall tối ưu. **KHÔNG nên trình bày z=3.0 như thành công** — trình bày như một
nghiên cứu độ nhạy tham số (điểm cộng học thuật).

> ⚙️ Lỗi công cụ đã sửa: lệnh thu log ban đầu (`docker compose logs --tail 0 -f` không có `--timestamps`)
> cho alerts.log rỗng. Đã dựng lại từ `docker logs --timestamps`. DO_DAC dùng `--timestamps` là đúng.
