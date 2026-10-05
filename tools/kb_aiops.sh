#!/usr/bin/env bash
# ============================================================================
# KB-AIOPS — đo vòng MAPE-K v2 (fog-aiops) với sự cố THẬT, KHÔNG injection.
#
# Đây là điểm khác biệt quyết định so với KB-ADAPT (kb_adapt.sh): controller v1
# theo dõi 2 metric cloud chết nên phải INJECT mode để demo. Engine v2 theo dõi
# tín hiệu gateway có phản hồi (queue depth, flush latency — kiểm chứng KB2),
# nên ở đây ta gây sự cố THẬT (dừng cloud MQTT = WAN outage) và đo engine TỰ:
#   phát hiện (MTTD) → leo thang mode → gateway giãn flush → mở incident Slack
#   → hồi phục → hạ thang → đóng incident.
#
#   Pha 1 (baseline): 300 s — engine học baseline (warmup 12 poll × 15 s)
#   Pha 2 (fault):    420 s — dừng container cloud-mqtt (outage thật)
#   Pha 3 (recovery): 420 s — bật lại, chờ hạ thang + đóng incident
#
# Dùng:  CLOUD_IP=<ip> KEY=~/.ssh/storm.pem ./tools/kb_aiops.sh
# ============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

CLOUD_IP="${CLOUD_IP:-52.74.153.60}"
KEY="${KEY:-$HOME/.ssh/storm.pem}"
PROM="${PROM:-http://localhost:9090}"
BASELINE_SEC="${BASELINE_SEC:-300}"
FAULT_SEC="${FAULT_SEC:-420}"
RECOVERY_SEC="${RECOVERY_SEC:-420}"
POLL_SEC="${POLL_SEC:-10}"
OUT_DIR="${OUT_DIR:-results/remeasure/aiops}"; mkdir -p "$OUT_DIR/img"
TL="$OUT_DIR/kb_aiops_$(date +%Y%m%d-%H%M%S).csv"
SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=8 "ec2-user@$CLOUD_IP")
COMPOSE="docker compose -f docker-compose.gateway.yml --env-file .env.gateway"

q(){ curl -s --get "$PROM/api/v1/query" --data-urlencode "query=$1" 2>/dev/null \
  | python3 -c "import sys,json
try: r=json.load(sys.stdin)['data']['result']; print(r[0]['value'][1] if r else 'nan')
except: print('nan')"; }

PUB_PID=""
cleanup(){
  [[ -n "$PUB_PID" ]] && kill "$PUB_PID" 2>/dev/null || true
  pkill -f "index.js.*-t iot-data" 2>/dev/null || true
  "${SSH[@]}" "docker start cloud-mqtt 2>/dev/null || true" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "╔════════════════════════════════════════════════════════════════╗"
echo "║ KB-AIOPS — MAPE-K v2, sự cố THẬT (~$(((BASELINE_SEC+FAULT_SEC+RECOVERY_SEC)/60))'): không injection      ║"
echo "╚════════════════════════════════════════════════════════════════╝"

echo "[aiops] Bật gateway adaptive + engine fog-aiops..."
ADAPTIVE_FLUSH_ENABLED=true $COMPOSE --profile multi --profile adaptive up -d --build >/dev/null 2>&1
sleep 8
[[ -x "$HOME/iot-data-publisher/send_all.sh" ]] && {
  PUB_DUR=$(( BASELINE_SEC + FAULT_SEC + RECOVERY_SEC + 60 ))
  echo "[aiops] Bắn tải nền 40 nhà (tự dừng ${PUB_DUR}s)..."
  ( cd "$HOME/iot-data-publisher" && BROKER_HOST=localhost SPEED=10 DURATION=$PUB_DUR ./send_all.sh ) \
    >"$OUT_DIR/kb_aiops_publisher.log" 2>&1 &
  PUB_PID=$!
}
sleep 10

echo "phase,epoch,t_rel,aiops_mode,queue_depth,flush_effective_sec,incidents_total" > "$TL"
T0=$(date +%s)
sample(){
  local ph="$1" e t mo qd fl it
  e=$(date +%s); t=$((e-T0))
  mo=$(q 'max(fog_aiops_mode)'); qd=$(q 'max(fog_gateway_store_queue_size)')
  fl=$(q 'max(fog_gateway_flush_interval_effective_sec)'); it=$(q 'max(fog_aiops_incidents_total)')
  echo "$ph,$e,$t,$mo,$qd,$fl,$it" >> "$TL"
  printf "  [%-8s t+%4ds] mode=%s queue=%s flush=%ss incidents=%s\n" \
    "$ph" "$t" "${mo%.*}" "${qd%.*}" "${fl%.*}" "${it%.*}"
}

echo "── PHA 1: BASELINE ${BASELINE_SEC}s (engine học baseline, kỳ vọng NORMAL) ──"
END=$(( $(date +%s) + BASELINE_SEC )); while (( $(date +%s) < END )); do sample BASELINE; sleep "$POLL_SEC"; done

echo "── PHA 2: FAULT — dừng cloud-mqtt (WAN outage THẬT, không injection) ──"
"${SSH[@]}" "docker stop cloud-mqtt" >/dev/null 2>&1 || echo "  (cảnh báo: không dừng được cloud-mqtt qua ssh)"
FAULT_AT=$(( $(date +%s) - T0 ))
END=$(( $(date +%s) + FAULT_SEC )); while (( $(date +%s) < END )); do sample FAULT; sleep "$POLL_SEC"; done

echo "── PHA 3: RECOVERY — bật lại cloud-mqtt, chờ hạ thang + đóng incident ──"
"${SSH[@]}" "docker start cloud-mqtt" >/dev/null 2>&1 || true
END=$(( $(date +%s) + RECOVERY_SEC )); while (( $(date +%s) < END )); do sample RECOVERY; sleep "$POLL_SEC"; done

echo ""
echo "════════ KẾT QUẢ ════════"
docker exec fog-aiops sh -c 'cat /data/incidents.jsonl 2>/dev/null' > "$OUT_DIR/kb_aiops_incidents.jsonl" || true
python3 - "$TL" "$FAULT_AT" <<'PY'
import csv, sys
rows = list(csv.DictReader(open(sys.argv[1])))
fault_at = int(sys.argv[2])
def f(r, k):
    try: return float(r[k])
    except: return float('nan')
detect = next((int(r['t_rel']) for r in rows
               if r['phase'] == 'FAULT' and f(r, 'aiops_mode') >= 1), None)
peak = max((f(r, 'aiops_mode') for r in rows if r['phase'] == 'FAULT'), default=0)
end_mode = f(rows[-1], 'aiops_mode')
flushes = {int(f(r, 'flush_effective_sec')) for r in rows
           if r['phase'] == 'FAULT' and f(r, 'flush_effective_sec') == f(r, 'flush_effective_sec')}
names = ['NORMAL', 'DEGRADED', 'CRITICAL']
print(f"Sự cố thật lúc t={fault_at}s (dừng cloud-mqtt)")
if detect is not None:
    print(f"AIOps TỰ phát hiện lúc t={detect}s  →  MTTD = {detect - fault_at}s (KHÔNG injection)")
else:
    print("⚠️ engine không leo thang trong pha FAULT")
print(f"Mode đỉnh: {names[int(peak)] if peak == peak else '?'} | flush hiệu dụng quan sát được trong FAULT: {sorted(flushes)}")
print(f"Mode cuối phiên: {names[int(end_mode)] if end_mode == end_mode else '?'}")
ok = detect is not None and peak >= 1 and end_mode == 0
print("✅ PASS: vòng MAPE-K TỰ khép kín với sự cố thật — phát hiện, leo thang, hạ thang."
      if ok else "⚠️ Chưa PASS — xem timeline và log: docker logs fog-aiops")
print(f"📁 timeline: {sys.argv[1]}")
PY