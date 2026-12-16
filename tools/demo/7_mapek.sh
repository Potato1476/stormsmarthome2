#!/usr/bin/env bash
# Bước ⑦ (dự phòng) — Vòng MAPE-K, bước Execute (CT 11; KB-ADAPT).
#   Giống KB-ADAPT: phát lệnh chế độ lên topic fog-control (retained) của broker cloud
#   → 8 gateway giãn chu kỳ gửi lô 60 s → 240 s (×4) → trả về NORMAL → 60 s.
source "$(dirname "$0")/lib.sh"
need_gateways; need_cloud

title "⑦ MAPE-K — giãn chu kỳ gửi lô khi đám mây quá tải"
send_mode() { "${SSH[@]}" "docker exec cloud-mqtt mosquitto_pub -t fog-control -r -q 1 -m '{\"mode\":\"$1\"}'"; }
intervals() {
  for i in 01 02 03 04 05 06 07 08; do
    printf "%s " "$(prom "fog_gateway_flush_interval_effective_sec{gateway_id=\"gw-$i\"}" | cut -d. -f1)"
  done
}
wait_all() { # wait_all <giá trị> <nhãn>; trong nhãn, {T} = số giây kể từ $T
  for _ in $(seq 1 20); do
    local v; v=$(intervals)
    printf "\r   chu kỳ gửi lô 8 gateway (s): %s  " "$v"
    [[ $(echo "$v" | tr ' ' '\n' | grep -c "^$1$") -eq 8 ]] && { echo; ok "${2//\{T\}/$(( $(date +%s) - ${T:-$(date +%s)} ))}"; return 0; }
    sleep 2
  done
  echo; fail "Chưa đủ 8 gateway về $1 s"; return 1
}

say "Hiện tại: chế độ NORMAL"; wait_all 60 "8/8 gateway gửi lô mỗi 60 s"
T=$(date +%s)
say "$(date +%H:%M:%S) Bộ điều khiển phát lệnh CRITICAL lên fog-control (đám mây quá tải)"
send_mode CRITICAL
wait_all 240 "8/8 gateway giãn chu kỳ gửi lô 60 → 240 s (×4) sau {T} s (Prometheus lấy mẫu mỗi 5 s) — đám mây bớt tải, dữ liệu vẫn cộng dồn tại biên"
docker logs --since "$T" gw-01 2>&1 | grep -m1 "AdaptiveFlush" | sed 's/^/   log gw-01: /' || true
sleep 3
say "$(date +%H:%M:%S) Đám mây hồi phục → phát lệnh NORMAL"
T=$(date +%s)
send_mode NORMAL
wait_all 60 "8/8 gateway trở về chu kỳ 60 s sau {T} s"
