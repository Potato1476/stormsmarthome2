# PROMPT TẠO ĐỒ ÁN HOÀN CHỈNH (Overleaf/LaTeX) — dán vào AI kèm quyền đọc 2 repo

> Điều kiện: AI phải đọc được 2 thư mục `~/stormsmarthome` (Monolithic) và
> `~/stormsmarthome2` (Fog). Nếu không, hãy cung cấp các file `BAO_CAO_*.md` liệt kê ở §2.

---

Bạn là một kỹ sư nghiên cứu + tác giả học thuật. Hãy viết **toàn bộ mã nguồn LaTeX** cho một
**đồ án tốt nghiệp đại học hoàn chỉnh, 60–80 trang, tiếng Việt**, biên dịch được ngay trên Overleaf,
đề tài:

> **"Xây dựng và đánh giá hiệu năng hệ thống Fog Computing cho IoT Nhà Thông Minh: So sánh kiến
> trúc Monolithic và Fog trên nền tảng Apache Storm"**

Đây là báo cáo sẽ bị hội đồng phản biện. **Mọi số liệu phải TRUY XUẤT từ dữ liệu thật trong 2 repo,
không được bịa.** Ưu tiên trung thực hơn "đẹp".

## 0. NGUYÊN TẮC TỐI THƯỢNG (chống bịa — đọc kỹ trước khi viết)

1. **Nguồn số liệu DUY NHẤT & ĐÃ KIỂM ĐỊNH** = các file `BAO_CAO_*.md` (§2). Chúng đã được kiểm định
   độc lập và SỬA các lỗi của bản nháp AI cũ. **KHÔNG** lấy số từ `report.html` hay bất kỳ bản tóm tắt
   nào mâu thuẫn với các `BAO_CAO_*.md`. Nếu CSV thô mâu thuẫn với `BAO_CAO_*.md`, tin `BAO_CAO_*.md`.
2. **Mỗi số liệu trích phải kèm nguồn** (tên file báo cáo). Không có nguồn = không viết.
3. **KHÔNG "làm tròn cho đẹp" theo hướng có lợi.** Nếu một kết quả yếu/không như kỳ vọng, trình bày
   trung thực kèm phân tích (xem §5 — các kết quả phải trình bày trung thực).
4. **Tải so sánh là `property==1` (~250 msg/s ở 40 nhà), KHÔNG phải 400 msg/s danh nghĩa.** Cả 2 hệ
   đều lọc `property==1` tại spout (fog `Spout_rawData.java`, mono `Spout_data.java`; dữ liệu thật 50/50).
5. **Độ trễ e2e CHỈ dùng cửa sổ `sliceGap=1`** (cửa sổ ≥5' cho giá trị âm/vô nghĩa do ngữ nghĩa cumulative).
6. **Throughput mono là ước lượng hiệu chỉnh cùng gốc với fog** (mono ở 10 nhà = 64.6 msg/s = fog, rồi
   bão hoà ở 20 nhà). Bằng chứng mono nghẽn là `fail_per_s` + latency (đo trực tiếp), KHÔNG phải con số
   throughput tuyệt đối.

## 1. HAI KIẾN TRÚC (bối cảnh)

- **Monolithic** (`~/stormsmarthome`, EC2 cloud 2 vCPU/8GB): toàn bộ pipeline (8 cửa sổ
  `{1,5,10,15,20,30,60,120}` + forecast) chạy tập trung trên cloud. Mỗi message thô bị **materialize
  fan-out** thành ~37.5 tuple qua 32 bolt (split/avg/sum/forecast ×8) tranh 2 vCPU + ghi MySQL đồng bộ.
- **Fog** (`~/stormsmarthome2`, 8 gateway biên + 1 cloud EC2 2 vCPU): gateway làm **logical fan-out**
  (cập nhật accumulator (count,sum) trong RAM, không phát tuple), gom + nén GZIP, flush mỗi 60s lên cloud;
  cloud chỉ merge batch. 8 cửa sổ giống mono (gateway 1–30 + cloud suy ra 60,120), forecast bật (parity).

## 2. DANH MỤC NGUỒN DỮ LIỆU (đọc hết, trích đúng)

**Monolithic (`~/stormsmarthome/`):**
- `results/remeasure/BAO_CAO_TONG_HOP_MONOLITHIC.md` — tổng hợp mono (nguồn chính).
- `results/remeasure/ramp/BAO_CAO_PHAN_TICH_RAMP_MONO.md` + `img/analysis_*.png` (5 biểu đồ).
- `results/remeasure/split_sweep/BAO_CAO_QUET_PARALLELISM.md` + `img/analysis_parallel_sweep.png`.
- `results/remeasure/steady/BAO_CAO_STEADY_MONO.md` + `img/analysis_steady_*.png`.
- CSV thô: `results/remeasure/{ramp,split_sweep,steady}/summary_mono_run*.csv` (chỉ để cross-check).
- Ảnh Grafana: `results/remeasure/*/img/{ramp,steady}_run3_*.png`.

**Fog (`~/stormsmarthome2/`):**
- `results/remeasure/kb1_summary/BAO_CAO_KB1_TONG_HOP.md` — **tổng hợp KB1 + so sánh 3 hệ + gốc rễ mono sập** (nguồn chính so sánh).
- `results/remeasure/kb1a/BAO_CAO_KB1A_FOG.md` + `img/analysis_*.png` + `kb1a_run3_*.png` (Grafana).
- `results/remeasure/kb1b/BAO_CAO_KB1B_FOG.md` + `img/` (trần biên).
- `results/remeasure/kb2a/BAO_CAO_KB2_FOG.md` (offline recovery) + `kb2a_run*/kb2_offline_*.md` (số thô).
- `results/remeasure/anomaly/BAO_CAO_ANOMALY_FOG.md` (phát hiện bất thường).
- `results/remeasure/adapt/BAO_CAO_KB_ADAPT.md` (vòng thích ứng MAPE-K).
- `docs/PHAN_TICH_CHI_PHI.md` (chi phí TCO mono vs fog vs Pi).
- `docs/CAI_TIEN_VAN_HANH.md` (Cải tiến 7 DevOps/AIOps).
- `docs/METRICS_EXPLANATION.md` (định nghĩa metric).
- `THESIS.tex` + `THESIS_PROMPT.md` — **khung chương + 11 cải tiến kỹ thuật đã có** (tái dùng, cập nhật số).

## 3. CẤU TRÚC ĐỒ ÁN (7 chương)

- **Ch.1 Mở đầu:** bối cảnh IoT/băng thông/độ trễ; vấn đề mono bão hoà; mục tiêu; đóng góp (11 cải tiến); phạm vi.
- **Ch.2 Cơ sở lý thuyết:** IoT/MQTT/dataset DEBS-REFIT; Fog vs Edge vs Cloud (NIST); Apache Storm
  (spout/bolt/acker, metric); Docker/Prometheus/Grafana/MySQL/GZIP; Raspberry Pi. Bảng định nghĩa
  8 chỉ số (lấy từ `docs/METRICS_EXPLANATION.md`). **Nêu rõ**: exporter mr4x2 tráo tên metric
  (capacity thật ở `bolts_process_latency`); tuple unanchored ⇒ acker complete_latency=0 nên latency
  so sánh dùng e2e từ DB.
- **Ch.3 Thiết kế & cài đặt:** 2 sơ đồ kiến trúc TikZ; topology mono (32 bolt, materialize fan-out) vs
  fog (gateway logical fan-out + cloud merge); 11 cải tiến kỹ thuật (từ `THESIS.tex`, gồm Cải tiến 7 =
  vận hành tin cậy DevOps/AIOps đã THAY TagAwareScheduler đã gỡ, và Cải tiến 11 = MAPE-K); schema DB;
  store-and-forward + idempotent (composite PK; `fog_device_data` dùng `INSERT..ON DUPLICATE KEY UPDATE`
  để giữ `firstWrittenAt`, household/house dùng `REPLACE INTO`).
- **Ch.4 Kết quả Monolithic:** RAMP (điểm gãy 20 nhà, gốc rễ fan-out), Parallelism (nghẽn kiến trúc),
  STEADY (không có steady-state). Vẽ lại biểu đồ bằng pgfplots từ số trong báo cáo.
- **Ch.5 Kết quả Fog:** KB1-A/B (scalability + trần biên), KB2 (offline recovery), Anomaly, MAPE-K.
- **Ch.6 So sánh & Chi phí:** bảng 3 hệ theo từng trục; **gốc rễ vì sao mono sập ở 20 nhà** (Ch.5 kb1_summary
  §2b); chi phí TCO (`PHAN_TICH_CHI_PHI.md`); năng lượng/carbon nếu có.
- **Ch.7 Kết luận & hướng phát triển:** đóng góp, giới hạn (trung thực), hướng mở (MLOps, đổi tín hiệu MAPE-K...).

## 4. YÊU CẦU LATEX/OVERLEAF

- `\documentclass[13pt,a4paper]{report}`; package: `fontenc[T5]`, `inputenc[utf8]`, `babel[vietnamese]`,
  `geometry`(lề 3/2.5cm), `graphicx`, `booktabs`, `longtable`, `xcolor`, `hyperref`, `pgfplots`, `tikz`,
  `pgf-pie`, `caption`, `subcaption`, `listings`, `amsmath`, `float`, `setspace`(1.5), `fancyhdr`,
  `titlesec`, `tocloft`, `multirow`, `array`, `makecell`, `siunitx`, `cleveref`.
- **Vẽ MỌI biểu đồ số liệu bằng pgfplots/TikZ** (điền số từ báo cáo); chỉ `\includegraphics` cho ảnh
  Grafana (`*_run3_*.png`) và các `analysis_*.png` đã có sẵn.
- Bảng dùng `booktabs`. Chương `\chapter{}`. Header trái=tên chương, phải=số trang.
- Trang bìa, cam đoan, tóm tắt Việt+Anh, danh mục hình/bảng/viết tắt, tài liệu tham khảo IEEE ≥20, phụ lục.

## 5. CÁC KẾT QUẢ PHẢI TRÌNH BÀY TRUNG THỰC (không tô hồng — đây là điểm cộng học thuật)

1. **Tải thực = property==1 (~250 msg/s @40 nhà)**, không phải 400 danh nghĩa. Ghi rõ mọi chỗ nói "%".
2. **Trần biên 1-GW** (KB1-B): 40 nhà = ~1.1% CPU biên → "dư địa rất lớn". Con số ngoại suy ~20.000 msg/s
   là **cận trên CPU lý thuyết**; giới hạn thật là RAM(JVM 384MB)/MQTT/phần-cứng-Pi-thật (đo trên CPU Mac).
   **KHÔNG viết "4.000 nhà" như sự thật.**
3. **KB1-B chỉ 4 run** (thiếu run5; run1 đo lại). Nêu rõ trong "threats to validity".
4. **Anomaly** (z=3.0): recall 0.80 nhưng **precision 0.17** (bão báo giả) + cooldown nuốt spike thật.
   Trình bày như **nghiên cứu độ nhạy tham số** (cần z≈5), KHÔNG như thành công.
5. **MAPE-K**: cơ chế đo được (flush 60↔240s, publish rate lên cloud 67.8→33.9 batch/phút) NHƯNG
   **trigger tự động không tái lập** (fog-cloud metrics `topology_stats_failed`=0 do tuple unanchored,
   `bolts_process_latency`≈0 do merge bolt nhẹ). Trình bày là **cơ chế an toàn dự phòng đã chứng minh,
   ít khi kích hoạt vì fog giữ cloud nhàn**; hướng phát triển: đổi tín hiệu monitor.
6. **Throughput mono** là ước lượng hiệu chỉnh cùng gốc; dùng fail+latency làm bằng chứng nghẽn.
7. **KB2**: 0 mất dữ liệu là ĐO được; "chịu nhiều tuần" là SUY RA (không đo cỡ file); mono "mất 100%"
   là **suy từ kiến trúc** (không chạy outage trên mono).

## 6. CÁC SỐ CHỐT (để đối chiếu — vẫn phải xác nhận lại từ báo cáo)

| Trục @ 40 nhà (~250 msg/s) | Monolithic | Fog 8-GW | Fog 1-GW |
|---|---:|---:|---:|
| Throughput xử lý (msg/s) | ~61 (bão hoà từ 20 nhà) | 248.6 | 248.8 |
| fail/s | ~905 | 0 | 0 |
| e2e p50 sliceGap=1 | 779s (~13') | 18.6s | 15.2s |
| WAN (KB/phút) | 1949 | 390.8 | 413.7 |
| Cloud cap | ~64% | ~20% | ~5% |
| CPU biên gwcap | — | 0.25% | 1.12% |

Mono: trần ~65–73 msg/s (~11–12 nhà); Parallelism P=1→4 fail 412→824 (nghẽn kiến trúc); STEADY tiêu thụ
97.8 msg/s, fail 110.8/s, e2e p50 ~10', dao động sụp-hồi. Chi phí: fog hoà vốn ~4.3 tháng, TCO 3 năm −63%,
uplink 4G −13×. Cả 2 EC2 cùng 2 vCPU/8GB.

## 7. ĐẦU RA
- Một file `.tex` DUY NHẤT upload thẳng Overleaf, biên dịch không lỗi.
- Mỗi bảng/biểu đồ ghi chú nguồn (tên báo cáo). Phần "Threats to Validity" liệt kê §5.
- Ngôn ngữ học thuật, khách quan; kết quả yếu trình bày kèm phân tích, không giấu.

---

# 🎓 PHẦN GIÁO SƯ PHẢN BIỆN — LỖ HỔNG BẮT BUỘC XỬ LÝ (đọc kỹ, đây là chỗ dễ bị đánh sập)

> Các điểm dưới đây là những câu hỏi hội đồng CHẮC CHẮN hỏi. Đồ án PHẢI chủ động nêu và trả lời
> (trong chương Kết quả + mục "Threats to Validity"), KHÔNG được lờ đi. Hai lỗ hổng đầu là chí mạng.

## 🔴 LỖ HỔNG 1 (CHÍ MẠNG) — Fog dùng NHIỀU phần cứng hơn Mono, KHÔNG phải so "cùng phần cứng"
- Mono: TẤT CẢ trên 1 cloud 2 vCPU. Fog: **cùng cloud 2 vCPU + THÊM 8 gateway** = ~8× tổng năng lực tính toán.
- Hội đồng sẽ nói: *"Đương nhiên fog thắng — anh cho nó thêm 8 máy!"*
- **CÁCH TRẢ LỜI BẮT BUỘC:** KHÔNG tuyên bố "so sánh cùng phần cứng". Định khung lại là **so sánh
  cùng BÀI TOÁN với hai CHIẾN LƯỢC MỞ RỘNG khác nhau**: mono scale-UP (thuê cloud to hơn) vs fog
  scale-OUT (thêm thiết bị biên rẻ). Trục so sánh công bằng là **CHI PHÍ và HIỆU QUẢ/CHI PHÍ**, không
  phải số lõi. Dựa vào `docs/PHAN_TICH_CHI_PHI.md`: mono muốn chịu tải phải lên c5.2xlarge ($286/mo)
  còn fog giữ cloud rẻ + 8 Pi ($112 mỗi cái, một lần) → fog rẻ hơn 63% TCO. **Nói thẳng fog dùng nhiều
  phần cứng hơn NHƯNG rẻ hơn và đó chính là luận điểm.** Phải có 1 tiểu mục riêng "Về tính công bằng
  của phép so sánh".

## 🔴 LỖ HỔNG 2 (CHÍ MẠNG) — Bất đối xứng đo latency: Mono LAST-write vs Fog FIRST-write
- Đã kiểm code: `device_data.reg_date TIMESTAMP ... ON UPDATE CURRENT_TIMESTAMP` (`DB_store.java:101`) ⇒
  **mono reg_date = thời điểm ghi CUỐI CÙNG** của slice. Fog `firstWrittenAt` = thời điểm ghi **ĐẦU TIÊN**
  (`FogDB_store.java`, dùng INSERT..ON DUPLICATE KEY UPDATE để giữ first).
- Với cửa sổ 1 phút, mỗi slice bị cập nhật liên tục → mono-last trễ hơn mono-first tới ~60s. So mono-LAST
  với fog-FIRST là **BẤT ĐỐI XỨNG, thiên vị fog** (latency fog bị hạ thấp giả).
- **CÁCH XỬ LÝ BẮT BUỘC (chọn 1, ghi rõ):**
  (a) Đo lại latency fog theo `updatedAt` (LAST-write, `LAT_KIND=last`) để so **last-vs-last** đối xứng; HOẶC
  (b) Nếu giữ số hiện tại, phải CÔNG KHAI bất đối xứng này và nêu: kết luận tải CAO vẫn vững (mono 779s so
      với fog kể cả +60s vẫn ~78s → vẫn hơn ~10×), NHƯNG so sánh tải THẤP (mono 48s vs fog 18s) bị ảnh
      hưởng — có thể fog-last ≈ mono ở tải thấp. **KHÔNG được ỉm.**

## 🟠 LỖ HỔNG 3 — Throughput mono là ước lượng, không đo trực tiếp
- Mono không có metric msg/s trực tiếp (chỉ topology_emitted có fan-out ~37.5). Throughput mono đã hiệu
  chỉnh về cùng gốc fog (neo 64.6 tại 10 nhà). **Bằng chứng nghẽn CHÍNH phải là `fail_per_s` và latency
  (đo trực tiếp), không phải con số throughput.** Trình bày throughput mono kèm nhãn "ước lượng".

## 🟠 LỖ HỔNG 4 — Tải thực bị giới hạn bởi máy test, không phải deployment thật
- ~250 msg/s (không phải 400 danh nghĩa) một phần vì 40 tiến trình publisher + 8 JVM gateway + broker
  chạy chung 1 MacBook → CPU phía phát bị nghẽn. Nêu rõ: thí nghiệm chạy trên 1 máy, tải là "tải mà bộ
  phát thực giao được", không phải tải lý thuyết. Trần biên 1-GW đo trên CPU Mac, không phải Pi thật.

## 🟠 LỖ HỔNG 5 — Cỡ mẫu không đồng đều
- RAMP/STEADY mono, KB1-A fog: 5 run (mean±std). **KB1-B fog: 4 run** (thiếu run5). **Quét Parallelism:
  1 run mỗi mức P** (không có error bar). Anomaly/MAPE-K/KB2: mỗi loại 1 phiên. Ghi cỡ mẫu THẬT cho từng
  kết quả; đừng ngụ ý mọi số đều n=5.

## 🟠 LỖ HỔNG 6 — 11 cải tiến: cái nào ĐO, cái nào chỉ HIỆN THỰC?
- Bắt buộc có 1 bảng: mỗi cải tiến → "đo bằng kịch bản nào / hay chỉ hiện thực, chưa đo riêng". Ví dụ:
  fan-out logical (đo qua throughput/latency KB1), store-and-forward (KB2), anomaly (kịch bản anomaly),
  MAPE-K (KB-ADAPT, chỉ đo cơ chế), self-healing (KB-CHAOS nếu chạy); còn Energy Optimizer, forecast
  parity, GZIP batch... nếu chưa đo riêng thì ghi "hiện thực, chưa đánh giá định lượng độc lập".

## 🟡 LỖ HỔNG 7 — Kết quả yếu đã biết (nhắc lại để chắc chắn đưa vào)
- Anomaly z=3.0: precision 0.17 (trình bày như parameter-sensitivity, đề xuất z≈5).
- MAPE-K: trigger tự động không tái lập (metrics fog-cloud ~0) → cơ chế defense-in-depth, ít kích hoạt.
- KB1-B trần biên: con số "nghìn nhà" chỉ là cận trên CPU lý thuyết.

## 🟡 LỖ HỔNG 8 — Phụ thuộc & tái lập
- Phân tích xây trên exporter mr4x2 v1.2.2 **tráo tên metric** — đã kiểm chứng bằng công thức
  capacity=rate×latency, nhưng nêu rõ đây là điểm cần lưu ý khi tái lập.
- 2 cloud là 2 EC2 instance khác nhau (cùng loại 2 vCPU/8GB) đo ở thời điểm khác → biến thiên run-to-run.
- Cold-start outlier (vd cloud cap run1 KB1-A =103%): báo cáo mean CÓ và KHÔNG có outlier, giải thích
  minh bạch (không phải cherry-pick).

## KẾT (giáo sư): 
Đồ án CÓ luận điểm mạnh và trung thực NẾU xử lý đủ 2 lỗ hổng chí mạng (công bằng phần cứng → chuyển sang
trục chi phí; bất đối xứng latency → công khai hoặc đo lại last-vs-last). Các luận điểm ROBUST không phụ
thuộc 2 lỗ hổng này: **fail_per_s (0 vs 905), WAN (5×), khả năng chịu lỗi offline (KB2), và độ dốc chi
phí** — hãy đặt trọng tâm vào chúng, và trình bày các số phụ thuộc-giả-định một cách có phòng vệ.
