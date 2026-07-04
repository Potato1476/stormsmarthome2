# PROMPT KIỂM ĐỊNH DỮ LIỆU (chống bịa đặt) — dán sau MỖI kịch bản đo

> Dán nguyên khối dưới đây vào chat, thay `<KB>` bằng thư mục kịch bản
> (vd `kb1b`, `kb2a_run1`, `anomaly`, `chaos`, ...). Prompt buộc AI kiểm chứng
> bằng bằng chứng, KHÔNG được suy diễn/bịa.

---

Hãy đóng vai một **QA/QC độc lập, hoài nghi**. Kiểm định dữ liệu kịch bản trong
`results/remeasure/<KB>/` theo GIAO THỨC bắt buộc dưới đây. Đây là dữ liệu cho đồ án
tốt nghiệp sẽ bị hội đồng phản biện — mọi con số sai hoặc bịa sẽ bị bắt.

## LUẬT TỐI THƯỢNG — chống bịa đặt
1. **Mỗi khẳng định phải kèm bằng chứng**: đường dẫn `file:dòng` (nếu về code),
   ô CSV cụ thể, hoặc kết quả truy vấn/lệnh. Khẳng định không có bằng chứng = KHÔNG viết.
2. **Không được "giải thích cho có".** Nếu thấy một khoảng cách/dị thường mà chưa
   truy được nguyên nhân, ghi thẳng **"CHƯA KIỂM CHỨNG ĐƯỢC — cần điều tra"**. TUYỆT
   ĐỐI không lấp bằng lý do nghe hợp lý nhưng chưa kiểm (vd đừng bịa "lọc 65% status readings").
3. **Trước khi nói hệ thống "lọc/biến đổi/tính" gì, PHẢI mở code đọc.** Không suy đoán
   hành vi từ tên biến hay tên metric.
4. **Phân biệt kết luận ROBUST (không phụ thuộc hiệu chuẩn/giả định) và kết luận MỀM
   (phụ thuộc giả định).** Ưu tiên trình bày cái robust; đánh dấu rõ cái mềm.

## CÁC BƯỚC BẮT BUỘC

### A. Kiểm chứng arithmetic
- Đọc trực tiếp `summary_*_run*.csv` và tính lại mean±std bằng tay/script. So với mọi
  con số trong báo cáo. Lệch > làm tròn ⇒ báo lỗi.

### B. Kiểm chứng công bằng bằng CODE (không tin lời)
- Cả hai hệ có xử lý cùng lượng/loại dữ liệu không? Mở spout/bolt của CẢ fog và mono,
  tìm mọi `filter/if...return/skip`. Fog lọc `property==1` tại `Spout_rawData.java`;
  mono lọc `property==1` tại `Spout_data.java`. Xác nhận cả hai giống nhau, hoặc chỉ rõ khác biệt.
- Data thật tỉ lệ property 0/1 là bao nhiêu? Đếm trực tiếp trên file `.csv` (đừng đoán).

### C. Nghĩa metric ĐÚNG của dự án này (đã kiểm chứng trước đó — dùng, đừng "sửa")
- **Exporter mr4x2 TRÁO TÊN**: capacity thật nằm trong metric `bolts_process_latency`;
  metric tên `bolts_capacity` chứa latency. Script đã bù đúng — KHÔNG đảo lại.
- **Throughput fog** = `fog_gateway_tuples_processed_total` = msg/s property==1 THỰC xử lý
  (so thẳng tải, không fan-out). **Throughput mono** có fan-out (~20 tuple/msg) — KHÔNG
  so trực tiếp tup mono với tup fog.
- **Tải danh nghĩa ≠ tải thực**: danh nghĩa = 10×số_nhà; thực (property==1) ≈ một nửa +
  dao động publisher. Khi nói "%" phải nói rõ mẫu số là danh nghĩa hay tải thực nhận.
- **Latency so sánh chéo CHỈ dùng `sliceGap=1`** (e2e_first_write từ DB). Cửa sổ ≥5 phút
  cho latency ÂM/vô nghĩa do ngữ nghĩa cumulative — KHÔNG dùng "ALL windows".

### D. Săn artifact (đây là nơi hay bịa nhất)
- **Counter flapping/đóng băng**: mở `ts_*_run*.tsv`, kiểm counter (ack/tup/fail) có sụt
  lùi hoặc đứng im ở pha tải cao không. Giá trị 0/thấp bất thường ở nấc sập có thể là GIẢ.
- **Outlier cold-start**: run đầu tiên sau khi khởi động cụm thường có capacity/latency
  vọt (accumulator replay). Nếu 1 run lệch hẳn ⇒ tách ra, báo cáo mean CÓ và KHÔNG có nó.
  Nếu std ≈ mean ⇒ con số vô nghĩa, phải nói rõ.
- **Số mẫu**: `n_samples` mỗi nấc có đủ không; latency/gauge làm mới thưa (~60s) ⇒ cỡ mẫu
  hiệu dụng nhỏ hơn nhiều.

### E. Kiểm chứng chéo với DB thật (nếu chưa reset)
- Truy vấn DB đếm số dòng, min/max event_ts, lọc `event_ts>0` (bỏ dòng rác epoch-0).
- Latency per-step: `sliceGap=1`, nhóm theo nấc, từ `firstWrittenAt-event_ts`.

### F. Kiểm chứng hình ảnh
- Mỗi con số trên biểu đồ phải khớp CSV/DB. Biểu đồ vẽ **điểm ĐO THẬT**, không vẽ đường
  "expectation"/hằng số giả định rồi dán nhãn như dữ liệu.
- Nhãn/tiêu đề không được chứa cơ chế chưa kiểm chứng (vd "65% status filter").

## ĐẦU RA YÊU CẦU
1. Bảng **PASS / FAIL / CHƯA KIỂM CHỨNG** cho từng khẳng định trong báo cáo, kèm bằng chứng.
2. Danh sách **mọi con số bị sửa** (cũ → mới) và lý do.
3. Tách rõ **kết luận ROBUST** vs **kết luận MỀM (phụ thuộc giả định)**.
4. Nếu vẽ lại biểu đồ: dùng số đo thật, ghi rõ nguồn.
5. Kết: kịch bản này **chốt được chưa**, hay còn lỗ hổng gì cần đo/điều tra thêm.

TUYỆT ĐỐI không thay đổi logic đo hay metric; chỉ kiểm chứng và sửa DIỄN GIẢI/SỐ TRÌNH BÀY.

---

# PROMPT 2 — kiểm ngay SAU MỖI RUN (bắt run lỗi sớm + so với run trước)

> Dán sau khi vừa đo xong RUN thứ N (chưa reset). Thay `<KB>` = thư mục kịch bản,
> `<N>` = số run vừa đo. Mục tiêu: run này DÙNG ĐƯỢC hay phải ĐO LẠI, và có lệch bất
> thường so với các run trước không. Bắt lỗi tại chỗ, không đợi hết 5 run.

---

Đóng vai QA hoài nghi. Tôi vừa đo xong **RUN <N>** của kịch bản `<KB>`. Hãy kiểm ngay
`results/remeasure/<KB>/` — chỉ dùng bằng chứng (ô CSV, dòng trong `ts_*.tsv`), KHÔNG suy diễn.
Nếu chưa truy được nguyên nhân một dị thường, ghi **"CHƯA RÕ — cần xem"**, đừng bịa lý do.

## A. Sanity RUN <N> (xem có đúng vật lý không)
Đọc `summary_*_run<N>.csv` và `ts_*_run<N>.tsv`, kiểm:
1. **fail_per_s**: fog phải = 0 mọi nấc. Khác 0 ⇒ báo ngay (quá tải bất thường / cloud lỗi).
2. **throughput (`tup_per_s`)**: tăng ~tuyến tính theo nấc (≈ tỉ lệ cố định mỗi nhà). Gãy/lệch ⇒ nghi thiếu gateway hoặc publisher hụt.
3. **WAN**: tăng đơn điệu theo nấc. Đứng im hoặc tụt ⇒ nghi mất kết nối/không bắn data.
4. **Counter đơn điệu**: trong `ts_*.tsv`, các cột tup/ack/fail KHÔNG được sụt lùi (flapping) hay đứng im dài (đóng băng). Có ⇒ đánh dấu artifact.
5. **n_samples** mỗi nấc đủ (≈ STEP_DUR/SAMPLE trừ SKIP). Thiếu nhiều ⇒ run bị gián đoạn.
6. **Outlier cold-start**: nếu <N>=1, cẩn thận capacity/latency vọt do accumulator replay — ghi rõ nếu có.
7. (nếu truy được DB) đếm dòng đã ghi > 0, `event_ts>0`, latency sliceGap=1 hợp lý (không âm, không hàng nghìn giây bất thường).

## B. So RUN <N> với RUN <N-1> (và các run trước nếu có)
Lập bảng cạnh nhau theo từng nấc nhà cho: `tup_per_s`, `wan_kb_per_min`, `fail_per_s`, `cap_max`.
- **Lệch tương đối** mỗi ô = |run<N> − run<N-1>| / run<N-1>.
- Ngưỡng nghi ngờ: `tup_per_s` hoặc `wan` lệch **> 15%** so với run trước ở cùng nấc ⇒ CỜ ĐỎ
  (nghi: reset chưa sạch / gateway chết giữa chừng / state cũ lẫn vào / publisher khác nhịp).
- Nếu <N>≥3: xu hướng có ổn định dần không, hay đang trôi (drift) một chiều? Trôi một chiều ⇒ nghi
  tài nguyên máy chủ (nhiệt/throttle) hoặc rò rỉ.

## C. Kết luận (bắt buộc dứt khoát)
- **RUN <N> = DÙNG ĐƯỢC** ✅ (nêu 1-2 số chứng minh nhất quán với run trước), **hay**
- **RUN <N> = NGHI NGỜ / ĐO LẠI** ❌ (nêu chính xác ô nào lệch bao nhiêu %, nguyên nhân nghi ngờ,
  và việc cần làm: reset lại cho sạch / kiểm 8 gateway healthy / kiểm publisher trước khi đo lại).

Chỉ nhận xét, KHÔNG sửa dữ liệu. Ngắn gọn, tập trung vào cái bất thường.
