#!/usr/bin/env bash
# Bước ① — Hệ đang chạy: 8 gateway xử lý tải đỉnh, đám mây chỉ còn 1 bolt (CT 2, 9).
source "$(dirname "$0")/lib.sh"
need_gateways; need_cloud

title "① KIẾN TRÚC FOG ĐANG CHẠY — 32 bolt của Monolithic còn 2 bolt"

say "Tầng biên (8 gateway giả lập Raspberry Pi 3, mỗi gateway 1 vCPU / 1 GB):"
printf "   %-7s %-12s %-22s %s\n" "Gateway" "Nhà" "Bản tin xử lý/s" "Mức sử dụng bolt"
TOTAL=0
for i in 01 02 03 04 05 06 07 08; do
  RATE=$(prom "rate(fog_gateway_tuples_processed_total{gateway_id=\"gw-$i\"}[1m])")
  CAP=$(prom "fog_gateway_bolt_capacity{gateway_id=\"gw-$i\"}")
  H0=$(( (10#$i - 1) * 5 ))
  printf "   gw-%s   %-12s %-22s %s\n" "$i" "${H0}–$((H0 + 4))" "$(printf '%.1f' "${RATE:-0}")" \
    "$(python3 -c "print('%.2f %%' % (float('${CAP:-0}')*100))")"
  TOTAL=$(python3 -c "print(${TOTAL} + float('${RATE:-0}'))")
done
if python3 -c "import sys; sys.exit(0 if ${TOTAL} > 1 else 1)"; then
  ok "Tổng tầng biên: $(printf '%.1f' "$TOTAL") bản tin/s (đồ án KB1-A: 248,6 msg/s ở 40 nhà)"
else
  fail "Tầng biên không xử lý bản tin nào (${TOTAL}/s) — gateway/publisher chưa chạy hoặc vừa khởi động lại; chạy lại ./demo.sh 0"
fi

echo
say "Tầng đám mây (Storm UI $CLOUD_IP:8080):"
"${SSH[@]}" "curl -s -m 5 localhost:8080/api/v1/topology/summary" | python3 -c '
import json, sys, subprocess
s = json.load(sys.stdin)["topologies"]
t = next(x for x in s if x["name"] == "fog-cloud")
print("   topology %s: %s, uptime %s, %s worker, %s executor" % (t["name"], t["status"], t["uptime"], t["workersTotal"], t["executorsTotal"]))
print("TOPO_ID=" + t["id"])' | tee "$STATE_DIR/.topo" | grep -v TOPO_ID
TID=$(grep TOPO_ID "$STATE_DIR/.topo" | cut -d= -f2)
"${SSH[@]}" "curl -s -m 5 localhost:8080/api/v1/topology/$TID" | python3 -c '
import json, sys
t = json.load(sys.stdin)
sp = [s["spoutId"] for s in t["spouts"]]
bo = [b for b in t["bolts"] if not b["boltId"].startswith("__")]
print("   spout: " + ", ".join(sp))
for b in bo:
    print("   bolt : %s  (capacity %s, executed %s)" % (b["boltId"], b["capacity"], b["executed"]))
print("   → đám mây chỉ còn %d bolt hợp nhất; Monolithic có 32 bolt tranh nhau 2 vCPU" % len(bo))'

echo
LAST=$(cloud_sql "SELECT COUNT(*), COUNT(DISTINCT houseId), FROM_UNIXTIME(MAX(updatedAt)/1000) FROM fog_device_data WHERE updatedAt > (UNIX_TIMESTAMP()-120)*1000" -N)
IFS=$'\t' read -r ROWS HOUSES LASTW <<<"$LAST"
ok "DB đám mây: $ROWS dòng thiết bị ghi trong 2 phút gần nhất, $HOUSES/40 nhà, lần ghi cuối $LASTW (UTC)"
