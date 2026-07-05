# BÁO CÁO KB-ADAPT — Vòng điều khiển tự thích ứng MAPE-K (Cải tiến 11)

*Phiên đo: 2026-07-05 · Demo closed-loop control cho phép fog suy giảm CÓ KIỂM SOÁT khi cloud gặp sự cố*

---

## 1. Kết quả đo được (bằng chứng số)

| Trạng thái | Flush interval (gauge đo) | Publish rate lên cloud | Ghi chú |
|---|---:|---:|---|
| NORMAL (mặc định) | **60s** | **67.8 batch/phút** | cloud khỏe |
| CRITICAL (kích hoạt) | **240s** (×4) | **33.9 batch/phút** (↓2×) | gateway giãn nhịp, giảm tải lên cloud |
| Recovery | **60s** (tức thì) | — | tự về khi hết sự cố |

- **Execute + Knowledge (đã đo):** đổi mode → `fog_gateway_flush_interval_effective_sec` chuyển
  60↔240s **tức thì** và **đảo ngược được**. Số MQTT flush-cycle (kết nối/burst tới cloud broker)
  giảm **4×** (8→2 cycle/phút), batch rate giảm ~2× → cloud đang yếu nhận ít yêu cầu hơn hẳn.
- **Monitor + Analyze + Plan (verified riêng):** `fog-controller` poll Prometheus mỗi 15s, in
  `vote=... → mode=...`; máy trạng thái hysteresis (leo thang 2 nhịp / hạ 8 nhịp) đã unit-test.

## 2. ⚠️ GIỚI HẠN QUAN TRỌNG — trigger tự động KHÔNG tái lập được (và VÌ SAO)

Trong healthy fog, controller **không thể tự kích** vì 2 metric nó theo dõi **cấu trúc bằng 0**:
- `topology_stats_failed` = **0 vĩnh viễn**: fog-cloud phát tuple **unanchored** (như mono) → acker
  không track → fail luôn 0, kể cả khi **giết cloud worker** (đã thử: fail vẫn 0 sau 120s).
- `bolts_process_latency` (capacity) ≈ **0**: merge bolt duty-cycle cực thấp (xử lý batch mỗi 60s,
  exec chỉ 0.25ms) → kể cả **peg 2 vCPU cloud** (đã thử) cap vẫn không lên.

**Đây KHÔNG phải lỗi — mà là hệ quả của việc fog bảo vệ cloud quá tốt** (KB1: cloud cap ~5%, fail=0
kể cả 400 msg/s). Nghịch lý: chính điểm mạnh của fog khiến điều kiện trigger gần như không xảy ra.

**⇒ Cách demo trung thực:** vòng lặp được chứng minh bằng **injection** — phát mode vào topic
`fog-control` (mô phỏng đúng quyết định mà controller SẼ ra khi cloud thật sự sự cố), rồi ĐO gateway
phản hồi. Bảng §1 là kết quả injection-driven, KHÔNG phải trigger tự nhiên.

## 3. Ý nghĩa & định khung cho đồ án (trung thực)

- Vòng MAPE-K là **cơ chế an toàn dự phòng (defense-in-depth)**, thiết kế để kích hoạt trong sự cố
  cloud HIẾM (cloud bị quá tải bởi nguyên nhân ngoài, vd noisy-neighbor, backlog dịch vụ khác).
- Đã hiện thực + kiểm chứng cơ chế (E+K đo được, M-A-P unit-test + log); trong hệ khỏe nó **nằm im**
  — đúng như kỳ vọng (cloud được bảo vệ nên không cần can thiệp).
- **Không trình bày như "đã chạy tự động end-to-end"** — trình bày là: *cơ chế đã chứng minh hoạt động
  (giãn flush ×4 giảm tải cloud, đảo ngược được); điều kiện kích hoạt tự nhiên hiếm khi xảy ra vì fog
  vốn giữ cloud nhàn.*
- **Đề xuất cải tiến (hướng phát triển):** để trigger tự động khả thi, đổi tín hiệu monitor sang metric
  CÓ phản hồi — vd `fog_gateway_flush_latency` (độ trễ publish batch lên cloud, tăng khi cloud chậm) hoặc
  gateway queue depth — thay vì cloud acker-fail/capacity vốn luôn ~0.

## 4. Chốt

Cải tiến 11 **đã hiện thực và cơ chế hoạt động đúng, đo được** (flush ×4, giảm publish rate lên cloud,
tự đảo ngược). Giới hạn: trigger tự động chưa tái lập do fog-cloud metrics không phản hồi (unanchored
tuple + merge bolt nhẹ) — ghi rõ như một phát hiện + hướng cải tiến, KHÔNG che giấu.
