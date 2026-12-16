# Biến Raspberry Pi 3 thành Gateway biên thật

Tài liệu này dành cho tình huống: **Pi 3 đã vào được WiFi**, cần đưa nó thành một
gateway thật của hệ Fog thay cho container giả lập trên laptop.

Kiến trúc sau khi xong:

```
Publisher (laptop)  --raw 1883-->  Pi 3 [ pi-mqtt + gw-pi ]  --aggregated 1883-->  EC2 Cloud
                                        ^
                       Prometheus (laptop) scrape <IP_PI>:9091
```

Raw data chỉ đi trong LAN; chỉ kết quả tổng hợp ra WAN — đúng luận điểm của báo cáo.
Khác với `docker-compose.gateway.yml` (8 container bị `limits: 1g/1cpu` để *giả lập* Pi),
ở đây **phần cứng chính là giới hạn**, nên số đo không còn bị phản biện "1 vCPU của Mac
nhanh hơn 1 lõi ARM".

---

## 0. Điều kiện tiên quyết

| Mục | Yêu cầu | Cách kiểm tra |
|---|---|---|
| OS trên Pi | Raspberry Pi OS **64-bit** (Bookworm/Bullseye) | `uname -m` → `aarch64` |
| SSH | đã bật | `ssh pi@<IP_PI>` từ laptop |
| IP Pi | nên đặt **DHCP reservation** trên router | `hostname -I` trên Pi |
| EC2 Cloud | đang chạy, có `CLOUD_PUBLIC_IP` | `terraform output -raw cloud_public_ip` |
| Laptop | Docker Desktop đang chạy (cần buildx) | `docker info` |

> **Nếu `uname -m` ra `armv7l`** (OS 32-bit): image nền `eclipse-temurin:8-jre-jammy`
> không có bản armv7 → phải flash lại thẻ SD bằng Raspberry Pi OS 64-bit.
> Pi 3 Model B/B+ đều chạy được 64-bit.

Chưa bật SSH? Trên Pi: `sudo raspi-config` → *Interface Options* → *SSH* → *Enable*,
hoặc `sudo systemctl enable --now ssh`.

Tìm IP Pi từ laptop: `ping raspberrypi.local` hoặc xem bảng client của router.

---

## 1. Chuẩn bị Pi (chạy TRÊN PI, một lần)

```bash
# từ laptop
scp tools/pi_bootstrap.sh pi@<IP_PI>:~
ssh pi@<IP_PI> 'bash ~/pi_bootstrap.sh'
```

Script in thông tin phần cứng, cài Docker, **bật memory cgroup** và nâng swap lên 1 GB.

Hai điểm dễ sai mà script xử lý sẵn:

- **Memory cgroup mặc định TẮT trên kernel Raspberry Pi.** Không bật thì mọi
  `--memory` / `deploy.resources.limits` bị Docker bỏ qua *âm thầm* — số RAM đo được
  vô nghĩa. Script thêm `cgroup_memory=1 cgroup_enable=memory` vào `cmdline.txt`.
- **Swap mặc định chỉ 100 MB.** JVM 384 MB heap + mosquitto + OS trên 1 GB RAM rất
  sát trần; thiếu swap là bị OOM-killer giết container giữa lúc đo.

Sau đó **`sudo reboot`** (bắt buộc, để cgroup có hiệu lực), rồi SSH lại.

---

## 2. Deploy gateway (chạy TRÊN LAPTOP)

```bash
./tools/pi_deploy.sh pi@<IP_PI>
```

Script tự làm: phát hiện kiến trúc Pi qua SSH → `docker buildx` cross-build image ARM
trên laptop (~2 phút, thay vì 20–40 phút nếu build trên Pi và dễ hết RAM) →
`docker save | ssh docker load` (không cần Docker Hub) → đẩy
`docker-compose.pi.yml` + `mosquitto.conf` + `alert-routes.json` → sinh `.env.pi` từ
`.env.gateway` của laptop → `docker compose up -d` → **thêm job `fog-gateway-pi` vào
`prometheus.gateway.yml`** và restart Prometheus → chờ `<IP_PI>:9091/metrics` sống.

Tuỳ biến:

```bash
# Kịch bản KB3: 1 Pi thật gánh cả 40 nhà
HOUSE_IDS=0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,17,18,19,20,21,22,23,24,25,26,27,28,29,30,31,32,33,34,35,36,37,38,39 \
  ./tools/pi_deploy.sh pi@<IP_PI>

# Chỉ đẩy lại config, không build lại image
SKIP_BUILD=1 ./tools/pi_deploy.sh pi@<IP_PI>

# IP Cloud thủ công (không đọc .env.gateway)
CLOUD_IP=52.74.153.60 ./tools/pi_deploy.sh pi@<IP_PI>
```

---

## 3. Bơm dữ liệu và kiểm chứng

Publisher giờ trỏ vào broker **trên Pi**, không còn `localhost`:

```bash
cd ~/iot-data-publisher
BROKER_HOST=<IP_PI> MAX_HOUSE=4 ./send_all.sh      # 5 nhà, khớp HOUSE_IDS mặc định
BROKER_HOST=<IP_PI> ./send_all.sh                  # cả 40 nhà (kịch bản KB3)
```

Kiểm tra theo thứ tự:

```bash
ssh pi@<IP_PI> 'docker compose -f ~/fog-pi/docker-compose.pi.yml ps'   # 2 container Up
curl -s http://<IP_PI>:9091/metrics | grep fog_gateway_tuples_processed # phải tăng
ssh pi@<IP_PI> 'docker stats --no-stream'                              # CPU/RAM thật của Pi
```

- `http://localhost:9090/targets` → job **fog-gateway-pi = UP**
- `http://localhost:3000` → Grafana, dashboard `fog-vs-mono-001`; series của Pi có label
  `gateway_id="gw-pi"`, `device="raspberry-pi-3"`
- Cloud có nhận aggregated? `ssh -i <key> ubuntu@<CLOUD_IP> 'docker logs --tail 50 cloud-mqtt'`

---

## 4. Kịch bản đo chạy được ngay

| Kịch bản | Cách làm |
|---|---|
| **1 Pi thật, 5 nhà** — đối chiếu trực tiếp với gw-01 giả lập | mặc định của `pi_deploy.sh` |
| **KB3: 1 Pi thật gánh 40 nhà** | `HOUSE_IDS=0..39` + `BROKER_HOST=<IP_PI> ./send_all.sh` |
| **KB4: 1 Pi thật + 7 gateway giả lập** | Pi giữ `HOUSE_IDS=0,1,2,3,4`; trên laptop chạy `--profile multi` nhưng tắt `gw-01`, publisher bắn `MIN_HOUSE=5 MAX_HOUSE=39` vào `localhost` và `MAX_HOUSE=4` vào `<IP_PI>` |
| **KB2: mất kết nối Cloud** | `ssh <cloud> 'docker stop cloud-mqtt'` rồi theo dõi `fog_gateway_store_queue_size` của `gw-pi` — chứng minh store-and-forward chạy trên thiết bị thật |
| **Đo điện năng thật** | cắm Pi qua đồng hồ đo công suất USB; đây là số liệu mà bản giả lập không thể có |

---

## 5. Sự cố thường gặp

| Hiện tượng | Nguyên nhân & cách xử lý |
|---|---|
| `docker load` báo `no matching manifest` | Build sai kiến trúc → `PLATFORM=linux/arm64 ./tools/pi_deploy.sh …` |
| `gw-pi` restart liên tục | Hết RAM. `ssh pi@… 'docker logs gw-pi'`; hạ `JAVA_OPTS=-Xmx256m` trong `~/fog-pi/.env.pi` rồi `docker compose … up -d` |
| Prometheus target DOWN | IP Pi đổi (DHCP). Đặt reservation trên router, hoặc chạy lại `SKIP_BUILD=1 ./tools/pi_deploy.sh pi@<IP_MOI>` |
| Publisher không kết nối | Mosquitto chỉ `allow_anonymous` trong LAN — kiểm tra laptop và Pi **cùng subnet WiFi** (không phải mạng khách) |
| Throughput thấp bất thường, latency răng cưa | WiFi của Pi 3 (2.4 GHz, ~40 Mbps thực tế) là nút cổ chai, không phải CPU. Nếu đo nghiêm túc: cắm cáp Ethernet và ghi rõ trong báo cáo |
| Latency đột nhiên tăng vọt | Đang swap ra thẻ SD. Giảm số nhà hoặc giảm `-Xmx` |

> Khi viết báo cáo: nêu rõ Pi 3 nối **WiFi** hay **Ethernet**. Pi 3 chỉ có Fast
> Ethernet 100 Mbps dùng chung bus USB với WiFi — cả hai đều có thể thành nút cổ chai
> trước khi CPU chạm trần, và đó là một phát hiện đáng ghi, không phải lỗi.
