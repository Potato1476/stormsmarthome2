# ĐO ĐẠC — HỆ FOG (quy trình chi tiết, copy-paste từng khối)

> **Hạ tầng:**
> - Cloud fog (EC2): **CLOUD IP `52.74.153.60`** · key `~/.ssh/storm.pem` · Storm UI :8080 · exporter :8000
> - Gateway + Prometheus (:9090) + Grafana (:3000, admin/admin) + fog-controller chạy **LOCAL** (Docker Desktop)
> - Bắn data từ `~/iot-data-publisher` · Kết quả lưu `results/remeasure/`
> - Đối chiếu hệ Mono: `~/stormsmarthome/results/remeasure/BAO_CAO_TONG_HOP_MONOLITHIC.md`
>
> ✅ **Trạng thái deploy (verify 2026-07-04):** topology `fog-cloud` **ACTIVE** trên EC2, banner
> `[WORKLOAD] windows=[1,5,10,15,20,30,60,120] forecast=true cloudMergeMode=batched flush=60s`;
> TagAwareScheduler đã gỡ; image `fog-gateway:latest` đã build local (có MAPE-K, mặc định TẮT);
> stack cloud dựng lại sạch (down -v) sau sự cố ZK giữ state cũ khi EC2 restart.

⚖️ **NGUYÊN TẮC CÔNG BẰNG (bắt buộc, khớp hệ Mono):**
- **8 cửa sổ GỐC** `1,5,10,15,20,30,60,120` (gateway tạo 1–30 gồm cả 20; cloud suy ra 60,120) + **forecast bật** — banner ở trên là bằng chứng.
- **Cùng cỡ EC2** (2 vCPU/8GB — đã verify `nproc` cả 2 máy) · **cùng bộ đo** `measure_ramp.sh`/`agg_runs.py` · **cùng publisher** SPEED=10.
- **Đo n=5 lần**/kịch bản chuẩn, mean±std, KHÔNG loại lần "xấu".
- **Adaptive (Cải tiến 11) phải TẮT trong mọi kịch bản chuẩn** (mặc định đã tắt) — chỉ bật ở KB-ADAPT.

📏 **QUY TẮC ĐỌC SỐ phía fog** (kế thừa quy tắc mono + khác biệt):
- **Throughput chính** = `tup_per_s` (= `fog_gateway_tuples_processed_total`) — **msg/s thô tại gateway,
  so THẲNG với tải vào, không cần fan-out** (khác mono). `gwcap_*` = capacity bolt biên.
- `cap_*` = capacity bolt cloud (exporter mr4x2 tráo tên — script đã bù đúng, ĐỪNG sửa).
- `spout_per_s`/`ack_per_s` phía fog đếm **batch** ở cloud (không phải msg) — chỉ tham khảo.
- **Latency so sánh chéo** = `e2e_first_write` từ DB (`LAT_KIND=first`); cột `lat_*` trong summary
  và `complete_latency` chỉ tham khảo (xem BAO_CAO mono §2 để hiểu vì sao).
- Nếu counter đóng băng/flap ở pha quá tải → đó là artifact stats (đã gặp bên mono) — đánh dấu, không trích số 0 giả.

📸 **CHÍNH SÁCH ẢNH:** số liệu = cả 5 run (CSV); ảnh Grafana = 1 bộ/kịch bản ở **run đại diện (RUN 3)**,
lưu `results/remeasure/<kb>/img/` với tên `<kb>_run3_<panel>.png`. Panel: throughput gateway,
queue store-and-forward, capacity cloud, WAN, (adaptive: mode + flush interval).

---

## 0a. (MỘT LẦN) Dọn sạch dữ liệu đo cũ
```bash
cd ~/stormsmarthome2
PURGE=1 ./tools/clean_measurements.sh
```

## 0. (MỘT LẦN) Rebuild + redeploy — ✅ ĐÃ LÀM XONG 2026-07-04
> Đã gồm: JDBC batch-transaction, forecast cloud, window 20 (8 cửa sổ), gỡ TagAwareScheduler,
> MAPE-K (mặc định tắt). Chỉ chạy lại khối dưới nếu SỬA CODE hoặc EC2 stop/start (IP có thể ĐỔI
> — cập nhật `CLOUD_IP` + `CLOUD_PUBLIC_IP` trong `.env.gateway`):
```bash
cd ~/stormsmarthome2
(cd fog-gateway && mvn -q package) && (cd fog-cloud && mvn -q -DskipTests package)
docker build -t fog-gateway:latest ./fog-gateway
CLOUD_IP=52.74.153.60; K=~/.ssh/storm.pem
rsync -az --exclude='.git' --exclude='**/target/classes' --exclude='node_modules' --exclude='results' -e "ssh -i $K" ./ ec2-user@$CLOUD_IP:/home/ec2-user/stormsmarthome2/
ssh -i $K ec2-user@$CLOUD_IP 'cd stormsmarthome2 && docker compose -f docker-compose.cloud.yml --env-file .env.cloud up -d --build'
ssh -i $K ec2-user@$CLOUD_IP 'docker exec cloud-nimbus storm kill fog-cloud -w 5 || true'; sleep 40
ssh -i $K ec2-user@$CLOUD_IP 'cd stormsmarthome2 && docker compose -f docker-compose.cloud.yml --env-file .env.cloud up -d cloud-topo-submit'
# BẮT BUỘC xác minh (bài học "deploy ảo" bên mono):
ssh -i $K ec2-user@$CLOUD_IP 'docker exec cloud-nimbus storm list | grep fog-cloud'   # phải ACTIVE
ssh -i $K ec2-user@$CLOUD_IP 'docker logs cloud-topo-submit 2>&1 | grep -m1 WORKLOAD' # banner 8 cửa sổ
```
> ⚠️ Nếu nimbus báo `No nimbus leader participant host found` (EC2 vừa restart, ZK giữ state cũ):
> `docker compose -f docker-compose.cloud.yml --env-file .env.cloud down -v && ... up -d` rồi submit lại.

## 0c. (MỖI PHIÊN) PREFLIGHT
```bash
cd ~/stormsmarthome2
CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem PROM=http://localhost:9090 ./tools/preflight.sh
# phải thấy: [WORKLOAD] windows=[1, 5, 10, 15, 20, 30, 60, 120] forecast=true
```
Khi data đã chạy ~2 phút (một lần trong đời phiên): kiểm tính đúng cửa sổ + idempotency:
```bash
CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/verify_windows.sh   # count=60 avg=100, 0 dòng trùng
```

## 0d. (MỘT LẦN/PHIÊN) Artifact minh bạch — chống "strawman" + tái lập
```bash
STORM_UI=http://$CLOUD_IP:8080 TOPO=fog-cloud OUT=results/remeasure/parallelism_fog_cloud.csv ./tools/gen_parallelism.sh
SEED=42 ./tools/gen_manifest.sh    # → results/remeasure/run_manifest.md (điền instance EC2 thật)
```

## 1. Tham số CHUNG (chạy ở MỖI terminal mới)
```bash
cd ~/stormsmarthome2
export CLOUD_IP=52.74.153.60
export WAN_SSH=ec2-user@$CLOUD_IP WAN_KEY=~/.ssh/storm.pem WAN_CONTAINER=cloud-mqtt
export PROM=http://localhost:9090
export HOUSES="1 5 10 20 40" STEP_DUR=360 SKIP=90 SAMPLE=2
```

---

## KB1-A — Scalability 8 GATEWAY (5 run)

Bật stack 8 gateway: `./demo.sh` → bấm `b` → `0` thoát. Mỗi run làm ĐỦ 6 bước:

1. **Terminal A (đo):**
   ```bash
   MODE=fog RUN_ID=1 OUT_DIR=results/remeasure/kb1a ./tools/measure_ramp.sh
   ```
2. **Terminal B — CHỈ khi A in `▶▶▶ BẮN DATA NGAY`:**
   ```bash
   cd ~/iot-data-publisher && STEP_DUR=360 ./ramp.sh
   ```
3. **Ngay khi run xong — TRƯỚC KHI reset** (reset TRUNCATE DB → mất latency):
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@$CLOUD_IP KEY=~/.ssh/storm.pem \
     LABEL=fog_kb1a_run1 OUT_DIR=results/remeasure/kb1a ./tools/latency_report.sh
   ```
   *(đổi `run1` theo RUN_ID)*. **Riêng RUN 5** (hoặc run cuối): trích thêm latency theo nấc
   TRƯỚC khi reset — chạy khối SQL ở mục "Ghi nhớ" cuối file.
4. **Riêng RUN 3:** chụp ảnh Grafana theo 📸 (URL ghim thời gian do measure in ra), lưu `results/remeasure/kb1a/img/`.
5. **Reset giữa các run:** `./tools/reset_fog.sh`
6. **Sau đủ 5 run:** `python3 tools/agg_runs.py mean results/remeasure/kb1a fog`

> 🤖 **PROMPT SAU KB1-A** (dán vào chat cùng thư mục repo):
> `Tôi đã đo xong 5 run kịch bản KB1-A (fog, 8 gateway, ramp 1→40 nhà) tại results/remeasure/kb1a/. Hãy kiểm định số liệu như đã làm với hệ mono: đối chiếu counter thô trong ts_*.tsv tìm artifact (flap/đóng băng), kiểm tra WAN tuyến tính, tup_per_s (msg/s thô tại gateway — so THẲNG tải vào, không fan-out), gwcap và cap cloud, fail_per_s, và latency e2e_first_write. Vẽ bộ biểu đồ riêng từng khía cạnh (không chồng trục) vào img/, rồi viết BAO_CAO_KB1A_FOG.md đầy đủ (bảng mean±std±CI, kiểm định PASS/artifact, so sánh trực diện với bảng RAMP mono trong BAO_CAO_TONG_HOP_MONOLITHIC.md §3: throughput có giữ 100% tới 400 msg/s không, WAN giảm bao nhiêu lần, latency nền 60s so với 48s của mono và có GIỮ PHẲNG khi mono nổ 167→779s không). TUYỆT ĐỐI không sửa logic đo; tuân thủ quy tắc đọc số ở đầu DO_DAC.md.`

## KB1-B — Scalability 1 GATEWAY (5 run)

Bật 1 gateway: `./demo.sh` → `c`. Lặp đúng 6 bước như KB1-A với `OUT_DIR=results/remeasure/kb1b`,
`LABEL=fog_kb1b_runN`. Tuỳ chọn tìm trần biên thật: thêm lượt với `HOUSES="40 80 120"`.

> 🤖 **PROMPT SAU KB1-B:**
> `Tôi đã đo xong 5 run KB1-B (fog, 1 gateway gánh cả 40 nhà) tại results/remeasure/kb1b/. Kiểm định như KB1-A, rồi viết BAO_CAO_KB1B_FOG.md tập trung trả lời: một thiết bị biên đơn lẻ (mô phỏng Pi) chịu được bao nhiêu msg/s trước khi gwcap bão hoà? So sánh kb1a vs kb1b (8 GW vs 1 GW) để chỉ ra scale-out biên hoạt động thế nào, và so với mono (sập tại 200 msg/s trên cloud 2 vCPU). Nếu có lượt HOUSES="40 80 120" thì xác định trần biên. Vẽ biểu đồ so sánh 3 cấu hình (mono / fog-1GW / fog-8GW). Tuân thủ quy tắc đọc số.`

## KB2-A / KB2-B — Offline Recovery (3 lần + 1 outage dài)
```bash
for r in 1 2 3; do
  CLOUD_IP=$CLOUD_IP KEY=~/.ssh/storm.pem OUTAGE_SEC=300 \
  OUT_DIR=results/remeasure/kb2a_run$r ./tools/kb2_offline_recovery.sh
done
CLOUD_IP=$CLOUD_IP KEY=~/.ssh/storm.pem OUTAGE_SEC=1800 \
OUT_DIR=results/remeasure/kb2a_long ./tools/kb2_offline_recovery.sh
```
Lặp cho 1 GW (`./demo.sh` → `c`) vào `kb2b_run*`.

> 🤖 **PROMPT SAU KB2:**
> `Tôi đã chạy xong kịch bản offline recovery (kb2a_run1-3 + kb2a_long, và kb2b_*). Hãy đọc kết quả, kiểm định logic (queue lên đúng lúc ngắt, drain sạch sau khi nối lại, 0 bản ghi trùng nhờ REPLACE INTO idempotent), tính thời gian phục hồi và tỉ lệ mất dữ liệu, viết BAO_CAO_KB2_FOG.md. Nhấn mạnh đối chiếu mono: mono mất WAN là mất TRẮNG dữ liệu (QoS0 raw không ai giữ), fog mất WAN thì store-and-forward giữ đủ — định lượng bằng số. Kiểm tra kịch bản outage dài 1800s xem giới hạn đĩa queue có lộ ra không.`

## ANOMALY — đánh giá định lượng cảnh báo biên
```bash
docker compose -f docker-compose.gateway.yml --profile multi logs -f --timestamps \
  | grep --line-buffered ' ALERT ' > results/remeasure/alerts.log &
BROKER=mqtt://localhost:1883 DURATION=600 N_SPIKES=20 HOUSES=0,1,2 \
GT_FILE=results/remeasure/anomaly_gt.json node tools/anomaly_eval.js
# xong: kill %1
python3 tools/anomaly_score.py results/remeasure/anomaly_gt.json results/remeasure/alerts.log 90
```

> 🤖 **PROMPT SAU ANOMALY:**
> `Tôi đã chạy xong đánh giá anomaly (anomaly_gt.json + alerts.log + kết quả anomaly_score). Hãy kiểm định và viết BAO_CAO_ANOMALY_FOG.md: precision/recall/F1/FPR/độ trễ phát hiện của EWMA z-score tại biên, ý nghĩa với người dùng smart home (cảnh báo thiết bị <1s tại biên so với mono phải chờ dữ liệu lên cloud xử lý — mà khi quá tải cloud trễ hàng phút thì cảnh báo vô dụng). Nêu giới hạn của phương pháp đánh giá.`

## KB-ADAPT — Demo vòng điều khiển MAPE-K (Cải tiến 11)

> Chạy SAU các kịch bản chuẩn. Mục tiêu: "suy giảm có kiểm soát" vs mono sụp đổ.

1. Bật adaptive: trong `.env.gateway` thêm `ADAPTIVE_FLUSH_ENABLED=true`, rồi:
   ```bash
   docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi --profile adaptive up -d
   docker logs -f fog-controller   # vòng M-A-P: vote=... → mode=...
   ```
2. Bắn tải vượt trần cloud (`HOUSES="40 80"` hoặc SPEED cao) và quan sát Prometheus:
   `fog_gateway_adaptive_mode` (0/1/2), `fog_gateway_flush_interval_effective_sec` (60→120→240),
   `sum(rate(topology_stats_failed[2m]))` cloud hạ sau khi giãn nhịp; hạ tải → tự về NORMAL.
3. Chạy 2 lần cùng tải để so: adaptive OFF vs ON (fail/s + e2e latency).
4. Tắt: bỏ env, `up -d` lại (controller thuộc profile `adaptive`, không gọi là không chạy).

> 🤖 **PROMPT SAU KB-ADAPT:**
> `Tôi đã chạy demo KB-ADAPT (2 lần cùng tải: adaptive OFF vs ON; log fog-controller + metrics adaptive_mode/flush_interval + fail cloud + latency). Hãy kiểm định vòng MAPE-K hoạt động đúng thiết kế (leo thang sau 2 nhịp, hạ từng bậc sau 8 nhịp, không dao động), định lượng: giảm bao nhiêu % tải đỉnh/fail tại cloud, đổi lấy độ tươi giảm từ ~60s xuống bao nhiêu, và có tự phục hồi không. Viết BAO_CAO_KB_ADAPT.md với time-series mode transitions, nhấn mạnh: mono về nguyên tắc KHÔNG THỂ có cơ chế này (không có tầng đệm điều khiển được giữa cảm biến và cloud).`

## KB-CHAOS — Chaos Engineering tầng biên (kiểm chứng resilience)

> Phương pháp đánh giá hiện đại (họ Chaos Monkey): giết ngẫu nhiên gateway TRONG LÚC có tải,
> đo hệ tự phục hồi. Kiểm chứng đồng thời Cải tiến 7 (self-healing) + 4 (store-and-forward).

```bash
# stack multi đang chạy + đang có tải (vd đang bắn 40 nhà steady):
CLOUD_IP=$CLOUD_IP KEY=~/.ssh/storm.pem DURATION=600 KILLS=5 ./tools/kb_chaos.sh
# ra: results/remeasure/chaos/chaos_<ts>.log — MTTR từng lần giết + queue enqueue/drain
```

> 🤖 **PROMPT SAU KB-CHAOS:**
> `Tôi đã chạy KB-CHAOS (log tại results/remeasure/chaos/). Hãy kiểm định và viết BAO_CAO_KB_CHAOS.md: MTTR từng lần giết gateway (kỳ vọng ≤45s nhờ healthcheck 15s×3), store-and-forward có giữ dữ liệu qua cái chết của container không (queue enqueued vs drained, completeness DB), và hệ quả với người dùng (dashboard có gián đoạn không). Đối chiếu mono: giết tiến trình Storm mono giữa tải thì mất gì? Đóng khung đây là thực hành Chaos Engineering — kiểm chứng resilience bằng thí nghiệm chủ động thay vì tin vào thiết kế.`

## ENERGY — Green Computing (chạy kèm bất kỳ phiên tải ổn định nào)
```bash
# trong lúc hệ đang chịu tải ổn định (vd giữa 1 run KB1) — KHÔNG ảnh hưởng phép đo:
CLOUD_IP=$CLOUD_IP KEY=~/.ssh/storm.pem DURATION=300 ./tools/energy_report.sh
# → W trung bình mỗi tầng, kWh/tháng, kgCO2/tháng (mô hình quy đổi ghi trong script)
```

> 🤖 **PROMPT SAU ENERGY:**
> `Tôi đã chạy energy_report (results/remeasure/energy_*.csv) trong lúc hệ fog chịu tải, và có thể chạy tương tự trên mono nếu cần đối chiếu. Hãy viết BAO_CAO_ENERGY.md: công suất/năng lượng/carbon từng tầng từ mẫu docker stats thật + mô hình quy đổi (Pi 2.7–11.6W, ~8.5W/vCPU cloud, lưới VN 0.72 kgCO2/kWh), ghép với docs/PHAN_TICH_CHI_PHI.md thành bức tranh chi phí + bền vững. Nêu rõ giới hạn mô hình quy đổi (threats to validity).`

---

## 🏁 CUỐI CÙNG — Gộp thành TÀI LIỆU TỔNG HỢP FOG + SO SÁNH 2 KIẾN TRÚC

> 🤖 **PROMPT TỔNG HỢP FOG** (sau khi xong mọi kịch bản trên):
> `Tôi đã hoàn thành toàn bộ kịch bản đo hệ Fog (kb1a, kb1b, kb2, anomaly, kb-adapt, kb-chaos, energy — các báo cáo con BAO_CAO_*.md và dữ liệu trong results/remeasure/). Hãy làm đúng như đã làm với hệ mono: viết results/remeasure/BAO_CAO_TONG_HOP_FOG.md hợp nhất — bức tranh một đoạn, hạ tầng & cấu hình đã kiểm chứng, quy tắc đọc số fog, bảng số liệu chốt từng kịch bản, bảng headline được phép trích nguyên văn, danh mục bằng chứng, phụ lục threats-to-validity (mọi artifact/sự cố đã gặp và cách xử lý). Kiểm tra chéo tính nhất quán giữa các kịch bản trước khi chốt số.`
>
> 🤖 **PROMPT SO SÁNH CUỐI (nguyên liệu đồ án):**
> `Bây giờ hãy ghép BAO_CAO_TONG_HOP_MONOLITHIC.md (repo stormsmarthome) với BAO_CAO_TONG_HOP_FOG.md và docs/PHAN_TICH_CHI_PHI.md thành BAO_CAO_SO_SANH_CUOI.md — tài liệu nguồn duy nhất cho đồ án: bảng so sánh từng trục (throughput/điểm gãy, độ tươi dữ liệu theo nấc, WAN, capacity 2 tầng, resilience offline+chaos, khả năng thích ứng MAPE-K, chi phí TCO + năng lượng/carbon), mỗi trục ghi rõ số hai bên + kết luận + trade-off trung thực (fog cõng 60s flush nên thua ở tải thấp; chi phí đầu tư Pi; độ phức tạp vận hành đã được bù bằng self-healing/CI). Vẽ các biểu đồ so sánh trực diện. Cuối cùng liệt kê các luận điểm chính cho slide bảo vệ kèm số dẫn chứng và nguồn file.`

---

## Ghi nhớ

- **Ba loại độ trễ — không bao giờ trộn trong một bảng:**
  1. `lat_*` trong summary = `bolts_execute_latency` cloud (gauge tham khảo);
  2. **`e2e_first_write`** (`LAT_KIND=first`, `firstWrittenAt − event_ts`) = **độ trễ SO SÁNH CHÍNH** giữa 2 kiến trúc;
  3. `e2e_last_write` (`LAT_KIND=last`) = artifact của ngữ nghĩa cumulative (row bị update liên tục) — chỉ minh hoạ, KHÔNG so hiệu năng.
- **latency_report LUÔN chạy TRƯỚC reset_fog.sh** (reset TRUNCATE DB).
- Trích latency theo nấc từ DB (run cuối mỗi KB, trước reset) — thay `<T0>` = `step_start` đầu tiên trong `steps_fog_runN.tsv`:
  ```bash
  ssh -i ~/.ssh/storm.pem ec2-user@$CLOUD_IP "docker exec cloud-mysql mysql -uuser1 -pUet123 iotdata_fog -N -B -e '
  SELECT LEAST(4,FLOOR((event_ts/1000-<T0>)/360)) AS step, COUNT(*),
         ROUND(AVG(updatedAt-event_ts)/1000,1), ROUND(MIN(updatedAt-event_ts)/1000,1), ROUND(MAX(updatedAt-event_ts)/1000,1)
  FROM fog_device_data WHERE event_ts/1000>=<T0> AND sliceGap=1 GROUP BY step ORDER BY step'"
  ```
- Sau khi đo xong tất cả + push git: có thể TẮT cả 2 EC2 (mọi bằng chứng đã về repo).
- Nhánh git: mono `remeasure-pipeline`, fog `sync-8-windows` — push khi đăng nhập đúng tài khoản GitHub.
