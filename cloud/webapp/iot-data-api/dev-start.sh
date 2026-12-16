#!/usr/bin/env bash
# ============================================================================
# Chạy trang "Điện nhà tôi" ở máy cá nhân để xem giao diện.
#
# Dùng một MySQL RIÊNG trên cổng 3399 (thư mục ~/.cache/claude-mysqltest),
# không đụng tới MySQL 3306 sẵn có trên máy. Dữ liệu mẫu 2 hộ gia đình đã
# được nạp sẵn ở đó — có tháng này và tháng trước để phần so sánh có nghĩa.
#
#   ./dev-start.sh          chạy
#   ./dev-start.sh stop     dừng
#   ./dev-start.sh reseed   nạp lại dữ liệu mẫu từ đầu
# ============================================================================
set -euo pipefail
cd "$(dirname "$0")"

DD="$HOME/.cache/claude-mysqltest"
PORT_DB=3399
PORT_WEB=9000

# Khoá API cho trợ lý: lấy từ .env.gateway của dự án nếu có.
# Chỉ trích đúng dòng cần, KHÔNG source cả file — file đó còn chứa tham số JVM
# (kiểu -XX:+UseSerialGC) mà bash sẽ hiểu nhầm là lệnh.
ENV_FILE="../../../.env.gateway"
if [[ -f "$ENV_FILE" ]]; then
  for key in GEMINI_API_KEY GOOGLE_API_KEY ANTHROPIC_API_KEY; do
    line=$(grep -m1 "^${key}=" "$ENV_FILE" 2>/dev/null || true)
    [[ -n "$line" ]] && export "${line?}"
  done
fi

stop_all() {
  pkill -f "node index.js" 2>/dev/null || true
  mysqladmin --no-defaults -u root -h 127.0.0.1 -P "$PORT_DB" shutdown 2>/dev/null || true
  echo "Đã dừng web app và CSDL."
}

if [[ "${1:-}" == "stop" ]]; then stop_all; exit 0; fi

# ── 1. CSDL ─────────────────────────────────────────────────────────────────
if ! nc -z 127.0.0.1 "$PORT_DB" 2>/dev/null; then
  if [[ ! -d "$DD/data/mysql" ]]; then
    echo "Chưa có CSDL — đang khởi tạo lần đầu..."
    mkdir -p "$DD"
    # --no-defaults: bỏ qua my.cnf hệ thống (có biến cũ không tương thích MySQL 9)
    mysqld --no-defaults --initialize-insecure --datadir="$DD/data" 2>/dev/null || true
  fi
  echo "Đang bật CSDL trên cổng $PORT_DB..."
  nohup mysqld --no-defaults --datadir="$DD/data" --port="$PORT_DB" \
        --socket="$DD/s.sock" --mysqlx=0 > "$DD/mysqld.log" 2>&1 &
  for _ in $(seq 1 30); do
    nc -z 127.0.0.1 "$PORT_DB" 2>/dev/null && break
    sleep 1
  done
fi
nc -z 127.0.0.1 "$PORT_DB" 2>/dev/null || { echo "CSDL không lên được. Xem $DD/mysqld.log"; exit 1; }

export DB_HOST=127.0.0.1 DB_PORT="$PORT_DB" DB_USER=root DB_PASS= DB_NAME=iotdata_fog

# ── 2. Dữ liệu mẫu ──────────────────────────────────────────────────────────
need_seed=false
[[ "${1:-}" == "reseed" ]] && need_seed=true
if ! $need_seed; then
  rows=$(node -e "
    const m=require('mysql2/promise');
    m.createConnection({host:'127.0.0.1',port:$PORT_DB,user:'root',password:'',database:'iotdata_fog'})
     .then(c=>c.query('SELECT COUNT(*) n FROM fog_household_data'))
     .then(([r])=>{console.log(r[0].n);process.exit(0)})
     .catch(()=>{console.log(0);process.exit(0)})" 2>/dev/null || echo 0)
  [[ "$rows" -lt 100 ]] && need_seed=true
fi
if $need_seed; then
  if [[ -f seed-demo.js ]]; then
    echo "Đang nạp dữ liệu mẫu..."
    node seed-demo.js
  else
    echo "⚠ Không tìm thấy seed-demo.js — CSDL sẽ trống."
  fi
fi

# ── 3. Web app ──────────────────────────────────────────────────────────────
pkill -f "node index.js" 2>/dev/null || true
sleep 1
[[ -d node_modules ]] || npm install --no-audit --no-fund
SESSION_SECRET="${SESSION_SECRET:-dev-secret-doi-khi-len-that}" \
  nohup node index.js > /tmp/dien-nha-toi.log 2>&1 &
sleep 3

if curl -sf -o /dev/null "http://localhost:$PORT_WEB/home.html"; then
  echo ""
  echo "  ✓ Đang chạy"
  echo ""
  echo "    Trang chủ nhà:      http://localhost:$PORT_WEB/home.html"
  echo "    Dashboard kỹ thuật: http://localhost:$PORT_WEB/index.html"
  echo ""
  if [[ -n "${GEMINI_API_KEY:-}" ]]; then
    echo "    Trợ lý AI: đã bật"
  else
    echo "    Trợ lý AI: tắt (chưa thấy GEMINI_API_KEY) — khu vực chat sẽ tự ẩn"
  fi
    echo ""
    echo "    Tài khoản thử: baonguyen / DienNha@2026"
  echo "    Nhật ký:   tail -f /tmp/dien-nha-toi.log"
  echo "    Dừng lại:  ./dev-start.sh stop"
  echo ""
else
  echo "✗ Web app không lên được. Xem: cat /tmp/dien-nha-toi.log"
  exit 1
fi
