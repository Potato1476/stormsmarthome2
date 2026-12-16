#!/usr/bin/env bash
# ============================================================================
# OTEL-OVERHEAD-AB — chi phí của CHÍNH việc tracing lên thiết bị biên (Phase P5)
#
# Hai pha nối tiếp, CÙNG tải (40 nhà × SPEED msg/s), cùng thời lượng:
#   A  OTEL_ENABLED=false  (payload giống hệt bản trước P5)
#   B  OTEL_ENABLED=true, lấy mẫu OTEL_SAMPLE_RATIO (mặc định 0.05 = cấu hình đề xuất)
# Mỗi pha: khởi động lại 8 gateway với cấu hình tương ứng → chờ WARM s cho JVM
# ổn định → đo MEASURE s:
#   tup_per_s   rate(fog_gateway_tuples_processed_total) cộng 8 gateway
#   cpu%/mem    docker stats của gw-01..08 (lấy mẫu mỗi ~5 s, trung bình + đỉnh)
#   wan_kb/min  rx_bytes của cloud-mqtt trên EC2 (cùng điểm đo với KB1)
# Ngưỡng prompt: tracing làm tup_per_s giảm > 5% thì phải hạ tỉ lệ lấy mẫu.
#
# n = 1 mỗi pha. Throughput giữa các lần chạy chỉ dao động 1,0–1,1× (đo trên 9
# lần chạy baseline) nên so được với n=1; CPU/RAM thì không có baseline độ dao
# động — đọc kết quả với giới hạn đó.
#
# Dùng: CLOUD_IP=<ip> ./tools/otel_overhead_ab.sh
# Env:  WARM=120 MEASURE=480 SPEED=10 OTEL_SAMPLE_RATIO=0.05 KEY=~/.ssh/storm.pem
# ============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."
CLOUD_IP="${CLOUD_IP:?Cần CLOUD_IP}"
KEY="${KEY:-$HOME/.ssh/storm.pem}"
WARM="${WARM:-120}"; MEASURE="${MEASURE:-480}"; SPEED="${SPEED:-10}"
RATIO="${OTEL_SAMPLE_RATIO:-0.05}"
PROM="${PROM:-http://localhost:9090}"
OUT="${OUT:-results/remeasure/aiops/tracing}"; mkdir -p "$OUT"
CSV="$OUT/otel_overhead_ab.csv"
PUB_DIR="${PUB_DIR:-$HOME/iot-data-publisher}"
SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=no -o LogLevel=ERROR "ec2-user@$CLOUD_IP")

q() { curl -s --get "$PROM/api/v1/query" --data-urlencode "query=$1" \
      | python3 -c "import sys,json; r=json.load(sys.stdin)['data']['result']; print(r[0]['value'][1] if r else 'nan')"; }
wan_rx() { "${SSH[@]}" "docker exec cloud-mqtt cat /sys/class/net/eth0/statistics/rx_bytes"; }

phase() {  # $1 = tên pha, $2 = OTEL_ENABLED
  local name=$1 enabled=$2
  echo "[ab] ── pha $name: OTEL_ENABLED=$enabled ratio=$RATIO"
  OTEL_ENABLED=$enabled OTEL_SAMPLE_RATIO=$RATIO docker compose -f docker-compose.gateway.yml \
    --env-file .env.gateway --profile multi --profile tracing up -d --force-recreate \
    gw-01 gw-02 gw-03 gw-04 gw-05 gw-06 gw-07 gw-08 >/dev/null 2>&1
  local got; got=$(docker exec gw-01 sh -c 'tr "\0" "\n" < /proc/1/environ | grep ^OTEL_ENABLED=' || true)
  [[ "$got" == "OTEL_ENABLED=$enabled" ]] || { echo "[ab] gw-01 không nhận đúng cấu hình ($got)"; exit 1; }

  ( cd "$PUB_DIR" && BROKER_HOST=localhost SPEED="$SPEED" DURATION=$((WARM + MEASURE + 30)) \
      ./send_all.sh >/dev/null 2>&1 ) &
  local pub=$!
  sleep "$WARM"

  local t0 rx0 samples; t0=$(date +%s); rx0=$(wan_rx); samples=$(mktemp)
  while (( $(date +%s) - t0 < MEASURE )); do
    docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' \
      | grep -E '^gw-0[1-8] ' >> "$samples" || true
    sleep 5
  done
  local tup rx1; tup=$(q "sum(rate(fog_gateway_tuples_processed_total[$((MEASURE / 60))m]))"); rx1=$(wan_rx)
  wait "$pub" 2>/dev/null || true

  python3 - "$samples" "$name" "$enabled" "$tup" "$rx0" "$rx1" "$MEASURE" "$CSV" <<'PY'
import sys, re, statistics as st, os
f, name, enabled, tup, rx0, rx1, measure, csv = sys.argv[1:]
cpu, mem = [], []
def mib(s):
    v, u = re.match(r"([\d.]+)\s*([KMG]i?B)", s).groups(); v = float(v)
    return v / 1024 if u.startswith("K") else v * 1024 if u.startswith("G") else v
for line in open(f):
    p = line.split()
    cpu.append(float(p[1].rstrip('%'))); mem.append(mib(p[2]))
row = dict(phase=name, otel_enabled=enabled, tup_per_s=round(float(tup), 2),
           wan_kb_per_min=round((int(rx1) - int(rx0)) / 1024 / (int(measure) / 60), 1),
           gw_cpu_mean=round(st.fmean(cpu), 2), gw_cpu_max=round(max(cpu), 2),
           gw_mem_mean_mib=round(st.fmean(mem), 1), gw_mem_max_mib=round(max(mem), 1), n_samples=len(cpu))
new = not os.path.exists(csv)
with open(csv, "a") as g:
    if new: g.write(",".join(row) + "\n")
    g.write(",".join(str(v) for v in row.values()) + "\n")
print("[ab]", row)
PY
  rm -f "$samples"
}

rm -f "$CSV"
phase A false
phase B true
echo "[ab] → $CSV"
