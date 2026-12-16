#!/usr/bin/env bash
# Bước ⑥ — Ứng dụng web cho chủ nhà + trợ lý hỏi đáp (đọc dữ liệu thật của pipeline).
source "$(dirname "$0")/lib.sh"
need_cloud
[[ -f .env.demo ]] && source .env.demo
USER_="${DEMO_WEB_USER:?Thiếu DEMO_WEB_USER trong .env.demo}"; PASS_="${DEMO_WEB_PASS:?Thiếu DEMO_WEB_PASS}"
URL="http://$CLOUD_IP:9000"
JAR="$STATE_DIR/.cookie"
QUESTION="${QUESTION:-Hôm nay thiết bị nào tốn điện nhất và tốn bao nhiêu tiền?}"

title "⑥ ỨNG DỤNG WEB CHO CHỦ NHÀ"
curl -s -m 10 -c "$JAR" -H 'Content-Type: application/json' \
  -d "{\"username\":\"$USER_\",\"password\":\"$PASS_\"}" "$URL/api/auth/login" \
  | python3 -c 'import sys,json
a = json.load(sys.stdin).get("account") or {}
sc = a.get("scope") or {}
if not a:
    print("\033[31m✘\033[0m Đăng nhập thất bại"); sys.exit(1)
print("\033[32m✔\033[0m Đăng nhập %s — phạm vi nhà %s, hộ %s" % (a.get("username"), sc.get("houseId"), sc.get("householdId")))'
say "Mở trình duyệt: $URL"
${DEMO_NO_OPEN:+:} open "$URL" 2>/dev/null || true

say "Hỏi trợ lý: “${QUESTION}”"
curl -s -m 90 -b "$JAR" -H 'Content-Type: application/json' \
  -d "$(python3 -c 'import json,sys; print(json.dumps({"question": sys.argv[1]}))' "$QUESTION")" \
  "$URL/api/home/assistant/ask" | python3 -c '
import sys, json, textwrap
r = json.load(sys.stdin)
if "answer" not in r:
    print("\033[31m✘\033[0m", r.get("error", r)); sys.exit(1)
print("\n".join("   " + l for l in textwrap.wrap(r["answer"], 90)))
tools = ", ".join(r.get("toolsUsed", [])) or ("câu trả lời từ bộ đệm" if r.get("fromCache") else "—")
q = r.get("quota", {})
print("\033[32m✔\033[0m Trợ lý đã gọi công cụ: %s · còn %s/%s lượt hỏi hôm nay" % (tools, q.get("remaining"), q.get("limit")))'
