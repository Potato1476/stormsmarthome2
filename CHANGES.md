# Báo cáo thay đổi sau nhận xét của giảng viên hướng dẫn (23--25/11/2026)

- **Nhánh làm việc:** `advisor-review-2026-11`
- **Tệp nguồn chính:** `DO_AN_TOT_NGHIEP.tex`, `tools/figures/charts.py`, `tools/figures/diagrams.py`
- **Tệp xuất:** `DO_AN_TOT_NGHIEP.pdf` — **95 trang** (khổ giấy A4 `595,28 × 841,89 pt`, không lỗi `undefined reference`, không còn `Overfull \hbox` nặng, Mục lục / Danh mục hình vẽ / Danh mục bảng biểu khớp tuyệt đối số trang thực tế).
- **Công cụ biên dịch:** `tectonic` (nhiều lượt tự động; môi trường hiện không cài `latexmk`/`xelatex` rời).
- **Kiểm tra số liệu:** Đối chiếu `git diff` toàn bộ chữ số từ commit gốc `8f59e47` đến `HEAD` xác nhận không làm thay đổi bất kỳ kết quả thực nghiệm định lượng nào, ngoại trừ 5 hiệu chỉnh lỗi đã chỉ định rõ (D2, D3, D7, D14, D16).

---

## Phần A — Khung bìa, trang phụ bìa và khổ giấy A4 (Nhận xét #1)

| Vị trí (mục / trang in) | Trước | Sau | Lý do |
|---|---|---|---|
| Tiền tố gói & `\datrangbia` (Trang bìa & Phụ bìa) | Không có khung viền trang bìa/phụ bìa; `geometry` dùng `[a4paper,...]` | Bổ sung `tikz` (`calc`) vẽ khung viền kép chuẩn ĐATN UET (`2pt` ngoài + `0,6pt` trong, cách mép giấy ~2 cm, căn giữa theo vùng chữ) chỉ áp dụng cho đúng 2 trang `titlepage`; đặt rõ `paper=a4paper` trong `geometry` (xác minh `/MediaBox [0 0 595.28 841.89]`) | Nhận xét #1 & Phần A |

---

## Phần B — 10 nhận xét cụ thể của giảng viên hướng dẫn (#2--#11)

| Vị trí (mục / trang in) | Trước | Sau | Lý do |
|---|---|---|---|
| §1.5, quy tắc (3) (tr. 11) | *"Ngữ nghĩa lát (`sliceGap=1`) và đồng hồ đo độ trễ"* | *"Chọn khoảng thời gian 1 phút (`sliceGap=1`) và đồng hồ đo độ trễ"*, giải thích rõ mỗi khoảng thời gian (slice) có độ dài bằng cửa sổ tổng hợp (ví dụ 10:00:00--10:00:59) | Nhận xét #2 |
| Bảng 1.2 & §1.5 quy tắc (4) (tr. 11--12) | *"Mức bận bolt (cap, capacity)"*, *"Mức bận bolt biên (gwcap)"* | *"Mức sử dụng bolt (cap, capacity)"*, *"Mức sử dụng bolt tại gateway (`gwcap`)"*; định nghĩa rõ một lần là tỷ lệ thời gian executor đang chạy `execute()` trong cửa sổ đo, không phải % CPU | Nhận xét #3 |
| Bảng 4.1, 4.2, 5.1, 5.2 & ghi chú * (tr. 40, 41, 56, 57) | *"Mức bận mây"*, *"Bận bolt biên"* | *"Mức sử dụng bolt trên đám mây"*, *"Mức sử dụng bolt tại gateway"* | Nhận xét #4 |
| Bảng 4.8 (tr. 49) | Hàng *"Đám mây suy giảm dần"*; cột *"MTTD v2"*, *"Báo trước ngưỡng nguy hiểm"*, *"Gộp sự kiện"*; *"0 leo thang sai"* | Hàng *"Hiệu năng đám mây suy giảm dần (độ trễ gửi lô tăng dần, không mất kết nối)"*; tiêu đề cột tường minh (*"Thời gian phát hiện TB MTTD (v2)"*, *"Thời gian báo sớm trước khi chạm ngưỡng nguy hiểm"*, *"Số sự kiện thô gộp thành 1 sự cố"*); *"0 lần nâng mức sai"* | Nhận xét #5 |
| Bảng 4.9 (tr. 50) | Hàng *"1 giờ ổn định, 2 lần nhiễu ngắn"*; cột *"Hàng đợi khi đó"*, *"Lượt gửi vào WAN"*, *"Độ trễ đồng bộ cửa sổ chi tiết"* | Hàng *"Vận hành ổn định 1 giờ, có 2 đợt nhiễu ngắn (không phải sự cố)"*; tiêu đề cột tường minh (*"Độ sâu hàng đợi lúc chuyển sang CRITICAL"*, *"Số lượt gửi lên WAN trong thời gian mất kết nối"*, *"Thời gian đồng bộ đầy đủ các cửa sổ chi tiết lên đám mây"*) | Nhận xét #6 |
| Chú thích Hình 4.4 & Danh mục hình (tr. 50, x) | *"Đáp ứng thích ứng của bộ điều khiển AIOps trong sự cố mất kết nối WAN."* | *"Độ sâu hàng đợi lưu tạm (trên) và chế độ điều khiển do bộ điều khiển v1 và v2 phát ra (dưới) trong sự cố mất kết nối WAN: v2 chuyển DEGRADED sau 15 s, v1 không phản ứng."* (đã kiểm tra hình xác nhận bố cục trên/dưới khớp) | Nhận xét #7 |
| Tiêu đề §4.5.6, Mở đầu, §2.5, Phụ lục B.3, Mục lục (tr. 52) | *"Tác tử chẩn đoán nguyên nhân gốc"* | *"Chẩn đoán nguyên nhân gốc rễ sự cố bằng tác tử LLM"* | Nhận xét #8 |
| Tiêu đề §5.4, Mở đầu §6, Mục lục (tr. 59) | *"Nguyên nhân gốc của điểm nghẽn"*; *"kèm phân tích nguyên nhân gốc"* | *"Nguyên nhân chính gây nghẽn của hệ Monolithic"*; *"kèm phân tích nguyên nhân chính của điểm nghẽn"* | Nhận xét #9 |
| §5.8 ý (3) và toàn văn (tr. 64) | *"mất lô tại biên trên chặng gateway → broker"* | *"mất lô tại biên trên đoạn truyền từ gateway đến broker"* | Nhận xét #10 |
| Kết luận, kết quả số 6 (tr. 66) | *"Khung kinh tế cho quyết định kiến trúc"* | *"Phân tích kinh tế phục vụ lựa chọn kiến trúc"* | Nhận xét #11 |

---

## Phần C — Rà soát và đồng bộ thuật ngữ toàn bài (văn bản + hình vẽ)

| Nhóm thuật ngữ | Trước | Sau (theo đúng ngữ cảnh) | Phạm vi áp dụng |
|---|---|---|---|
| Fog Computing | Không nối với tên tiếng Việt ở thân bài | Ghi *"Fog Computing (điện toán sương mù)"* ở lần đầu trong Tóm tắt, Mở đầu và §1.2.1 | Tóm tắt, Mở đầu, §1.2.1 |
| Mức bận bolt | *"mức bận bolt / bận bolt biên / mức bận mây"* (19 vị trí + `charts.py`) | *"mức sử dụng bolt (capacity)"*, *"mức sử dụng bolt tại gateway (`gwcap`)"*, *"mức sử dụng bolt trên đám mây"* | Toàn văn + Hình `fog_gwcap.pdf` |
| Lát | *"lát / ngữ nghĩa lát / $E_{\text{lát}}$"* (14 vị trí + `diagrams.py`) | *"khoảng thời gian (slice)"* / *"cửa sổ 1 phút"* / *"cửa sổ 30 phút"* / $E_{\text{slice}}$ | Toàn văn + Hình `bolt_mapping.pdf` |
| Chặng | *"chặng"* (15 vị trí + `diagrams.py`) | *"đoạn truyền"* (đường mạng), *"công đoạn"* (bước xử lý), *"khoảng từ spout đến ack đầu tiên"* (`complete_latency`), *"đoạn vết (span)"* | Toàn văn + Hình `efc.pdf` |
| Khung so sánh / kinh tế / tiêu chí | *"khung so sánh"*, *"khung kinh tế"*, *"khung tiêu chí"* (5 vị trí) | *"tiêu chí và điều kiện so sánh"* (§5.1, Mở đầu), *"phân tích kinh tế"* (Mở đầu, Kết luận), *"bộ tiêu chí đa chiều"* (Bảng 1.3) | Mở đầu, Bảng 1.3, §2.1, §5.1, Kết luận |
| Hệ quy chiếu | *"hệ quy chiếu"* (5 vị trí) | *"hệ cơ sở (baseline)"* (lần đầu) / *"hệ cơ sở"* | Tóm tắt, Mở đầu, §5.1, Kết luận |
| Tiêu thụ / Tải vào | *"thông lượng tiêu thụ"*, *"tiêu thụ quy đổi"*, *"tải vào"* | *"thông lượng xử lý"*, *"thông lượng xử lý quy đổi"*, *"tải đầu vào"* (giữ nguyên *"tiêu thụ điện/năng lượng/ngân sách lỗi"*) | Bảng 1.2, Chương 3 |
| Báo giả / Bỏ lọt | *"báo giả / cảnh báo giả"*, *"bỏ lọt"* (8 vị trí + `charts.py`) | *"cảnh báo sai (FP)"*, *"bỏ sót (FN)"* (đồng bộ cả Danh mục từ viết tắt và nhãn cột `FP` ở Hình 4.3) | Danh mục viết tắt, §2.5, §4.5.1--4.5.2, Hình 4.3 |
| Bán kính sự cố / ảnh hưởng | *"bán kính sự cố"*, *"bán kính ảnh hưởng"* (4 vị trí) | *"phạm vi ảnh hưởng của sự cố"* | §4.2, §4.7, §5.6, Kết luận |
| Leo thang / Hạ thang | *"leo thang"*, *"hạ thang"* (5 vị trí) | *"nâng mức"*, *"hạ mức"* | §2.4.11, §4.5.3, Bảng 4.8, Kết luận |
| Nhiễu xung ngắn vô hại | *"nhiễu xung ngắn vô hại"* (2 vị trí) | *"xung nhiễu ngắn (không phải sự cố)"* | §4.5.6, Bảng 4.11 |
| Đẩy lô | *"đẩy lô"* (21 vị trí) | *"gửi lô (flush)"* (lần đầu) / *"gửi lô"* | Toàn văn và Phụ lục B |

---

## Phần D — 17 lỗi cụ thể (D1--D17)

| Mã lỗi | Vị trí | Trước | Sau | Lý do / Ghi chú |
|---|---|---|---|---|
| **D1** | Kết luận, Hướng phát triển mục 1 & 6 | Mục 1 cụt câu sau `...ở KB1-A),`; Mục 6 trộn 2 ý | Hoàn chỉnh mục 1 (mở rộng lên nhiều thiết bị Pi 3 vật lý, ví dụ 8 thiết bị mỗi thiết bị 5 nhà và đo lại); tách mục 6 thành 2 ý riêng (mục 6: đánh giá tách biệt từng nhóm cải tiến; mục 7: mở rộng nền tảng Flink/Spark và bảo mật TLS) | Lỗi D1 |
| **D2** | Tóm tắt, Abstract, §4.5.2, Kết luận ý 4 | *"F1 0,784 trên 48 lỗi được tiêm"* | *"F1 0,784 trên 35 lỗi nằm trong vùng đánh giá (trong 48 lỗi được tiêm)"* | Lỗi D2 (khớp Bảng 4.7) |
| **D3** | Ghi chú Bảng 4.7 | *"cả bốn họ đạt 10/10, riêng Half-Space Trees 7/10"* | *"ba họ đầu đạt 10/10, riêng Half-Space Trees đạt 7/10"* | Lỗi D3 |
| **D4** | §3.2 (`complete_latency`) | Tham chiếu `\Cref{sec:metrics}` (Mục 1.5) | Thêm nhãn `\label{sec:storm-acker}` cho Mục 1.3.2 và sửa tham chiếu về `\Cref{sec:storm-acker}` | Lỗi D4 |
| **D5** | Mục lục (LOF / LOT) | `\addcontentsline` đặt sau `\listoffigures` và `\listoftables` nên lệch +1 trang (xi/xiii thay vì x/xii) | Chuyển `\phantomsection\addcontentsline` lên trước `\listoffigures` và `\listoftables`; đã kiểm tra khớp đúng trang `x` và `xii` | Lỗi D5 |
| **D6** | §4.3.1, Hình 4.1 & 4.2 | Không phân biệt lượt 12 phút trước sửa lỗi và lượt 5 phút sau sửa lỗi; chưa giải thích chênh `71 s` so với `106--122 s` | Bổ sung chú thích rõ panel/đường trước và sau sửa lỗi; nêu rõ lượt 12 phút chỉ dùng để phát hiện lỗi spout nên không nằm trong Bảng 3.1/4.3; nêu rõ `71 s` và `106--122 s` cùng đo từ lúc broker đám mây hoạt động trở lại tới khi xả hết hàng đợi (`71 s` nhanh hơn nhờ giới hạn độ trễ kết nối lại Paho ở 5 s sau khi sửa lỗi) | Lỗi D6 |
| **D7** | §4.2 | *"$\approx 0{,}00494\%$ mỗi msg/s"* | Tính lại bằng hồi quy tuyến tính OLS trên 5 mức tải của Bảng 4.2: hệ số góc $\approx 0{,}00445\%$ mỗi msg/s ($R^2 = 0{,}987$); tại tải đỉnh đạt $1{,}12\% / 248{,}8 \approx 0{,}0045\%$ mỗi msg/s | Lỗi D7 |
| **D8** | §3.3 | *"giảm mức bận từng luồng trên số liệu trong khi tổng công việc không đổi"* | *"chia tải cho nhiều luồng làm mức sử dụng của từng luồng giảm, trong khi tổng khối lượng công việc không đổi và chi phí chuyển ngữ cảnh tăng"* | Lỗi D8 |
| **D9** | Bảng 3.1 (`tab:mono-ramp`) & Bảng 5.1 | `e2e max ≈ 1.073 s` ở Bảng 5.1 chưa xuất hiện ở Chương 3 | Đã xác minh trong `results/remeasure/kb1a/BAO_CAO_KB1A_FOG.md` và `BAO_CAO_KB1_TONG_HOP.md`; bổ sung giá trị `e2e max ≈ 1.073 s` (mức tải 40 nhà) vào ghi chú Bảng 3.1 (`tab:mono-ramp`) để khớp Bảng 5.1 | Lỗi D9 |
| **D10** | Bảng 1.2 & §3.2 | Chưa nêu rõ mẫu số giữa `22--26` và `37,5 tuple/bản tin` | Nêu rõ `22--26 tuple/bản tin` tính theo tải danh nghĩa quy ước `100 msg/s`, tương ứng `≈ 37,5 tuple/bản tin` khi quy đổi về tải hữu ích `64,6 msg/s` ở Mục 5.4 | Lỗi D10 |
| **D11** | Danh mục từ viết tắt; Tóm tắt & Abstract | Có `CapEx/OpEx`, `MSRP` (không dùng); thiếu 12 từ viết tắt; từ khóa thiếu `AIOps`, `MAPE-K` | Bỏ `CapEx/OpEx`, `MSRP`; thêm theo thứ tự ABC: `API`, `F1`, `GC`, `ILP`, `LLM`, `MAE`, `NTP`, `OTA`, `RAG`, `RCA`, `TLS`, `TTL`; thêm `AIOps`, `MAPE-K` vào Từ khóa/Keywords | Lỗi D11 |
| **D12** | Tài liệu tham khảo & §2.5, §2.6, §4.5.2, §4.5.6 | Trích `[10]` (Chandola) cho Isolation Forest và Half-Space Trees; thiếu nguồn gốc CUSUM, Holt, RAG, QĐ 1279 | Bổ sung 6 tài liệu đã xác minh thư mục: Liu et al. (ICDM 2008), Tan et al. (IJCAI 2011), Page (Biometrika 1954), Holt (IJF 2004/1957), Lewis et al. (NeurIPS 2020), Bộ Công Thương (QĐ 1279/QĐ-BCT ngày 09/05/2025) và trích dẫn đúng vị trí | Lỗi D12 |
| **D13** | §1.1.3 (Footnote 1), §2.2--2.4, §3.1.1, Phụ lục C | Lệnh shell kiểm đếm nằm ở Footnote 1; tham chiếu số dòng `.java:line` rải trong thân bài | Đưa lệnh kiểm đếm DEBS và bảng ánh xạ lớp mã nguồn (`tab:src-map`) sang Phụ lục C; thân bài chỉ mô tả kết quả và tên lớp chức năng | Lỗi D13 |
| **D14** | Bảng 4.11, Phần B | Độ bám dữ liệu ghi thập phân (`0,873`, `0,869`, `0,879`) khác Phần A (`%`) | Thống nhất sang `%`: `87,3% (57--100%)`, `86,9% (68--100%)`, `87,9% (71--100%)` | Lỗi D14 |
| **D15** | Tóm tắt, Abstract, §5.6, Kết luận (mục 1 & mục 2) | Chưa nêu cận dưới độ trễ 60 s ở tải thấp; gộp chung `67--92%`; chưa tách cấu hình đo và cấu hình tính toán `t3.small` | Bổ sung điều kiện cận dưới độ trễ gom lô (`≈ 82,5 s` so với `48 s` ở 1 nhà) vào Kết luận mục 2; nêu rõ B$'$ và C (`t3.small`) và B (8 Pi 3 vật lý) là cấu hình tính toán từ đơn giá; Tóm tắt/Abstract/Kết luận tách rõ *"67% (cỡ máy chủ đã đo) đến 92% (cấu hình tính toán)"* | Lỗi D15 |
| **D16** | Bảng 5.5 dòng C & §5.6 | Cột chi phí/tháng ghi `$19,7` khiến `$19,7 × 36 + $68 = $777 ≠ $775` | Hiển thị chính xác 2 chữ số thập phân (`$19,65`, `$286,20`, `$79,90`, `$22,10`) và thêm ghi chú làm tròn TCO tới hàng đơn vị USD | Lỗi D16 |
| **D17** | §4.5.1 & §4.5.5 | Chưa giải thích chênh lệch `34,2 s` (trace p50) với `12--20 s` (first-write e2e) và `94` (đo trực tiếp) với `971` cảnh báo (phát lại C1) | Thêm câu giải thích rõ khác biệt mốc đo thời gian ở §4.5.5 và khác biệt số thiết bị/thời lượng ở §4.5.1 | Lỗi D17 |

---

## Phần E — Viết tường minh toàn bài và tinh gọn bố cục

- Tách các câu dài nhiều mệnh đề ở Tóm tắt, Abstract, §1.5 (chuyển 4 quy tắc đọc số từ 1 đoạn dài sang danh sách đánh số 4 mục rõ ràng), §4.4, §4.5.3, §5.3 (áp dụng đúng bản đề xuất tường minh cho độ trễ mốc ghi cuối).
- Ở §4.4 (giải thích `67,8` và `33,9 batch/phút`) và §4.5.3 (MAPE-K v2 & 3 chiến lược phân bố): đảo cấu trúc theo hướng nêu kết luận trước, giải thích cơ chế sau.
- Cải thiện tiêu đề cột và chú thích chi tiết cho Bảng 4.1, 4.2, 4.4, 4.6, 4.8, 4.9, 4.11 và Hình 4.1, 4.2, 4.3, 4.4, 4.5.
- Gộp dòng lặp *"Nguồn số liệu: Số liệu thực nghiệm của tác giả (chi tiết tái lập xem Phụ lục C)."* thành một câu mở đầu chung cho Chương 3--4, chỉ giữ `\src{...}` ở các bảng tổng hợp chính hoặc bảng có ghi chú/mô hình tính toán riêng.
- Khắc phục cảnh báo `Overfull \hbox` ở công thức (2.1) (`16,05 pt` → `0 pt`) và đường dẫn tệp trong §4.3.1 (`39,80 pt` → `0 pt`).

---

## Mục không sửa được / Cần xác nhận thêm

- **Không có mục nào bị bỏ sót.** Tất cả 11 nhận xét (Phần A + B), toàn bộ bảng thuật ngữ (Phần C), 17 lỗi cụ thể (D1--D17, kể cả D9 đã xác minh nguồn trong `BAO_CAO_KB1A_FOG.md` và `BAO_CAO_KB1_TONG_HOP.md`) và các mục viết tường minh (Phần E) đều đã được xử lý và kiểm chứng trên bản PDF cuối cùng.
- **Lưu ý nhỏ về công cụ biên dịch:** Môi trường cục bộ chỉ cài `tectonic` (không có `latexmk`/`xelatex` rời), nên đã biên dịch đủ lượt bằng `tectonic` (tự động chạy lại cho tới khi `.aux`/`.toc`/`.lof`/`.lot` hội tụ hoàn toàn). Khi đưa lên Overleaf, giữ nguyên tệp `DO_AN_TOT_NGHIEP.tex` là biên dịch trực tiếp bằng XeLaTeX hoặc pdfLaTeX.
