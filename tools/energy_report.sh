#!/usr/bin/env bash
# ============================================================================
# ENERGY REPORT — Green Computing: ước lượng công suất/năng lượng/carbon của
# TỪNG TẦNG trong lúc hệ chịu tải, từ mẫu `docker stats` thật (không bịa số).
#
# Mô hình quy đổi (ghi rõ trong báo cáo — đơn giản, kiểm chứng được):
#   • Gateway (mô phỏng Pi 5): P = P_IDLE_PI + CPU% × (P_MAX_PI − P_IDLE_PI)
#       P_IDLE_PI=2.7W, P_MAX_PI=11.6W (đo bởi raspberry.tips 2026 / Jeff Geerling)
#   • Cloud EC2 (share của t3.large): P = CPU_host% × TDP_SHARE (mặc định 2 vCPU
#       trên host ~ 17W/2vCPU theo ước tính public-cloud per-vCPU ~8.5W)
#   • Carbon: hệ số lưới điện VN GRID_CO2=0.72 kgCO2/kWh (điều chỉnh theo nguồn mới)
#
# Dùng (trong lúc đang có tải, chạy DURATION giây):
#   CLOUD_IP=<ip> KEY=~/.ssh/storm.pem DURATION=300 ./tools/energy_report.sh
# Ra: results/remeasure/energy_<ts>.csv (mẫu 5s) + tóm tắt W trung bình mỗi tầng.
# ============================================================================
set -euo pipefail
cd "$(dirname "$0")/.."

DURATION="${DURATION:-300}"
SAMPLE="${SAMPLE:-5}"
CLOUD_IP="${CLOUD_IP:-52.74.153.60}"
KEY="${KEY:-$HOME/.ssh/storm.pem}"
P_IDLE_PI="${P_IDLE_PI:-2.7}"; P_MAX_PI="${P_MAX_PI:-11.6}"
W_PER_VCPU="${W_PER_VCPU:-8.5}"; VCPUS="${VCPUS:-2}"
GRID_CO2="${GRID_CO2:-0.72}"
OUT_DIR="${OUT_DIR:-results/remeasure}"
mkdir -p "$OUT_DIR"
OUT="$OUT_DIR/energy_$(date +%Y%m%d-%H%M%S).csv"

echo "epoch,tier,cpu_pct_sum,power_w" > "$OUT"
N=$(( DURATION / SAMPLE ))
echo "[energy] Lấy $N mẫu (mỗi ${SAMPLE}s) — gateway local + cloud ${CLOUD_IP:-'(bỏ qua: chưa đặt CLOUD_IP/KEY)'}"

for i in $(seq 1 "$N"); do
  E=$(date +%s)
  # Gateway local: tổng CPU% các container gw-*
  GW_CPU=$(docker stats --no-stream --format '{{.Name}} {{.CPUPerc}}' 2>/dev/null \
    | awk '/^gw-/ {gsub("%","",$2); s+=$2} END {printf "%.1f", s+0}')
  GW_N=$(docker ps --format '{{.Names}}' | grep -c '^gw-' || true)
  GW_W=$(python3 -c "print(round($GW_N*$P_IDLE_PI + ($GW_CPU/100.0)*($P_MAX_PI-$P_IDLE_PI), 2))")
  echo "$E,gateway,$GW_CPU,$GW_W" >> "$OUT"

  if [[ -n "$CLOUD_IP" && -n "$KEY" ]]; then
    C_CPU=$(ssh -i "$KEY" -o StrictHostKeyChecking=no -o ConnectTimeout=8 "ec2-user@$CLOUD_IP" \
      "top -bn1 | awk '/%Cpu/ {print 100-\$8}'" 2>/dev/null || echo nan)
    C_W=$(python3 -c "
try: print(round(($C_CPU/100.0)*$W_PER_VCPU*$VCPUS, 2))
except Exception: print('nan')")
    echo "$E,cloud,$C_CPU,$C_W" >> "$OUT"
  fi
  sleep "$SAMPLE"
done

python3 - "$OUT" "$GRID_CO2" <<'PY'
import csv, sys, statistics as st
rows=list(csv.DictReader(open(sys.argv[1]))); co2=float(sys.argv[2])
for tier in ("gateway","cloud"):
    w=[float(r["power_w"]) for r in rows if r["tier"]==tier and r["power_w"]!="nan"]
    if not w: continue
    mw=st.mean(w)
    kwh_mo=mw*24*30/1000
    print(f"[energy] {tier:8s}: TB {mw:.1f} W  → {kwh_mo:.1f} kWh/tháng  ≈ {kwh_mo*co2:.1f} kgCO2/tháng")
print(f"[energy] 📁 {sys.argv[1]} (hệ số lưới {co2} kgCO2/kWh — chỉnh GRID_CO2 nếu có nguồn mới)")
PY
