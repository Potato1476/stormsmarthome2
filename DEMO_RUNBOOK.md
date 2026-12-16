# Kịch bản demo bảo vệ — các lệnh chạy

Tất cả lệnh chạy trong terminal **bash/zsh tại thư mục gốc repo**:

```bash
cd ~/stormsmarthome2
```

---

## 0. Trước giờ demo ~10 phút

```bash
./demo.sh 0
```

- Tự làm: bật EC2 (security group đang mở 0.0.0.0/0 nên đổi mạng không cần cập nhật IP), bật dịch vụ cloud, nộp topology, bật 8 gateway, bật publisher DEBS.
- An toàn khi hệ thống đang chạy sẵn — chỉ kiểm tra và bật lại phần nào đang tắt.
- Mỗi lần chạy lệnh này publisher được khởi động lại và chạy **3 giờ** (setup in giờ dừng) → chạy lệnh này trong vòng 3 giờ trước khi demo.
- Kết thúc bằng dòng `SẴN SÀNG — mở 4 tab`.

**Mở sẵn 4 tab:**

| Tab | Địa chỉ |
|---|---|
| Grafana | http://localhost:3000 (admin / admin) — trang chủ **Tổng quan vận hành** |
| Storm UI | http://13.55.158.135:8080 |
| Web chủ nhà | http://13.55.158.135:9000 (tài khoản trong `.env.demo`) |
| Slack | kênh mặc định + kênh nhà 1 + kênh nhà 3 |

---

## Các bước demo (theo thứ tự trình bày)

> Thiếu thời gian: chỉ chạy **① ② ③ ⑤** — phần cốt lõi.
> Có thể dùng menu tương tác: `./demo.sh` (bấm số từng bước).

### ① Kiến trúc đang chạy — 32 bolt còn 2 bolt (~10 s)

```bash
./demo.sh 1
```

Thấy: 8 gateway, tổng ~250 bản tin/s · cloud chỉ còn 1 bolt `bolt-cloud-merge` · 40/40 nhà có dữ liệu trong DB.

### ② Bản tin thô bị drop tại gateway (~2–3 phút)

```bash
./demo.sh 2
```

Thấy: phát 10 bản tin thô → lô gửi lên cloud chỉ còn **1 bản ghi (count, sum)** mỗi cửa sổ, 6 cửa sổ đều `✔` khớp trung bình · so sánh byte qua WAN Monolithic vs Fog.

### ③ Mất WAN 90 s — lưu tạm và chuyển tiếp (~4–5 phút)

```bash
./demo.sh 3
```

Thấy: hàng đợi tăng trong lúc mất WAN → xả về 0 khi có lại · **mất 0 lô** · DB không hụt phút nào · 0 dòng trùng.
Gợi ý: mở Grafana **Tổng quan vận hành** song song — đồ thị "Hàng đợi store-and-forward" dâng lên rồi xả về 0.

### ④ Tự phục hồi khi gateway crash (~15 s)

```bash
./demo.sh 4
```

Thấy: `kill -SEGV` gw-05 → tự khởi động lại, HEALTHY sau ~6 s (đồ án: MTTR 6,6 s).
Nếu AIOps engine đang chạy (bước 0 bật sẵn): Slack kênh vận hành nhận 🔴 **NGỪNG PHỤC VỤ** (chẩn đoán: crash, Docker
đang dựng lại) rồi 🟢 **ĐÃ HOẠT ĐỘNG LẠI** sau ~6 s. Engine bắt crash qua `RestartCount` của Docker, nên crash
ngắn lọt giữa hai lần Prometheus scrape vẫn được báo. Chọn `VICTIM=gw-01 ./demo.sh 4` để **kênh nhà 1 và nhà 3**
cũng nhận tin (gw-01 phục vụ nhà 0–4) — đó là "báo cho người dùng".

### ⑤ Cảnh báo tại gateway → Slack (~1 phút)

```bash
./demo.sh 5
```

Thấy: 3/3 kịch bản đúng — A quá tải 4000 W → CRITICAL (kênh nhà 1) · B thiết bị 2800 W ổn định → không báo · C tủ lạnh 120 → 720 W → WARNING (kênh nhà 3). Mở Slack cho hội đồng xem tin nhắn thật.
⚠️ ~3 phút sau Slack nhận thêm 3 cảnh báo **"device silent"** (plug 90/91/92) — đó là kênh SILENCE phát hiện thiết bị thử ngừng gửi, đúng thiết kế.

### ⑥ Ứng dụng web + trợ lý AI (~15 s)

```bash
./demo.sh 6
```

Tự mở trình duyệt trang web chủ nhà, hỏi trợ lý "Hôm nay thiết bị nào tốn điện nhất…".
Câu hỏi lặp lại trong ngày sẽ trả từ bộ đệm (không tốn lượt).

### ⑦ (Dự phòng) MAPE-K — giãn chu kỳ gửi lô (~40 s)

```bash
./demo.sh 7
```

Thấy: phát lệnh CRITICAL → 8 gateway giãn chu kỳ 60 → 240 s · phát NORMAL → về 60 s.
Mở song song **http://localhost:9109/topology**: khi CRITICAL, cạnh "cửa sổ tinh 1/5/10' → hoãn" từ bolt-ingest
xuống **Hàng đợi lưu tạm** sáng vàng (nhãn "AIOps dời về biên"), cạnh xả lên mây bị chặn ("xả bị giữ"), GZIP lên mức 9,
bolt-cloud-merge gắn nhãn "AIOps giãn ×4".
Khi engine đang chạy, lệnh đi qua kênh ghi đè của người vận hành (`/data/override_mode`), header ghi
"NGƯỜI VẬN HÀNH GHI ĐÈ → CRITICAL".

### ⑧ AIOps tự khắc phục gateway TREO (~60 s)

```bash
./demo.sh 8          # VICTIM=gw-05 ./demo.sh 8 để chọn gateway khác
```

Thấy (bảng in theo từng 3 s): SIGSTOP gw-03 → cột **Docker vẫn `running/healthy`** suốt thời gian treo
(healthcheck TCP qua vì kernel tự bắt tay hộ, restart policy chỉ xét exit) · Prometheus `up=0` ·
engine SUSPECT → sau 30 s xác nhận + probe HTTP hỏng → REMEDIATING (restart) → HEALTHY. Đo 16/12: **hồi phục 49–62 s**;
không có engine thì treo vô thời hạn. Slack: 🔴 "NGỪNG PHỤC VỤ" (chẩn đoán treo, đang restart) → 🟢 "ĐÃ HOẠT ĐỘNG LẠI",
ở kênh vận hành và kênh riêng của các nhà gateway đó phục vụ (`VICTIM=gw-01` → nhà 1, nhà 3).
Cột GatewayDown hiện `suppressed`: Alertmanager nín cảnh báo trùng vì engine đang giữ sự cố
(engine chết → GatewayDown tự báo lại).

Ý để nói: **3 tầng phục hồi** — ④ crash: Docker (6 s) · ⑧ treo: AIOps (~1 phút) · hết ngân sách 3 lần/giờ,
container mất, gateway ở máy khác (Pi): leo thang Slack cho người, kèm chẩn đoán. Engine **không bao giờ**
restart dựa trên một nguồn: Prometheus đỏ mà probe HTTP xanh ⇒ đứt đường giám sát ⇒ không đụng gateway khoẻ.

Trang **http://localhost:9109/topology** (để mở suốt buổi): đồ thị luồng xử lý kiểu Storm UI —
thiết bị → spout-rawdata (bỏ số đo tích luỹ kWh) → bolt-ingest (gộp, bản tin thô dừng tại biên) → GZIP → WAN →
cloud-mqtt → spout-aggregated → bolt-cloud-merge → MySQL → web; số liệu biên từ Prometheus từng gateway, số liệu mây
từ REST API Storm UI. Ô chọn "Xem" hoặc bấm ô gateway để xem riêng một gateway (5 nhà).

Bảo trì một gateway mà không để engine bật lại:
`docker exec fog-aiops sh -c 'echo gw-03 >> /data/maintenance'` (xoá dòng đó khi xong).

---

## Sau demo — tắt hết (tránh tốn tiền EC2)

```bash
./demo.sh 9
```

Thứ tự: dừng gateway → dừng publisher → gỡ dữ liệu thiết bị thử → dừng dịch vụ cloud → tắt EC2.

**Sau buổi bảo vệ — đóng lại security group** (đang mở 0.0.0.0/0 cho cả SSH, MQTT, Storm UI):

```bash
cd infrastructure/terraform
sed -i '' -E "s|^your_ip_cidr *=.*|your_ip_cidr  = \"$(curl -s https://checkip.amazonaws.com)/32\"|" terraform.tfvars
terraform apply -auto-approve
```

---

## Tập dượt nhanh

```bash
./demo.sh rehearse      # chạy liền ①→⑦, ~10 phút (⑧ chạy riêng: ./demo.sh 8)
```

## Khi có sự cố

| Triệu chứng | Lệnh |
|---|---|
| Không vào được Storm UI, web | `./demo.sh 0` (EC2 đang mở mọi IP — kiểm tra EC2 đã bật chưa) |
| Storm UI báo lỗi / topology không ACTIVE | `./demo.sh 0` (tự restart Nimbus, nộp lại topology) |
| Bước ① báo 0 bản tin/s (publisher đã dừng) | `./demo.sh 0` |
| Kiểm tra gateway | `docker ps --format '{{.Names}} {{.Status}}' \| grep gw-` |
| Xem log một gateway | `docker logs --tail 30 gw-01` |
| Dữ liệu thiết bị thử lẫn vào web | `bash tools/demo/clean_test_devices.sh` |

Báo cáo các lần chạy lưu tại `results/demo/` và `results/alert_proof/`.

## Hệ giám sát (xem thêm `fog-monitoring/README.md`)

| Dashboard Grafana | Dùng khi |
|---|---|
| Tổng quan vận hành | Mở suốt buổi demo: gateway, luồng dữ liệu, cảnh báo, tài nguyên, log lỗi |
| Log tập trung | Hội đồng hỏi "log ở đâu?" — chọn LokiEdge/LokiCloud, lọc service/mức |
| Hệ giám sát, cảnh báo & trace | Trace end-to-end gateway → cloud (bấm Trace ID) |
| Container & máy chủ | CPU/RAM từng gateway so với giới hạn Pi 3 (1 vCPU / 1 GB) |
