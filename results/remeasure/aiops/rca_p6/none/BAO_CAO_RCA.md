# BÁO CÁO ĐÁNH GIÁ RCA AGENT (model: gemini-3.5-flash-lite)

*11 case · sinh bởi pipeline engine thật trên kịch bản có nhãn · chấm tự động bởi aiops_rca_eval.py — không gõ tay số*

- **Accuracy phân loại nguyên nhân gốc: 91%** (10/11)
- **Grounding (evidence có trong dữ liệu đã xem): trung bình 87%**
- **Chi phí: tổng $0.10, trung bình $0.009/incident**
- **Độ trễ chẩn đoán: trung bình 9 s/incident**

| Case | Kịch bản (nhãn) | Dự đoán | Đúng | Grounding | Token in/out | USD | Giây |
|---|---|---|---|---|---|---|---|
| wan_outage_s0 | wan_outage | wan_outage | ✓ | 75% | 17301/1614 | 0.009 | 11 |
| wan_outage_s1 | wan_outage | wan_outage | ✓ | 93% | 14836/1491 | 0.008 | 8 |
| wan_outage_s2 | wan_outage | wan_outage | ✓ | 94% | 15139/1495 | 0.008 | 8 |
| wan_degradation_s0 | wan_degradation | wan_degradation | ✓ | 94% | 23268/1448 | 0.011 | 8 |
| wan_degradation_s1 | wan_degradation | wan_degradation | ✓ | 94% | 15709/1439 | 0.008 | 7 |
| wan_degradation_s2 | wan_degradation | wan_degradation | ✓ | 92% | 20148/2535 | 0.012 | 10 |
| cloud_degradation_s0 | cloud_degradation | cloud_degradation | ✓ | 87% | 22635/1633 | 0.011 | 11 |
| cloud_degradation_s1 | cloud_degradation | wan_degradation | ✗ | 57% | 20784/1420 | 0.010 | 9 |
| cloud_degradation_s2 | cloud_degradation | cloud_degradation | ✓ | 100% | 10636/1301 | 0.006 | 7 |
| benign_blip_s0 | no_incident | no_incident | ✓ | 90% | 20878/1310 | 0.009 | 9 |
| benign_blip_s1 | no_incident | no_incident | ✓ | 83% | 20781/1175 | 0.009 | 10 |

## Nhầm lẫn

- cloud_degradation → dự đoán wan_degradation: 1 lần

## Phương pháp & giới hạn

- Incident + decisions sinh bằng đúng Analyzer/Planner/IncidentManager của engine trên trace kịch bản tất định (seed ghi trong từng case JSON).
- Grounding ±1% trên corpus tool-results; số DẪN XUẤT hợp lệ (hiệu/tổng do agent tự tính) bị tính là không grounded → con số này là CẬN DƯỚI của độ trung thực.
- Nhãn `edge_overload`/`device_fault` có trong enum nhưng chưa có kịch bản test — phạm vi đánh giá là 4 lớp sự cố hạ tầng đã đo được trong đồ án.
- Chi phí tính theo giá niêm yết của model `gemini-3.5-flash-lite` (bảng PRICES trong rca.py).
