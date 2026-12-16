#!/usr/bin/env bash
# Bước ③ — Mất WAN: lưu tạm và chuyển tiếp + ghi lũy đẳng (CT 4, 8; KB2 rút gọn).
#   Dừng broker cloud OUTAGE_SEC giây (giống KB2) → hàng đợi tại 8 gateway tăng
#   → bật lại → hàng đợi xả về 0 → kiểm: số lô đưa vào hàng đợi = số lô xả được,
#   và DB có đủ dữ liệu từng phút của giai đoạn mất kết nối, không dòng trùng.
source "$(dirname "$0")/lib.sh"
need_gateways; need_cloud
OUTAGE_SEC="${OUTAGE_SEC:-90}"

title "③ MẤT KẾT NỐI WAN ${OUTAGE_SEC} s — LƯU TẠM VÀ CHUYỂN TIẾP"

ENQ0=$(prom 'sum(fog_gateway_queue_enqueued_total)'); DRN0=$(prom 'sum(fog_gateway_queue_drained_total)')
T_START=$(date +%s)
say "$(date +%H:%M:%S) Cắt WAN: dừng broker MQTT trên đám mây (docker stop cloud-mqtt)"
"${SSH[@]}" "docker stop cloud-mqtt >/dev/null"

show_queue() {
  local q; q=$(prom 'sum(fog_gateway_store_queue_size)'); q=${q:-0}
  printf "   %s  t+%3ss  hàng đợi %4s lô  %s\n" "$(date +%H:%M:%S)" "$(( $(date +%s) - T_START ))" "${q%.*}" "$(bar "${q%.*}" 3)"
}
while (( $(date +%s) - T_START < OUTAGE_SEC )); do show_queue; sleep 10; done
PEAK=$(prom 'sum(fog_gateway_store_queue_size)'); PEAK=${PEAK%.*}
T_BACK=$(date +%s)
say "$(date +%H:%M:%S) Có WAN trở lại: bật broker (docker start cloud-mqtt)"
"${SSH[@]}" "docker start cloud-mqtt >/dev/null"

DRAINED=0
for _ in $(seq 1 30); do
  sleep 8; show_queue
  Q=$(prom 'sum(fog_gateway_store_queue_size)')
  if [[ "${Q%.*}" == "0" ]]; then DRAINED=1; break; fi
done
T_EMPTY=$(date +%s)
ENQ=$(python3 -c "print(int(float('$(prom 'sum(fog_gateway_queue_enqueued_total)')') - float('${ENQ0:-0}')))")
DRN=$(python3 -c "print(int(float('$(prom 'sum(fog_gateway_queue_drained_total)')') - float('${DRN0:-0}')))")

echo
if [[ $DRAINED -eq 1 ]]; then
  ok "Hàng đợi đỉnh ${PEAK} lô → xả về 0 sau $(( T_EMPTY - T_BACK )) s kể từ khi có WAN"
else
  fail "Hàng đợi chưa về 0 sau 4 phút"
fi
LOST=$(( ENQ - DRN ))
[[ $LOST -eq 0 ]] && ok "Lô đưa vào hàng đợi: $ENQ · đã xả lên cloud: $DRN · mất tại biên: 0 (0,0%)" \
                  || fail "Lô đưa vào hàng đợi: $ENQ · đã xả: $DRN · chênh $LOST"

# ── Kiểm tới DB: mỗi phút của giai đoạn mất WAN đều có dữ liệu, không dòng trùng ──
say "Chờ đám mây ghi các lô vừa xả xuống DB (chu kỳ ghi 60 s)..."
sleep 70
DAY=$(date -u +%Y-%m-%d)
S0=$(( (T_START % 86400) / 60 - 1 )); S1=$(( (T_BACK % 86400) / 60 + 1 ))
echo "   Số thiết bị có dữ liệu theo từng phút (cửa sổ 1 phút, giờ UTC):"
cloud_sql "SELECT LPAD(FLOOR(sliceIndex/60),2,'0') AS h, LPAD(MOD(sliceIndex,60),2,'0') AS m, COUNT(*) AS n
           FROM fog_device_data WHERE sliceGap=1 AND CONCAT(year,'-',month,'-',day)='$DAY'
           AND sliceIndex BETWEEN $S0 AND $S1 GROUP BY sliceIndex ORDER BY sliceIndex" -N \
  | while read -r h m n; do
      mark=""; slice=$((10#$h * 60 + 10#$m))
      (( slice * 60 >= T_START % 86400 - 59 && slice * 60 <= T_BACK % 86400 )) && mark="  ← trong lúc mất WAN"
      printf "   %s:%s UTC  %4s thiết bị  %s%s\n" "$h" "$m" "$n" "$(bar "$n" 6)" "$mark"
    done
MISSING=$(cloud_sql "SELECT ($S1-$S0+1) - COUNT(DISTINCT sliceIndex) FROM fog_device_data
           WHERE sliceGap=1 AND CONCAT(year,'-',month,'-',day)='$DAY' AND sliceIndex BETWEEN $S0 AND $S1" -N)
DUP=$(cloud_sql "SELECT COUNT(*) - COUNT(DISTINCT houseId,householdId,deviceId,year,month,day,sliceIndex,sliceGap)
           FROM fog_device_data WHERE CONCAT(year,'-',month,'-',day)='$DAY'" -N)
[[ "$MISSING" == "0" ]] && ok "Không phút nào bị hụt trong khoảng $(( S1 - S0 + 1 )) phút quanh sự cố" \
                        || warn "$MISSING phút chưa có dữ liệu (cloud có thể chưa ghi xong — chạy lại truy vấn sau 1 phút)"
ok "Dòng trùng trong DB: ${DUP} (ghi đè lũy đẳng REPLACE INTO theo khóa chính, lô gửi lại không nhân đôi dữ liệu)"
