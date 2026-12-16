#!/usr/bin/env bash
# ============================================================================
# GITOPS AGENT — bộ đồng bộ kiểu ArgoCD cho docker compose (pull-based).
#
#   Git (deploy/<target>/images.env)  ──fetch──▶  agent  ──compose──▶  container
#        trạng thái MONG MUỐN                         so sánh            trạng thái THỰC
#
# Mỗi vòng:
#   1. git fetch nhánh theo dõi; revision mới → reset thư mục làm việc về đó
#   2. nạp images.env (tag image = SHA commit do CI ghi)
#   3. so với container đang chạy (phát hiện DRIFT: ai đó sửa tay → tự đưa về)
#   4. service lệch: pull → rolling update TỪNG container → chờ healthy
#      → hỏng thì ROLLBACK về image cũ + báo Slack
#   5. topology Storm (cloud): kill → nộp lại bằng image mới → xác nhận ACTIVE
#   6. ghi trạng thái (Synced / Degraded / OutOfSync) + dọn image cũ
# Agent chỉ đi RA ngoài (git fetch, docker pull) — không mở cổng nào vào máy.
#
# Dùng:
#   deploy/agent/gitops-agent.sh --target cloud   --env-file .env.cloud   [--once|--loop 60] [--dry-run]
#   deploy/agent/gitops-agent.sh --target gateway --env-file .env.gateway [--once|--loop 60] [--dry-run]
# Chạy trong một git clone RIÊNG của repo (thư mục do agent toàn quyền reset).
# Tương thích bash 3.2 (macOS) và Linux.
# ============================================================================
set -uo pipefail

TARGET="" ENV_FILE="" BRANCH="${GITOPS_BRANCH:-main}" REMOTE="${GITOPS_REMOTE:-origin}"
INTERVAL=60 ONCE=1 DRY=0
PROJECT="${COMPOSE_PROJECT:-stormsmarthome2}"
HEALTH_TIMEOUT="${HEALTH_TIMEOUT:-180}"
KEEP_IMAGES="${KEEP_IMAGES:-2}"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target) TARGET="$2"; shift 2 ;;
    --env-file) ENV_FILE="$2"; shift 2 ;;
    --branch) BRANCH="$2"; shift 2 ;;
    --remote) REMOTE="$2"; shift 2 ;;
    --loop) ONCE=0; INTERVAL="${2:-60}"; shift 2 ;;
    --once) ONCE=1; shift ;;
    --dry-run) DRY=1; shift ;;
    -h|--help) sed -n 2,26p "$0"; exit 0 ;;
    *) echo "tham số lạ: $1" >&2; exit 2 ;;
  esac
done

REPO="$(cd "$(dirname "$0")/../.." && pwd)"
cd "$REPO" || exit 1
STATE="$REPO/.gitops-state/$TARGET"
mkdir -p "$STATE"

case "$TARGET" in
  cloud)
    BASE=docker-compose.cloud.yml; ENV_FILE="${ENV_FILE:-.env.cloud}"; PROFILES=""
    # biến image | các service dùng nó | image dự phòng khi biến còn "unset"
    MAP="IOT_DATA_API_IMAGE|iot-data-api|${PROJECT}-iot-data-api
HOME_WEB_IMAGE|home-web|${PROJECT}-home-web
FOG_CLOUD_TOPO_IMAGE|@topology|storm:2.1.0" ;;
  gateway)
    BASE=docker-compose.gateway.yml; ENV_FILE="${ENV_FILE:-.env.gateway}"; PROFILES="--profile multi --profile adaptive"
    GW_SERVICES="${GW_SERVICES:-gw-01 gw-02 gw-03 gw-04 gw-05 gw-06 gw-07 gw-08}"
    MAP="FOG_GATEWAY_IMAGE|$GW_SERVICES|fog-gateway:latest
FOG_AIOPS_IMAGE|${AIOPS_SERVICES:-fog-aiops}|${PROJECT}-fog-aiops" ;;
  *) echo "cần --target cloud|gateway" >&2; exit 2 ;;
esac
OVERRIDE="deploy/$TARGET/compose.override.yml"
IMAGES="deploy/$TARGET/images.env"

log()  { printf '%s [gitops/%s] %s\n' "$(date '+%F %T')" "$TARGET" "$*"; }
run()  { if [[ $DRY -eq 1 ]]; then log "DRY-RUN: $*"; else "$@"; fi; }
compose() {
  # shellcheck disable=SC2086
  docker compose -p "$PROJECT" -f "$BASE" -f "$OVERRIDE" --env-file "$ENV_FILE" $PROFILES "$@"
}

slack() {
  local url
  url=$(grep -m1 '^SLACK_WEBHOOK_URL=' "$ENV_FILE" 2>/dev/null | cut -d= -f2- | tr -d '"'"'")
  [[ -z "$url" || $DRY -eq 1 ]] && return 0
  local payload
  payload=$(python3 -c 'import json,sys; print(json.dumps({"text": sys.argv[1]}))' "$1" 2>/dev/null) || return 0
  curl -s -m 8 -X POST -H 'Content-Type: application/json' --data "$payload" "$url" >/dev/null || true
}

# Đọc images.env an toàn: chỉ nhận KEY=giá-trị-image, không source file (tránh chạy lệnh lạ).
desired_of() {
  local v
  v=$(grep -E "^$1=" "$STATE/desired.env" 2>/dev/null | tail -1 | cut -d= -f2-)
  [[ "$v" =~ ^[A-Za-z0-9._/:@-]+$ ]] && echo "$v" || echo "unset"
}
applied_of() { grep -E "^$1=" "$STATE/applied.env" 2>/dev/null | tail -1 | cut -d= -f2-; }
set_applied() {
  touch "$STATE/applied.env"
  grep -vE "^$1=" "$STATE/applied.env" > "$STATE/applied.tmp" || true
  echo "$1=$2" >> "$STATE/applied.tmp"; mv "$STATE/applied.tmp" "$STATE/applied.env"
}
running_image() { docker inspect -f '{{.Config.Image}}' "$1" 2>/dev/null || echo "<không có>"; }

export_images() {
  # Mọi biến image phải có giá trị để compose hợp lệ; "unset" → image cục bộ dự phòng.
  local line var fallback val
  while IFS= read -r line; do
    var=${line%%|*}; fallback=${line##*|}
    val=$(desired_of "$var"); [[ "$val" == unset ]] && val="$fallback"
    [[ -n "${OVERRIDE_IMAGE_VAR:-}" && "$var" == "$OVERRIDE_IMAGE_VAR" ]] && val="$OVERRIDE_IMAGE_VAL"
    export "$var=$val"
  done <<< "$MAP"
}

wait_healthy() { # wait_healthy <container> — running (+ healthy nếu có healthcheck) liên tục 10 s
  local c=$1 t0 ok_since="" st
  t0=$(date +%s)
  while (( $(date +%s) - t0 < HEALTH_TIMEOUT )); do
    st=$(docker inspect -f '{{.State.Status}}/{{if .State.Health}}{{.State.Health.Status}}{{else}}none{{end}}' "$c" 2>/dev/null || echo missing)
    case "$st" in
      running/healthy|running/none)
        [[ -z "$ok_since" ]] && ok_since=$(date +%s)
        (( $(date +%s) - ok_since >= 10 )) && return 0 ;;
      *) ok_since="" ;;
    esac
    sleep 3
  done
  log "  $c không healthy sau ${HEALTH_TIMEOUT}s (trạng thái cuối: $st)"
  return 1
}

rollout() { # rollout <biến> <danh sách service> — rolling, từng service một
  local var=$1 services=$2 svc
  for svc in $services; do
    log "  ↻ $svc → ${!var}"
    run compose up -d --no-deps "$svc" || return 1
    [[ $DRY -eq 1 ]] && continue
    wait_healthy "$svc" || return 1
    log "  ✔ $svc healthy"
  done
}

topology_rollout() {
  log "  ↻ topology fog-cloud → $FOG_CLOUD_TOPO_IMAGE (kill + nộp lại)"
  [[ $DRY -eq 1 ]] && { log "DRY-RUN: storm kill fog-cloud; compose up --force-recreate cloud-topo-submit"; return 0; }
  docker exec cloud-nimbus storm kill fog-cloud -w 1 >/dev/null 2>&1 || true
  for _ in $(seq 1 40); do docker exec cloud-nimbus storm list 2>/dev/null | grep -q fog-cloud || break; sleep 3; done
  compose up -d --no-deps --force-recreate cloud-topo-submit || return 1
  for _ in $(seq 1 60); do
    [[ "$(docker inspect -f '{{.State.Status}}' cloud-topo-submit 2>/dev/null)" == exited ]] && break; sleep 5
  done
  [[ "$(docker inspect -f '{{.State.ExitCode}}' cloud-topo-submit 2>/dev/null)" == 0 ]] || { log "  nộp topology lỗi"; return 1; }
  for _ in $(seq 1 20); do
    curl -s -m 5 localhost:8080/api/v1/topology/summary 2>/dev/null | python3 -c 'import json,sys
t=[x for x in json.load(sys.stdin).get("topologies",[]) if x.get("name")=="fog-cloud" and x.get("status")=="ACTIVE"]
sys.exit(0 if t else 1)' 2>/dev/null && { log "  ✔ topology ACTIVE"; return 0; }
    sleep 5
  done
  log "  topology không ACTIVE sau khi nộp"; return 1
}

prune_images() {
  [[ $DRY -eq 1 ]] && return 0
  docker image prune -f >/dev/null 2>&1 || true
  # Giữ KEEP_IMAGES bản mới nhất của mỗi repository GHCR (bản đang chạy luôn được giữ vì Docker từ chối xoá).
  local repo
  for repo in $(docker images --format '{{.Repository}}' | grep '^ghcr.io/' | sort -u); do
    docker images "$repo" --format '{{.Repository}}:{{.Tag}}' | tail -n +"$((KEEP_IMAGES + 1))" \
      | while read -r old; do docker rmi "$old" >/dev/null 2>&1 || true; done
  done
}

write_status() { # write_status <Synced|Degraded|OutOfSync> <revision> <chi tiết>
  printf '{"target":"%s","status":"%s","revision":"%s","branch":"%s","time":"%s","detail":"%s"}\n' \
    "$TARGET" "$1" "$2" "$BRANCH" "$(date -u +%FT%TZ)" "$3" > "$STATE/status.json"
}

sync_once() {
  if ! mkdir "$STATE/lock" 2>/dev/null; then log "vòng trước chưa xong — bỏ qua"; return 0; fi
  trap 'rmdir "$STATE/lock" 2>/dev/null' RETURN

  git fetch -q "$REMOTE" "$BRANCH" || { log "git fetch lỗi"; write_status OutOfSync "?" "git fetch lỗi"; return 1; }
  local desired_rev applied_rev short
  desired_rev=$(git rev-parse "$REMOTE/$BRANCH")
  applied_rev=$(cat "$STATE/applied_rev" 2>/dev/null || echo none)
  short=${desired_rev:0:7}
  if [[ "$desired_rev" != "$(git rev-parse HEAD)" ]]; then
    log "revision mới $short (đang ở ${applied_rev:0:7}) → cập nhật thư mục làm việc"
    run git reset -q --hard "$desired_rev"
  fi
  # Trạng thái mong muốn đọc thẳng từ revision đích trong Git (đúng cả khi --dry-run)
  git show "$desired_rev:$IMAGES" > "$STATE/desired.env" 2>/dev/null || : > "$STATE/desired.env"

  # Kế hoạch: biến nào cần triển khai (git đổi, hoặc DRIFT so với container thật)
  local line var services desired prev plan="" first
  while IFS= read -r line; do
    var=${line%%|*}; services=${line#*|}; services=${services%|*}
    desired=$(desired_of "$var"); [[ "$desired" == unset ]] && continue
    prev=$(applied_of "$var")
    if [[ "$services" == "@topology" ]]; then
      [[ "$desired" != "$prev" ]] && plan="$plan $var"
    else
      first=${services%% *}
      if [[ "$desired" != "$prev" || "$(running_image "$first")" != "$desired" ]]; then
        [[ "$desired" == "$prev" ]] && log "DRIFT: $first đang chạy $(running_image "$first"), git khai báo $desired → tự đưa về"
        plan="$plan $var"
      fi
    fi
  done <<< "$MAP"

  if [[ -z "$plan" ]]; then
    write_status Synced "$desired_rev" "không có thay đổi"
    [[ $DRY -eq 0 ]] && echo "$desired_rev" > "$STATE/applied_rev"
    return 0
  fi

  log "cần đồng bộ:$plan (revision $short)"
  export_images
  local failed="" done_list=""
  for var in $plan; do
    services=$(echo "$MAP" | grep "^$var|" | cut -d'|' -f2)
    prev=$(applied_of "$var")
    if [[ "$services" != "@topology" ]]; then
      run compose pull -q $services || { log "  pull $var lỗi"; failed="$failed $var"; continue; }
    else
      run docker pull -q "${!var}" >/dev/null || { log "  pull $var lỗi"; failed="$failed $var"; continue; }
    fi
    if { [[ "$services" == "@topology" ]] && topology_rollout; } || { [[ "$services" != "@topology" ]] && rollout "$var" "$services"; }; then
      [[ $DRY -eq 0 ]] && set_applied "$var" "${!var}"
      done_list="$done_list $var"
    else
      failed="$failed $var"
      if [[ -n "$prev" ]]; then
        log "  ⟲ ROLLBACK $var về $prev"
        OVERRIDE_IMAGE_VAR=$var OVERRIDE_IMAGE_VAL=$prev export_images
        if [[ "$services" == "@topology" ]]; then topology_rollout; else rollout "$var" "$services"; fi
        export_images
      fi
    fi
  done

  if [[ $DRY -eq 1 ]]; then
    log "DRY-RUN xong — sẽ triển khai:$plan"; return 0
  elif [[ -n "$failed" ]]; then
    write_status Degraded "$desired_rev" "lỗi:$failed — đã rollback về image trước"
    slack ":x: *[GitOps $TARGET] Đồng bộ revision \`$short\` THẤT BẠI* ở:$failed — đã rollback về image trước. Xem: journalctl -u gitops-agent / .gitops-state/$TARGET/status.json"
  else
    write_status Synced "$desired_rev" "đã triển khai:$done_list"
    slack ":rocket: *[GitOps $TARGET] Đã triển khai revision \`$short\`*:$done_list — healthy"
  fi
  [[ $DRY -eq 0 ]] && echo "$desired_rev" > "$STATE/applied_rev"
  prune_images
  log "xong: $(cat "$STATE/status.json" 2>/dev/null)"
}

if [[ $ONCE -eq 1 ]]; then sync_once; exit $?; fi
log "chạy vòng lặp, mỗi ${INTERVAL}s, theo dõi $REMOTE/$BRANCH"
while true; do sync_once || true; sleep "$INTERVAL"; done
