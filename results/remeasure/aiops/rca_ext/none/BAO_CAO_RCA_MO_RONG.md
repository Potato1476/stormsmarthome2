# ĐÁNH GIÁ RCA AGENT — BỘ MỞ RỘNG (model `gemini-3.5-flash-lite`, ngữ cảnh `none`)

*25 seed/kịch bản × 4 kịch bản, tham số kịch bản rút ngẫu nhiên theo seed (thời điểm, độ dài, tốc độ ±~30%), mỗi case chạy 3 lần. Chấm tự động bởi aiops_rca_eval.py — không gõ tay số.*

- **Đúng: 285/300 lượt = 95.0%** (khoảng tin cậy 95% Wilson: 91.9%–96.9%)
- Lượt không chốt được chẩn đoán (tính là sai): 2
- Case bị bỏ vì engine không mở incident: 0
- Grounding trung bình: 89.8% (min 53%)
- Chi phí: tổng $2.91, $0.0097/lượt; thời gian TB 8 s/lượt

## Theo kịch bản

| Kịch bản (nhãn) | Đúng | Tỉ lệ | Nhầm thành |
|---|---|---|---|
| wan_outage (wan_outage) | 75/75 | 100% | — |
| wan_degradation (wan_degradation) | 73/75 | 97% | wan_outage×1, None×1 |
| cloud_degradation (cloud_degradation) | 63/75 | 84% | wan_degradation×11, None×1 |
| benign_blip (no_incident) | 74/75 | 99% | edge_overload×1 |

## Theo lần lặp (độ ổn định của LLM)

| Lần | Đúng |
|---|---|
| 1 | 99/100 |
| 2 | 90/100 |
| 3 | 96/100 |

- Case cho kết quả giống nhau ở mọi lần lặp: 86/100; đúng ở mọi lần lặp: 86/100

## Các lượt sai

| Lượt | Nhãn | Dự đoán | Conf |
|---|---|---|---|
| wan_degradation_v11_r1 | wan_degradation | wan_outage | high |
| cloud_degradation_v6_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v7_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v12_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v14_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v15_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v16_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v17_r2 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v19_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v20_r0 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v20_r1 | cloud_degradation | wan_degradation | high |
| cloud_degradation_v22_r1 | cloud_degradation | wan_degradation | high |
| benign_blip_v21_r2 | no_incident | edge_overload | high |
| wan_degradation_v22_r2 | wan_degradation | None | - |
| cloud_degradation_v0_r2 | cloud_degradation | None | - |

## Giới hạn

- Trace vẫn sinh tổng hợp theo cùng quy tắc mà system prompt mô tả; tham số được rút ngẫu nhiên nhưng 4 lớp sự cố vẫn phân biệt được. Bộ này đo độ ổn định và độ phủ tham số, chưa thay thế được incident thật có nhãn.
- Kho RAG chỉ gồm 11 case gốc, loại trừ mọi case cùng kịch bản (leave-one-scenario-out).
