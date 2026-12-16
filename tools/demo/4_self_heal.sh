#!/usr/bin/env bash
# Bước ④ — Tự phục hồi sự cố biên (CT 7; KB-CHAOS rút gọn, 1 lần tiêm lỗi).
#   Gây crash thật cho JVM của một gateway bằng SIGSEGV (docker kill/stop không kích
#   restart policy vì Docker coi đó là chủ ý của người vận hành) → Docker tự khởi
#   động lại → đo MTTR tới khi lượt kiểm tra sức khoẻ MỚI đạt.
source "$(dirname "$0")/lib.sh"
need_gateways
VICTIM="${VICTIM:-gw-05}"

title "④ TỰ PHỤC HỒI — tiêm lỗi crash vào $VICTIM"

up_count() { docker ps --filter health=healthy --format '{{.Names}}' | grep -c '^gw-0' || true; }
say "Trước sự cố: $(up_count)/8 gateway healthy · $VICTIM phục vụ nhà $(( (10#${VICTIM#gw-} - 1) * 5 ))–$(( (10#${VICTIM#gw-} - 1) * 5 + 4 ))"
STARTED_BEFORE=$(docker inspect -f '{{.State.StartedAt}}' "$VICTIM")
RESTARTS_BEFORE=$(docker inspect -f '{{.RestartCount}}' "$VICTIM")
T_KILL=$(date +%s)
say "$(date +%H:%M:%S) 💥 kill -SEGV tiến trình JVM trong $VICTIM"
docker exec "$VICTIM" kill -SEGV 1 2>/dev/null || true

RECOVERED=0; SEEN_DOWN=0
for _ in $(seq 1 90); do
  ST=$(docker inspect -f '{{.State.Status}}{{if .State.Health}}/{{.State.Health.Status}}{{end}}' "$VICTIM" 2>/dev/null || echo gone)
  [[ "$ST" != "running/healthy" ]] && SEEN_DOWN=1
  STARTED_NOW=$(docker inspect -f '{{.State.StartedAt}}' "$VICTIM")
  FRESH_OK=$(docker inspect -f '{{range .State.Health.Log}}{{.Start.Unix}} {{.ExitCode}}{{"\n"}}{{end}}' "$VICTIM" \
    | awk -v t="$T_KILL" '$1>t && $2==0 {ok=1} END{print ok+0}')
  printf "\r   t+%2ss  %-22s %s/8 healthy   " "$(( $(date +%s) - T_KILL ))" "$ST" "$(up_count)"
  if [[ "$STARTED_NOW" != "$STARTED_BEFORE" && "$FRESH_OK" == "1" ]]; then RECOVERED=1; break; fi
  sleep 1
done
T_UP=$(date +%s); echo

if [[ $RECOVERED -eq 1 ]]; then
  ok "$VICTIM tự khởi động lại và HEALTHY sau $(( T_UP - T_KILL )) s (đồ án KB-CHAOS: MTTR trung bình 6,6 s)"
  ok "Docker restart count: $RESTARTS_BEFORE → $(docker inspect -f '{{.RestartCount}}' "$VICTIM") · không cần người can thiệp"
  docker logs --since "$T_KILL" "$VICTIM" 2>&1 | grep -m1 -E "fatal error|SIGSEGV" | sed 's/^/   log: /' || true
else
  fail "$VICTIM chưa hồi phục sau 90 s"
fi
say "Sau sự cố: $(up_count)/8 gateway healthy"
