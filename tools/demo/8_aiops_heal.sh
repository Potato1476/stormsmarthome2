#!/usr/bin/env bash
# Bước ⑧ — AIOps tự khắc phục gateway TREO (vòng khắc phục, remediate.py).
#   Khác bước ④: ④ là CRASH (tiến trình thoát) → Docker restart policy tự lo.
#   Ở đây tiến trình bị ĐÓNG BĂNG (SIGSTOP): vẫn "running", healthcheck TCP vẫn qua
#   vì kernel tự bắt tay hộ → Docker báo healthy mãi mãi, không bao giờ restart.
#   AIOps engine: Prometheus up=0 → chờ xác nhận 30 s → probe HTTP trực tiếp
#   cũng hỏng → hỏi Docker → chẩn đoán TREO → restart (ngân sách 3 lần/giờ) →
#   xác nhận hồi phục → Slack 2 tin (ngừng phục vụ / hoạt động lại). GatewayDown của
#   Alertmanager bị nín vì engine đang giữ sự cố.
source "$(dirname "$0")/lib.sh"
need_gateways
VICTIM="${VICTIM:-gw-03}"
AM="${AM:-http://localhost:9193}"

title "⑧ AIOps TỰ KHẮC PHỤC — gateway $VICTIM bị treo"

docker ps --format '{{.Names}}' | grep -q '^fog-aiops$' \
  || { fail "AIOps engine chưa chạy. Chạy bước 0 hoặc: docker compose ... --profile adaptive up -d fog-aiops"; exit 1; }
say "Trang topology: http://localhost:9109/topology (ô $VICTIM đổi màu theo trạng thái)"

engine_state() {
  curl -s -m 3 localhost:9109/metrics | awk -v g="$VICTIM" -F'[ ]' \
    '$1=="fog_aiops_gateway_state{gateway_id=\""g"\"}" {print $2}'
}
name_of() { case "$1" in 0) echo HEALTHY;; 1) echo "SUSPECT     ";; 2) echo REMEDIATING;; 3) echo ESCALATED;; 4) echo MAINTENANCE;; *) echo "?";; esac; }
am_gwdown() {
  curl -s -m 3 "$AM/api/v2/alerts?filter=alertname=\"GatewayDown\"&filter=gateway_id=\"$VICTIM\"" \
    | python3 -c 'import sys,json
a=json.load(sys.stdin); print(a[0]["status"]["state"] if a else "-")' 2>/dev/null || echo "-"
}

[[ "$(engine_state)" == "0" ]] || { fail "Engine chưa coi $VICTIM là HEALTHY (đang $(engine_state)) — chờ thêm"; exit 1; }
T0=$(date +%s)
say "$(date +%H:%M:%S) 🧊 Đóng băng tiến trình JVM của $VICTIM (SIGSTOP) — mô phỏng treo/deadlock"
trap 'docker kill -s CONT "$VICTIM" >/dev/null 2>&1 || true' EXIT
docker kill -s STOP "$VICTIM" >/dev/null

echo "   giây  Docker thấy          Prometheus  AIOps engine   GatewayDown(Alertmanager)"
RECOVERED=0; ACTED=0
for _ in $(seq 1 40); do
  sleep 3
  D=$(docker inspect -f '{{.State.Status}}/{{if .State.Health}}{{.State.Health.Status}}{{end}}' "$VICTIM")
  U=$(prom "up{gateway_id=\"$VICTIM\"}"); S=$(engine_state)
  [[ "$S" == "2" ]] && ACTED=1
  printf "   %4s  %-20s %-11s %-14s %s\n" "$(( $(date +%s) - T0 ))" "$D" "up=${U:-?}" "$(name_of "$S")" "$(am_gwdown)"
  if [[ $ACTED -eq 1 && "$S" == "0" ]]; then RECOVERED=1; break; fi
done
T1=$(date +%s); trap - EXIT; echo

if [[ $RECOVERED -eq 1 ]]; then
  ok "$VICTIM hồi phục sau $(( T1 - T0 )) s nhờ AIOps engine — Docker báo 'healthy' suốt thời gian treo, restart policy KHÔNG BAO GIỜ tự xử lý ca này"
  docker logs --since "$T0" fog-aiops 2>&1 | grep "aiops.remediate" | sed 's/^/   engine: /'
  ok "Slack: 🔴 NGỪNG PHỤC VỤ → 🟢 ĐÃ HOẠT ĐỘNG LẠI (kênh vận hành + kênh riêng của nhà gateway phục vụ) — GatewayDown của Alertmanager bị nín, không báo trùng"
  echo "   Tri thức (K của MAPE-K): docker exec fog-aiops tail -2 /data/remediations.jsonl"
else
  docker kill -s CONT "$VICTIM" >/dev/null 2>&1 || true
  fail "$VICTIM chưa hồi phục trong 120 s — đã thả SIGCONT. Xem: docker logs fog-aiops"
fi
