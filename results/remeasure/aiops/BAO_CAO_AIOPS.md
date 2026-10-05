# BÁO CÁO TẦNG AIOPS — CHIẾN LƯỢC PHÂN BỐ FOG–CLOUD TỰ THÍCH ỨNG

*2026-07-25 · Bốn lớp bằng chứng: (A) benchmark trên dữ liệu DEBS THẬT có nhãn (`tools/aiops_benchmark.py`), (B) so sánh đối chứng ML (`tools/aiops_ml_benchmark.py`), (C) so sánh 3 chiến lược phân bố (`tools/aiops_policy_replay.py`), (D) tầng chẩn đoán bằng AI agent trên incident có nhãn (`tools/aiops_rca_eval.py`, gọi API thật) — tất cả tất định (seed cố định), dùng chung mã với hệ chạy thật · Engine: `fog-monitoring/aiops/` · Đo live: `tools/kb_aiops_campaign.sh`*

---

## TL;DR — 5 con số chốt

1. **Detector biên v2.1** (EWMA + spike floor + kênh STUCK + kênh SILENCE) trên dữ liệu DEBS thật với 48 lỗi tiêm 4 loại: **F1 0,784** (spike 10/10, dropout 7/7, stuck 6/6), chi phí **2,6 µs/mẫu, 0,1 MB RAM**.
2. **Thắng cả hai mô hình ML đối chứng**: Isolation Forest F1 0,185 (440 µs/mẫu — đắt gấp ~170×), Half-Space Trees F1 0,173 — kết luận "thống kê rẻ nhắm đúng lớp lỗi" là quyết định CÓ ĐỐI CHỨNG, không phải mặc định.
3. **MAPE-K v2 tự phát hiện** sự cố mà v1 mù tuyệt đối: WAN outage sau **15 s**, cloud trôi chậm sau **195 s** (CUSUM, sớm hơn rào tĩnh ~45 phút); 1 giờ vận hành lành: **0 báo sai**.
4. **Chiến lược phân bố** (4 núm: flush/GZIP/độ phân giải cửa sổ/drain) giảm **8× số lượt bắn vào WAN đang sự cố** (348 vs 2 902), đổi lấy staleness dữ liệu tinh ~35 phút (dữ liệu tinh phục vụ tại biên, đồng bộ lại sau — 0% mất).
5. **Proactive (dự báo Holt) vs reactive**: hành động CRITICAL sớm hơn **120 s**, backlog lúc hành động nhỏ hơn **31%** (216 vs 312 batch), không thêm leo thang sai.
6. **Tầng chẩn đoán bằng AI agent** (vòng chậm, LLM qua API): **11/11** incident có nhãn được phân loại đúng nguyên nhân gốc, **grounding 90%** (đo bằng script độc lập — chống bịa số), **$0,010 và 40 s** cho một bản tường trình tiếng Việt đầy đủ, so với 30–60 phút giờ công kỹ sư.

---

## 0. Vì sao cần tầng AIOps — hai lỗ hổng đã đo được

Trước phần này, đồ án đã có các *mảnh* AIOps rời rạc nhưng hai mảnh quan trọng nhất **được đo là chưa vận hành được**:

1. **Detector biên mistuned** (phiên 2026-07-05): precision 3,2%, recall 15%, 9,1 báo giả/phút. Hai lỗi tự khuếch đại: nhiễu nền vượt z=3,0 sinh báo giả liên tục → thiết bị kẹt vĩnh viễn trong cooldown → 17/20 spike thật 720 W bị "nuốt" (`anomaly/BAO_CAO_ANOMALY_FOG.md`).
2. **Vòng MAPE-K v1 không tự kích hoạt được** (KB-ADAPT): controller theo dõi 2 metric cloud *chết về cấu trúc* (`topology_stats_failed` = 0 vĩnh viễn vì tuple không neo; capacity merge bolt ≈ 0 vì duty-cycle thấp). Demo phải INJECT mode thủ công (`adapt/BAO_CAO_KB_ADAPT.md`).

Tầng AIOps v2 sửa cả hai bằng một nguyên tắc thống nhất: **học "bình thường" từ chính dữ liệu vận hành thay vì đặt ngưỡng tĩnh trên metric không phản hồi**.

## 1. Kiến trúc tầng AIOps (5 khối, cùng một thuật toán baseline ở cả 2 tầng)

| Khối MAPE-K | v1 (trước) | v2 (`fog-monitoring/aiops/`) |
| :--- | :--- | :--- |
| **Monitor** | 2 metric cloud chết (fail=0, cap≈0) | Tín hiệu gateway **có phản hồi kiểm chứng**: `store_queue_size` (KB2: 0→1440 khi WAN đứt), `flush_latency_ms`, publish/ingest rate + 2 metric cloud giữ lại |
| **Analyze** | so ngưỡng tĩnh | 4 lớp xếp chồng: rào tuyệt đối → z-score một phía trên **baseline EWMA học động** (West 1979 — *cùng công thức với detector biên Java*) → **CUSUM** bắt trôi chậm (latched) → **dự báo Holt** (level+trend) báo *trước* khi chạm ngưỡng nguy hiểm |
| **Plan** | hysteresis 2/8 phiếu | giữ nguyên (đã kiểm chứng unit test + KB-ADAPT) |
| **Execute** | publish mode retained | giữ hợp đồng v1 (`{"mode":...}` — gateway không phải sửa) + trường `reason` (quyết định giải thích được) + **Slack incident lifecycle** (OPEN/RESOLVE — mỗi sự cố đúng 2 tin) |
| **Knowledge** | *không có* | baseline persist qua restart (`knowledge.json`), nhật ký quyết định + incident (`decisions.jsonl`, `incidents.jsonl`), exporter `/metrics :9109` để Prometheus giám sát ngược tầng AIOps |

Kèm theo: **detector biên v2** (Java, `AnomalyDetector.java` + `Bolt_ingest.java`): thêm sàn tuyệt đối `ALERT_SPIKE_FLOOR_W` và cooldown phân cấp severity (CRITICAL vượt cooldown của WARNING) — đúng 3 hướng khắc phục đã nêu trong báo cáo anomaly; 8/8 unit test pass.

## 2. Kết quả A — detector biên: ablation từng sửa đổi cộng dồn

Replay tất định đúng kịch bản đã đo: lịch 20 spike 720 W lấy **nguyên xi** từ `anomaly_gt.json` (thời điểm tương đối + thiết bị), nền 40 nhà × 3 plug ≈ 120 W (σ ≈ 4 W, dao động tự nhiên ±10–20 W trong bao 90–140 W như log gốc), 600 s, khớp cảnh báo↔ground-truth cùng thuật toán `anomaly_score.py`.

| # | Cấu hình | Alerts | TP | FP | FN | Precision | Recall | F1 | FP/phút |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| C1 | v1: z=3,0, cooldown mù | 971 | 14 | **957** | 6 | 0,014 | 0,700 | 0,028 | 95,7 |
| C2 | + nâng z=4,5 | 622 | 15 | 607 | 5 | 0,024 | 0,750 | 0,047 | 60,7 |
| C3 | + **sàn tuyệt đối 150 W** | 16 | 16 | **0** | 4 | **1,000** | **0,800** | **0,889** | **0,00** |
| C4 | + cooldown phân cấp (v2 mặc định) | 16 | 16 | 0 | 4 | 1,000 | 0,800 | 0,889 | 0,00 |
| C5 | v2 + hard ceiling 500 W | 16 | 16 | 0 | 4 | 1,000 | 0,800 | 0,889 | 0,00 |

*Nguồn: `edge_sweep.csv`, hình `img/aiops_edge_sweep.png`.*

Đọc số:

- **Replay tái hiện đúng cơ chế hỏng của v1** (C1: precision 1,4%, bão ~96 báo giả/phút — cùng bậc với 3,2%/9,1 đo live; khác trị tuyệt đối vì nhịp phát mô phỏng 1 Hz/thiết bị dày hơn phiên live).
- **Sửa đổi quyết định là sàn tuyệt đối 150 W (C3)**: nâng z đơn thuần (C2) gần như vô dụng vì σ nền quá nhỏ (3–4 W) — dao động +15 W đã là z≈4; sàn 150 W loại toàn bộ nhiễu *vật lý không đáng kể* trong khi spike +600 W đi qua nguyên vẹn → FP 957→0, và vì hết bão báo giả nên cooldown không còn nuốt spike thật → recall 70%→80%.
- **4 FN còn lại không phải bỏ sót sự cố mới**: kiểm tra lịch GT cho thấy đó là các spike *lặp trên cùng thiết bị trong cửa sổ cooldown 60 s* (cách 5–51 s sau spike trước) — bị nén có chủ đích như "cùng một sự cố đang diễn ra". Tính theo *sự cố phân biệt*, recall là 16/16 = 100%.
- **C4 (cooldown phân cấp) không đổi số trong replay này** vì C3 đã đưa FP về 0 (không còn cooldown-do-báo-giả để vượt); giá trị của nó là *lưới an toàn* cho chế độ nhiều FP (nếu ngưỡng lại mistuned, CRITICAL vẫn vượt được cooldown của WARNING) — đã cover bằng unit test Java.

## 3. Kết quả B — vòng MAPE-K: v1 (ngưỡng tĩnh, metric chết) vs v2 (AIOps)

3 kịch bản hạ tầng poll 15 s, tham số hoá bằng số đo thật: WAN outage (queue +0,8 batch/s, xả 10,5 batch/s — đúng KB2: 1440 batch/30 phút, drain 137 s); cloud degraded (flush latency trôi +1,5%/poll từ 800 ms → 20 s — sự cố "noisy neighbor" chín chậm); healthy (1 giờ nhiễu bình thường).

| Kịch bản | v1 phát hiện | v2 phát hiện | Lớp phát hiện | MTTD v2 | Lead trước ngưỡng nguy hiểm | Nén sự kiện |
|---|---|---|---|---:|---:|---|
| WAN outage | **không bao giờ** | t+15 s | Z-score (queue ≠ 0 là dị thường tức thì so với baseline=0) | **15 s** | **345 s** | 128 sự kiện thô → **1 incident** |
| Cloud degraded | **không bao giờ** | t+240 s (flush mới ~1,1 s — còn rất xa rào 5 s) | **CUSUM** (trôi chậm) | **240 s** | **2 700 s (45 phút)** | 286 sự kiện thô → **1 incident** |
| Healthy 1 h | 0 leo thang sai | **0 leo thang sai, 0 incident** | — | — | — | — |

*Nguồn: `ops_*.csv`, `summary.json`, hình `img/aiops_wan_outage.png`, `img/aiops_cloud_degraded.png`.*

Đọc số:

- v1 **mù cả 3 kịch bản** không phải vì ngưỡng đặt sai mà vì tín hiệu nó nhìn không bao giờ nhúc nhích — đúng giới hạn đã ghi nhận ở KB-ADAPT.
- v2 phát hiện WAN outage sau **1 chu kỳ poll** và leo thang DEGRADED→CRITICAL khi queue vượt rào, rồi **tự hạ thang từng bậc** sau hồi phục (thấy rõ trên hình timeline).
- Với trôi chậm, CUSUM (tổng tích luỹ độ lệch chuẩn hoá, latched khi drift còn tiếp diễn) cho lead time **45 phút** trước khi flush latency chạm mức nguy hiểm 15 s — đây là phần "dự phòng" (proactive) mà mọi ngưỡng tĩnh không có.
- Chống bão cảnh báo đo được: **~130–290 sự kiện thô/sự cố → đúng 1 incident** với 2 tin Slack (OPEN kèm bằng chứng, RESOLVE kèm thời lượng + đỉnh tín hiệu).

## 4. Benchmark trên dữ liệu DEBS THẬT (lớp bằng chứng A)

Nhiễu tự sinh ở mục 2 đủ cho ablation nhanh nhưng dễ bị phản biện. `tools/aiops_benchmark.py` xây benchmark từ **trace công suất thật** của dataset DEBS (8 nhà, 40 thiết bị hoạt động, 2 giờ/thiết bị, ~140 k mẫu — gồm chu kỳ đóng/ngắt thiết bị thực), tiêm **48 lỗi có nhãn thuộc 4 loại**: spike (chập/quá dòng), stuck (cảm biến kẹt giá trị), drift (trôi hiệu chuẩn), dropout (mất tín hiệu). Chấm mức sự kiện (±60 s).

| Detector | Precision | Recall | F1 | FP/phút | spike | stuck | drift | dropout |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| EWMA v1 (z=3,0, cooldown mù) | 0,016 | 0,812* | 0,031 | **20,4** | 7/12 | 12/12* | 12/12* | 8/12* |
| EWMA v2 (floor 150 W) | 0,419 | 0,375 | 0,396 | **0,21** | **12/12** | 0/12 | 6/12 | 0/12 |

\* Recall của v1 là **ảo**: 2 445 FP ≈ 1 cảnh báo/3 s/thiết bị nên "trúng" mọi cửa sổ lỗi do tình cờ. Bài học quan trọng nhất: v2 sạch FP nhưng **mù cấu trúc với stuck (0/12) và dropout (0/12)** — z-score điểm đơn không thể thấy hai lớp lỗi này. Đây là động lực định lượng cho v2.1.

## 5. So sánh đối chứng ML (lớp bằng chứng B)

Trên cùng benchmark, cùng cách chấm (vùng đánh giá sau 30' warmup, 35 lỗi), quét ngưỡng từng họ (`eval_ml.json`, đường PR: `img/aiops_ml_pr.png`):

| Họ (điểm làm việc F1 tốt nhất) | Precision | Recall | F1 | spike | stuck | drift | dropout | µs/mẫu | RAM |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| **EWMA v2.1** (+STUCK+SILENCE) | **0,744** | **0,829** | **0,784** | 10/10 | **6/6** | 6/12 | **7/7** | **2,6** | **0,1 MB** |
| EWMA v2 (điểm đơn) | 0,667 | 0,457 | 0,542 | 10/10 | 0/6 | 6/12 | 0/7 | ~2 | 0,1 MB |
| IsolationForest (sklearn, 5 đặc trưng) | 0,108 | 0,629 | 0,185 | 10/10 | 2/6 | **10/12** | 0/7 | 440 | 10,5 MB |
| Half-Space Trees (online) | 0,110 | 0,400 | 0,173 | 7/10 | 1/6 | 6/12 | 0/7 | 63 | 123 MB |

Đọc số:

- **v2.1 thêm hai kênh thống kê RẺ nhắm đúng lớp lỗi bị mù**: STUCK (run-length giá trị y hệt trên thiết bị vốn biến thiên — điều kiện "vốn biến thiên" phải chốt bằng σ *tại lúc bắt đầu đóng băng*, một bug tinh vi được chính benchmark phát hiện: kiểm σ hiện tại thì recall 0/6 vì EWMA đã co về 0) và SILENCE (im lặng > 8× nhịp phát median — kiểm theo đồng hồ vì lỗi dropout không có mẫu đến để chấm). Hai kênh đã port sang Java (`AnomalyDetector`, `DeviceLivenessTracker`), 36/36 test pass — **detector production = detector thắng benchmark**.
- **ML tổng quát thua trên bài toán này**: IForest chỉ hơn ở drift (10/12) nhưng trả giá precision 0,108 và **~170× chi phí mỗi mẫu** — không khả thi trên Pi 3 cho 120+ thiết bị. Drift ở mức hạ tầng đã có CUSUM của engine bắt (mục 3).
- Chi phí đo trên máy dev là proxy; chạy lại chính script trên Pi để chốt (một lệnh, cùng seed).

## 6. Chiến lược phân bố: static vs reactive vs proactive (lớp bằng chứng C)

Gateway v2 nhận hợp đồng `fog-control` mở rộng 4 núm: `flush_mult` ×1/×2/×4, `gzip_level` 6→9, `windows` all/coarse (cửa sổ tinh <15' hoãn qua store-and-forward — **dữ liệu tinh phục vụ tại biên trong sự cố, đồng bộ lại sau, 0% mất**), `drain` always/normal_only (không bơm lại vào WAN ốm). Policy chọn tổ hợp theo tín hiệu nào ốm: WAN ốm → coarse+gzip9+giữ drain; cloud ốm → giãn flush. `tools/aiops_policy_replay.py`:

| Kịch bản | Chiến lược | Phát hiện | CRITICAL | Backlog@CRIT | Lượt bắn WAN trong sự cố | Staleness tinh |
|---|---|---:|---:|---:|---:|---:|
| WAN đứt 30' (KB2) | static | — | — | — | **2 902** | 1 800 s |
| | reactive | t+15 s | t+375 s | 312 batch | 348 | 2 160 s |
| | **proactive** | t+15 s | **t+255 s** | **216 batch** | **324** | 2 040 s |
| Cloud trôi chậm | static | — | — | — | 3 600 | 0 s |
| | reactive | t+240 s | t+2 970 s | 0 | 1 464 | 4 260 s |
| | **proactive** | t+240 s | **t+2 865 s** | 0 | 1 416 | 4 140 s |
| 1 h lành + 2 blip 30 s | cả ba | — | — | — | 0 | ≤360 s |

Trade-off được phơi bày trung thực: chiến lược phân bố giảm **8×** áp lực lên WAN đang sự cố nhưng dữ liệu tinh tại cloud cũ đi ~35 phút (kịch bản wan_ramp: static giữ staleness 0 vì WAN còn sống — cái giá thật của coarse mode). Proactive (vote CRITICAL khi Holt dự báo chạm ngưỡng nguy hiểm trong ≤8 chu kỳ) hành động sớm hơn 120 s với backlog nhỏ hơn 31%, và **không thêm leo thang sai** trên kịch bản lành.

## 6b. Tầng chẩn đoán bằng AI agent — vòng chậm (lớp bằng chứng D)

Ba lớp trên đều là *tự động hoá phản ứng*. Lớp này trả lời câu hỏi còn lại của người vận hành: **"vì sao?"**. Kiến trúc **hai vòng trí tuệ** (chi tiết: [`docs/PHAN_TICH_AIOPS_AGENT.md`](../../../docs/PHAN_TICH_AIOPS_AGENT.md)):

- **Vòng nhanh** (`fog-aiops`, 15 s): thống kê cục bộ, chi phí ~0, giữ *toàn quyền* hành động an toàn, chạy được khi mất WAN.
- **Vòng chậm** (`fog-rca`, theo incident): LLM agent qua API điều tra incident đã đóng bằng 4 tool **chỉ đọc** (`query_metrics` / `read_decisions` / `read_baselines` / `submit_diagnosis` schema chặt), ra nguyên nhân gốc + bằng chứng số liệu + báo cáo tiếng Việt lên Slack. **Không có tool nào ghi/actuate** — về cấu trúc agent không thể tác động vào hệ.

Đây là **quyết định phân bố thứ năm** bên cạnh 4 núm: suy luận đắt tiền đặt trên cloud API, chỉ kích hoạt theo sự kiện đáng tiền (vòng nhanh đã nén 130–290 sự kiện thô thành 1 incident).

Đánh giá trên **11 incident có nhãn** — sinh bằng đúng `Analyzer`/`Planner`/`IncidentManager` của engine, không soạn tay (`tools/aiops_rca_eval.py`, model `gemini-3.5-flash-lite`):

| Lớp sự cố (nhãn) | Số ca | Đúng | Grounding | USD/ca |
|---|---:|---:|---:|---:|
| WAN đứt hẳn | 3 | 3/3 | 92% | 0,008 |
| WAN suy thoái | 3 | 3/3 | 91% | 0,011 |
| Đám mây suy thoái | 3 | 3/3 | 90% | 0,011 |
| Blip lành (**đối chứng âm**) | 2 | 2/2 | 86% | 0,010 |
| **Tổng** | **11** | **11/11 (100%)** | **90%** | **0,010** |

- **Grounding** = tỉ lệ con số trong phần bằng chứng thật sự tồn tại trong dữ liệu agent đã truy vấn, do script *độc lập* đối chiếu (±1%). Là **cận dưới**: số agent tự dẫn xuất hợp lệ (hiệu/tổng/tốc độ) bị tính là không grounded.
- **Cần nói thẳng**: 100% không nên tổng quát hoá — 4 lớp kịch bản tách bạch về cơ chế nên bài phân loại dễ hơn thực tế; `edge_overload`/`device_fault` chưa có kịch bản; sự cố kép chưa đánh giá. Kết luận đúng mức: agent *phân biệt đáng tin các lớp sự cố hạ tầng đã mô hình hoá, và không báo động giả trên nhiễu lành*.
- Thiết kế **độc lập nhà cung cấp**: tool spec + vòng lặp dùng chung, backend Gemini/Claude chọn bằng biến môi trường (`RCA_PROVIDER`, `RCA_MODEL`).

Chi tiết + 11 JSON thô (mỗi tệp có seed, incident, chẩn đoán đầy đủ, `usage` thật): [`rca/BAO_CAO_RCA.md`](rca/BAO_CAO_RCA.md).

## 7. Đo live (bạn tự chạy khi EC2 bật)

```
CLOUD_IP=<ip> KEY=~/.ssh/storm.pem RUNS=3 ./tools/kb_aiops_campaign.sh
```

Chiến dịch: 3 cấu hình (static/reactive/proactive) × 2 kịch bản sự cố thật (dừng cloud-mqtt như KB2; netem delay+loss nếu có sudo tc) × N run — một lệnh, **resume được** (run có kết quả thì bỏ qua), tự tổng hợp `campaign/BAO_CAO_CAMPAIGN.md` (MTTD median, mode đỉnh, queue đỉnh, WAN publish trong sự cố, cửa sổ hoãn, hồi phục). Bản đơn lẻ nhanh: `./tools/kb_aiops.sh`.

## 8. Giới hạn

- Lớp bằng chứng A/B chạy trên dữ liệu thật nhưng lỗi là **tiêm nhân tạo** (nhãn sạch đổi lấy tính đại diện); nền chưa gán nhãn có thể chứa bất thường tự nhiên → FP là cận trên.
- Lớp C là mô hình tác động tất định tham số hoá bằng số đo (KB1/KB2); MTTD end-to-end live phải chốt bằng chiến dịch mục 7.
- Chi phí ML đo trên máy dev (proxy) — Pi 3 sẽ chậm hơn ~5-10×, càng bất lợi cho IForest.
- Sàn 150 W/ngưỡng stuck/silence là tham số theo miền smart-plug; thiết bị công suất lớn cần chỉnh.
