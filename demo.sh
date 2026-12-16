#!/usr/bin/env bash
# ============================================================================
# DEMO BẢO VỆ ĐỒ ÁN — Fog Computing cho phân tích dữ liệu IoT nhà thông minh
#
#   ./demo.sh          menu tương tác (mỗi phím một bước)
#   ./demo.sh 2        chạy thẳng một bước
#   ./demo.sh rehearse chạy thử toàn bộ ①→⑦ không dừng (tập dượt)
#
# Thứ tự trình bày (~8 phút): ① → ② → ③ → ④ → ⑤ → ⑥, ⑦ dự phòng.
# Thiếu thời gian thì giữ ① ② ③ ⑤ — đúng phần cốt lõi của đồ án.
# ============================================================================
set -uo pipefail
cd "$(dirname "$0")"
D=tools/demo

run() {
  case "$1" in
    0) bash $D/setup.sh ;;
    1) bash $D/1_overview.sh ;;
    2) python3 $D/2_edge_drop.py ;;
    3) bash $D/3_wan_outage.sh ;;
    4) bash $D/4_self_heal.sh ;;
    5) python3 tools/prove_alerts.py ;;
    6) bash $D/6_web.sh ;;
    7) bash $D/7_mapek.sh ;;
    8) bash $D/8_aiops_heal.sh ;;
    9) bash $D/teardown.sh ;;
    *) echo "Bước không hợp lệ: $1"; return 1 ;;
  esac
}

if [[ $# -gt 0 ]]; then
  if [[ "$1" == "rehearse" ]]; then
    rc=0
    for s in 1 2 3 4 5 6 7; do run "$s" || { rc=1; echo "!! Bước $s CHƯA ĐẠT"; }; done
    exit $rc
  fi
  run "$1"; exit $?
fi

while true; do
  cat <<'MENU'

══════════════════════════ DEMO BẢO VỆ ĐỒ ÁN ══════════════════════════
  0  Chuẩn bị: bật EC2, cloud, 8 gateway, phát DEBS 40 nhà  (15' trước giờ)
  ─────────────────────────────────────────────────────────────────────
  1  ① Hệ đang chạy: 8 gateway, đám mây chỉ còn 1 bolt       CT 2, 9
  2  ② Bản tin thô bị drop tại biên, chỉ (count,sum) qua WAN  CT 1, 3
  3  ③ Mất WAN 90 s: lưu tạm–chuyển tiếp, DB đủ, không trùng   CT 4, 8
  4  ④ Crash một gateway → tự phục hồi (MTTR)                CT 7
  5  ⑤ Cảnh báo tại biên → Slack đúng kênh từng nhà           CT 5, 6
  6  ⑥ Web chủ nhà + trợ lý hỏi đáp
  7  ⑦ (dự phòng) MAPE-K giãn chu kỳ gửi lô 60 → 240 s       CT 11
  8  ⑧ Gateway TREO → AIOps tự chẩn đoán + restart + Slack
     Topology biên → WAN → mây: http://localhost:9109/topology
  ─────────────────────────────────────────────────────────────────────
  9  Kết thúc: dừng tất cả, tắt EC2                q  Thoát
MENU
  read -r -p "Chọn bước: " c
  [[ "$c" == "q" ]] && exit 0
  run "$c"
  read -r -p $'\nEnter để quay lại menu...' _
done
