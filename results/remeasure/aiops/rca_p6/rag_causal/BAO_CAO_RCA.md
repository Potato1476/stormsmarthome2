# BÁO CÁO ĐÁNH GIÁ RCA AGENT (model: gemini-3.5-flash-lite)

*11 case · sinh bởi pipeline engine thật trên kịch bản có nhãn · chấm tự động bởi aiops_rca_eval.py — không gõ tay số*

- **Accuracy phân loại nguyên nhân gốc: 100%** (11/11)
- **Grounding (evidence có trong dữ liệu đã xem): trung bình 88%**
- **Chi phí: tổng $0.12, trung bình $0.011/incident**
- **Độ trễ chẩn đoán: trung bình 9 s/incident**

| Case | Kịch bản (nhãn) | Dự đoán | Đúng | Grounding | Token in/out | USD | Giây |
|---|---|---|---|---|---|---|---|
| wan_outage_s0 | wan_outage | wan_outage | ✓ | 90% | 21389/1644 | 0.011 | 11 |
| wan_outage_s1 | wan_outage | wan_outage | ✓ | 92% | 20560/1387 | 0.010 | 8 |
| wan_outage_s2 | wan_outage | wan_outage | ✓ | 75% | 20574/1421 | 0.010 | 8 |
| wan_degradation_s0 | wan_degradation | wan_degradation | ✓ | 92% | 20050/1229 | 0.009 | 7 |
| wan_degradation_s1 | wan_degradation | wan_degradation | ✓ | 91% | 20064/1365 | 0.009 | 8 |
| wan_degradation_s2 | wan_degradation | wan_degradation | ✓ | 93% | 20031/1260 | 0.009 | 7 |
| cloud_degradation_s0 | cloud_degradation | cloud_degradation | ✓ | 100% | 40438/1649 | 0.016 | 11 |
| cloud_degradation_s1 | cloud_degradation | cloud_degradation | ✓ | 83% | 25679/1267 | 0.011 | 9 |
| cloud_degradation_s2 | cloud_degradation | cloud_degradation | ✓ | 71% | 25684/1413 | 0.011 | 9 |
| benign_blip_s0 | no_incident | no_incident | ✓ | 95% | 28243/1303 | 0.012 | 9 |
| benign_blip_s1 | no_incident | no_incident | ✓ | 86% | 21233/1170 | 0.009 | 9 |

## Phương pháp & giới hạn

- Incident + decisions sinh bằng đúng Analyzer/Planner/IncidentManager của engine trên trace kịch bản tất định (seed ghi trong từng case JSON).
- Grounding ±1% trên corpus tool-results; số DẪN XUẤT hợp lệ (hiệu/tổng do agent tự tính) bị tính là không grounded → con số này là CẬN DƯỚI của độ trung thực.
- Nhãn `edge_overload`/`device_fault` có trong enum nhưng chưa có kịch bản test — phạm vi đánh giá là 4 lớp sự cố hạ tầng đã đo được trong đồ án.
- Chi phí tính theo giá niêm yết của model `gemini-3.5-flash-lite` (bảng PRICES trong rca.py).
