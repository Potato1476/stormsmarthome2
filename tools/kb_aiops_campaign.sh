#!/usr/bin/env bash
# ============================================================================
# KB-AIOPS-CAMPAIGN — chiến dịch đo live tầng AIOps: 3 cấu hình × 2 kịch bản
# sự cố × N run, một lệnh, tự dọn dẹp, RESUME được (run đã có kết quả thì bỏ
# qua). Người đo chỉ cần: EC2 đang chạy + publisher tại ~/iot-data-publisher.
#
#   Cấu hình:  static     — fog tĩnh (ADAPTIVE_FLUSH_ENABLED=false, không engine)
#              reactive   — fog-aiops POLICY=reactive
#              proactive  — fog-aiops POLICY=proactive
#   Kịch bản:  wan_outage — dừng cloud-mqtt 420 s (thao tác chuẩn KB2)
#              cloud_slow — netem delay 800ms loss 30% trên cloud 420 s
#                           (cần sudo tc trên EC2; thiếu thì kịch bản bị bỏ qua)
#
#   Số thu mỗi run (poll 10 s): fog_aiops_mode, queue depth, flush hiệu dụng,
#   windows_deferred, mqtt_published — đủ tính MTTD, backlog đỉnh, lượt bắn
#   WAN trong sự cố, số cửa sổ hoãn. Tổng hợp: BAO_CAO_CAMPAIGN.md.
#
# Dùng:  CLOUD_IP=<ip> KEY=~/.ssh/storm.pem RUNS=3 ./tools/kb_aiops_campaign.sh
#        Chạy nhanh 1 run:  RUNS=1 ./tools/kb_aiops_campaign.sh
# ============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

CLOUD_IP="${CLOUD_IP:-52.74.153.60}"
KEY="${KEY:-$HOME/.ssh/storm.pem}"
PROM="${PROM:-http://localhost:9090}"
RUNS="${RUNS:-3}"
BASELINE_SEC="${BASELINE_SEC:-300}"
FAULT_SEC="${FAULT_SEC:-420}"
RECOVERY_SEC="${RECOVERY_SEC:-420}"
POLL_SEC="${POLL_SEC:-10}"
CONFIGS="${CONFIGS:-static reactive proactive}"
SCENARIOS="${SCENARIOS:-wan_outage cloud_slow}"
OUT_DIR="${OUT_DIR:-results/remeasure/aiops/campaign}"; mkdir -p "$OUT_DIR"
SSH=(ssh -i "$KEY" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o ConnectTimeout=8 "ec2-user@$CLOUD_IP")
COMPOSE="docker compose -f docker-compose.gateway.yml --env-file .env.gateway"

q(){ curl -s --get "$PROM/api/v1/query" --data-urlencode "query=$1" 2>/dev/null \
  | python3 -c "import sys,json
try: r=json.load(sys.stdin)['data']['result']; print(r[0]['value'][1] if r else 'nan')
except: print('nan')"; }

PUB_PID=""
cleanup(){
  [[ -n "$PUB_PID" ]] && kill "$PUB_PID" 2>/dev/null || true
  pkill -f "index.js.*-t iot-data" 2>/dev/null || true
  "${SSH[@]}" "docker start cloud-mqtt 2>/dev/null; sudo tc qdisc del dev eth0 root 2>/dev/null; true" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

fault_on(){
  case "$1" in
    wan_outage) "${SSH[@]}" "docker stop cloud-mqtt" >/dev/null 2>&1 ;;
    cloud_slow) "${SSH[@]}" "sudo tc qdisc add dev eth0 root netem delay 800ms loss 30%" >/dev/null 2>&1 ;;
  esac
}
fault_off(){
  case "$1" in
    wan_outage) "${SSH[@]}" "docker start cloud-mqtt" >/dev/null 2>&1 ;;
    cloud_slow) "${SSH[@]}" "sudo tc qdisc del dev eth0 root" >/dev/null 2>&1 ;;
  esac
}

stack_up(){
  local cfg="$1"
  $COMPOSE --profile multi --profile adaptive down --remove-orphans >/dev/null 2>&1 || true
  if [[ "$cfg" == "static" ]]; then
    ADAPTIVE_FLUSH_ENABLED=false $COMPOSE --profile multi up -d --build >/dev/null 2>&1
  else
    ADAPTIVE_FLUSH_ENABLED=true AIOPS_POLICY="$cfg" \
      $COMPOSE --profile multi --profile adaptive up -d --build >/dev/null 2>&1
  fi
}

one_run(){
  local cfg="$1" sc="$2" run="$3"
  local tag="${cfg}_${sc}_run${run}"
  local tl="$OUT_DIR/${tag}.csv"
  local summ="$OUT_DIR/${tag}.json"
  [[ -s "$summ" ]] && { echo "[campaign] $tag đã có — bỏ qua (resume)"; return; }

  echo "───────────────────────────────────────────────────────────"
  echo "[campaign] RUN $tag (baseline $BASELINE_SEC + fault $FAULT_SEC + recovery $RECOVERY_SEC s)"
  stack_up "$cfg"; sleep 10
  if [[ -x "$HOME/iot-data-publisher/send_all.sh" ]]; then
    local dur=$(( BASELINE_SEC + FAULT_SEC + RECOVERY_SEC + 60 ))
    ( cd "$HOME/iot-data-publisher" && BROKER_HOST=localhost SPEED=10 DURATION=$dur ./send_all.sh ) \
      >"$OUT_DIR/${tag}_publisher.log" 2>&1 &
    PUB_PID=$!
  fi
  sleep 10

  echo "phase,epoch,t_rel,mode,queue,flush_eff,deferred_total,published_total" > "$tl"
  local T0; T0=$(date +%s)
  sample(){
    local ph="$1" e t
    e=$(date +%s); t=$((e-T0))
    echo "$ph,$e,$t,$(q 'max(fog_aiops_mode)'),$(q 'max(fog_gateway_store_queue_size)'),$(q 'max(fog_gateway_flush_interval_effective_sec)'),$(q 'sum(fog_gateway_windows_deferred_total)'),$(q 'sum(fog_gateway_mqtt_published_total)')" >> "$tl"
  }
  local END
  END=$(( $(date +%s) + BASELINE_SEC )); while (( $(date +%s) < END )); do sample BASELINE; sleep "$POLL_SEC"; done
  fault_on "$sc"; local FAULT_AT=$(( $(date +%s) - T0 ))
  END=$(( $(date +%s) + FAULT_SEC ));    while (( $(date +%s) < END )); do sample FAULT;    sleep "$POLL_SEC"; done
  fault_off "$sc"
  END=$(( $(date +%s) + RECOVERY_SEC )); while (( $(date +%s) < END )); do sample RECOVERY; sleep "$POLL_SEC"; done
  [[ -n "$PUB_PID" ]] && { kill "$PUB_PID" 2>/dev/null || true; PUB_PID=""; }
  pkill -f "index.js.*-t iot-data" 2>/dev/null || true

  python3 - "$tl" "$FAULT_AT" "$cfg" "$sc" "$run" > "$summ" <<'PY'
import csv, json, sys
tl, fault_at, cfg, sc, run = sys.argv[1], int(sys.argv[2]), sys.argv[3], sys.argv[4], sys.argv[5]
rows = list(csv.DictReader(open(tl)))
def f(r, k):
    try: return float(r[k])
    except: return float('nan')
def series(ph, k): return [f(r, k) for r in rows if r['phase'] == ph and f(r, k) == f(r, k)]
detect = next((int(r['t_rel']) for r in rows if r['phase'] == 'FAULT' and f(r, 'mode') >= 1), None)
pub = series('FAULT', 'published_total')
defr = [v for ph in ('FAULT', 'RECOVERY') for v in series(ph, 'deferred_total')]
out = {
  "config": cfg, "scenario": sc, "run": run, "fault_at": fault_at,
  "mttd_sec": (detect - fault_at) if detect is not None else None,
  "peak_mode": max(series('FAULT', 'mode') or [0]),
  "peak_queue": max((series('FAULT', 'queue') or [0]) + (series('RECOVERY', 'queue') or [0])),
  "wan_publishes_in_fault": (pub[-1] - pub[0]) if len(pub) >= 2 else None,
  "windows_deferred": (max(defr) - min(defr)) if len(defr) >= 2 else 0,
  "end_mode": series('RECOVERY', 'mode')[-1] if series('RECOVERY', 'mode') else None,
  "recovered": bool(series('RECOVERY', 'mode')) and series('RECOVERY', 'mode')[-1] == 0,
}
print(json.dumps(out, ensure_ascii=False, indent=1))
PY
  echo "[campaign] ✔ $tag → $summ"
}

for sc in $SCENARIOS; do
  if [[ "$sc" == "cloud_slow" ]] && ! "${SSH[@]}" "sudo -n tc qdisc show >/dev/null 2>&1"; then
    echo "[campaign] ⚠ bỏ qua cloud_slow: không có sudo tc trên EC2"; continue
  fi
  for cfg in $CONFIGS; do
    for run in $(seq 1 "$RUNS"); do one_run "$cfg" "$sc" "$run"; done
  done
done

# ── Tổng hợp ──────────────────────────────────────────────────────────────────
python3 - "$OUT_DIR" <<'PY'
import glob, json, os, statistics as st, sys
out_dir = sys.argv[1]
runs = [json.load(open(p)) for p in glob.glob(os.path.join(out_dir, "*_run*.json"))]
if not runs:
    print("Chưa có run nào."); sys.exit(0)
groups = {}
for r in runs:
    groups.setdefault((r["scenario"], r["config"]), []).append(r)
lines = ["# BÁO CÁO CHIẾN DỊCH ĐO LIVE TẦNG AIOPS", "",
         f"*{len(runs)} run · sinh tự động bởi kb_aiops_campaign.sh — không gõ tay số*", "",
         "| Kịch bản | Cấu hình | Runs | MTTD (median) | Mode đỉnh | Queue đỉnh | WAN publish/sự cố | Cửa sổ hoãn | Hồi phục |",
         "|---|---|---|---|---|---|---|---|---|"]
NAMES = {0: "NORMAL", 1: "DEGRADED", 2: "CRITICAL"}
for (sc, cfg), rs in sorted(groups.items()):
    mttd = [r["mttd_sec"] for r in rs if r["mttd_sec"] is not None]
    wan = [r["wan_publishes_in_fault"] for r in rs if r["wan_publishes_in_fault"] is not None]
    lines.append("| {} | {} | {} | {} | {} | {:.0f} | {} | {:.0f} | {}/{} |".format(
        sc, cfg, len(rs),
        (f"{st.median(mttd):.0f}s" if mttd else "—"),
        NAMES.get(int(max(r['peak_mode'] for r in rs)), "?"),
        max(r["peak_queue"] for r in rs),
        (f"{st.median(wan):.0f}" if wan else "—"),
        st.median([r["windows_deferred"] for r in rs]),
        sum(1 for r in rs if r["recovered"]), len(rs)))
path = os.path.join(out_dir, "BAO_CAO_CAMPAIGN.md")
open(path, "w").write("\n".join(lines) + "\n")
print("\n".join(lines))
print(f"\n📁 {path}")
PY