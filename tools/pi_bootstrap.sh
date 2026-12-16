#!/usr/bin/env bash
# ============================================================================
# BƯỚC 1 — chuẩn bị Raspberry Pi 3 để làm gateway. CHẠY TRÊN PI.
#
#   scp tools/pi_bootstrap.sh pi@<IP_PI>:~
#   ssh pi@<IP_PI> 'bash ~/pi_bootstrap.sh'
#
# Script làm 4 việc: in thông tin phần cứng/OS (cần biết arm64 hay armv7 để
# build image đúng), cài Docker, bật cgroup memory (để docker giới hạn RAM
# được nếu sau này cần), và nâng swap lên 1 GB cho an toàn khi JVM nặng.
#
# Cần reboot sau khi chạy lần đầu (cgroup + quyền nhóm docker).
# ============================================================================
set -euo pipefail

say() { echo "[pi-bootstrap] $*"; }

# ── 1) Thông tin máy ────────────────────────────────────────────────────────
say "Phần cứng & OS:"
echo "  uname -m        : $(uname -m)        # aarch64 = OS 64-bit, armv7l = 32-bit"
echo "  model           : $(tr -d '\0' </proc/device-tree/model 2>/dev/null || echo '?')"
echo "  OS              : $(. /etc/os-release && echo "$PRETTY_NAME")"
echo "  RAM             : $(free -h | awk '/^Mem:/{print $2" tong, "$7" kha dung"}')"
echo "  CPU             : $(nproc) loi"
echo "  IP LAN          : $(hostname -I | awk '{print $1}')"
echo "  hostname        : $(hostname).local"

# ── 2) Docker ───────────────────────────────────────────────────────────────
if command -v docker >/dev/null 2>&1; then
  say "Docker đã có: $(docker --version)"
else
  say "Cài Docker (script chính thức của Docker, mất ~3-5 phút trên Pi 3)…"
  curl -fsSL https://get.docker.com -o /tmp/get-docker.sh
  sudo sh /tmp/get-docker.sh
fi
sudo usermod -aG docker "$USER" || true
sudo systemctl enable --now docker
say "docker compose: $(docker compose version 2>/dev/null || echo 'THIEU — cai: sudo apt install -y docker-compose-plugin')"

# ── 3) cgroup memory ────────────────────────────────────────────────────────
# Kernel Raspberry Pi mặc định TẮT memory cgroup → mọi `deploy.resources.limits`
# hoặc `--memory` của Docker bị bỏ qua âm thầm. Bật để số liệu RAM đáng tin.
CMDLINE=/boot/firmware/cmdline.txt
[[ -f $CMDLINE ]] || CMDLINE=/boot/cmdline.txt
if grep -q 'cgroup_enable=memory' "$CMDLINE"; then
  say "cgroup memory: đã bật"
else
  say "Bật cgroup memory trong $CMDLINE (cần reboot)"
  sudo cp "$CMDLINE" "$CMDLINE.bak"
  sudo sed -i '1 s/$/ cgroup_memory=1 cgroup_enable=memory/' "$CMDLINE"
  NEED_REBOOT=1
fi

# ── 4) Swap 1 GB ────────────────────────────────────────────────────────────
# Pi 3 có 1 GB RAM; mặc định swap chỉ 100 MB. JVM + mosquitto + OS lúc cao điểm
# dễ chạm trần → OOM-killer giết container. 1 GB swap là phao cứu sinh.
# (Swap trên thẻ SD chậm — nếu thấy latency tăng vọt thì đó là lý do.)
if [[ -f /etc/dphys-swapfile ]]; then
  CUR=$(grep -E '^CONF_SWAPSIZE' /etc/dphys-swapfile | cut -d= -f2)
  if [[ "${CUR:-0}" -lt 1024 ]]; then
    say "Nâng swap ${CUR}MB → 1024MB"
    sudo sed -i 's/^CONF_SWAPSIZE=.*/CONF_SWAPSIZE=1024/' /etc/dphys-swapfile
    sudo dphys-swapfile setup && sudo dphys-swapfile swapon
  else
    say "Swap: ${CUR}MB — đủ"
  fi
fi

say "XONG."
if [[ "${NEED_REBOOT:-0}" == "1" ]]; then
  say "→ CHẠY: sudo reboot   (bắt buộc, để cgroup memory + quyền docker có hiệu lực)"
else
  say "→ Nếu đây là lần đầu cài docker: thoát SSH rồi vào lại để có quyền nhóm docker."
fi
say "→ Bước tiếp: TRÊN LAPTOP chạy  tools/pi_deploy.sh $USER@$(hostname -I | awk '{print $1}')"
