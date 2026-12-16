#!/usr/bin/env bash
# Bước 0 — Chuẩn bị (chạy ~15 phút trước giờ bảo vệ).
#   IP hiện tại có được mở trên security group? → bật EC2 → đồng bộ cấu hình cloud
#   → cloud chạy, topology ACTIVE → bật 8 gateway → phát DEBS 40 nhà → chờ dữ liệu vào DB.
source "$(dirname "$0")/lib.sh"

title "0. CHUẨN BỊ HỆ THỐNG DEMO"

# ── 1. IP mạng hiện tại phải nằm trong security group ────────────────────────
MYIP=$(curl -s -m 5 https://checkip.amazonaws.com || true)
ALLOWED=$(grep -m1 '^your_ip_cidr' "$TF_DIR/terraform.tfvars" | sed -E 's/.*"([^"]+)".*/\1/')
if [[ "$ALLOWED" == "0.0.0.0/0" ]]; then
  ok "Security group đang mở cho mọi IP (0.0.0.0/0) — không cần cập nhật IP"
elif [[ -n "$MYIP" && "$MYIP/32" != "$ALLOWED" ]]; then
  warn "IP hiện tại $MYIP khác IP được mở trên EC2 ($ALLOWED) — EC2 sẽ chặn kết nối."
  read -r -p "  Cập nhật security group sang $MYIP/32 bằng terraform apply? [y/N] " a
  if [[ "$a" =~ ^[yY]$ ]]; then
    sed -i '' -E "s|^your_ip_cidr *=.*|your_ip_cidr  = \"$MYIP/32\"   # cập nhật $(date +%F) bởi tools/demo/setup.sh|" "$TF_DIR/terraform.tfvars"
    (cd "$TF_DIR" && terraform apply -input=false -auto-approve | grep -E "Apply complete|Error")
  else
    fail "Dừng lại. Hãy mở IP rồi chạy lại."; exit 1
  fi
else
  ok "IP $MYIP đã được mở trên security group"
fi

# ── 2. Bật EC2 nếu đang tắt ──────────────────────────────────────────────────
ID=$(cd "$TF_DIR" && terraform show -json | python3 -c "import sys,json; r=json.load(sys.stdin)['values']['root_module']['resources']; print(next(x['values']['id'] for x in r if x['type']=='aws_instance'))")
STATE=$(aws ec2 describe-instances --region "$AWS_REGION" --instance-ids "$ID" --query 'Reservations[0].Instances[0].State.Name' --output text)
if [[ "$STATE" != "running" ]]; then
  say "Bật EC2 $ID (đang $STATE)..."
  aws ec2 start-instances --region "$AWS_REGION" --instance-ids "$ID" >/dev/null
  aws ec2 wait instance-running --region "$AWS_REGION" --instance-ids "$ID"
fi
for _ in $(seq 1 30); do cloud_up && break; sleep 5; done
need_cloud
ok "EC2 $ID đang chạy tại $CLOUD_IP"

# ── 3. Đồng bộ .env.cloud rồi bật toàn bộ dịch vụ cloud ───────────────────────
LOCAL_SUM=$(shasum .env.cloud | cut -c1-40)
REMOTE_SUM=$("${SSH[@]}" "sha1sum ~/stormsmarthome2/.env.cloud 2>/dev/null | cut -c1-40" || true)
RESUBMIT=0
if [[ "$LOCAL_SUM" != "$REMOTE_SUM" ]]; then
  say "Cấu hình cloud thay đổi → chép .env.cloud lên EC2"
  scp -q -i "$KEY" -o LogLevel=ERROR .env.cloud "ec2-user@$CLOUD_IP:stormsmarthome2/.env.cloud"
  "${SSH[@]}" "chmod 600 ~/stormsmarthome2/.env.cloud; \
    if [ -d $GITOPS_DIR ]; then cp ~/stormsmarthome2/.env.cloud $GITOPS_DIR/.env.cloud; chmod 600 $GITOPS_DIR/.env.cloud; fi"
  RESUBMIT=1
fi
say "Bật dịch vụ cloud (docker compose up -d)..."
# Nếu EC2 đã có gitops-agent (deploy/README.md): chạy compose ở thư mục GitOps với override
# + tag image trong Git, để bước này KHÔNG đổi iot-data-api/home-web/topology về image build
# tay (agent sẽ phải kéo lại). Không có thư mục GitOps thì chạy như cũ.
CLOUD_DC="if [ -d $GITOPS_DIR ]; then cd $GITOPS_DIR && set -a && . deploy/cloud/images.env && set +a && \
  DC='docker compose -p stormsmarthome2 -f docker-compose.cloud.yml -f deploy/cloud/compose.override.yml --env-file .env.cloud'; \
  else cd ~/stormsmarthome2 && DC='docker compose -f docker-compose.cloud.yml --env-file .env.cloud'; fi"
"${SSH[@]}" "$CLOUD_DC && \$DC up -d \
  cloud-mqtt cloud-mysql cloud-zookeeper cloud-nimbus cloud-supervisor jaeger cloud-storm-exporter iot-data-api home-web 2>&1 | tail -1"
"${SSH[@]}" "test -d $GITOPS_DIR" && ok "Cloud do GitOps quản lý · $("${SSH[@]}" "cat $GITOPS_DIR/.gitops-state/cloud/status.json 2>/dev/null" | python3 -c 'import sys,json
try: d=json.load(sys.stdin); print(d["status"], d["revision"][:7])
except Exception: print("chưa có trạng thái")')"

# Topology: nộp lại nếu chưa có hoặc cấu hình vừa đổi (ngưỡng cảnh báo nằm trong topology).
# Sau khi EC2 khởi động lại, Nimbus có thể lên TRƯỚC ZooKeeper, gặp ConnectionLoss
# rồi chết; container vẫn "Up" vì Storm UI chạy chung nên restart policy không kích
# hoạt. Kiểm tra Nimbus trả lời thật (API UI gọi Thrift tới Nimbus), không thì khởi
# động lại riêng Nimbus khi ZooKeeper đã sẵn sàng.
nimbus_ok() { "${SSH[@]}" "curl -sf -m 5 localhost:8080/api/v1/topology/summary" >/dev/null 2>&1; }
say "Chờ Storm Nimbus sẵn sàng..."
for attempt in 1 2 3; do
  for _ in $(seq 1 15); do nimbus_ok && break 2; sleep 4; done
  warn "Nimbus chưa trả lời (lần $attempt) → khởi động lại cloud-nimbus"
  "${SSH[@]}" "docker restart cloud-nimbus >/dev/null"
done
nimbus_ok || { fail "Nimbus vẫn không trả lời — xem: docker logs cloud-nimbus"; exit 1; }
TOPO=$("${SSH[@]}" "curl -s -m 5 localhost:8080/api/v1/topology/summary" | python3 -c 'import sys,json
try: print(" ".join(t["status"] for t in json.load(sys.stdin)["topologies"] if t["name"]=="fog-cloud"))
except Exception: print("")' || true)
if [[ "$TOPO" != "ACTIVE" || $RESUBMIT -eq 1 ]]; then
  say "Nộp topology fog-cloud (khoảng 1–2 phút)..."
  "${SSH[@]}" "$CLOUD_DC && \
    (docker exec cloud-nimbus storm kill fog-cloud -w 1 >/dev/null 2>&1 || true) && \
    until ! docker exec cloud-nimbus storm list 2>/dev/null | grep -q fog-cloud; do sleep 3; done && \
    \$DC up -d --force-recreate cloud-topo-submit >/dev/null 2>&1 && \
    until [ \"\$(docker inspect -f '{{.State.Status}}' cloud-topo-submit)\" = exited ]; do sleep 5; done && \
    docker logs cloud-topo-submit 2>&1 | tail -1"
fi
ok "Topology fog-cloud ACTIVE · Storm UI http://$CLOUD_IP:8080"

# ── 4. Bật 8 gateway + giám sát ở máy local ──────────────────────────────────
grep -q "^CLOUD_PUBLIC_IP=$CLOUD_IP$" .env.gateway || ./infrastructure/scripts/set-cloud-ip.sh "$CLOUD_IP" >/dev/null
say "Bật 8 gateway, broker local, Prometheus, Grafana..."
"${COMPOSE_GW[@]}" up -d 2>&1 | tail -1
for _ in $(seq 1 60); do
  [[ $(docker ps --filter health=healthy --format '{{.Names}}' | grep -c '^gw-0') -eq 8 ]] && break; sleep 3
done
for _ in $(seq 1 60); do docker logs gw-01 2>&1 | grep -q "Alerting ON" && break; sleep 2; done
ok "8/8 gateway healthy · $(docker logs gw-01 2>&1 | grep -m1 'Alerting ON' | sed 's/.*Alerting ON: //')"

# AIOps engine: vòng khắc phục gateway (⑧) + trang phân bố biên/mây.
# AIOPS_PLACEMENT=observe: engine HIỂN THỊ đề xuất phân bố nhưng không tự gửi lệnh,
# để bước ③ (mất WAN) giữ đúng hành vi đã đo — chính sách tự động sẽ giữ hàng đợi
# tại biên tới khi hệ về NORMAL (~2–4 phút), làm lệch thời gian xả trong demo.
# Bước ⑦ vẫn điều khiển được qua kênh ghi đè của người vận hành.
say "Bật AIOps engine (khắc phục gateway + trang phân bố)..."
AIOPS_PLACEMENT="${AIOPS_PLACEMENT:-observe}" "${COMPOSE_GW[@]}" --profile adaptive up -d --build fog-aiops 2>&1 | tail -1
docker exec fog-aiops rm -f /data/override_mode 2>/dev/null || true
for _ in $(seq 1 20); do curl -sf -m 2 localhost:9109/api/placement >/dev/null && break; sleep 2; done
curl -sf -m 2 localhost:9109/api/placement >/dev/null && ok "AIOps engine chạy · http://localhost:9109/topology"                                                      || warn "AIOps engine chưa trả lời — xem: docker logs fog-aiops"

# ── 5. Phát lại DEBS 40 nhà (10 msg/s mỗi nhà ≈ 400 msg/s, như KB1-A) ─────────
# Luôn khởi động lại publisher để có đủ 3 giờ tính từ lúc chuẩn bị: publisher cũ có
# DURATION cố định, nếu tái dùng có thể tự dừng giữa buổi demo → mọi thiết bị "im
# lặng" → hàng trăm cảnh báo SILENCE làm Slack trả 429 (gặp khi diễn tập 16/12).
if pgrep -f "index.js.*-t iot-data" >/dev/null || pgrep -f "send_all.sh" >/dev/null; then
  pkill -f "send_all.sh" 2>/dev/null || true
  pkill -f "index.js.*-t iot-data" 2>/dev/null || true
  sleep 2
fi
say "Phát lại DEBS 40 nhà × 10 msg/s (chạy nền 3 giờ, đến $(date -v+3H +%H:%M 2>/dev/null || date -d '+3 hours' +%H:%M))..."
(cd "$PUBLISHER_DIR" && BROKER_HOST=localhost SPEED=10 DURATION=10800 nohup ./send_all.sh \
   > "$STATE_DIR/publisher.log" 2>&1 &)
sleep 5
pgrep -f "index.js.*-t iot-data" >/dev/null && ok "Publisher DEBS đang chạy" || fail "Publisher DEBS không khởi động — xem $STATE_DIR/publisher.log"

# ── 6. Chờ dữ liệu đi hết đường xuống DB ─────────────────────────────────────
say "Chờ lô đầu tiên vào DB (tối đa ~2 phút)..."
for _ in $(seq 1 30); do
  NROWS=$(cloud_sql "SELECT COUNT(*) FROM fog_device_data WHERE updatedAt > (UNIX_TIMESTAMP()-180)*1000" -N || echo 0)
  [[ "${NROWS:-0}" -gt 0 ]] && break; sleep 5
done
[[ "${NROWS:-0}" -gt 0 ]] && ok "Dữ liệu đang vào DB ($NROWS dòng thiết bị ghi trong 3 phút gần nhất)" \
                       || warn "Chưa thấy dữ liệu mới trong DB — kiểm tra lại log gateway/cloud"

title "SẴN SÀNG — mở 4 tab"
echo "  Grafana       http://localhost:3000        (admin/admin) → trang chủ: Tổng quan vận hành"
echo "  Topology AIOps http://localhost:9109/topology  (luồng xử lý biên → WAN → mây, trạng thái gateway)"
echo "  Storm UI      http://$CLOUD_IP:8080"
echo "  Web chủ nhà   http://$CLOUD_IP:9000        (tài khoản trong .env.demo)"
echo "  Slack         kênh mặc định + kênh nhà 1, nhà 3"
