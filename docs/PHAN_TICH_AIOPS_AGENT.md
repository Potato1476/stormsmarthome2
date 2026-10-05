# PHÂN TÍCH BÀI TOÁN DOANH NGHIỆP: AI AGENT (LLM QUA API) TRONG HỆ AIOPS FOG–CLOUD

*2026-07-25 · Tài liệu phân tích kèm hiện thực chạy thật: `fog-monitoring/aiops/aiops/rca.py` (agent), `rca_daemon.py` (service `fog-rca`), `tools/aiops_rca_eval.py` (đánh giá có nhãn) · Số liệu đo: `results/remeasure/aiops/rca/BAO_CAO_RCA.md`*

---

## 1. Bài toán doanh nghiệp

Đặt hệ trong bối cảnh khai thác thương mại: một nhà cung cấp dịch vụ quản lý năng lượng smart-home vận hành hạ tầng fog–cloud này cho **fleet 40 nhà** (kiến trúc đã chứng minh mở rộng được theo chiều ngang — KB1-A), với lộ trình 500–1.000+ nhà. Ba điểm đau vận hành, đều đã **đo được** trong đồ án:

| Điểm đau | Bằng chứng đã đo | Chi phí doanh nghiệp |
|---|---|---|
| **Bão cảnh báo** | 94 cảnh báo thô/phiên trước correlator; 2.445 FP trên benchmark với detector v1 | Kỹ sư trực bỏ sót cảnh báo thật (17/20 spike bị nuốt); burnout; chi phí trực đêm |
| **Chẩn đoán phụ thuộc chuyên gia** | Phân biệt "WAN đứt / WAN suy thoái / cloud yếu" đòi hỏi đọc chéo 4 tín hiệu + hiểu kiến trúc store-and-forward | 30–60 phút/incident cho kỹ sư hiểu hệ; không chuyển giao được khi thay người |
| **Quyết định không được giải thích** | Engine v2 đổi mode đúng nhưng chỉ log JSON — người vận hành không biết *vì sao* | Mất niềm tin vào tự động hoá → tắt adaptive, quay về vận hành tay |

Điểm mấu chốt: **vòng điều khiển thống kê đã giải quyết việc *phát hiện* và *phản ứng*** (MTTD 15 s, 0 báo sai trên kịch bản lành — đã đo). Cái còn thiếu là tầng **chẩn đoán – giải thích – khuyến nghị** cho con người. Đó chính xác là chỗ LLM agent tạo giá trị: nó không cần nhanh, không cần rẻ tuyệt đối, nhưng phải *đọc được dữ liệu, lập luận trên kiến trúc, và viết cho con người hiểu*.

## 2. Sử dụng như thế nào: kiến trúc "hai vòng trí tuệ"

Nguyên tắc thiết kế (nhất quán với đề tài *chiến lược phân bố*): **đặt trí tuệ đắt tiền đúng chỗ và đúng lúc**.

```
┌─ VÒNG NHANH — thống kê cục bộ (fog-aiops, 15 s/chu kỳ) ──────────────────┐
│ EWMA/CUSUM/Holt → mode + 4 núm phân bố. Chi phí ~0. Không phụ thuộc WAN. │
│ GIỮ TOÀN QUYỀN hành động an toàn. Ghi incidents.jsonl + decisions.jsonl. │
└──────────────────────────┬───────────────────────────────────────────────┘
                           │ incident đóng (hiếm: theo sự cố, không theo chu kỳ)
┌─ VÒNG CHẬM — LLM agent (fog-rca, theo incident) ─────────────────────────┐
│ LLM qua API (độc lập nhà cung cấp: Gemini 2.5 Pro / Claude — đổi bằng    │
│ env) + 4 tool READ-ONLY: query_metrics / read_decisions /                │
│ read_baselines / submit_diagnosis (schema chặt).                         │
│ Ra: nguyên nhân gốc + bằng chứng số liệu + báo cáo tiếng Việt → Slack.   │
│ KHÔNG có đường tới actuator. Chết/mất WAN → hệ vận hành như không có nó. │
└──────────────────────────────────────────────────────────────────────────┘
```

Bảng phân vai (đưa nguyên vào đồ án):

| Việc | Ai làm | Vì sao |
|---|---|---|
| Phát hiện bất thường, đổi mode, 4 núm phân bố | Thống kê (vòng nhanh) | Cần <15 s, cần chạy khi mất WAN, sai số phải chặn được bằng hysteresis |
| Chẩn đoán nguyên nhân gốc, tường trình, khuyến nghị | LLM agent (vòng chậm) | Cần lập luận đa tín hiệu trên tri thức kiến trúc; độ trễ phút chấp nhận được |
| Phê duyệt hành động ngoài policy, thay đổi ngưỡng | Con người | Trách nhiệm cuối; agent chỉ *đề xuất* |

Đây là một **quyết định phân bố thứ năm** bên cạnh 4 núm: *suy luận đắt tiền được phân bố lên cloud API, kích hoạt theo sự kiện* — cùng logic với "cửa sổ tinh phục vụ tại biên, đồng bộ khi đáng": tài nguyên đắt chỉ dùng khi có giá trị tương xứng.

## 3. Lợi ích định lượng

Số từ phiên đánh giá có nhãn (11 case, sinh bằng đúng pipeline engine — xem `BAO_CAO_RCA.md` để lấy số chính xác):

- **Accuracy phân loại nguyên nhân gốc** trên 4 lớp sự cố hạ tầng (kèm negative control blip lành — đo cả khả năng nói "không có gì").
- **Grounding**: tỉ lệ con số trong bằng chứng thật sự tồn tại trong dữ liệu agent được xem — chỉ số chống hallucination *đo được bằng script độc lập*, không phải lời hứa.
- **Chi phí/incident**: từ `usage` thật của API (~10–30 nghìn token vào, ~2–5 nghìn ra ≈ **$0,02–0,08/incident** với Gemini 2.5 Pro giá niêm yết $1,25/$10 mỗi triệu token; với Claude Opus ~$0,10–0,25).
- **MTTR-diagnose**: từ lúc incident đóng đến bản tường trình đầy đủ — **hàng chục giây đến ~2 phút**, so với 30–60 phút giờ công kỹ sư.

Khung ROI theo quy mô (giả định tần suất sự cố hạ tầng 2–5 incident/tháng/fleet như tần suất chaos/outage đã mô phỏng; lương kỹ sư vận hành VN ~200–400 nghìn đồng/giờ):

| Quy mô fleet | Chi phí agent/tháng | Giờ công tiết kiệm/tháng | Tỉ lệ |
|---|---|---|---|
| 40 nhà (hiện tại) | ~$0,5–1,5 | ~2–5 giờ | chi phí agent ≈ tiền lẻ so với 1 giờ công |
| 1.000 nhà (25 fleet) | ~$12–40 | ~50–125 giờ | vẫn < 1% chi phí giờ công thay thế |

Chi phí agent **tuyến tính theo số sự cố, không theo số thiết bị** — càng mở rộng fleet càng lợi, vì vòng nhanh (chi phí ~0) đã lọc sạch: chỉ sự kiện đáng tiền mới chạm tới API.

## 4. Đột phá

1. **Vận hành giải thích được (explainable ops)**: mỗi incident có bản tường trình tiếng Việt kèm dòng thời gian và số liệu — cái mà một hệ thống ngưỡng thuần tuý không bao giờ tạo ra. Đây là điều kiện để người vận hành *tin* và *giữ* chế độ tự động.
2. **Tri thức chuyên gia được mã hoá và nhân bản**: "queue tăng + flush timeout = WAN chết; flush trôi + queue 0 = cloud yếu" — kinh nghiệm này nằm trong system prompt, chạy 24/7, không nghỉ việc, không cần đào tạo lại người mới.
3. **Knowledge flywheel** (hướng phát triển): các chẩn đoán đã duyệt ghi vào `rca.jsonl` → trở thành few-shot cho lần sau → agent tốt dần theo lịch sử vận hành của *chính hệ này*.
4. **Lộ trình closed-loop có giám sát** (hướng phát triển, guardrail rõ): agent đề xuất tổ hợp 4 núm → policy engine đối chiếu tính hợp lệ → người vận hành duyệt 1 chạm trên Slack → publish `fog-control`. Con người rời khỏi vòng *chẩn đoán* trước, rời vòng *hành động* sau — đúng trình tự trưởng thành của AIOps.

## 5. Rủi ro, guardrail và giới hạn

| Rủi ro | Guardrail đã hiện thực | Còn lại |
|---|---|---|
| Hallucination số liệu | Tool read-only + quy tắc "mọi khẳng định kèm số từ tool" + **grounding check bằng script độc lập** (±1%) | Số dẫn xuất (hiệu/tổng) không phân biệt được với số bịa — grounding là cận dưới |
| Agent hành động sai | **Không có tool ghi/publish/actuate** — về cấu trúc không thể hành động | Khi mở closed-loop phải thêm lớp duyệt + đối chiếu policy |
| Chi phí mất kiểm soát | Chỉ chạy theo incident (vòng nhanh đã lọc); `max_iterations=8`, `max_tokens=16000`; retry tối đa 2 | Bão incident (flapping) → cần rate-limit theo giờ (TODO nhỏ) |
| Mất WAN/API | RCA là tầng phụ fail-safe: chết thì hệ chạy như fog tĩnh; incident chẩn đoán bù khi WAN về | — |
| Lộ API key | Key chỉ từ env (`.env.gateway`, gitignored); không log; container riêng | Vault/rotation khi lên production |
| Privacy telemetry | Dữ liệu gửi đi là metrics vận hành tổng hợp (queue, latency) — không có dữ liệu tiêu thụ điện của từng nhà | Nếu sau này đưa dữ liệu thiết bị vào RCA thiết bị → cần đánh giá lại |
| Đánh giá chưa live | Eval trên incident sinh từ engine thật + trace tất định; chưa chạy trên EC2 | Chiến dịch live (`kb_aiops_campaign.sh`) sẽ sinh incident thật cho daemon |
