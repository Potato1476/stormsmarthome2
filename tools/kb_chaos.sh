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

# ── TỰ bắn tải nền (không cần terminal B, không Ctrl-C) ───────────────────────
AUTO_PUBLISH="${AUTO_PUBLISH:-1}"
PUBLISHER_DIR="${PUBLISHER_DIR:-$HOME/iot-data-publisher}"
PUB_SPEED="${PUB_SPEED:-10}"
PUB_PID=""
cleanup_publisher() {
  [[ -n "$PUB_PID" ]] && kill "$PUB_PID" 2>/dev/null || true
  pkill -f "index.js.*-t iot-data" 2>/dev/null || true
}
trap cleanup_publisher EXIT INT TERM
if [[ "$AUTO_PUBLISH" == "1" && -x "$PUBLISHER_DIR/send_all.sh" ]]; then
  PUB_DURATION=$(( DURATION + 120 ))   # phủ hết phiên chaos + đệm
  echo "[chaos] ▶ TỰ bắn tải: send_all.sh (40 nhà × ${PUB_SPEED} msg/s, tự dừng sau ${PUB_DURATION}s)"
  ( cd "$PUBLISHER_DIR" && BROKER_HOST=localhost SPEED="$PUB_SPEED" DURATION="$PUB_DURATION" ./send_all.sh ) \
    >"$OUT_DIR/chaos_publisher_$(date +%H%M%S).log" 2>&1 &
  PUB_PID=$!
  echo "[chaos] publisher PID=$PUB_PID — chờ 20s cho tải ổn định trước khi giết..."
  sleep 20
fi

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
  STARTED_BEFORE=$(docker inspect -f '{{.State.StartedAt}}' "$VICTIM")
  T_KILL=$(date +%s)
  Q_BEFORE=$(q 'sum(fog_gateway_store_queue_size)')
  echo "[chaos] 💀 t+$((T_KILL-START))s GIẾT tiến trình trong $VICTIM (queue trước khi giết: $Q_BEFORE)" | tee -a "$LOG"
  # QUAN TRỌNG — 2 bài học QA 2026-07-04 (đã kiểm chứng thực nghiệm):
  # 1) `docker kill`/`docker stop` KHÔNG kích restart policy (Docker coi là chủ ý
  #    của người vận hành) → không dùng để mô phỏng crash.
  # 2) `kill -9 1` từ BÊN TRONG container bị kernel chặn (đặc quyền PID 1 chỉ nhận
  #    signal có handler). JVM CÓ handler SIGSEGV (fatal error → abort) ⇒ dùng
  #    SIGSEGV để gây crash thật: tiến trình tự chết → restart policy kích hoạt.
  docker exec "$VICTIM" kill -SEGV 1 2>/dev/null || true

  # Đo MTTR TRUNG THỰC (trần 180s, không treo): phải thấy (1) container THẬT SỰ
  # restart (StartedAt đổi) và (2) một probe health MỚI (Start > lúc giết) pass —
  # tránh đọc nhầm trạng thái "healthy" cũ còn sót ngay sau restart (bài học QA).
  RECOVERED=0
  for w in $(seq 1 90); do
    STARTED_NOW=$(docker inspect -f '{{.State.StartedAt}}' "$VICTIM" 2>/dev/null || echo gone)
    FRESH_OK=$(docker inspect -f '{{range .State.Health.Log}}{{.Start.Unix}} {{.ExitCode}}{{"\n"}}{{end}}' "$VICTIM" 2>/dev/null \
      | awk -v t="$T_KILL" '$1>t && $2==0 {ok=1} END{print ok+0}')
    if [[ "$STARTED_NOW" != "$STARTED_BEFORE" && "$FRESH_OK" == "1" ]]; then RECOVERED=1; break; fi
    sleep 2
  done
  T_UP=$(date +%s)
  if [[ $RECOVERED -eq 1 ]]; then
    echo "[chaos] ✅ $VICTIM sống lại HEALTHY sau $((T_UP-T_KILL))s (MTTR)" | tee -a "$LOG"
  else
    echo "[chaos] ❌ $VICTIM KHÔNG hồi phục trong 180s — self-healing FAIL, điều tra ngay" | tee -a "$LOG"
  fi
done

REMAIN=$(( START + DURATION - $(date +%s) )); (( REMAIN > 0 )) && sleep "$REMAIN"
echo "[chaos] ─── KẾT QUẢ ───" | tee -a "$LOG"
echo "[chaos] Queue store-and-forward còn tồn: $(q 'sum(fog_gateway_store_queue_size)') batch (kỳ vọng → 0 sau drain)" | tee -a "$LOG"
echo "[chaos] Tổng batch từng phải queue: $(q 'sum(fog_gateway_queue_enqueued_total)') | đã drain: $(q 'sum(fog_gateway_queue_drained_total)')" | tee -a "$LOG"
echo "[chaos] 👉 Đối chiếu completeness: tổng msg publisher (.publish.stat / log send) vs COUNT(*) sliceGap=1 trong fog_device_data."
echo "[chaos] 📁 Log: $LOG"
