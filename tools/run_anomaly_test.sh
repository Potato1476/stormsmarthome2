#!/usr/bin/env bash
# ============================================================================
# RUN ANOMALY TEST — Tự động chạy và kiểm thử kịch bản phát hiện bất thường.
# ============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

DUR="${DUR:-600}"
OUT_DIR="results/remeasure/anomaly"
mkdir -p "$OUT_DIR"

# Đảm bảo dọn dẹp tiến trình ghi log khi kết thúc
LOG_PID=""
cleanup() {
  if [[ -n "$LOG_PID" ]]; then
    echo "[anomaly-test] Dừng tiến trình ghi log (PID: $LOG_PID)..."
    kill "$LOG_PID" 2>/dev/null || true
  fi
}
trap cleanup EXIT INT TERM

echo "[anomaly-test] 1/4 Khởi động thu thập log của gateway biên với --timestamps..."
docker compose -f docker-compose.gateway.yml --profile multi logs --timestamps --tail 0 -f 2>/dev/null \
  | grep --line-buffered ' ALERT ' > "$OUT_DIR/alerts.log" &
LOG_PID=$!
echo "  PID log collector: $LOG_PID"
sleep 5

echo "[anomaly-test] 2/4 Tiêm 20 spikes bất thường (DURATION=${DUR}s)..."
BROKER=mqtt://localhost:1883 DURATION="$DUR" N_SPIKES=20 HOUSES=0,1,2 \
  GT_FILE="$OUT_DIR/anomaly_gt.json" node tools/anomaly_eval.js

echo "[anomaly-test] 3/4 Đợi 25s cooldown để thu thập các cảnh báo muộn..."
sleep 25

# Kết thúc logging để ghi nhận toàn bộ dữ liệu
cleanup
LOG_PID=""

echo "[anomaly-test] 4/4 Chấm điểm độ chính xác bằng tools/anomaly_score.py..."
python3 tools/anomaly_score.py "$OUT_DIR/anomaly_gt.json" "$OUT_DIR/alerts.log" 90
