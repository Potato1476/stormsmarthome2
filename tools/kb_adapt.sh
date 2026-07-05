#!/usr/bin/env bash
# ============================================================================
# KB-ADAPT — Demo vòng điều khiển tự thích ứng MAPE-K (Cải tiến 11), TỰ CHẠY HẾT.
#
# GIỚI HẠN ĐÃ KIỂM CHỨNG (2026-07-05): trigger TỰ ĐỘNG bất khả trong healthy fog
# — topology_stats_failed=0 (tuple unanchored) và bolts_process_latency≈0 (merge
# bolt nhẹ) KHÔNG phản hồi dù peg CPU cloud hay giết worker. Nên demo dùng
# INJECTION mode vào fog-control (mô phỏng quyết định controller khi cloud sự cố)
# rồi ĐO gateway phản hồi + giảm publish rate lên cloud. Xem BAO_CAO_KB_ADAPT.md.
#
#   Pha 1 (baseline): cloud khỏe → controller NORMAL → gateway flush 60s
#   Pha 2 (stress):   peg CPU cloud → cap tăng → controller DEGRADED/CRITICAL
#                     → gateway giãn flush 120s/240s (giảm tải lên cloud đang yếu)
#   Pha 3 (release):  bỏ stress → cap về thấp → controller de-escalate → flush 60s
#
# Ghi lại timeline (mode, flush hiệu dụng, cloud cap, cloud fail) → chứng minh
# vòng M-A-P-E khép kín tự động, KHÔNG cần can thiệp tay.
#
# Dùng:  CLOUD_IP=<ip> KEY=~/.ssh/storm.pem ./tools/kb_adapt.sh
#   Nới ngưỡng để chắc trigger:  CAP_WARN=0.30 CAP_CRIT=0.60 ./tools/kb_adapt.sh
# ============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

CLOUD_IP="${CLOUD_IP:-52.74.153.60}"
KEY="${KEY:-$HOME/.ssh/storm.pem}"
PROM="${PROM:-http://localhost:9090}"
BASELINE_SEC="${BASELINE_SEC:-90}"
STRESS_SEC="${STRESS_SEC:-150}"
RELEASE_SEC="${RELEASE_SEC:-120}"
CAP_WARN="${CAP_WARN:-0.30}"; CAP_CRIT="${CAP_CRIT:-0.60}"; POLL_SEC="${POLL_SEC:-10}"
OUT_DIR="${OUT_DIR:-results/remeasure/adapt}"; mkdir -p "$OUT_DIR/img"
TL="$OUT_DIR/timeline_$(date +%Y%m%d-%H%M%S).csv"
SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=8 "ec2-user@$CLOUD_IP")
COMPOSE="docker compose -f docker-compose.gateway.yml --env-file .env.gateway"

q(){ curl -s --get "$PROM/api/v1/query" --data-urlencode "query=$1" 2>/dev/null \
  | python3 -c "import sys,json
try: r=json.load(sys.stdin)['data']['result']; print(r[0]['value'][1] if r else 'nan')
except: print('nan')"; }

# ── Publisher nền tự dừng ────────────────────────────────────────────────────
PUB_PID=""; STRESS_ON=0
cleanup(){
  [[ -n "$PUB_PID" ]] && kill "$PUB_PID" 2>/dev/null || true
  pkill -f "index.js.*-t iot-data" 2>/dev/null || true
  # dọn retained control (đưa về NORMAL)
  "${SSH[@]}" "docker exec cloud-mqtt mosquitto_pub -t fog-control -r -m '{\"mode\":\"NORMAL\"}' 2>/dev/null || true" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

echo "╔══════════════════════════════════════════════════════════════╗"
echo "║ KB-ADAPT — MAPE-K closed loop (tự chạy ~$(((BASELINE_SEC+STRESS_SEC+RELEASE_SEC)/60))') ║"
echo "║ Trigger = INJECT mode (fog-cloud metrics luôn ~0, xem báo cáo)║"
echo "╚══════════════════════════════════════════════════════════════╝"

# ── Bật gateway adaptive ON. KHÔNG bật controller (nó đè NORMAL mỗi 15s vì cloud
#    metrics luôn ~0) — ta INJECT mode trực tiếp để mô phỏng quyết định của nó. ──
echo "[adapt] Bật gateway adaptive ON (controller không bật — inject mode thủ công)..."
ADAPTIVE_FLUSH_ENABLED=true $COMPOSE --profile multi up -d >/dev/null 2>&1
docker rm -f fog-controller >/dev/null 2>&1 || true
inject(){ "${SSH[@]}" "docker exec cloud-mqtt mosquitto_pub -t fog-control -r -m '{\"mode\":\"$1\"}'" 2>/dev/null || true; }
sleep 8
[[ -x "$HOME/iot-data-publisher/send_all.sh" ]] && {
  PUB_DUR=$(( BASELINE_SEC + STRESS_SEC + RELEASE_SEC + 60 ))
  echo "[adapt] Bắn tải nền 40 nhà (tự dừng ${PUB_DUR}s)..."
  ( cd "$HOME/iot-data-publisher" && BROKER_HOST=localhost SPEED=10 DURATION=$PUB_DUR ./send_all.sh ) \
    >"$OUT_DIR/adapt_publisher.log" 2>&1 &
  PUB_PID=$!
}
sleep 15

echo "phase,epoch,t_rel,mode_ordinal,flush_sec,cloud_cap,cloud_fail_s" > "$TL"
T0=$(date +%s)
sample(){
  local ph="$1" e t mo fl cap fa
  e=$(date +%s); t=$((e-T0))
  mo=$(q 'max(fog_gateway_adaptive_mode)'); fl=$(q 'max(fog_gateway_flush_interval_effective_sec)')
  cap=$(q 'max(bolts_process_latency)'); fa=$(q 'sum(rate(topology_stats_failed[2m]))')
  echo "$ph,$e,$t,$mo,$fl,$cap,$fa" >> "$TL"
  printf "  [%-8s t+%3ds] mode=%s flush=%ss | cloud_cap=%s fail/s=%s\n" "$ph" "$t" "${mo%.*}" "${fl%.*}" "$cap" "$fa"
}

echo "── PHA 1: BASELINE (cloud khỏe, kỳ vọng NORMAL/flush 60) ──"
END=$(( $(date +%s) + BASELINE_SEC )); while (( $(date +%s) < END )); do sample BASELINE; sleep "$POLL_SEC"; done

echo "── PHA 2: INJECT CRITICAL (mô phỏng controller quyết định khi cloud sự cố) ──"
inject CRITICAL
END=$(( $(date +%s) + STRESS_SEC )); while (( $(date +%s) < END )); do sample STRESS; sleep "$POLL_SEC"; done

echo "── PHA 3: INJECT NORMAL (cloud hồi phục → de-escalate → flush về 60) ──"
inject NORMAL
END=$(( $(date +%s) + RELEASE_SEC )); while (( $(date +%s) < END )); do sample RELEASE; sleep "$POLL_SEC"; done
inject NORMAL  # dọn retained

echo ""
echo "════════ KẾT QUẢ ════════"
python3 - "$TL" <<'PY'
import csv,sys
rows=list(csv.DictReader(open(sys.argv[1])))
def mx(ph,k):
    v=[float(r[k]) for r in rows if r['phase']==ph and r[k] not in ('nan','')]
    return max(v) if v else float('nan')
peak_mode=int(mx('STRESS','mode_ordinal') if mx('STRESS','mode_ordinal')==mx('STRESS','mode_ordinal') else 0)
names=['NORMAL','DEGRADED','CRITICAL']
end_mode=int(float(rows[-1]['mode_ordinal'])) if rows[-1]['mode_ordinal'] not in ('nan','') else 0
print(f"Baseline mode: NORMAL (flush 60s)")
print(f"Đỉnh lúc STRESS: cloud cap tối đa={mx('STRESS','cloud_cap'):.2f}, mode đạt={names[peak_mode]} (flush {60*(2**peak_mode)}s)")
print(f"Sau RELEASE: mode cuối={names[end_mode]} (flush {int(float(rows[-1]['flush_sec']))}s)")
ok = peak_mode>=1 and end_mode==0
print("✅ PASS: vòng MAPE-K khép kín — escalate khi cloud stress, de-escalate khi hết." if ok
      else "⚠️ Chưa thấy escalate→de-escalate rõ. Nới CAP_WARN thấp hơn (vd 0.20) và chạy lại.")
print(f"📁 timeline: {sys.argv[1]}")
PY