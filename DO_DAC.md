# ĐO ĐẠC — HỆ FOG (QUY TRÌNH CHI TIẾT TỪNG BƯỚC, KHÔNG CẦN THAY THẾ SỐ)

> **Hạ tầng đã được cấu hình sẵn:**
> - Cloud fog (EC2): **CLOUD IP `52.74.153.60`** · Key SSH: `~/.ssh/storm.pem` · Storm UI: :8080 · Exporter: :8000
> - Gateway + Prometheus (:9090) + Grafana (:3000, admin/admin) + fog-controller chạy **LOCAL** (Docker Desktop)
> - Dữ liệu bắn từ thư mục: `~/iot-data-publisher` · Kết quả lưu vào: `results/remeasure/`
> - Đối chiếu hệ Mono tại: `~/stormsmarthome/results/remeasure/BAO_CAO_TONG_HOP_MONOLITHIC.md`
>
> ✅ **Trạng thái deploy hiện tại (Đã sẵn sàng):**
> - Môi trường Docker local đã được kích hoạt hoàn chỉnh. 8 Gateway, local-mqtt broker, fog-prometheus và fog-grafana đang chạy ổn định.
> - Topology `fog-cloud` đang **ACTIVE** trên EC2 cloud với cấu hình chuẩn:
>   `[WORKLOAD] windows=[1,5,10,15,20,30,60,120] forecast=true cloudMergeMode=batched flush=60s`.

---

## ⚖️ NGUYÊN TẮC CÔNG BẰNG (BẮT BUỘC)
- **8 cửa sổ gốc** `1,5,10,15,20,30,60,120` (gateway tạo 1–30 gồm cả 20; cloud suy ra 60,120) + **forecast bật**.
- **Cùng cỡ EC2** (2 vCPU/8GB) · **cùng bộ đo** `measure_ramp.sh`/`agg_runs.py` · **cùng publisher** SPEED=10.
- **Đo n=5 lần** cho mỗi kịch bản chuẩn, lấy trung bình mean ± std, KHÔNG tự ý loại bỏ lần chạy "xấu".
- **Adaptive (Cải tiến 11) phải TẮT** trong mọi kịch bản chuẩn (mặc định đã tắt trong `.env.gateway`) — chỉ bật khi chạy demo KB-ADAPT.

---

## 📏 QUY TẮC ĐỌC SỐ PHÍA FOG
- **Throughput chính** = `tup_per_s` (= `fog_gateway_tuples_processed_total`) — **msg/s thô tại gateway, so THẲNG với tải vào, không nhân hệ số fan-out** (khác mono). `gwcap_*` = capacity bolt biên.
- `cap_*` = capacity bolt cloud (exporter mr4x2 tráo tên — script đo đã tự bù đúng, ĐỪNG sửa).
- `spout_per_s`/`ack_per_s` phía fog đếm **batch** ở cloud (không phải msg) — chỉ dùng tham khảo.
- **Latency so sánh chéo chính** = `e2e_first_write` từ DB (`LAT_KIND=first`); cột `lat_*` trong summary và `complete_latency` chỉ tham khảo.
- Nếu counter đóng băng/flapping ở pha quá tải → đó là lỗi hiển thị của Storm UI/Exporter (đã gặp bên mono) — đánh dấu lại, không trích số 0 giả.

---

## 📸 CHÍNH SÁCH CHỤP ẢNH GRAFANA
- Số liệu tính toán lấy từ cả 5 run (file CSV).
- Ảnh chụp Grafana lấy ở **RUN đại diện (RUN 3)**, lưu vào thư mục `results/remeasure/<tên-kịch-bản>/img/` dưới tên `<tên-kịch-bản>_run3_<panel>.png`.
- Các panel cần chụp: *Throughput gateway*, *Queue store-and-forward*, *Capacity cloud*, *WAN traffic*, *(Adaptive: mode + flush interval nếu có)*.

---

## 0. PREFLIGHT & KIỂM TRA ĐẦU PHIÊN (Chỉ cần chạy 1 lần để xác minh)

Mở **Terminal A** tại `~/stormsmarthome2` và chạy:
```bash
KEY=~/.ssh/storm.pem ./tools/preflight.sh
```
*Kết quả kỳ vọng: `31 PASS / 1 WARN / 0 FAIL`. Warning về Prometheus chưa scrape được metrics cloud là bình thường khi chưa có dữ liệu.*

Khi dữ liệu đã bắt đầu chạy ~2 phút, kiểm tra tính đúng đắn của cửa sổ và tính không trùng lặp (idempotency) bằng cách chạy:
```bash
CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/verify_windows.sh
```

Tạo thông tin minh bạch về cấu hình tài nguyên:
```bash
STORM_UI=http://52.74.153.60:8080 TOPO=fog-cloud OUT=results/remeasure/parallelism_fog_cloud.csv ./tools/gen_parallelism.sh
SEED=42 ./tools/gen_manifest.sh
```

---

## KB1-A — Scalability 8 GATEWAY (Chế độ Phân tán - 5 Run)

Đảm bảo 8 Gateway đang chạy (nếu chưa, chạy lệnh dưới):
```bash
docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi up -d
```

### ➡️ RUN 1:
1. **Terminal A (Đo):**
   ```bash
   MODE=fog RUN_ID=1 OUT_DIR=results/remeasure/kb1a ./tools/measure_ramp.sh
   ```
2. **Terminal B (Khi Terminal A hiện thông báo `▶▶▶ BẮN DATA NGAY`):**
   ```bash
   cd ~/iot-data-publisher && STEP_DUR=360 ./ramp.sh
   ```
3. **Terminal A (Ngay khi kết thúc đo, trước khi reset):**
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_kb1a_run1 OUT_DIR=results/remeasure/kb1a ./tools/latency_report.sh
   ```
4. **Terminal A (Reset hệ thống chuẩn bị cho run tiếp theo):**
   ```bash
   CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
   docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi up -d
   ```

### ➡️ RUN 2:
1. **Terminal A (Đo):**
   ```bash
   MODE=fog RUN_ID=2 OUT_DIR=results/remeasure/kb1a ./tools/measure_ramp.sh
   ```
2. **Terminal B (Khi Terminal A hiện thông báo `▶▶▶ BẮN DATA NGAY`):**
   ```bash
   cd ~/iot-data-publisher && STEP_DUR=360 ./ramp.sh
   ```
3. **Terminal A (Ngay khi kết thúc đo, trước khi reset):**
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_kb1a_run2 OUT_DIR=results/remeasure/kb1a ./tools/latency_report.sh
   ```
4. **Terminal A (Reset hệ thống):**
   ```bash
   CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
   docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi up -d
   ```

### ➡️ RUN 3 (Chụp ảnh minh hoạ):
1. **Terminal A (Đo):**
   ```bash
   MODE=fog RUN_ID=3 OUT_DIR=results/remeasure/kb1a ./tools/measure_ramp.sh
   ```
2. **Terminal B (Khi Terminal A hiện thông báo `▶▶▶ BẮN DATA NGAY`):**
   ```bash
   cd ~/iot-data-publisher && STEP_DUR=360 ./ramp.sh
   ```
3. **Terminal A (Ngay khi kết thúc đo, trước khi reset):**
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_kb1a_run3 OUT_DIR=results/remeasure/kb1a ./tools/latency_report.sh
   ```
4. **Chụp ảnh Grafana của RUN 3:**
   - Mở liên kết Grafana hiển thị cuối Terminal A (ví dụ: `http://localhost:3000/?from=...&to=...`, tài khoản `admin / admin`).
   - Chụp ảnh màn hình các biểu đồ sau và lưu vào `results/remeasure/kb1a/img/`:
     - `kb1a_run3_throughput.png` (Throughput Gateway)
     - `kb1a_run3_queue.png` (Queue Store-and-Forward)
     - `kb1a_run3_capacity.png` (Capacity Cloud)
     - `kb1a_run3_wan.png` (WAN Traffic)
5. **Terminal A (Reset hệ thống):**
   ```bash
   CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
   docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi up -d
   ```

### ➡️ RUN 4:
1. **Terminal A (Đo):**
   ```bash
   MODE=fog RUN_ID=4 OUT_DIR=results/remeasure/kb1a ./tools/measure_ramp.sh
   ```
2. **Terminal B (Khi Terminal A hiện thông báo `▶▶▶ BẮN DATA NGAY`):**
   ```bash
   cd ~/iot-data-publisher && STEP_DUR=360 ./ramp.sh
   ```
3. **Terminal A (Ngay khi kết thúc đo, trước khi reset):**
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_kb1a_run4 OUT_DIR=results/remeasure/kb1a ./tools/latency_report.sh
   ```
4. **Terminal A (Reset hệ thống):**
   ```bash
   CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
   docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi up -d
   ```

### ➡️ RUN 5 (Run cuối + Trích độ trễ theo nấc):
1. **Terminal A (Đo):**
   ```bash
   MODE=fog RUN_ID=5 OUT_DIR=results/remeasure/kb1a ./tools/measure_ramp.sh
   ```
2. **Terminal B (Khi Terminal A hiện thông báo `▶▶▶ BẮN DATA NGAY`):**
   ```bash
   cd ~/iot-data-publisher && STEP_DUR=360 ./ramp.sh
   ```
3. **Terminal A (Ngay khi kết thúc đo, trước khi reset):**
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_kb1a_run5 OUT_DIR=results/remeasure/kb1a ./tools/latency_report.sh
   ```
4. **Terminal A (Trích latency theo từng nấc từ Database cloud - Chạy trực tiếp):**
   ```bash
   T0=$(head -n 2 results/remeasure/kb1a/steps_fog_run5.tsv | tail -n 1 | cut -f 2)
   ssh -i ~/.ssh/storm.pem ec2-user@52.74.153.60 "docker exec cloud-mysql mysql -uuser1 -pUet123 iotdata_fog -N -B -e \"SELECT LEAST(4,FLOOR((event_ts/1000-$T0)/360)) AS step, COUNT(*), ROUND(AVG(updatedAt-event_ts)/1000,1), ROUND(MIN(updatedAt-event_ts)/1000,1), ROUND(MAX(updatedAt-event_ts)/1000,1) FROM fog_device_data WHERE event_ts/1000>=$T0 AND sliceGap=1 GROUP BY step ORDER BY step\""
   ```
5. **Terminal A (Reset hệ thống):**
   ```bash
   CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
   ```

### ➡️ TỔNG HỢP KB1-A:
Chạy lệnh gộp kết quả cả 5 lần đo của KB1-A:
```bash
python3 tools/agg_runs.py mean results/remeasure/kb1a fog
```

---

## KB1-B — Scalability 1 GATEWAY (Chế độ Single-node - 5 Run)

Chuyển đổi sang môi trường 1 Gateway gánh cả 40 nhà (chạy tại **Terminal A**):
```bash
docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi down
docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile single up -d
```

### ➡️ RUN 1:
1. **Terminal A (Đo):**
   ```bash
   MODE=fog RUN_ID=1 OUT_DIR=results/remeasure/kb1b ./tools/measure_ramp.sh
   ```
2. **Terminal B (Khi Terminal A hiện `▶▶▶ BẮN DATA NGAY`):**
   ```bash
   cd ~/iot-data-publisher && STEP_DUR=360 ./ramp.sh
   ```
3. **Terminal A (Trước khi reset):**
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_kb1b_run1 OUT_DIR=results/remeasure/kb1b ./tools/latency_report.sh
   ```
4. **Terminal A (Reset hệ thống):**
   ```bash
   CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
   docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile single up -d
   ```

### ➡️ RUN 2:
1. **Terminal A (Đo):**
   ```bash
   MODE=fog RUN_ID=2 OUT_DIR=results/remeasure/kb1b ./tools/measure_ramp.sh
   ```
2. **Terminal B (Khi Terminal A hiện `▶▶▶ BẮN DATA NGAY`):**
   ```bash
   cd ~/iot-data-publisher && STEP_DUR=360 ./ramp.sh
   ```
3. **Terminal A (Trước khi reset):**
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_kb1b_run2 OUT_DIR=results/remeasure/kb1b ./tools/latency_report.sh
   ```
4. **Terminal A (Reset hệ thống):**
   ```bash
   CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
   docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile single up -d
   ```

### ➡️ RUN 3 (Chụp ảnh minh hoạ):
1. **Terminal A (Đo):**
   ```bash
   MODE=fog RUN_ID=3 OUT_DIR=results/remeasure/kb1b ./tools/measure_ramp.sh
   ```
2. **Terminal B (Khi Terminal A hiện `▶▶▶ BẮN DATA NGAY`):**
   ```bash
   cd ~/iot-data-publisher && STEP_DUR=360 ./ramp.sh
   ```
3. **Terminal A (Trước khi reset):**
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_kb1b_run3 OUT_DIR=results/remeasure/kb1b ./tools/latency_report.sh
   ```
4. **Chụp ảnh Grafana của RUN 3:**
   - Mở liên kết Grafana cuối Terminal A.
   - Chụp các biểu đồ lưu vào `results/remeasure/kb1b/img/`:
     - `kb1b_run3_throughput.png`
     - `kb1b_run3_queue.png`
     - `kb1b_run3_capacity.png`
     - `kb1b_run3_wan.png`
5. **Terminal A (Reset hệ thống):**
   ```bash
   CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
   docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile single up -d
   ```

### ➡️ RUN 4:
1. **Terminal A (Đo):**
   ```bash
   MODE=fog RUN_ID=4 OUT_DIR=results/remeasure/kb1b ./tools/measure_ramp.sh
   ```
2. **Terminal B (Khi Terminal A hiện `▶▶▶ BẮN DATA NGAY`):**
   ```bash
   cd ~/iot-data-publisher && STEP_DUR=360 ./ramp.sh
   ```
3. **Terminal A (Trước khi reset):**
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_kb1b_run4 OUT_DIR=results/remeasure/kb1b ./tools/latency_report.sh
   ```
4. **Terminal A (Reset hệ thống):**
   ```bash
   CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
   docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile single up -d
   ```

### ➡️ RUN 5 (Run cuối + Trích độ trễ theo nấc):
1. **Terminal A (Đo):**
   ```bash
   MODE=fog RUN_ID=5 OUT_DIR=results/remeasure/kb1b ./tools/measure_ramp.sh
   ```
2. **Terminal B (Khi Terminal A hiện `▶▶▶ BẮN DATA NGAY`):**
   ```bash
   cd ~/iot-data-publisher && STEP_DUR=360 ./ramp.sh
   ```
3. **Terminal A (Trước khi reset):**
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_kb1b_run5 OUT_DIR=results/remeasure/kb1b ./tools/latency_report.sh
   ```
4. **Terminal A (Trích latency theo từng nấc từ Database cloud - Chạy trực tiếp):**
   ```bash
   T0=$(head -n 2 results/remeasure/kb1b/steps_fog_run5.tsv | tail -n 1 | cut -f 2)
   ssh -i ~/.ssh/storm.pem ec2-user@52.74.153.60 "docker exec cloud-mysql mysql -uuser1 -pUet123 iotdata_fog -N -B -e \"SELECT LEAST(4,FLOOR((event_ts/1000-$T0)/360)) AS step, COUNT(*), ROUND(AVG(updatedAt-event_ts)/1000,1), ROUND(MIN(updatedAt-event_ts)/1000,1), ROUND(MAX(updatedAt-event_ts)/1000,1) FROM fog_device_data WHERE event_ts/1000>=$T0 AND sliceGap=1 GROUP BY step ORDER BY step\""
   ```
5. **Terminal A (Reset hệ thống):**
   ```bash
   CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
   ```

### ➡️ TỔNG HỢP KB1-B & TÌM TRẦN BIÊN THẬT (Tùy chọn):
1. Chạy gộp 5 lần đo của KB1-B:
   ```bash
   python3 tools/agg_runs.py mean results/remeasure/kb1b fog
   ```
2. **Đo trần biên thật (nấc tải 40, 80, 120 nhà):**
   - Đảm bảo đã link đủ 120 file nhà bên publisher (chỉ cần chạy một lần duy nhất):
     ```bash
     cd ~/iot-data-publisher/data-file
     for i in {40..119}; do ln -sf house-$((i%40)).csv house-$i.csv; done
     ```
   - Khởi động lại gateway profile single:
     ```bash
     cd ~/stormsmarthome2
     docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile single up -d
     ```
   - Terminal A (Đo):
     ```bash
     MODE=fog RUN_ID=boundary HOUSES="40 80 120" OUT_DIR=results/remeasure/kb1b ./tools/measure_ramp.sh
     ```
   - Terminal B (Khi Terminal A hiện `▶▶▶ BẮN DATA NGAY`):
     ```bash
     cd ~/iot-data-publisher && HOUSES="40 80 120" STEP_DUR=360 ./ramp.sh
     ```
   - Terminal A (Đo xong, trích xuất latency trước khi reset):
     ```bash
     MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_kb1b_boundary OUT_DIR=results/remeasure/kb1b ./tools/latency_report.sh
     ```
   - Reset hệ thống sau khi hoàn thành:
     ```bash
     CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
     ```

---

## KB2-A — Offline Recovery 8 GATEWAY (3 Run + 1 Outage Dài)

> ✅ **MỘT LỆNH MỖI RUN — script TỰ bắn data & TỰ dừng, không cần Terminal B, không Ctrl-C.**
> Mỗi run tự chạy hết (~11 phút): 3' warmup → 5' cắt mạng → ~1' phục hồi → 2' theo dõi.
> KB2 đo counter delta của queue (stability gate đảm bảo queue=0 lúc bắt đầu) nên
> **KHÔNG cần reset_fog giữa các run** — gateway để nguyên chạy suốt.

Khởi động 8 Gateway (một lần), rồi chạy lần lượt 4 lệnh dưới (chờ lệnh trước xong hẳn):
```bash
cd ~/stormsmarthome2
docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile single down
docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi up -d
```

```bash
# RUN 1 — cắt mạng 5 phút (tự chạy hết ~11')
OUTAGE_SEC=300 OUT_DIR=results/remeasure/kb2a_run1 CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/kb2_offline_recovery.sh
```
```bash
# RUN 2
OUTAGE_SEC=300 OUT_DIR=results/remeasure/kb2a_run2 CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/kb2_offline_recovery.sh
```
```bash
# RUN 3
OUTAGE_SEC=300 OUT_DIR=results/remeasure/kb2a_run3 CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/kb2_offline_recovery.sh
```
```bash
# RUN OUTAGE DÀI — cắt mạng 30 phút (tự chạy hết ~40', publisher tự nới DURATION theo outage)
OUTAGE_SEC=1800 OUT_DIR=results/remeasure/kb2a_long CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/kb2_offline_recovery.sh
```

> 💡 Sau mỗi run có thể dán **PROMPT 2** (kiểm run vừa đo) — xem `PROMPT_KIEM_DINH.md`.
> Muốn tự bắn data thủ công (không dùng auto): thêm `AUTO_PUBLISH=0` và chạy publisher ở terminal riêng.

---

## KB2-B — Offline Recovery 1 GATEWAY (3 Run + 1 Outage Dài)

Chuyển sang môi trường 1 Gateway, rồi chạy 4 lệnh (cùng dạng KB2-A, đổi `kb2a`→`kb2b`):
```bash
cd ~/stormsmarthome2
docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi down
docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile single up -d
```
```bash
OUTAGE_SEC=300  OUT_DIR=results/remeasure/kb2b_run1 CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/kb2_offline_recovery.sh
OUTAGE_SEC=300  OUT_DIR=results/remeasure/kb2b_run2 CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/kb2_offline_recovery.sh
OUTAGE_SEC=300  OUT_DIR=results/remeasure/kb2b_run3 CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/kb2_offline_recovery.sh
OUTAGE_SEC=1800 OUT_DIR=results/remeasure/kb2b_long CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/kb2_offline_recovery.sh
```
*(3 lệnh 5-phút có thể dán liền một lần — chúng chạy tuần tự tự động.)*

---


## ANOMALY — Đánh giá phát hiện bất thường tại Biên (2 Terminal)

Đảm bảo 8 Gateway đang hoạt động:
```bash
docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi up -d
```

1. **Terminal B (Ghi log cảnh báo của gateway ra file):**
   ```bash
   docker compose -f docker-compose.gateway.yml --profile multi logs -f --timestamps | grep --line-buffered ' ALERT ' > results/remeasure/alerts.log
   ```
2. **Terminal A (Chạy script tiêm bất thường và giả lập tải):**
   ```bash
   BROKER=mqtt://localhost:1883 DURATION=600 N_SPIKES=20 HOUSES=0,1,2 GT_FILE=results/remeasure/anomaly_gt.json node tools/anomaly_eval.js
   ```
3. **Terminal B:** Ngay khi Terminal A chạy xong (hiển thị dòng `DONE`), nhấn `Ctrl + C` để dừng quá trình ghi log.
4. **Terminal A (Chấm điểm độ chính xác):**
   ```bash
   python3 tools/anomaly_score.py results/remeasure/anomaly_gt.json results/remeasure/alerts.log 90
   ```

---

## KB-ADAPT — Vòng điều khiển tự động thích ứng MAPE-K (Cải tiến 11)

### ➡️ BƯỚC 1: Bật chế độ thích ứng Adaptive và giám sát controller
1. Tại **Terminal A**, kích hoạt tính năng trong file cấu hình `.env.gateway`:
   ```bash
   python3 -c "
   with open('.env.gateway', 'r') as f: content = f.read()
   content = content.replace('ADAPTIVE_FLUSH_ENABLED=false', 'ADAPTIVE_FLUSH_ENABLED=true')
   with open('.env.gateway', 'w') as f: f.write(content)
   "
   ```
2. Khởi động lại hệ thống tích hợp container `fog-controller`:
   ```bash
   docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi --profile adaptive up -d
   ```
3. **Terminal B (Theo dõi vòng MAPE-K ra quyết định):**
   ```bash
   docker logs -f fog-controller
   ```

### ➡️ BƯỚC 2: Chạy bài test tải cao (Kiểm chứng thích ứng ON)
1. **Terminal A (Đo thích ứng ON):**
   ```bash
   MODE=fog RUN_ID=adapt_on HOUSES="40 80" STEP_DUR=360 OUT_DIR=results/remeasure/kb_adapt ./tools/measure_ramp.sh
   ```
2. **Terminal B (Ngay khi Terminal A hiện `▶▶▶ BẮN DATA NGAY`):** Nhấn `Ctrl + C` để dừng xem logs, sau đó chạy publisher:
   ```bash
   cd ~/iot-data-publisher && HOUSES="40 80" STEP_DUR=360 ./ramp.sh
   ```
3. **Terminal A (Đo xong):** Trích xuất latency trước khi reset:
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_adapt_on OUT_DIR=results/remeasure/kb_adapt ./tools/latency_report.sh
   ```
4. Reset hệ thống:
   ```bash
   CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
   ```

### ➡️ BƯỚC 3: Tắt thích ứng để đo đối chứng (Kiểm chứng thích ứng OFF)
1. Tại **Terminal A**, tắt cấu hình thích ứng:
   ```bash
   python3 -c "
   with open('.env.gateway', 'r') as f: content = f.read()
   content = content.replace('ADAPTIVE_FLUSH_ENABLED=true', 'ADAPTIVE_FLUSH_ENABLED=false')
   with open('.env.gateway', 'w') as f: f.write(content)
   "
   ```
2. Khởi động lại hệ thống không có controller:
   ```bash
   docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi down
   docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi up -d
   ```
3. **Terminal A (Đo đối chứng):**
   ```bash
   MODE=fog RUN_ID=adapt_off HOUSES="40 80" STEP_DUR=360 OUT_DIR=results/remeasure/kb_adapt ./tools/measure_ramp.sh
   ```
4. **Terminal B (Khi Terminal A hiện `▶▶▶ BẮN DATA NGAY`):**
   ```bash
   cd ~/iot-data-publisher && HOUSES="40 80" STEP_DUR=360 ./ramp.sh
   ```
5. **Terminal A (Đo xong):** Trích xuất latency trước khi reset:
   ```bash
   MODE=fog LAT_KIND=first SSH_TARGET=ec2-user@52.74.153.60 KEY=~/.ssh/storm.pem LABEL=fog_adapt_off OUT_DIR=results/remeasure/kb_adapt ./tools/latency_report.sh
   ```
6. Reset hệ thống:
   ```bash
   CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/reset_fog.sh
   ```

---

## KB-CHAOS — Thử nghiệm Chaos Engineering tại Biên (Giết Container ngẫu nhiên)

> ✅ **MỘT LỆNH — script TỰ bắn tải nền & tự dừng, không cần Terminal B, không Ctrl-C.**

Đảm bảo 8 Gateway đang chạy, rồi chạy đúng 1 lệnh (tự chạy hết ~12 phút):
```bash
docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi up -d
DURATION=600 KILLS=5 CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem ./tools/kb_chaos.sh
```
*Script tự bắn tải 40 nhà, chờ 20s ổn định, giết ngẫu nhiên 5 gateway trong 600s, đo MTTR & self-healing, rồi tự tắt publisher.*

---

## ENERGY — Đo đạc điện năng tiêu thụ và lượng phát thải Carbon

*Thực hiện trong lúc hệ thống đang chịu tải ổn định ở bất kỳ kịch bản nào (ví dụ ở giữa nấc 40 nhà của KB1-A), chạy trực tiếp mà không gây ảnh hưởng tới phép đo.*

```bash
CLOUD_IP=52.74.153.60 KEY=~/.ssh/storm.pem DURATION=300 ./tools/energy_report.sh
```
*Kết quả xuất ra: `results/remeasure/energy_<timestamp>.csv` và hiển thị trực tiếp lượng điện năng quy đổi.*

---

## 🏁 BƯỚC TỔNG HỢP CUỐI CÙNG (Dành cho AI / Viết báo cáo)

Dưới đây là các câu lệnh dán trực tiếp vào chat AI để tự động đọc dữ liệu đo đạc và viết báo cáo hoàn chỉnh:

### 📄 Tổng hợp KB1-A:
> **Prompt:** `Tôi đã đo xong 5 run kịch bản KB1-A (fog, 8 gateway, ramp 1→40 nhà) tại results/remeasure/kb1a/. Hãy kiểm định số liệu như đã làm với hệ mono: đối chiếu counter thô trong ts_*.tsv tìm artifact (flap/đóng băng), kiểm tra WAN tuyến tính, tup_per_s (msg/s thô tại gateway — so THẲNG tải vào, không fan-out), gwcap và cap cloud, fail_per_s, và latency e2e_first_write. Vẽ bộ biểu đồ riêng từng khía cạnh (không chồng trục) vào img/, rồi viết BAO_CAO_KB1A_FOG.md đầy đủ (bảng mean±std±CI, kiểm định PASS/artifact, so sánh trực diện với bảng RAMP mono trong BAO_CAO_TONG_HOP_MONOLITHIC.md §3: throughput có giữ 100% tới 400 msg/s không, WAN giảm bao nhiêu lần, latency nền 60s so với 48s của mono và có GIỮ PHẲNG khi mono nổ 167→779s không). TUYỆT ĐỐI không sửa logic đo; tuân thủ quy tắc đọc số ở đầu DO_DAC.md.`

### 📄 Tổng hợp KB1-B:
> **Prompt:** `Tôi đã đo xong 5 run KB1-B (fog, 1 gateway gánh cả 40 nhà) tại results/remeasure/kb1b/. Kiểm định như KB1-A, rồi viết BAO_CAO_KB1B_FOG.md tập trung trả lời: một thiết bị biên đơn lẻ (mô phỏng Pi) chịu được bao nhiêu msg/s trước khi gwcap bão hoà? So sánh kb1a vs kb1b (8 GW vs 1 GW) để chỉ ra scale-out biên hoạt động thế nào, và so với mono (sập tại 200 msg/s trên cloud 2 vCPU). Nếu có lượt HOUSES="40 80 120" thì xác định trần biên. Vẽ biểu đồ so sánh 3 cấu hình (mono / fog-1GW / fog-8GW). Tuân thủ quy tắc đọc số.`

### 📄 Tổng hợp KB2:
> **Prompt:** `Tôi đã chạy xong kịch bản offline recovery (kb2a_run1-3 + kb2a_long, và kb2b_*). Hãy đọc kết quả, kiểm định logic (queue lên đúng lúc ngắt, drain sạch sau khi nối lại, 0 bản ghi trùng nhờ REPLACE INTO idempotent), tính thời gian phục hồi và tỉ lệ mất dữ liệu, viết BAO_CAO_KB2_FOG.md. Nhấn mạnh đối chiếu mono: mono mất WAN là mất TRẮNG dữ liệu (QoS0 raw không ai giữ), fog mất WAN thì store-and-forward giữ đủ — định lượng bằng số. Kiểm tra kịch bản outage dài 1800s xem giới hạn đĩa queue có lộ ra không.`

### 📄 Tổng hợp Anomaly:
> **Prompt:** `Tôi đã chạy xong đánh giá anomaly (anomaly_gt.json + alerts.log + kết quả anomaly_score). Hãy kiểm định và viết BAO_CAO_ANOMALY_FOG.md: precision/recall/F1/FPR/độ trễ phát hiện của EWMA z-score tại biên, ý nghĩa với người dùng smart home (cảnh báo thiết bị <1s tại biên so với mono phải chờ dữ liệu lên cloud xử lý — mà khi quá tải cloud trễ hàng phút thì cảnh báo vô dụng). Nêu giới hạn của phương pháp đánh giá.`

### 📄 Tổng hợp KB-Adapt:
> **Prompt:** `Tôi đã chạy demo KB-ADAPT (2 lần cùng tải: adaptive OFF vs ON; log fog-controller + metrics adaptive_mode/flush_interval + fail cloud + latency). Hãy kiểm định vòng MAPE-K hoạt động đúng thiết kế (leo thang sau 2 nhịp, hạ từng bậc sau 8 nhịp, không dao động), định lượng: giảm bao nhiêu % tải đỉnh/fail tại cloud, đổi lấy độ tươi giảm từ ~60s xuống bao nhiêu, và có tự phục hồi không. Viết BAO_CAO_KB_ADAPT.md với time-series mode transitions, nhấn mạnh: mono về nguyên tắc KHÔNG THỂ có cơ chế này (không có tầng đệm điều khiển được giữa cảm biến và cloud).`

### 📄 Tổng hợp KB-Chaos:
> **Prompt:** `Tôi đã chạy KB-CHAOS (log tại results/remeasure/chaos/). Hãy kiểm định và viết BAO_CAO_KB_CHAOS.md: MTTR từng lần giết gateway (kỳ vọng ≤45s nhờ healthcheck 15s×3), store-and-forward có giữ dữ liệu qua cái chết của container không (queue enqueued vs drained, completeness DB), và hệ quả với người dùng (dashboard có gián đoạn không). Đối chiếu mono: giết tiến trình Storm mono giữa tải thì mất gì? Đóng khung đây là thực hành Chaos Engineering — kiểm chứng resilience bằng thí nghiệm chủ động thay vì tin vào thiết kế.`

### 📄 Tổng hợp Energy:
> **Prompt:** `Tôi đã chạy energy_report (results/remeasure/energy_*.csv) trong lúc hệ fog chịu tải, và có thể chạy tương tự trên mono nếu cần đối chiếu. Hãy viết BAO_CAO_ENERGY.md: công suất/năng lượng/carbon từng tầng từ mẫu docker stats thật + mô hình quy đổi (Pi 2.7–11.6W, ~8.5W/vCPU cloud, lưới VN 0.72 kgCO2/kWh), ghép với docs/PHAN_TICH_CHI_PHI.md thành bức tranh chi phí + bền vững. Nêu rõ giới hạn mô hình quy đổi (threats to validity).`

### 📄 Hợp nhất Báo cáo và So sánh Cuối cùng:
> **Prompt 1 (Hợp nhất):** `Tôi đã hoàn thành toàn bộ kịch bản đo hệ Fog (kb1a, kb1b, kb2, anomaly, kb-adapt, kb-chaos, energy — các báo cáo con BAO_CAO_*.md và dữ liệu trong results/remeasure/). Hãy làm đúng như đã làm với hệ mono: viết results/remeasure/BAO_CAO_TONG_HOP_FOG.md hợp nhất — bức tranh một đoạn, hạ tầng & cấu hình đã kiểm chứng, quy tắc đọc số fog, bảng số liệu chốt từng kịch bản, bảng headline được phép trích nguyên văn, danh mục bằng chứng, phụ lục threats-to-validity (mọi artifact/sự cố đã gặp và cách xử lý). Kiểm tra chéo tính nhất quán giữa các kịch bản trước khi chốt số.`
>
> **Prompt 2 (So sánh chéo cho đồ án):** `Bây giờ hãy ghép BAO_CAO_TONG_HOP_MONOLITHIC.md (repo stormsmarthome) với BAO_CAO_TONG_HOP_FOG.md và docs/PHAN_TICH_CHI_PHI.md thành BAO_CAO_SO_SANH_CUOI.md — tài liệu nguồn duy nhất cho đồ án: bảng so sánh từng trục (throughput/điểm gãy, độ tươi dữ liệu theo nấc, WAN, capacity 2 tầng, resilience offline+chaos, khả năng thích ứng MAPE-K, chi phí TCO + năng lượng/carbon), mỗi trục ghi rõ số hai bên + kết luận + trade-off trung thực (fog cõng 60s flush nên thua ở tải thấp; chi phí đầu tư Pi; độ phức tạp vận hành đã được bù bằng self-healing/CI). Vẽ các biểu đồ so sánh trực diện. Cuối cùng liệt kê các luận điểm chính cho slide bảo vệ kèm số dẫn chứng và nguồn file.`

---

## Ghi nhớ bổ sung
- **`latency_report.sh` LUÔN chạy TRƯỚC khi gọi `reset_fog.sh`** (vì reset sẽ thực hiện lệnh `TRUNCATE DB`, làm mất hoàn toàn dữ liệu tính toán latency).
- Nhánh git làm việc: mono `remeasure-pipeline`, fog `sync-8-windows`. Sau khi đo xong, nhớ push lên GitHub để lưu trữ kết quả.
