# BÁO CÁO ĐÁNH GIÁ RCA AGENT (model: gemini-3.5-flash-lite)

*11 case · sinh bởi pipeline engine thật trên kịch bản có nhãn · chấm tự động bởi aiops_rca_eval.py — không gõ tay số*

- **Accuracy phân loại nguyên nhân gốc: 100%** (11/11)
- **Grounding (evidence có trong dữ liệu đã xem): trung bình 90%**
- **Chi phí: tổng $0.10, trung bình $0.009/incident**
- **Độ trễ chẩn đoán: trung bình 44 s/incident**

| Case | Kịch bản (nhãn) | Dự đoán | Đúng | Grounding | Token in/out | USD | Giây |
|---|---|---|---|---|---|---|---|
| wan_outage_s0 | wan_outage | wan_outage | ✓ | 100% | 16582/1363 | 0.008 | 10 |
| wan_outage_s1 | wan_outage | wan_outage | ✓ | 100% | 7720/1780 | 0.007 | 7 |
| wan_outage_s2 | wan_outage | wan_outage | ✓ | 76% | 14823/1506 | 0.008 | 10 |
| wan_degradation_s0 | wan_degradation | wan_degradation | ✓ | 86% | 14216/1592 | 0.008 | 47 |
| wan_degradation_s1 | wan_degradation | wan_degradation | ✓ | 91% | 21603/1535 | 0.010 | 9 |
| wan_degradation_s2 | wan_degradation | wan_degradation | ✓ | 91% | 16758/1723 | 0.009 | 10 |
| cloud_degradation_s0 | cloud_degradation | cloud_degradation | ✓ | 92% | 13039/1467 | 0.008 | 9 |
| cloud_degradation_s1 | cloud_degradation | cloud_degradation | ✓ | 83% | 23190/3034 | 0.015 | 18 |
| cloud_degradation_s2 | cloud_degradation | cloud_degradation | ✓ | 93% | 22621/1428 | 0.010 | 150 |
| benign_blip_s0 | no_incident | no_incident | ✓ | 79% | 20871/1387 | 0.010 | 133 |
| benign_blip_s1 | no_incident | no_incident | ✓ | 94% | 20857/1343 | 0.010 | 77 |

## Phương pháp & giới hạn

- Incident + decisions sinh bằng đúng Analyzer/Planner/IncidentManager của engine trên trace kịch bản tất định (seed ghi trong từng case JSON).
- Grounding ±1% trên corpus tool-results; số DẪN XUẤT hợp lệ (hiệu/tổng do agent tự tính) bị tính là không grounded → con số này là CẬN DƯỚI của độ trung thực.
- Nhãn `edge_overload`/`device_fault` có trong enum nhưng chưa có kịch bản test — phạm vi đánh giá là 4 lớp sự cố hạ tầng đã đo được trong đồ án.
- Chi phí tính theo giá niêm yết của model `gemini-3.5-flash-lite` (bảng PRICES trong rca.py).
