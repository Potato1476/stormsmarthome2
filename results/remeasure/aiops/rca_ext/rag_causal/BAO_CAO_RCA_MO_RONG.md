# ĐÁNH GIÁ RCA AGENT — BỘ MỞ RỘNG (model `gemini-3.5-flash-lite`, ngữ cảnh `rag_causal`)

*25 seed/kịch bản × 4 kịch bản, tham số kịch bản rút ngẫu nhiên theo seed (thời điểm, độ dài, tốc độ ±~30%), mỗi case chạy 3 lần. Chấm tự động bởi aiops_rca_eval.py — không gõ tay số.*

- **Đúng: 284/300 lượt = 94.7%** (khoảng tin cậy 95% Wilson: 91.5%–96.7%)
- Lượt không chốt được chẩn đoán (tính là sai): 1
- Case bị bỏ vì engine không mở incident: 0
- Grounding trung bình: 91.7% (min 67%)
- Chi phí: tổng $3.36, $0.0112/lượt; thời gian TB 8 s/lượt

## Theo kịch bản

| Kịch bản (nhãn) | Đúng | Tỉ lệ | Nhầm thành |
|---|---|---|---|
| wan_outage (wan_outage) | 75/75 | 100% | — |
| wan_degradation (wan_degradation) | 75/75 | 100% | — |
| cloud_degradation (cloud_degradation) | 59/75 | 79% | wan_degradation×15, None×1 |
| benign_blip (no_incident) | 75/75 | 100% | — |

## Theo lần lặp (độ ổn định của LLM)

| Lần | Đúng |
|---|---|
| 1 | 94/100 |
| 2 | 95/100 |
| 3 | 95/100 |

- Case cho kết quả giống nhau ở mọi lần lặp: 87/100; đúng ở mọi lần lặp: 87/100

## Các lượt sai

| Lượt | Nhãn | Dự đoán | Conf |
|---|---|---|---|
| cloud_degradation_v0_r2 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v2_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v3_r0 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v4_r0 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v7_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v8_r0 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v8_r2 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v11_r2 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v13_r0 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v14_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v15_r0 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v15_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v18_r2 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v21_r0 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v21_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v20_r2 | cloud_degradation | None | - |

## Giới hạn

- Trace vẫn sinh tổng hợp theo cùng quy tắc mà system prompt mô tả; tham số được rút ngẫu nhiên nhưng 4 lớp sự cố vẫn phân biệt được. Bộ này đo độ ổn định và độ phủ tham số, chưa thay thế được incident thật có nhãn.
- Kho RAG chỉ gồm 11 case gốc, loại trừ mọi case cùng kịch bản (leave-one-scenario-out).
