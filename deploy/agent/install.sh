#!/usr/bin/env bash
# ============================================================================
# Cài gitops-agent lên một máy chủ Linux (EC2 cloud hoặc máy gateway).
#
#   curl/scp file này lên máy rồi:
#   sudo ./install.sh --target cloud --repo https://github.com/<owner>/stormsmarthome2.git \
#        --branch main --dir /opt/stormsmarthome2-gitops --env-from ~/stormsmarthome2/.env.cloud
#
# Việc làm:
#   1. clone repo vào --dir (thư mục RIÊNG, agent toàn quyền git reset)
#   2. chép file .env.<tầng> (bí mật, không nằm trong git) vào đó
#      Project compose vẫn là "stormsmarthome2" nên volume dữ liệu (MySQL, Loki…)
#      của bản cài tay cũ được DÙNG LẠI, không mất dữ liệu.
#   3. cài systemd unit gitops-agent@<tầng> và bật nó
# Gỡ: systemctl disable --now gitops-agent@<tầng>
# ============================================================================
set -euo pipefail
TARGET="" REPO="" BRANCH=main DIR=/opt/stormsmarthome2-gitops ENV_FROM="" INTERVAL=60
RUN_USER="${SUDO_USER:-$(id -un)}"
while [[ $# -gt 0 ]]; do
  case "$1" in
    --target) TARGET="$2"; shift 2 ;;
    --repo) REPO="$2"; shift 2 ;;
    --branch) BRANCH="$2"; shift 2 ;;
    --dir) DIR="$2"; shift 2 ;;
    --env-from) ENV_FROM="$2"; shift 2 ;;
    --interval) INTERVAL="$2"; shift 2 ;;
    --user) RUN_USER="$2"; shift 2 ;;
    *) echo "tham số lạ: $1" >&2; exit 2 ;;
  esac
done
[[ "$TARGET" == cloud || "$TARGET" == gateway ]] || { echo "cần --target cloud|gateway" >&2; exit 2; }
[[ -n "$REPO" && -n "$ENV_FROM" ]] || { echo "cần --repo và --env-from" >&2; exit 2; }
[[ $EUID -eq 0 ]] || { echo "chạy bằng sudo" >&2; exit 1; }
docker compose version >/dev/null || { echo "thiếu docker compose v2" >&2; exit 1; }

if [[ ! -d "$DIR/.git" ]]; then
  git clone -q --branch "$BRANCH" "$REPO" "$DIR"
fi
install -m 600 "$ENV_FROM" "$DIR/.env.$TARGET"
chown -R "$RUN_USER" "$DIR"
id -nG "$RUN_USER" | grep -qw docker || usermod -aG docker "$RUN_USER"

cat > /etc/default/gitops-agent <<CFG
GITOPS_BRANCH=$BRANCH
GITOPS_REMOTE=origin
GITOPS_INTERVAL=$INTERVAL
COMPOSE_PROJECT=stormsmarthome2
CFG

sed -e "s|__USER__|$RUN_USER|" -e "s|__DIR__|$DIR|g" \
  "$DIR/deploy/agent/gitops-agent@.service" > /etc/systemd/system/gitops-agent@.service
systemctl daemon-reload

echo "→ chạy thử một vòng (dry-run) trước khi bật:"
sudo -u "$RUN_USER" "$DIR/deploy/agent/gitops-agent.sh" --target "$TARGET" --env-file "$DIR/.env.$TARGET" --branch "$BRANCH" --once --dry-run || true
systemctl enable --now "gitops-agent@$TARGET"
echo "✔ đã bật gitops-agent@$TARGET — xem: journalctl -fu gitops-agent@$TARGET"
echo "  trạng thái: cat $DIR/.gitops-state/$TARGET/status.json"
