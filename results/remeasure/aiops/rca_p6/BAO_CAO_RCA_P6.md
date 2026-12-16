# Phase P6 — RCA có truy xuất (RAG) và bằng chứng khởi phát

*2026-11-07 · model `gemini-3.5-flash-lite` · 11 case có nhãn · mỗi cấu hình chạy 1 lần, cùng lúc*

## Đọc phần này trước — giới hạn của chính bộ đánh giá

11 case được sinh từ **4 loại kịch bản** bằng `gen_trace()` trong `tools/aiops_rca_eval.py`, theo **đúng các quy tắc mà system prompt của agent mô tả** ("queue tăng nhanh + flush kẹt ~10 s = WAN đứt hẳn"…). Bộ đánh giá vì vậy đo việc LLM *làm theo prompt* trên dữ liệu *sinh theo chính prompt đó*. Nó **không** chứng minh agent chẩn đoán được sự cố thật mơ hồ. Muốn chứng minh điều đó cần incident thật có nhãn — hệ chưa có.

## Kết quả

| Cấu hình | Đúng | Grounding TB (min..max) | Chi phí | Token vào TB |
|---|---|---|---|---|
| LLM đơn thuần | **10/11** | 0,873 (0,57..1,00) | $0,103 | 18.374 |
| + RAG | 10/11 | 0,869 (0,68..1,00) | $0,122 (+18%) | 24.876 |
| + RAG + khởi phát | **11/11** | 0,879 (0,71..1,00) | $0,117 (+14%) | 23.995 |

1. **Con số 11/11 công bố trước đây không tái lập được.** Cùng model, cùng 11 case, cấu hình gốc hôm nay ra 10/11: `cloud_degradation_s1` → `wan_degradation`. LLM không tất định; 11/11 là kết quả một lần chạy. Báo cáo luận văn nên ghi kèm số lần chạy.
2. **Chỉ cấu hình có khối khởi phát chẩn đoán đúng case đó** — đúng loại nhầm lẫn khối này nhắm tới (flush lệch nền, queue không lệch → phía cloud). Là **gợi ý, chưa phải bằng chứng**: một case lật, mỗi cấu hình chạy một lần.
3. **RAG không giảm chi phí — tăng 18%** (thêm ~6.500 token ngữ cảnh mỗi lần). Grounding của ba cấu hình chênh nhau 0,01, nhỏ hơn nhiều so với dao động giữa các case trong cùng một cấu hình (0,57–1,00): **không kết luận được** cấu hình nào bám dữ liệu tốt hơn.
4. **RAG đối kháng không kéo agent sai theo.** Xem mục chống rò rỉ: mọi "ca tương tự" mà agent được xem đều mang nhãn **khác** với ca đang chẩn đoán, vậy mà agent không chép nhãn của chúng.

## Chống rò rỉ đáp án

11 case cùng loại sinh từ cùng bộ sinh gần như trùng nhau; cho agent xem chẩn đoán của chúng là đưa thẳng đáp án. Nên dùng **leave-one-scenario-out**: khi chấm một case, kho tri thức loại **mọi** case cùng kịch bản, kể cả chính nó. Đã kiểm khô trên đủ 11 case: **0 ca cùng kịch bản lọt vào kết quả truy xuất**. Hệ quả: mọi ca tham khảo đều thuộc loại khác (ví dụ `wan_outage` lấy về `wan_degradation`; `benign_blip` lấy về `wan_degradation` với độ tương tự chỉ 0,088). Phép đo RAG ở đây là phép thử đối kháng — đúng tình huống production gặp với sự cố loại mới.

Grounding: khối **khởi phát** (về chính incident) được tính vào dữ liệu agent đã xem; khối **ca tương tự** (số của incident khác) thì **không** — agent lấy đỉnh của ca cũ làm bằng chứng cho ca hiện tại là lỗi bám dữ liệu và bị trừ điểm.

## Vì sao "nhân quả" là thứ tự khởi phát, không phải Granger

Prompt gợi ý Granger hoặc PC algorithm. Đã chạy Granger thật (OLS + F-test, độ trễ 2, chuỗi sai phân) trên đúng 11 trace — `tools/rca_causal_check.py`. Trong `gen_trace()`, flush latency được sinh **độc lập hoàn toàn** với queue ở mọi kịch bản, nên đáp án đúng luôn là "không có quan hệ nhân quả giữa hai tín hiệu".

| Kịch bản | Granger | Thứ tự khởi phát (`aiops/evidence.py`) |
|---|---|---|
| `wan_outage` ×3 | "queue gây ra flush" có ý nghĩa ở **cả 3** (p 0,002–0,046) — giả | đồng thời ✓ |
| `wan_degradation` ×3 | không nhất quán giữa các seed | đồng thời ✓ |
| `cloud_degradation` ×3 | **không xác định** (queue phương sai 0) | flush khởi phát, queue không ✓ |
| `benign_blip` ×2 | 1/2: "queue gây ra flush" — **nhân quả giả trong ca không có sự cố** | không khởi phát ✓ |

Granger báo có nhân quả ở **5/11 trace, cả 5 đều sai** (kỳ vọng ~10% ở α = 0,05 với 2 phép thử/trace): bước nhảy đột ngột lúc khởi phát phá giả định chuỗi dừng của nó. Thứ tự khởi phát không bao giờ bịa thứ tự trước-sau. Hạn chế: cả hai cùng được đo trên dữ liệu sinh theo cùng các quy tắc.

## Đã thay đổi trong mã

- `aiops/knowledge.py` — `fingerprint()`, `similarity()`, `KnowledgeStore.search_similar(incident, k, exclude)`: chỉ trả ca **đã có chẩn đoán**, không bao giờ trả chính nó.
- `aiops/evidence.py` — `onset_order()`: chỉ thư viện chuẩn (image `fog-rca` không có numpy).
- `aiops/rca.py` — `build_context(mode=none|rag|rag_causal)`, `diagnose(..., extra_context="")`. **Sửa lỗi có sẵn:** nguồn Prometheus cắt cụt `pts[:120]` (= 30 phút đầu) nên với sự cố ≥ 30' trên hệ thật agent không thấy giai đoạn phục hồi; nay giảm mẫu đều như bản offline.
- `aiops/rca_daemon.py` — biến `RCA_CONTEXT`, **mặc định `none`** (hành vi production không đổi).
- `tests/test_rca_context.py` — 11 test mới; tổng **39 test đạt**.

## Khuyến nghị

Giữ `RCA_CONTEXT=none` cho tới khi có incident thật có nhãn. Nếu bật, chọn `rag_causal` và thêm **ngưỡng tương tự tối thiểu** cho RAG — không chọn giá trị ngưỡng bằng bộ test này, vì đó là nắn kết quả.

Lệnh: `.venv-aiops/bin/python tools/aiops_rca_eval.py --context {none|rag|rag_causal}` (~$0,11/cấu hình) · `.venv-aiops/bin/python tools/rca_causal_check.py`
