# Báo cáo rà soát và chỉnh sửa ngôn từ (nhánh `sua-ngon-tu`)

- **Nhánh làm việc:** `sua-ngon-tu` (tách từ `f5e6315`)
- **Tệp chỉnh sửa:** `DO_AN_TOT_NGHIEP.tex`, `tools/figures/diagrams.py`, `tools/figures/charts.py`, `images/fig/{mapek,aiops,kb2_e2e,trace_breakdown}.pdf`
- **Tệp xuất:** `DO_AN_TOT_NGHIEP.pdf` — **95 trang A4** (giữ nguyên số trang ban đầu 95/95; 0 lỗi tham chiếu `??`; 0 lỗi biên dịch)
- **Kiểm chứng số liệu (`pdftotext -layout`):** Đã chạy so sánh toàn bộ token số giữa PDF trước và sau khi sửa (`diff a.txt b.txt`); mọi số liệu đo, đơn vị, công thức và kết luận định lượng giữ nguyên tuyệt đối. Các chênh lệch nhỏ về tần suất token số chỉ phát sinh từ vị trí số trang/mục lục và việc tường minh hóa chữ theo yêu cầu `RA_SOAT_NGON_TU` (A3: `9 sự cố và 2 ca...`; A9: `phiên 600 s`; A16: `tháng 7/2026`; B8: `xung công suất 720 W`; D10: `mục tiêu 99%`; E2/F1: `30/60/120 phút`; F4: `mức tối thiểu 48 s`).

## Danh mục thay đổi (`vị trí | trước | sau | nhóm`)

vị trí | trước | sau | nhóm
---|---|---|---
Lời cam đoan (tr. v) | Tôi xin cam đoan / tôi | Em xin cam đoan / em | A1
Bìa, Phụ bìa, Lời cảm ơn | Cán bộ hướng dẫn; Cán bộ đồng hướng dẫn; hai thầy hướng dẫn | Giảng viên hướng dẫn; Giảng viên đồng hướng dẫn; hai giảng viên hướng dẫn | A2
§4.5.6, Bảng 4.11, §4.7, Kết luận | 11 sự cố có nhãn…; chẩn đoán đúng 11/11 sự cố; mỗi ca | 11 tình huống (9 sự cố và 2 ca xung nhiễu ngắn không phải sự cố); chẩn đoán đúng 11/11 tình huống; mỗi tình huống | A3
Bảng 4.7 | ĐCX \| Độ TH \| F1 \| Đứng GT \| Trôi \| Mất TH | Chính xác \| Thu hồi \| F1 \| Đứng giá trị (stuck) \| Trôi (drift) \| Mất tín hiệu (dropout) | A4
Danh mục từ viết tắt; Bảng 4.5 | Mục FPR = False Positive Rate; cột FPR (cảnh báo/phút) | Xóa mục FPR khỏi danh mục viết tắt; đổi nhãn thành Số cảnh báo sai mỗi phút | A5
§2.4.5; Phụ lục B.1 | ngưỡng sàn phương sai $\sigma_{\min} = 1$ W; thiết bị có phương sai $\sigma$ | độ lệch chuẩn tối thiểu $\sigma_{\min} = 1$ W; thiết bị có độ lệch chuẩn $\sigma$ | A6
§4.5.3 | Trên cả hai kịch bản sự cố… (Bảng 4.8) | Trên hai kịch bản sự cố và một kịch bản vận hành bình thường (Bảng 4.8) | A7
§3.2 | Kết luận nghẽn dựa trên hai bằng chứng đo trực tiếp… / Bốn đường bằng chứng… | bốn chỉ báo, trong đó hai chỉ báo đo trực tiếp là `fail_per_s` và độ trễ e2e (hai chỉ báo còn lại là thông lượng quy đổi và độ trễ xếp hàng spout→ack) | A8
§4.6 | $\approx 1{,}5\%$ lưu lượng phân đoạn | $\approx 1{,}5\%$ lưu lượng của 5 nhà đó trong phiên 600 s | A9
§1.1.3, §2.4.6, §5.5, Kết luận | mỗi hộ / từng hộ / 40 hộ (trùng nghĩa với household ở §2.6) | Quy ước ở §1.1.3 (nhà = house đơn vị tải; hộ = household cấp gộp con); đổi hộ→nhà ở §2.4.6, §5.5 và Kết luận mục 6 & Phạm vi ý 2; giữ hộ ở §2.6 và web | A10
§5.2, Bảng 5.1, Hình 5.1, §5.3, §5.4 | ba hệ; hai hệ (khi đối chiếu kiến trúc) | ba cấu hình; hai kiến trúc | A11
§3.1.1, Phụ lục C | trong `\Cref{ch:...}` (sinh chữ "Các Chương") | trong `\cref{ch:...}` (sinh chữ "các Chương") | A12
§4.1 | Các kết quả sau đo trực tiếp | Các kết quả sau đây được đo trực tiếp | A13
Phụ lục C (tiêu đề) | Tái lập thí nghiệm và danh mục hình ảnh | Tái lập thực nghiệm và ánh xạ mã nguồn | A14
Tóm tắt | máy chủ hai nhân | máy chủ 2 vCPU | A15
§4.5, §5.5, §5.6, Bảng 5.5 | `$286,2`, `$544`…; `50.000 đ/GB`, `399.000 đ`, `9.000 đ`; `phiên 2026-07`, `đơn giá 7/2026` | Thống nhất `x USD` (và đơn vị USD ở tiêu đề Bảng 5.5); `đồng` trong văn bản; `tháng 7/2026` | A16
§4.5.6 | tỉ lệ | tỷ lệ | A17
Bảng 1.2, 3.2, 5.4, 5.5, 5.6 | Mono xử lý; Mono scale-up; Mono: | Monolithic xử lý; Monolithic mở rộng dọc; Monolithic: | A18
Toàn văn (§1.5, §3.1.2, §4.1, §4.4, §4.5.1, Kết luận) | cửa sổ 1 phút / cửa sổ ổn định 270 s / cửa sổ trượt 2 phút / cửa sổ cooldown 60 s | khoảng dữ liệu 1 phút (`sliceGap=1`) / đoạn đo ổn định 270 s / cửa sổ tính tốc độ 2 phút / khoảng nghỉ cảnh báo 60 s / vùng đánh giá | B1
§2.4.5, §3.2, §4.1, §4.3, §4.5.1, §5.3, Phụ lục B.1 | thời gian chờ (cooldown / timeout / chốt cửa sổ / backoff) | khoảng nghỉ cảnh báo (cooldown) / thời hạn xử lý (timeout) 120 s / thời gian chờ đóng khoảng thời gian / thời gian chờ lùi dần (backoff) | B2
§3.2, §4.3.1, §4.4, §4.5.1, §5.4 | độ trễ nền 48 s; mức nền DB; cấu hình nền v1; pha nền | độ trễ tối thiểu khi chưa quá tải (48 s); mức tham chiếu; cấu hình gốc v1; pha bình thường | B3
§2.4.5, Phụ lục B.1 | ngưỡng sàn phương sai $\sigma_{\min}$ | độ lệch chuẩn tối thiểu $\sigma_{\min}$ (giữ "ngưỡng sàn công suất 150 W") | B4
Toàn văn (§2.4.2, Bảng 4.3, 4.4, 4.9, §5.8, Kết luận, Phụ lục B.4) | batch (27 chỗ rải rác) | lô (chỉ giữ `lô (batch)` một lần khi định nghĩa tại Bảng 1.2) | B5
Tóm tắt, Bảng 2.1, §4.3.1, §4.7, §5.8, Kết luận | kiểm chứng/kiểm tra đầu--cuối tới cơ sở dữ liệu | kiểm chứng toàn vẹn dữ liệu từ biên tới cơ sở dữ liệu | B6
Tóm tắt, §1.5, §4.5.2, §4.5.5, §4.5.6, §5.1 | đo đối chứng / so sánh đối chứng / đối chứng âm | đo so sánh / so sánh A/B (bật và tắt truy vết) / ca âm tính | B7
§4.5.1, §4.5.2, Bảng 4.5, 4.6 | xung đột biến công suất 720 W / xung bất thường | xung công suất 720 W được tiêm / lỗi được tiêm | B8
§3.2, §3.3, §3.4 | capacity (sau lần định nghĩa) | mức sử dụng bolt | B9
Bảng 3.1, §3.3, §4.3, Kết luận | Số lượt đo / lượt đo | Số lượt chạy / lượt chạy | B10
§4.5.3, Bảng 4.8, Kết luận, Phụ lục B.2 | không nâng mức sai; bỏ phiếu CRITICAL; hành động sớm hơn 120 s | không chuyển chế độ nhầm; đề xuất chuyển sang CRITICAL; chuyển sang CRITICAL sớm hơn 120 s | B11
§1.5, §5.5 | tầng tải tin (payload) MQTT | phần dữ liệu (payload) của bản tin MQTT | B12
Danh mục từ viết tắt | Chưa định nghĩa KB1, KB2 | Bổ sung mục `KB1, KB2 \| Kịch bản 1, Kịch bản 2 \| Kịch bản mở rộng và mất WAN trên hệ Fog` | B13
Tóm tắt, §2.5 | tác tử ngôn ngữ lớn | tác tử (agent) dùng mô hình ngôn ngữ lớn (LLM) ở lần đầu, về sau tác tử LLM | B14
Hình 2.5 (`tools/figures/diagrams.py`) | poll Prometheus 15 s (fail rate, capacity); leo 2 nhịp, hạ 8 nhịp; phát mode (retained); nhịp flush | truy vấn Prometheus 15 s (lỗi, mức sử dụng bolt); nâng 2 nhịp, hạ 8 nhịp; phát chế độ (retained) lên chủ đề fog-control; Spout_trigger: nhịp gửi lô | C1
Hình 2.6 (`tools/figures/diagrams.py`) | độ trễ flush; hysteresis 2/8 nhịp; mode và 4 tham số; giãn flush ×1, ×2, ×4; Agent chẩn đoán | độ trễ gửi lô; trạng thái có trễ 2/8 nhịp; chế độ và 4 tham số; giãn nhịp gửi lô ×1, ×2, ×4; Tác tử chẩn đoán (LLM) | C2
Hình 4.2 (`tools/figures/charts.py`) | spout chưa tự đăng ký lại topic / spout tự đăng ký lại topic | spout chưa tự đăng ký lại chủ đề / spout tự đăng ký lại chủ đề | C3
Hình 4.5 (`tools/figures/charts.py`) | Gateway nén và publish; Chờ nhịp ghi DB; Ghi DB | Gateway nén và gửi lô; Chờ nhịp ghi cơ sở dữ liệu; Ghi cơ sở dữ liệu | C4
Bảng 2.1 | Bolt_cloudMerge (mây: việc theo lô); câu cô đọng ở hàng 2, 6, 7, 9, 10 | Bỏ ngoặc khó hiểu; diễn đạt đầy đủ bằng tiếng Việt (cùng F1--F3) | C5
Bảng 2.3 | LocalCluster tại GW | LocalCluster tại gateway | C6
Bảng 4.4 | tự đảo ngược; trở lại mức nền | tự trở về trạng thái ban đầu; trở về mức ban đầu | C7
Bảng 4.11 | `(none)`, `(rag)`, `(rag_causal)` | LLM đơn thuần (`none`), + Truy xuất ca tương tự, RAG (`rag`), + RAG và thứ tự khởi phát (`rag_causal`) | C8
Bảng 5.1 | `($\div$4,99)`; `(nhanh hơn 8,4$\times$)`; `(split bolt)` | `(giảm 4,99 lần)`; `(nhanh hơn 8,4 lần)`; `(bolt split)` | C9
Bảng 5.5 | TCO 12 th; TCO 36 th | TCO 12 tháng; TCO 36 tháng | C10
Tiền tố listings; Phụ lục A | Listing A.1; exporter mr4x2 v1.2.2 hoán đổi tên chỉ số capacity | `\renewcommand{\lstlistingname}{Mã}` → Mã A.1; exporter mr4x2 v1.2.2 đặt tên chỉ số capacity không đúng với ý nghĩa | C11
Tiền tố & tiêu đề §2.4.2, §2.4.10, §5.4 | Ngắt dòng giữa từ tiếng Anh (`topol-/ogy`, `Opti-/mizer`, `Mono-/lithic`) | Bổ sung `\hyphenation{topology Optimizer Monolithic Prometheus OpenTelemetry LocalCluster}` và `\mbox{}` trong tiêu đề | C12
Tóm tắt, §2.4.1, §4.1, §4.5.5, §4.7, §5.8, Kết luận | xử lý trọn / đo trọn vẹn | xử lý toàn bộ / xử lý đủ / đo toàn bộ | D1
§2.5, §4.5.1, §4.5.2, Phụ lục B.4 | chấm ở mức sự kiện (±60 s); chấm điểm qua 4 lớp | đánh giá theo sự kiện (cảnh báo trong ±60 s quanh lỗi được tính là phát hiện đúng); tính điểm bất thường qua 4 lớp | D2
§4.5.1 | cảnh báo sai tràn ngập; giữ thiết bị trong trạng thái cooldown… | số cảnh báo sai rất lớn; thiết bị không còn bị giữ trong khoảng nghỉ cảnh báo… | D3
§4.5.1 | đóng vai trò lưới an toàn | đóng vai trò lớp bảo vệ dự phòng | D4
§4.5.2 | độ thu hồi 81% nhờ 2.445 cảnh báo sai trúng ngẫu nhiên | độ thu hồi 81% chỉ nhờ số cảnh báo rất lớn (2.445 cảnh báo sai) nên ngẫu nhiên trùng với khoảng ±60 s quanh lỗi | D5
§4.5.2 | chi phí gấp ≈ 170 lần | thời gian xử lý mỗi mẫu gấp ≈ 170 lần | D6
§4.5.2 | đóng vai trò đối chứng kỹ thuật cho mô-đun mở rộng | cho thấy bộ phát hiện nhẹ tại biên đạt độ chính xác cao hơn mô hình học máy tổng quát trên cùng bộ đánh giá | D7
§2.5, §4.5.3 | bắt trôi chậm | phát hiện trôi chậm | D8
§4.5.3 | độ trễ gửi lô mới ≈ 1,1 s | khi độ trễ gửi lô mới tăng lên ≈ 1,1 s | D9
§4.5.4 | freshness… kích hoạt sau 720 giây do ngân sách lỗi lớn | do ngân sách lỗi của mục tiêu 99% lớn nên cần thời gian dài mới bị tiêu thụ hết | D10
§4.5.5 | Đo đối chứng A/B; công cụ quan sát mở rộng | So sánh A/B (bật và tắt truy vết); công cụ hỗ trợ khả năng quan sát (observability) mở rộng | D11
§4.5.6 | 11 sự cố có nhãn chuẩn sinh từ…; khối khởi phát; đối chứng âm xung nhiễu ngắn | nhãn chuẩn được sinh tự động từ ba mô-đun…; thành phần thứ tự khởi phát; ca âm tính là xung nhiễu ngắn không phải sự cố | D12
§4.6 (tiêu đề) | Kỹ thuật tiêm lỗi (Chaos engineering) tại biên | Thực nghiệm tiêm lỗi (Chaos engineering) tại biên | D13
§4.6 | ưu thế trực tiếp của việc phân mảnh tải | lợi ích trực tiếp của việc chia tải cho 8 gateway | D14
§4.2, §5.6 | dư địa CPU/RAM gấp 8; dư địa tài nguyên gấp 8 lần | dư tài nguyên CPU/RAM gấp 8 lần; dư tài nguyên gấp 8 lần | D15
§4.7, Kết luận mục 4 | sự cố trôi chậm trước 45 phút | phát hiện sự cố trôi chậm sớm hơn ngưỡng nguy hiểm 45 phút | D16
§3.3, §4.5.5, §5.4, §5.7 | Tỷ lệ % thiếu mẫu số (WAN < 2%, CPU/WAN/RAM truy vết, CPU 12,9%) | Bổ sung mẫu số rõ: so với mức trung bình giữa ba lượt chạy; so với lượt không bật truy vết; so với tổng CPU khả dụng mỗi gateway | D17
§2.6, Kết luận mục 5 | trợ lý hỏi đáp chỉ đọc khóa theo phiên đăng nhập…; khóa phạm vi dữ liệu | trợ lý hỏi đáp chỉ đọc và chỉ truy cập dữ liệu của hộ đang đăng nhập | D18
Hướng phát triển 2, 3, 5 | đẩy hệ số xuống gateway; khởi động lại cuốn chiếu không gián đoạn; Bền vững hóa trạng thái | gửi hệ số mô hình xuống gateway; cập nhật lần lượt từng gateway theo cơ chế rolling update mà không gián đoạn dịch vụ; Lưu bền trạng thái tại biên | D19
§1.2.2, §1.5, §5.5, Kết luận mục 6 | đường lên | đường truyền lên (uplink) | D20
§5.7 | có thể giảm thấp hơn Monolithic khi kết hợp điện mặt trời mái nhà | lượng phát thải của Fog có thể thấp hơn Monolithic nếu gateway dùng điện mặt trời mái nhà | D21
§2.4.2 | Câu dài ≈ 85 từ về bản chụp trạng thái và REPLACE | Tách thành 4 câu rõ ràng theo đúng bản viết lại mẫu E1 | E1
§2.5 (gạch 2) | Câu dài ≈ 75 từ, 3 cấp ngoặc về hợp đồng 4 tham số | Viết lại tường minh theo đúng bản viết lại mẫu E2 | E2
§2.5 (gạch 3) | Câu dài, thiếu chủ ngữ về MAPE-K v2, SLO và OpenTelemetry | Tách thành 3 câu theo đúng bản viết lại mẫu E3 | E3
§2.6 | Câu dài ≈ 100 từ gộp ngữ nghĩa `sumValue`/`count` và công thức | Tách thành 3 câu: bảng thiết bị, bảng hộ/nhà và công thức (2.2) | E4
§3.1.2 | Câu mở đầu dài ≈ 90 từ kèm mô tả đường bao cực đại | Tách câu giới thiệu kịch bản riêng với mô tả thuật toán đường bao cực đại | E5
§3.2 | Đoạn mở đầu lồng 3 lớp ngoặc về hiệu chuẩn | Tách phần giải thích thang danh nghĩa hiệu chuẩn thành câu riêng | E6
§4.3.1 | Đoạn dài gộp phát hiện lỗi, sửa lỗi và kết quả kiểm chứng | Tách rõ thành ba phần: *Phát hiện lỗi*, *Sửa lỗi*, *Kiểm chứng sau sửa lỗi* | E7
§4.5.1 | Đoạn cuối dài ≈ 100 từ, ngoặc lồng về ngưỡng sàn 150 W | Viết lại thành 4 câu theo đúng bản viết lại mẫu E8 | E8
§4.5.6 | Ý về kiểm định Granger bị nhét trong ngoặc đơn dài | Tách câu riêng theo đúng bản viết lại mẫu E9 | E9
§5.4 | Câu mở đầu dài ≈ 100 từ về điểm neo hiệu chuẩn | Tách thành 3 câu theo đúng bản viết lại mẫu E10 | E10
Bảng 2.1 (hàng 2, 6, 9) | Các ô cô đọng kiểu gạch đầu dòng bị nén | Viết thành câu hoàn chỉnh, rõ nghĩa theo F1--F3 | F1--F3
Bảng 3.2 | Tải đầu vào; `(×3,5)`; `(×16)` | Tải danh nghĩa; `(gấp 3,5 lần mức tối thiểu 48 s)`; `(gấp 16 lần)` | F4
Bảng 3.4 | Đóng băng / dao động bộ đếm thống kê; mất ổn định kéo dài | Số lần bộ đếm thống kê ngừng cập nhật hoặc dao động; tầng thống kê của Storm mất ổn định trong thời gian dài | F5
Bảng 4.1, 4.2 | Lỗi /s | Tuple lỗi/s | F6
Bảng 4.3 | Tuple xử lý | Số tuple xử lý (cả lượt chạy) | F7
Bảng 4.8 | không / không / 0 sự cố; 0 lần nâng mức sai | Không phát hiện / Không phát hiện / 0 sự cố; 0 lần chuyển chế độ nhầm | F8
Bảng 4.9 | Hàng cuối `không \| không \| không \| 0 \| ≤ 360 s` | Ghi rõ bằng chữ từng cột (Không phát hiện sự cố / Không chuyển / Không có lượt gửi trong sự cố / Đồng bộ đủ trong ≤ 360 s) | F9
Bảng 4.10 | `OfflineQueueGrowing (cũ)`; `SLOFastBurn delivery` | `OfflineQueueGrowing (luật cũ)`; `SLOFastBurn – mục tiêu delivery` | F10
Bảng B.1 | đổi CPU biên lấy byte WAN; khi nào xả hàng đợi vào WAN | đánh đổi CPU tại biên để giảm số byte truyền trên WAN; thời điểm cho phép xả hàng đợi lên WAN | F11

---

## Các mục cần tác giả tự quyết (giữ nguyên, chưa tự sửa theo yêu cầu)

1. **§4.5.3:** Cụm *"giảm khoảng 8 lần số lượt gửi (348 và 324 so với 2.902)"* — thực tế `2.902 / 348 ≈ 8,3` và `2.902 / 324 ≈ 9,0`; tác giả cân nhắc đổi thành *"khoảng 8--9 lần"*.
2. **§5.4:** Cụm *"năng lực lý thuyết của bolt đạt khoảng 20.000 msg/s (gấp ≈ 270 lần)"* — tính từ `248,8 / 1,12% ≈ 22.200 msg/s` và hệ số góc `0,00445%/msg/s` (`≈ 22.500`); nếu giữ `20.000` nên thêm chữ *"làm tròn xuống"*.
3. **§5.7 (D22):** Bổ sung trích dẫn tài liệu tham khảo `[n]` chính thức cho hai hệ số phát thải lưới điện (`0,72 kgCO2/kWh` của Bộ TN&MT và `0,41 kgCO2/kWh` của EMA Singapore).

---

## Lượt hoàn thiện bổ sung theo `AUDIT.md` (commit từng nhóm A → F)

vị trí | trước | sau | mã
---|---|---|---
Tóm tắt (L300); Bảng 1.3 (L794); Hình 2.1 & 2.2 (`diagrams.py:207,229`) | 40 hộ gia đình | 40 nhà | A4
Mở đầu §5 (L539) | 11 tình huống sự cố có nhãn | 11 tình huống có nhãn (9 sự cố và 2 ca xung nhiễu ngắn không phải sự cố) | A3
Mở đầu §5 (L544) | đơn giá thị trường 7/2026 | đơn giá thị trường tháng 7/2026 | A13
Mở đầu §6 (L556) | chi tiết kỹ thuật tầng AIOps, danh mục hình và hướng dẫn tái lập | chi tiết kỹ thuật tầng AIOps, quy trình tái lập thực nghiệm và ánh xạ mã nguồn | A9
Bảng 4.8 (L1622) | trên ba kịch bản hạ tầng phát lại | trên hai kịch bản sự cố và một kịch bản vận hành bình thường | A8
Toàn văn (16 vị trí: Danh mục viết tắt, Mở đầu, Bảng 1.3, §2.4.7, Bảng 2.3, Kết luận, Hướng phát triển 2, Bảng B.1, Bảng C.1, Hình 2.6) | mây (đứng một mình: biên--mây, lên mây, cụm mây, tại mây, (mây)) | đám mây (0 kết quả `(?<!đám )\bmây\b`) | B
Toàn văn (12 vị trí trong `.tex` + Hình 3.2 & 5.2 trong `charts.py`) | KB/phút; 90 KB đĩa | kB/phút; 90 kB đĩa | B
Bảng 1.2 (L740) | Mức sử dụng bolt (`cap`, capacity); dù `cap` chỉ 60--80% | Mức sử dụng bolt (capacity); dù mức sử dụng bolt chỉ 60--80% | B
§1.3.3 (L698) | độ trễ e2e (lần đầu Chương 1) | độ trễ đầu--cuối (e2e) | B
Mở đầu Chương 4 (L1364) | dùng cửa sổ `sliceGap=1` | dùng khoảng dữ liệu 1 phút (`sliceGap=1`) | B
§2.5, §4.5.1, Bảng 4.6, Hình 4.3 (`charts.py:309`), Phụ lục B.1 | lặp lại `cooldown` sau lần định nghĩa đầu ở §2.4.5 | chỉ dùng `khoảng nghỉ cảnh báo` (`+ khoảng nghỉ phân cấp`) | B
Hình 2.3, 2.4, 3.1 (`diagrams.py:310–314,328,391`) | flush → publish MQTT; publish lỗi/thành công; topic iot-data | gửi lô → MQTT; gửi lỗi/thành công; chủ đề iot-data | C
Hình 4.4 & 5.3 (`charts.py:278,366–367`) | Engine v2 / Controller v1; A. Monolithic scale-up | Bộ điều khiển v2 / Bộ điều khiển v1; A. Monolithic mở rộng dọc | C
Bảng 5.1 (L1805) & Bảng 5.6 (L1995) | đoạn truyền GW→broker; 8 GW, CPU 12,9%/GW | đoạn truyền gateway → broker; 8 gateway, CPU 12,9%/gateway | C
Tóm tắt, Mở đầu, §2.1, §5.1, §5.6, Kết luận (6 chỗ) | cỡ máy chủ / cỡ máy ảo / cỡ máy | cấu hình máy chủ / cấu hình máy ảo | D
Mở đầu, §3.1, Kết luận (3 chỗ thân bài; giữ Lời cảm ơn) | đo đạc | đo / thực hiện các phép đo | D
Mở đầu mục tiêu 3 (L501) | mức chiếm dụng tài nguyên | mức sử dụng tài nguyên | D
§1.1.2 (L587–589) | nguồn phát/nguồn nhận; phát tối đa một lần | bên phát/bên nhận; chuyển phát tối đa một lần (at most once) | D
§1.1.3 (L595, L603) | báo giá trị đo; không trực tiếp bằng | ghi nhận và gửi giá trị đo; không đồng nhất với | D
Bảng 1.1 (L626), §2.3.3 (L947), §4.3 (L1471, L1484), §4.5.1–4.5.2 (L1577, L1592) | rất hạn chế / rất thấp / rất nhanh / rất nhỏ / rất lớn | bỏ từ "rất", thay bằng số đo hoặc tính từ chuẩn (`\sigma \approx 3--4 W`, `957 FP`, `2.445 cảnh báo sai`) | D
§1.2.2 (L638), §1.3.3 (L712), §1.4 (L718) | được áp vào; khiến hệ càng quá tải nặng hơn; thu thập/hiển thị chỉ số TSDB | được vận dụng ở; làm mức quá tải trầm trọng thêm; thu thập và lưu chỉ số vào cơ sở dữ liệu chuỗi thời gian (TSDB), hiển thị bằng Grafana | D
§1.5 (L749–755) | Hoán đổi tên chỉ số; Dao động/đóng băng bộ đếm; Trong báo cáo | Exporter đặt nhầm tên chỉ số; Bộ đếm thống kê dao động hoặc ngừng cập nhật; Trong đồ án | D
Bảng 1.3 (L788–794) | cột "Hạn chế" | cột "Phạm vi và nội dung chưa đề cập" (ô bắt đầu bằng "Chưa xét..." / "Chỉ đánh giá...") | D
§2.1 (L806), §2.2.1 (L848), §2.3.3 (L933) | đối chiếu hai kiến trúc được xây dựng dưới dạng sơ đồ khối; chỉ cơ chế phân nhánh; ngữ nghĩa thay thế theo khóa | trình bày sơ đồ khối của hai kiến trúc; dùng để chỉ cơ chế phân nhánh; nguyên tắc ghi đè theo khóa (REPLACE): lô đến sau thay thế giá trị cũ của cùng khoảng thời gian | D
§2.4.10, Bảng 2.3, §4.4, Hướng phát triển 7 (4 chỗ) | tắt / bật (cấu hình) | vô hiệu hóa / kích hoạt | D
§3.2 (L1267), Bảng 4.8 (L1624), §4.5.3 (L1633), §5.4 (L1906), Phụ lục B.2 (L2121) | chạm ngưỡng / chưa chạm 100% | đạt ngưỡng / chưa đạt 100% | D
Hình 4.1 (L1478), Bảng 4.4 & §4.4 (L1518–1525), §4.5.1 (L1539), §4.6 (L1729, L1751) | bám sát; tức thì; dao động tự nhiên của nền tải; trúng lỗi; nếu treo | trùng với; ngay sau khi đổi chế độ; dao động ngẫu nhiên vốn có của tải nền; bị tiêm lỗi; nếu tiến trình ngừng phản hồi | D
Mở đầu, §1.2.1, §2.2.1, §2.3.1 (`\label{sec:fog-gw}`), §4.1–4.2, §4.6, §5.6–5.7, Kết luận | Tách câu dài (>60 từ) và gom mô tả lặp lại 8 lần về 1 Pi 3 thật + 7 container giả lập | Định nghĩa chuẩn một lần "cấu hình 8 gateway" và "cấu hình 1 gateway" tại §2.3.1, các mục khác dẫn chéo `\Cref{sec:fog-gw}` | E
Bảng 4.10 (L1671), Bảng 5.1 (L1793), Bảng 5.2 (L1819–1821), Bảng 5.4 (L1892) | Tắt sau khi WAN phục hồi; Chỉ số @ 40/20 nhà; Xử lý (msg/s); Lỗi/s | Ngừng cảnh báo sau khi WAN phục hồi; Chỉ số tại 40/20 nhà; Thông lượng xử lý (msg/s); Tuple lỗi/s | F

## Những chỗ chưa chắc chắn (để tác giả xem xét thêm)

1. **Từ `"cỡ mẫu"` (§3.1.2, Kết luận mục 2) và `"cỡ lô"` (§4.3):** Đã giữ nguyên theo quy ước nhóm D (chỉ đổi `"cỡ máy"` → `"cấu hình máy ảo/máy chủ"`).
2. **Nhãn viết tắt `"8-GW"` / `"1-GW"` ở tiêu đề cột Bảng 5.1, 5.2, 5.5 và Hình 3.1 (`deploy_tiers`):** `GW` đã được định nghĩa trong Danh mục từ viết tắt; đã đổi toàn bộ `GW` đứng lẻ trong ô nội dung (Bảng 5.1, 5.6) sang `gateway`, còn giữ `Fog 8-GW`/`Fog 1-GW` ở tiêu đề cột hẹp để không tăng số dòng/số trang.
3. **Cụm `"mỗi hộ gia đình"` ở Mở đầu §1 (dòng 465):** Ngữ cảnh nói chung về thị trường IoT dân dụng toàn cầu (`\cite{iotanalytics}`), không phải đơn vị tải 40 nhà của thực nghiệm DEBS, nên tạm giữ nguyên.
4. **Cụm `"đo đạc"` ở Lời cảm ơn (dòng 374):** Đã giữ nguyên đúng theo chỉ dẫn nhóm D.
5. **Từ `"tắt/bật"` trong ngữ cảnh `"bật và tắt truy vết"` (§4.5.5, Phụ lục B.4):** Mang nghĩa bật/tắt cờ `OTEL_ENABLED` trong phép so sánh A/B nên tạm giữ để dễ đọc; nếu muốn tuyệt đối hóa có thể đổi thành *"kích hoạt và vô hiệu hóa truy vết"*.
6. **D22 (§5.7):** Hệ số phát thải `0,72 kgCO2/kWh` (Bộ TN&MT) và `0,41 kgCO2/kWh` (EMA Singapore) hiện chưa có mục `\bibitem` chính thức — đề nghị tác giả bổ sung nguồn truy cập.
