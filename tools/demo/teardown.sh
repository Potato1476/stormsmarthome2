#!/usr/bin/env bash
# Kết thúc demo: dừng mọi thứ. Chỉ xoá dữ liệu của thiết bị thử (plug >= 90) do bước ②⑤ tạo ra.
# Thứ tự quan trọng: dừng gateway TRƯỚC publisher — nếu publisher dừng trước,
# gateway thấy hàng trăm thiết bị im lặng và gửi cảnh báo SILENCE tràn Slack.
source "$(dirname "$0")/lib.sh"

title "KẾT THÚC DEMO"
# AIOps engine dừng TRƯỚC gateway: còn chạy thì nó thấy gateway "exited" và tự bật
# lại (vòng khắc phục không phân biệt được tắt chủ ý với chết bất thường).
say "Dừng AIOps engine..."
docker stop fog-aiops >/dev/null 2>&1 || true
say "Dừng 8 gateway, broker local, Prometheus, Grafana..."
"${COMPOSE_GW[@]}" stop 2>&1 | tail -1
say "Dừng publisher DEBS..."
pkill -f "send_all.sh" 2>/dev/null || true
pkill -f "index.js.*-t iot-data" 2>/dev/null || true
if cloud_up; then
  "$(dirname "$0")/clean_test_devices.sh"
  say "Dừng dịch vụ trên EC2..."
  "${SSH[@]}" "cd ~/stormsmarthome2 && docker compose -f docker-compose.cloud.yml --env-file .env.cloud stop 2>&1 | tail -1"
fi
if [[ "${KEEP_EC2:-0}" != "1" ]]; then
  say "Tắt EC2 (giữ ổ đĩa, IP tĩnh không đổi)..."
  ./infrastructure/scripts/stop.sh 2>&1 | grep "\[stop\]" || true
fi
ok "Đã dừng. Lần sau chạy lại bước 0 (Chuẩn bị)."
