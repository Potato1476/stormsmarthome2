#!/usr/bin/env bash
# ============================================================================
# KB-CHAOS — Chaos Engineering cho tầng biên (phương pháp đánh giá hiện đại,
# cùng họ với Netflix Chaos Monkey): trong lúc hệ đang chịu tải, GIẾT ngẫu
# nhiên các gateway container và ĐO xem hệ tự phục hồi thế nào.
#
# Kiểm chứng đồng thời 3 cải tiến:
#   • Cải tiến 7  (self-healing): Docker healthcheck + restart kéo gateway dậy
#   • Cải tiến 4  (store-and-forward): dữ liệu trong lúc chết không mất
#   • Cải tiến 11 (MAPE-K, nếu bật): hệ điều tiết khi năng lực biên hụt
#
# Đo được:
#   - MTTR từng lần giết (giây, từ docker events / health status)
#   - Số batch queue lên rồi drain về 0 (Prometheus)
#   - Completeness: tổng msg publisher gửi vs bản ghi cửa sổ 1' trong DB
#
# Dùng (khi stack multi đang chạy + đang có tải):
#   CLOUD_IP=<ip> KEY=~/.ssh/storm.pem DURATION=600 KILLS=5 ./tools/kb_chaos.sh
# Env: TARGET_PREFIX=gw-  OUT_DIR=results/remeasure/chaos  PROM=http://localhost:9090
# ============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

DURATION="${DURATION:-600}"
KILLS="${KILLS:-5}"
TARGET_PREFIX="${TARGET_PREFIX:-gw-}"
PROM="${PROM:-http://localhost:9090}"
OUT_DIR="${OUT_DIR:-results/remeasure/chaos}"
mkdir -p "$OUT_DIR"
LOG="$OUT_DIR/chaos_$(date +%Y%m%d-%H%M%S).log"

q() { curl -s --get "$PROM/api/v1/query" --data-urlencode "query=$1" \
  | python3 -c "import sys,json
try:
    r=json.load(sys.stdin)['data']['result']; print(r[0]['value'][1] if r else 'nan')
except Exception: print('nan')"; }

targets() { docker ps --format '{{.Names}}' | grep "^${TARGET_PREFIX}" || true; }

echo "[chaos] Bắt đầu: $KILLS lần giết ngẫu nhiên trong ${DURATION}s | log: $LOG" | tee "$LOG"
echo "[chaos] Gateway đang sống: $(targets | tr '\n' ' ')" | tee -a "$LOG"
[[ -z "$(targets)" ]] && { echo "[chaos] LỖI: không có gateway nào đang chạy (bật demo.sh trước)"; exit 1; }

GAP=$(( DURATION / (KILLS + 1) ))
START=$(date +%s)
for i in $(seq 1 "$KILLS"); do
  sleep "$GAP"
  VICTIM=$(targets | sort -R | head -1)
  [[ -z "$VICTIM" ]] && continue
  T_KILL=$(date +%s)
  Q_BEFORE=$(q 'sum(fog_gateway_store_queue_size)')
  echo "[chaos] 💀 t+$((T_KILL-START))s GIẾT $VICTIM (queue toàn cụm trước khi giết: $Q_BEFORE)" | tee -a "$LOG"
  docker kill "$VICTIM" >/dev/null

  # Đo MTTR: chờ container Up + healthy trở lại
  while true; do
    ST=$(docker inspect -f '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{end}}' "$VICTIM" 2>/dev/null || echo "gone")
    [[ "$ST" == "running healthy" ]] && break
    sleep 2
  done
  T_UP=$(date +%s)
  echo "[chaos] ✅ $VICTIM sống lại HEALTHY sau $((T_UP-T_KILL))s (MTTR)" | tee -a "$LOG"
done

REMAIN=$(( START + DURATION - $(date +%s) )); (( REMAIN > 0 )) && sleep "$REMAIN"
echo "[chaos] ─── KẾT QUẢ ───" | tee -a "$LOG"
echo "[chaos] Queue store-and-forward còn tồn: $(q 'sum(fog_gateway_store_queue_size)') batch (kỳ vọng → 0 sau drain)" | tee -a "$LOG"
echo "[chaos] Tổng batch từng phải queue: $(q 'sum(fog_gateway_queue_enqueued_total)') | đã drain: $(q 'sum(fog_gateway_queue_drained_total)')" | tee -a "$LOG"
echo "[chaos] 👉 Đối chiếu completeness: tổng msg publisher (.publish.stat / log send) vs COUNT(*) sliceGap=1 trong fog_device_data."
echo "[chaos] 📁 Log: $LOG"
