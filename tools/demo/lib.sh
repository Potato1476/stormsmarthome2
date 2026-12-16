#!/usr/bin/env bash
# Hàm và biến dùng chung cho các bước demo bảo vệ (source, không chạy trực tiếp).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

TF_DIR="$ROOT/infrastructure/terraform"
KEY="${KEY:-$HOME/.ssh/storm.pem}"
PROM="${PROM:-http://localhost:9090}"
COMPOSE_GW=(docker compose -f docker-compose.gateway.yml --env-file .env.gateway --profile multi)
PUBLISHER_DIR="${PUBLISHER_DIR:-$HOME/iot-data-publisher}"
STATE_DIR="$ROOT/results/demo"; mkdir -p "$STATE_DIR"
GITOPS_DIR="${GITOPS_DIR:-/opt/stormsmarthome2-gitops}"   # clone của gitops-agent trên EC2

B=$'\033[1m'; G=$'\033[32m'; R=$'\033[31m'; Y=$'\033[33m'; C=$'\033[36m'; N=$'\033[0m'

cloud_ip() {
  local ip
  ip=$(cd "$TF_DIR" && terraform output -raw cloud_public_ip 2>/dev/null || true)
  [[ -z "$ip" ]] && ip=$(grep -m1 '^CLOUD_PUBLIC_IP=' .env.gateway | cut -d= -f2)
  echo "$ip"
}
CLOUD_IP="${CLOUD_IP:-$(cloud_ip)}"
AWS_REGION="${AWS_REGION:-$(cd "$TF_DIR" && terraform output -raw aws_region 2>/dev/null || echo ap-southeast-2)}"
SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=8 -o LogLevel=ERROR "ec2-user@$CLOUD_IP")

title() { echo; echo "${B}${C}━━━ $* ━━━${N}"; }
say()   { echo "${C}▸${N} $*"; }
ok()    { echo "${G}✔${N} $*"; }
warn()  { echo "${Y}!${N} $*"; }
fail()  { echo "${R}✘${N} $*"; }

# Giá trị vô hướng từ Prometheus phía biên (rỗng nếu không có).
prom() {
  curl -s -m 5 --get "$PROM/api/v1/query" --data-urlencode "query=$1" \
    | python3 -c 'import sys,json
try:
    r=json.load(sys.stdin)["data"]["result"]
    print(r[0]["value"][1] if r else "")
except Exception: print("")'
}

# Chạy lệnh SQL trên MySQL cloud, in dạng bảng tab.
cloud_sql() {
  "${SSH[@]}" "cd ~/stormsmarthome2 && set -a && . ./.env.cloud && set +a && \
    docker exec -e MYSQL_PWD=\"\$MYSQL_PASSWORD\" cloud-mysql mysql --default-character-set=utf8mb4 \
    -u\"\$MYSQL_USER\" \"\$MYSQL_DATABASE\" ${2:-} -e \"$1\" 2>/dev/null"
}

cloud_up() { "${SSH[@]}" true 2>/dev/null; }

need_gateways() {
  docker ps --format '{{.Names}}' | grep -q '^gw-01$' \
    || { fail "Gateway chưa chạy. Chạy bước 0 (Chuẩn bị) trước."; exit 1; }
}
need_cloud() {
  cloud_up || { fail "Không SSH được EC2 $CLOUD_IP. Chạy bước 0 (Chuẩn bị) trước."; exit 1; }
}

bar() { # bar <value> <scale>
  local n=$(( ${1%.*} / ${2:-4} )); (( n > 60 )) && n=60
  printf '%*s' "$n" '' | tr ' ' '█'
}
