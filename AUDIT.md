# AUDIT.md — Rà soát ngôn từ toàn văn trước lượt chỉnh sửa hoàn thiện (nhánh `sua-ngon-tu`)

Rà soát trên toàn bộ mã nguồn `DO_AN_TOT_NGHIEP.tex`, `tools/figures/diagrams.py` và `tools/figures/charts.py` (tại commit `7470e06`, 95 trang A4, trang in = trang PDF − 17 đối với phần thân bài). Nhiều mục của A–F đã được xử lý ở lượt trước (`7470e06`); bảng dưới đây liệt kê **toàn bộ các điểm còn tồn đọng và các quy tắc mới cần xử lý bổ sung** theo từng nhóm A–F.

## Nhóm A — Lỗi sai và mâu thuẫn

| Vị trí (tệp:dòng, mục, trang in) | Hiện tại | Đề xuất | Mã |
|---|---|---|---|
| `DO_AN_TOT_NGHIEP.tex:300`, Tóm tắt, tr. ii | `40 hộ gia đình` | `40 nhà` | A4 |
| `DO_AN_TOT_NGHIEP.tex:794`, Bảng 1.3 (§1.6), tr. 14 | `giám sát điện năng 40 hộ gia đình` | `giám sát điện năng 40 nhà` | A4 |
| `tools/figures/diagrams.py:207`, Hình 2.1 (§2.1), tr. 16 | `"40 hộ gia đình"` | `"40 nhà"` | A4 |
| `tools/figures/diagrams.py:229`, Hình 2.2 (§2.1), tr. 16 | `"40 hộ gia đình"` | `"40 nhà"` | A4 |
| `DO_AN_TOT_NGHIEP.tex:1622`, Bảng 4.8 (§4.5.3), tr. 49 | `trên ba kịch bản hạ tầng phát lại` | `trên hai kịch bản sự cố và một kịch bản vận hành bình thường` | A8 |
| `DO_AN_TOT_NGHIEP.tex:556`, Mở đầu §6, tr. 5 | `chi tiết kỹ thuật tầng AIOps, danh mục hình và hướng dẫn tái lập.` | `chi tiết kỹ thuật tầng AIOps, quy trình tái lập thực nghiệm và ánh xạ mã nguồn.` | A9 |
| `DO_AN_TOT_NGHIEP.tex:544`, Mở đầu §5, tr. 4 | `đơn giá thị trường 7/2026` | `đơn giá thị trường tháng 7/2026` | A13 |
| `DO_AN_TOT_NGHIEP.tex:539`, Mở đầu §5, tr. 4 | `11 tình huống sự cố có nhãn` | `11 tình huống có nhãn (9 sự cố và 2 ca xung nhiễu ngắn không phải sự cố)` | A3 |

## Nhóm B — Thuật ngữ đa nghĩa hoặc không nhất quán

| Vị trí (tệp:dòng, mục, trang in) | Hiện tại | Đề xuất | Mã |
|---|---|---|---|
| `DO_AN_TOT_NGHIEP.tex:444`, Danh mục viết tắt, tr. xv | `đường truyền biên--mây` | `đường truyền biên--đám mây` | B-mây |
| `DO_AN_TOT_NGHIEP.tex:476`, Mở đầu §1, tr. 1 | `gửi lên mây` | `gửi lên đám mây` | B-mây |
| `DO_AN_TOT_NGHIEP.tex:791`, Bảng 1.3 (§1.6), tr. 14 | `mất kết nối biên--mây` | `mất kết nối biên--đám mây` | B-mây |
| `DO_AN_TOT_NGHIEP.tex:1047`, §2.4.7, tr. 26 | `do biên và mây đã tách` | `do biên và đám mây đã tách` | B-mây |
| `DO_AN_TOT_NGHIEP.tex:1136`, Bảng 2.3 (§2.7), tr. 31 | `cụm mây 1 bolt` | `cụm đám mây 1 bolt` | B-mây |
| `DO_AN_TOT_NGHIEP.tex:2070`, Kết luận mục 2, tr. 68 | `phân tầng biên--mây` | `phân tầng biên--đám mây` | B-mây |
| `DO_AN_TOT_NGHIEP.tex:2079`, Hướng phát triển 2, tr. 68 | `huấn luyện lại định kỳ tại mây` | `huấn luyện lại định kỳ tại đám mây` | B-mây |
| `DO_AN_TOT_NGHIEP.tex:2134`, Bảng B.1 (Phụ lục B.2), tr. 71 | `giãn nhịp gửi lô lên mây` | `giãn nhịp gửi lô lên đám mây` | B-mây |
| `DO_AN_TOT_NGHIEP.tex:2171–2176`, Bảng C.1 (Phụ lục C), tr. 74 | `Monolithic (mây)`, `Fog (mây)` (4 dòng) | `Monolithic (đám mây)`, `Fog (đám mây)` | B-mây |
| `tools/figures/diagrams.py:372`, Hình 2.6 (§2.5), tr. 28 | `"vết biên → mây → DB,"` | `"vết biên → đám mây → DB,"` | B-mây |
| `DO_AN_TOT_NGHIEP.tex:574–575, 614–615, 1783–1784`, §1.1, §1.2.1, §5.1 | Ngắt dòng giữa `đám` / `mây` khiến `grep` từng dòng thấy `mây` đứng đầu dòng | Giữ `đám~mây` trên cùng dòng để sạch cả hiển thị lẫn `grep` | B-mây |
| `DO_AN_TOT_NGHIEP.tex:742, 1023, 1328, 1380, 1404, 1422, 1486, 1803, 1924, 1926, 1927, 2010` | `KB/phút`, `90 KB đĩa` | `kB/phút`, `90 kB đĩa` (chuẩn SI, tránh trùng với `KB1`/`KB2`) | B-kB |
| `tools/figures/charts.py:88, 267`, Hình 3.2 & Hình 5.2 | `"WAN tới broker (KB/phút)"` | `"WAN tới broker (kB/phút)"` | B-kB |
| `DO_AN_TOT_NGHIEP.tex:740`, Bảng 1.2 (§1.5), tr. 12 | `Mức sử dụng bolt (\code{cap}, capacity)` và `dù \code{cap} chỉ 60--80\%` | `Mức sử dụng bolt (capacity)` và `dù mức sử dụng bolt chỉ 60--80\%` (bỏ `cap` lẻ) | B-cap |
| `DO_AN_TOT_NGHIEP.tex:1364`, Mở đầu Chương 4, tr. 40 | `dùng cửa sổ \code{sliceGap=1}` | `dùng khoảng dữ liệu 1 phút (\code{sliceGap=1})` | B-slice |
| `DO_AN_TOT_NGHIEP.tex:1091, 1541, 1571, 1579, 2121`, §2.5, §4.5.1, Bảng 4.6, Phụ lục B.1 | Dùng lặp lại `(cooldown)` hoặc `cooldown` sau lần định nghĩa đầu ở §2.4.5 | Sau lần định nghĩa đầu ở §2.4.5 chỉ dùng `khoảng nghỉ cảnh báo` (Bảng 4.6 hàng C4: `+ khoảng nghỉ phân cấp (v2)`) | B-cooldown |
| `tools/figures/charts.py:309`, Hình 4.3 (§4.5.1), tr. 47 | `"C4\n+ cooldown\nphân cấp"` | `"C4\n+ khoảng nghỉ\nphân cấp"` | B-cooldown |
| `DO_AN_TOT_NGHIEP.tex:699, 705`, §1.3.3, tr. 10 | Dùng `độ trễ e2e` trước khi viết đầy đủ | Viết `độ trễ đầu--cuối (e2e)` ở lần xuất hiện đầu tiên trong Chương 1 (§1.3.3) | B-e2e |

## Nhóm C — Nhãn tiếng Anh trong hình và bảng

| Vị trí (tệp:dòng, mục, trang in) | Hiện tại | Đề xuất | Mã |
|---|---|---|---|
| `tools/figures/diagrams.py:310–314`, Hình 2.3 (§2.3.2), tr. 19 | `"flush → publish MQTT"`, `"flush → ghi queue.jsonl"`, `"publish lỗi (mất WAN)"`, `"publish thành công"` | `"gửi lô → MQTT"`, `"gửi lô → ghi queue.jsonl"`, `"gửi lỗi (mất WAN)"`, `"gửi thành công"` | C |
| `tools/figures/diagrams.py:328`, Hình 2.4 (§2.3.3), tr. 20 | `"mỗi 60 s flush một lô nén"` | `"mỗi 60 s gửi một lô nén"` | C |
| `tools/figures/diagrams.py:391`, Hình 3.1 (§3.1.1), tr. 32 | `"topic iot-data"` | `"chủ đề iot-data"` | C |
| `tools/figures/charts.py:278`, Hình 5.3 (§5.6), tr. 63 | `"A. Monolithic scale-up, c5.2xlarge"` | `"A. Monolithic mở rộng dọc, c5.2xlarge"` | C |
| `tools/figures/charts.py:366–367`, Hình 4.4 (§4.5.3), tr. 50 | `"Engine v2"`, `"Controller v1"` | `"Bộ điều khiển v2"`, `"Bộ điều khiển v1"` | C |
| `DO_AN_TOT_NGHIEP.tex:1996`, Bảng 5.6 (§5.7), tr. 64 | `18,50 W (8 GW, CPU 12,9\%/GW)` | `18,50 W (8 gateway, CPU 12,9\%/gateway)` | C |
| `DO_AN_TOT_NGHIEP.tex:1806`, Bảng 5.1 (§5.2), tr. 57 | `đoạn truyền GW$\to$broker` | `đoạn truyền gateway $\to$ broker` | C |

## Nhóm D — Từ khẩu ngữ, diễn đạt mơ hồ và bảng thay thế

| Vị trí (tệp:dòng, mục, trang in) | Hiện tại | Đề xuất | Mã |
|---|---|---|---|
| `DO_AN_TOT_NGHIEP.tex:302, 496, 831, 1783, 1948, 2056` | `cỡ máy chủ`, `cỡ máy ảo`, `cỡ máy t3.large`, `cỡ máy đám mây` | `cấu hình máy chủ`, `cấu hình máy ảo` (giữ `cỡ mẫu`, `cỡ lô`) | D-comay |
| `DO_AN_TOT_NGHIEP.tex:495, 1151, 2028` | `Đo đạc` / `đo đạc` (trong thân bài; giữ ở Lời cảm ơn dòng 374) | `Thực hiện các phép đo` / `đo` | D-dodac |
| `DO_AN_TOT_NGHIEP.tex:501`, Mở đầu mục tiêu 3, tr. 3 | `mức chiếm dụng tài nguyên` | `mức sử dụng tài nguyên` | D |
| `DO_AN_TOT_NGHIEP.tex:588–589`, §1.1.2, tr. 6 | `nguồn phát/nguồn nhận`, `0: phát tối đa một lần` | `bên phát/bên nhận`, `0: chuyển phát tối đa một lần (at most once)` | D-qos |
| `DO_AN_TOT_NGHIEP.tex:595`, §1.1.3, tr. 6 | `báo giá trị đo mỗi vài giây` | `ghi nhận và gửi giá trị đo mỗi vài giây` | D |
| `DO_AN_TOT_NGHIEP.tex:603`, §1.1.3, tr. 7 | `\textbf{không} trực tiếp bằng tỷ lệ` | `\textbf{không} đồng nhất với tỷ lệ` | D |
| `DO_AN_TOT_NGHIEP.tex:639`, §1.2.2, tr. 8 | `được áp vào tầng ứng dụng IoT` | `được vận dụng ở tầng ứng dụng IoT` | D |
| `DO_AN_TOT_NGHIEP.tex:713`, §1.3.3, tr. 10 | `khiến hệ càng quá tải nặng hơn` | `làm mức quá tải trầm trọng thêm` | D |
| `DO_AN_TOT_NGHIEP.tex:719`, §1.4, tr. 11 | `Prometheus và Grafana thu thập/hiển thị chỉ số TSDB` | `Prometheus thu thập và lưu chỉ số vào cơ sở dữ liệu chuỗi thời gian (TSDB), hiển thị bằng Grafana` | D |
| `DO_AN_TOT_NGHIEP.tex:750`, §1.5 quy tắc 1, tr. 12 | `Hoán đổi tên chỉ số của exporter: Bộ xuất ... đặt giá trị mức sử dụng bolt thật trong chỉ số bolts_process_latency` | `Exporter đặt nhầm tên chỉ số: Bộ xuất ... lưu giá trị mức sử dụng bolt thật trong chỉ số bolts_process_latency` | D |
| `DO_AN_TOT_NGHIEP.tex:751`, §1.5 quy tắc 2, tr. 12 | `Dao động/đóng băng bộ đếm (stat flapping)` | `Bộ đếm thống kê dao động hoặc ngừng cập nhật (stat flapping)` | D |
| `DO_AN_TOT_NGHIEP.tex:756`, §1.5, tr. 12 | `Trong báo cáo, các số liệu` | `Trong đồ án, các số liệu` | D |
| `DO_AN_TOT_NGHIEP.tex:789–794`, Bảng 1.3 (§1.6), tr. 14 | Cột `Hạn chế` và các ô mô tả | Đổi tiêu đề cột thành `Phạm vi và nội dung chưa đề cập`; mỗi ô bắt đầu bằng `Chưa xét...` hoặc `Chỉ đánh giá...` | D |
| `DO_AN_TOT_NGHIEP.tex:807–808`, §2.1, tr. 15 | `\Cref{fig:arch-mono,fig:arch-fog} đối chiếu hai kiến trúc được xây dựng dưới dạng sơ đồ khối.` | `\Cref{fig:arch-mono,fig:arch-fog} trình bày sơ đồ khối của hai kiến trúc.` | D |
| `DO_AN_TOT_NGHIEP.tex:850`, §2.2.1, tr. 17 | `Thuật ngữ \textit{phân nhánh tuple (fan-out)} trong đồ án chỉ cơ chế phân nhánh` | `Trong đồ án, thuật ngữ \textit{phân nhánh tuple (fan-out)} dùng để chỉ cơ chế phân nhánh` | D |
| `DO_AN_TOT_NGHIEP.tex:935–936`, §2.3.3, tr. 20 | `theo ngữ nghĩa thay thế theo khóa: mỗi lô là bản chụp trạng thái` | `theo nguyên tắc ghi đè theo khóa (REPLACE): lô đến sau thay thế giá trị cũ của cùng khoảng thời gian, vì mỗi lô là bản chụp trạng thái` | D |
| `DO_AN_TOT_NGHIEP.tex:949`, §2.3.3, tr. 20 | `mức sử dụng bolt rất thấp` | `mức sử dụng bolt thấp` | D-rat |
| `DO_AN_TOT_NGHIEP.tex:1269`, §3.2, tr. 36 | `chưa chạm 100\%` | `chưa đạt 100\%` | D |
| `DO_AN_TOT_NGHIEP.tex:1473`, §4.3, tr. 43 | `xả hàng đợi rất nhanh ($\approx$ 5--15 s` | `xả hàng đợi trong $\approx$ 5--15 s` | D-rat |
| `DO_AN_TOT_NGHIEP.tex:1480`, Hình 4.1 (§4.3), tr. 43 | `cùng bám sát đường lý thuyết` | `cùng trùng với đường lý thuyết` | D |
| `DO_AN_TOT_NGHIEP.tex:1486`, §4.3, tr. 43 | `rất nhỏ so với dung lượng thẻ nhớ` | `nhỏ so với dung lượng thẻ nhớ` | D-rat |
| `DO_AN_TOT_NGHIEP.tex:1520, 1525`, Bảng 4.4 & §4.4, tr. 45 | `60 s (tức thì)`; `hoạt động tức thì` | `60 s (ngay sau khi đổi chế độ)`; `phản hồi ngay sau khi đổi chế độ` | D |
| `DO_AN_TOT_NGHIEP.tex:1527`, §4.4, tr. 45 | `đồng thời bật \code{windowScope=COARSE}` | `đồng thời kích hoạt \code{windowScope=COARSE}` | D-tatbat |
| `DO_AN_TOT_NGHIEP.tex:1059, 1137, 2090`, §2.4.10, Bảng 2.3, Hướng phát triển 7 | `tắt trong các phép đo`; `dự báo bật`; `bật TLS` | `vô hiệu hóa trong các phép đo`; `kích hoạt dự báo`; `kích hoạt TLS` | D-tatbat |
| `DO_AN_TOT_NGHIEP.tex:1541`, §4.5.1, tr. 46 | `dao động tự nhiên của nền tải` | `dao động ngẫu nhiên vốn có của tải nền` | D |
| `DO_AN_TOT_NGHIEP.tex:1579, 1594`, §4.5.1–4.5.2, tr. 47–48 | `rất lớn`, `rất nhỏ` (`\sigma` của nền tải) | bỏ `rất`, thay bằng số đã có (`957 cảnh báo sai`, `\sigma \approx 3--4 W`, `2.445 cảnh báo sai`) | D-rat |
| `DO_AN_TOT_NGHIEP.tex:1731`, §4.6, tr. 53 | `các gateway trúng lỗi là` | `các gateway bị tiêm lỗi là` | D |
| `DO_AN_TOT_NGHIEP.tex:1753`, §4.6, tr. 54 | `(giới hạn thiết kế 45 s nếu treo)` | `(giới hạn thiết kế 45 s nếu tiến trình ngừng phản hồi)` | D |
| `DO_AN_TOT_NGHIEP.tex:1908`, §5.4, tr. 60 | `khiến cụm 2 vCPU chạm ngưỡng ở khoảng` | `khiến cụm 2 vCPU đạt ngưỡng ở khoảng` | D |

## Nhóm E — Câu quá dài và chống lặp mô tả phần cứng biên

| Vị trí (tệp:dòng, mục, trang in) | Hiện tại | Đề xuất | Mã |
|---|---|---|---|
| `DO_AN_TOT_NGHIEP.tex:491–494`, Mở đầu mục tiêu 1, tr. 3 | Câu 126 từ lồng mô tả chi tiết Pi 3 và 7 container | Tách thành 2–3 câu ngắn gọn, dẫn sang chi tiết cấu hình tại Mục 2.3.1 | E |
| `DO_AN_TOT_NGHIEP.tex:852–858`, §2.2.1, tr. 17 | Câu 82 từ gộp lý do 4 bolt và phân tích mở rộng ngang | Tách phần mở rộng ngang thành câu độc lập | E |
| `DO_AN_TOT_NGHIEP.tex:881–883`, §2.3.1, tr. 18 | Câu dài gộp mô tả 8-GW, 1-GW, giới hạn Docker và JVM | Định nghĩa chuẩn một lần **cấu hình 8 gateway** và **cấu hình 1 gateway** (tách thành 3 câu rõ ràng) | E |
| `DO_AN_TOT_NGHIEP.tex:516, 635, 719, 753, 1135, 1371, 1413, 1435, 1730–1731, 1948, 1983, 2066, 2077, 2154` | Lặp lại đầy đủ mô tả `1 Pi 3 thật (4 lõi, 1 GB RAM...) + 7 container giả lập (1 vCPU/1 GB RAM)` hơn 8 lần | Rút gọn các chỗ lặp về **cấu hình 8 gateway (\Cref{sec:design-fog})** / **cấu hình 1 gateway (\Cref{sec:design-fog})** (vẫn giữ nguyên con số ở những nơi là số liệu trực tiếp của mục đó) | E |
| `DO_AN_TOT_NGHIEP.tex:1948–1950`, §5.6, tr. 61 | Câu dài gộp đầu tư 1 lần, tiền điện biên và cách tính tháng | Tách riêng câu về tiền điện biên và chi phí hằng tháng từng phương án | E |

## Nhóm F — Kiểm tra bổ sung nhãn bảng cô đọng

| Vị trí (tệp:dòng, mục, trang in) | Hiện tại | Đề xuất | Mã |
|---|---|---|---|
| `DO_AN_TOT_NGHIEP.tex:789–794`, Bảng 1.3 (§1.6), tr. 14 | Ô cột 4 chưa đồng nhất cấu trúc | Viết thống nhất bắt đầu bằng `Chưa xét...` hoặc `Chỉ đánh giá...` | F |
| `DO_AN_TOT_NGHIEP.tex:1825`, Bảng 5.2 (§5.2), tr. 57 | `Xử lý (msg/s)` | `Thông lượng xử lý (msg/s)` (đồng nhất Bảng 5.1) | F |
| `DO_AN_TOT_NGHIEP.tex:1217, 1380, 1422, 1627, 1645, 2133` | Bảng 2.1, 3.2, 3.4, 4.1–4.3, 4.8–4.10, B.1 đã được cập nhật ở commit `7470e06` | Rà soát lại toàn bộ để đảm bảo không sót ô cô đọng | F |

---

## Hai điểm số liệu giữ nguyên cho tác giả tự quyết (không tự sửa)
1. **§4.5.3:** *"giảm khoảng 8 lần số lượt gửi (348 và 324 so với 2.902)"* (`2.902 / 348 ≈ 8,3`, `2.902 / 324 ≈ 9,0`).
2. **§5.4:** *"năng lực lý thuyết của bolt đạt khoảng 20.000 msg/s (gấp ≈ 270 lần)"* (tính từ `248,8 / 1,12% ≈ 22.200 msg/s`).
