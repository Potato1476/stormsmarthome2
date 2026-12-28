#!/usr/bin/env bash
# ============================================================================
# BƯỚC 2 — build image cho ARM, đẩy sang Pi, chạy gateway. CHẠY TRÊN LAPTOP.
#
#   ./tools/pi_deploy.sh pi@192.168.1.50
#   HOUSE_IDS=0,1,...,39 ./tools/pi_deploy.sh pi@192.168.1.50   # KB3: 1 Pi 40 nhà
#
# Vì sao build trên laptop rồi đẩy sang, không build trên Pi?
#   Maven build Storm trên Pi 3 mất 20-40 phút và dễ hết RAM. buildx trên
#   laptop cross-build ra ARM trong ~2 phút. Không cần Docker Hub: dùng
#   `docker save` → scp → `docker load`.
#
# Biến môi trường:
#   PLATFORM   linux/arm64 | linux/arm/v7   (mặc định: tự phát hiện qua SSH)
#   HOUSE_IDS  danh sách nhà Pi phục vụ      (mặc định 0,1,2,3,4)
#   CLOUD_IP   IP EC2 Cloud                  (mặc định: đọc từ .env.gateway)
#   SKIP_BUILD=1  bỏ qua build, chỉ đẩy config + restart
# ============================================================================
set -euo pipefail

PI="${1:-}"
[[ -n "$PI" ]] || { echo "Dùng: $0 <user>@<ip-pi>   (ví dụ: $0 pi@192.168.1.50)"; exit 1; }

REPO_ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$REPO_ROOT"
REMOTE_DIR="fog-pi"
TAR=/tmp/fog-gateway-arm.tar
say() { echo "[pi-deploy] $*"; }

# ── 0) Kiểm tra SSH + kiến trúc Pi ──────────────────────────────────────────
say "Kiểm tra SSH tới $PI…"
ARCH=$(ssh -o ConnectTimeout=10 "$PI" 'uname -m') || { echo "Không SSH được vào $PI"; exit 1; }
case "$ARCH" in
  aarch64) DETECTED=linux/arm64 ;;
  armv7l)  DETECTED=linux/arm/v7 ;;
  *)       echo "Kiến trúc lạ: $ARCH — đặt PLATFORM thủ công"; exit 1 ;;
esac
PLATFORM="${PLATFORM:-$DETECTED}"
say "Pi arch = $ARCH → build cho $PLATFORM"
ssh "$PI" 'command -v docker >/dev/null' || { echo "Pi chưa có Docker — chạy tools/pi_bootstrap.sh trên Pi trước."; exit 1; }

# ── 1) IP Cloud ─────────────────────────────────────────────────────────────
CLOUD_IP="${CLOUD_IP:-$(grep -E '^CLOUD_PUBLIC_IP=' .env.gateway 2>/dev/null | cut -d= -f2 || true)}"
[[ -n "$CLOUD_IP" ]] || { echo "Không tìm được CLOUD_PUBLIC_IP. Truyền: CLOUD_IP=x.x.x.x $0 $PI"; exit 1; }
say "CLOUD_PUBLIC_IP = $CLOUD_IP"

# ── 2) Cross-build image ARM rồi nạp vào Pi ─────────────────────────────────
if [[ "${SKIP_BUILD:-0}" != "1" ]]; then
  # Builder `default` của Docker Desktop dùng driver "docker", KHÔNG xuất được
  # `-o type=docker,dest=…` (báo: "Docker exporter is not supported for the
  # docker driver"). Phải có builder driver docker-container.
  BUILDER="${BUILDER:-fog-builder}"
  if ! docker buildx inspect "$BUILDER" >/dev/null 2>&1; then
    say "Tạo buildx builder '$BUILDER' (driver docker-container)"
    docker buildx create --name "$BUILDER" --driver docker-container >/dev/null
  fi
  say "buildx cross-build fog-gateway cho $PLATFORM (builder=$BUILDER)…"
  docker buildx build --builder "$BUILDER" --platform "$PLATFORM" \
    -t fog-gateway:latest \
    -o "type=docker,dest=$TAR" \
    ./fog-gateway
  say "Đẩy image sang Pi ($(du -h "$TAR" | cut -f1)) — qua WiFi mất vài phút…"
  gzip -c "$TAR" | ssh "$PI" 'gunzip | docker load'
  rm -f "$TAR"
fi

# ── 3) Đẩy compose + config ─────────────────────────────────────────────────
say "Đồng bộ compose + config sang ~/$REMOTE_DIR"
ssh "$PI" "mkdir -p ~/$REMOTE_DIR/fog-gateway/mqtt ~/$REMOTE_DIR/fog-gateway/config"
scp -q docker-compose.pi.yml "$PI:~/$REMOTE_DIR/"
scp -q fog-gateway/mqtt/mosquitto.conf "$PI:~/$REMOTE_DIR/fog-gateway/mqtt/"
scp -q fog-gateway/config/alert-routes.json "$PI:~/$REMOTE_DIR/fog-gateway/config/"

# .env.pi sinh trực tiếp (mặc định giống mục Configuration trong README.md)
SLACK=$(grep -E '^SLACK_WEBHOOK_URL=' .env.gateway 2>/dev/null | cut -d= -f2- || true)
TMP_ENV=$(mktemp)
cat > "$TMP_ENV" <<ENV
CLOUD_PUBLIC_IP=$CLOUD_IP
CLOUD_MQTT_PORT=1883
GATEWAY_ID=gw-pi
HOUSE_IDS=${HOUSE_IDS:-0,1,2,3,4}
FLUSH_INTERVAL_SEC=60
GATEWAY_WINDOWS=1,5,10,15,20,30
JAVA_OPTS=-Xmx384m -XX:+UseSerialGC -Djava.awt.headless=true
SLACK_WEBHOOK_URL=$SLACK
ALERT_ENABLED=true
ALERT_HARD_CEILING_W=2500
ALERT_Z_THRESHOLD=3.0
ALERT_EWMA_ALPHA=0.3
ALERT_WARMUP=20
ALERT_COOLDOWN_SEC=60
ALERT_MIN_INTERVAL_MS=1000
ENV
scp -q "$TMP_ENV" "$PI:~/$REMOTE_DIR/.env.pi"
rm -f "$TMP_ENV"

# ── 4) Khởi động trên Pi ────────────────────────────────────────────────────
say "docker compose up trên Pi…"
ssh "$PI" "cd ~/$REMOTE_DIR && docker compose -f docker-compose.pi.yml --env-file .env.pi up -d"

# ── 5) Mở job Prometheus trỏ sang Pi (chạy ở laptop) ────────────────────────
PI_IP="${PI##*@}"
PROM=fog-monitoring/prometheus/prometheus.gateway.yml
if grep -q "job_name: 'fog-gateway-pi'" "$PROM"; then
  sed -i.bak -E "s|- targets: \['[^']*:9091'\]( *# PI)|- targets: ['$PI_IP:9091']\1|" "$PROM" && rm -f "$PROM.bak"
else
  cat >> "$PROM" <<EOF

  # ── Raspberry Pi 3 THẬT (gateway biên qua WiFi LAN) ──────────────────────────
  # Target do tools/pi_deploy.sh ghi. Pi phải được router cấp IP tĩnh (DHCP
  # reservation), nếu không IP đổi là Prometheus mất target.
  - job_name: 'fog-gateway-pi'
    static_configs:
      - targets: ['$PI_IP:9091']   # PI
        labels:
          tier: 'gateway'
          gateway_id: 'gw-pi'
          device: 'raspberry-pi-3'
EOF
fi
say "Prometheus target → $PI_IP:9091 (nạp lại cấu hình)"
docker restart fog-prometheus >/dev/null 2>&1 || say "fog-prometheus chưa chạy — bỏ qua"

# ── 6) Kiểm chứng ───────────────────────────────────────────────────────────
say "Chờ gateway mở cổng metrics (Pi 3 khởi động JVM chậm, ~60-90s)…"
for i in $(seq 1 30); do
  if curl -fsS --max-time 3 "http://$PI_IP:9091/metrics" >/dev/null 2>&1; then
    say "OK — $PI_IP:9091/metrics đã sống."
    break
  fi
  sleep 5
  [[ $i == 30 ]] && say "CHƯA thấy metrics. Xem log: ssh $PI 'docker logs -f gw-pi'"
done

cat <<EOF

[pi-deploy] XONG. Việc còn lại:
  1. Bơm dữ liệu vào broker TRÊN PI (không phải localhost nữa):
       cd ~/iot-data-publisher && BROKER_HOST=$PI_IP MAX_HOUSE=4 ./send_all.sh
  2. Kiểm tra số liệu:  http://localhost:9090/targets   (job fog-gateway-pi = UP)
                        http://localhost:3000           (Grafana)
  3. Log gateway:       ssh $PI 'docker logs -f gw-pi'
  4. Tài nguyên thật:   ssh $PI 'docker stats --no-stream'
EOF
