# Handbook demo bảo vệ đồ án

Fog Computing cho phân tích dữ liệu IoT nhà thông minh. Các lệnh chạy ở thư mục gốc repo: `cd ~/stormsmarthome2`.
Chi tiết từng bước có trong [DEMO_RUNBOOK.md](DEMO_RUNBOOK.md). File này gom mọi thứ cần cho ngày demo vào một chỗ: link, lịch chuẩn bị, lời nói, câu hỏi dự kiến và cách xử lý sự cố.

---

## 1. Link (mở sẵn theo thứ tự tab)

### Tab chính khi trình bày

| # | Tab | Link | Ghi chú |
|---|---|---|---|
| 1 | Grafana: Tổng quan vận hành | http://localhost:3000/d/fog-overview | admin / admin. Mở suốt buổi |
| 2 | Topology biên → WAN → mây | http://localhost:9109/topology | Đồ thị luồng xử lý kiểu Storm UI |
| 3 | Storm UI (cloud) | http://13.55.158.135:8080 | Topology `fog-cloud`, 1 bolt `bolt-cloud-merge` |
| 4 | Web chủ nhà | http://13.55.158.135:9000 | Tài khoản: `DEMO_WEB_USER` / `DEMO_WEB_PASS` trong `.env.demo` |
| 5 | Slack | ứng dụng Slack | Kênh vận hành, kênh nhà 1, kênh nhà 3 |
| 6 | GitHub Actions (CI/CD) | https://github.com/Potato1476/stormsmarthome2/actions | Chỉ mở khi nói phần CI/CD |

### Giám sát phía biên (máy laptop)

| Thành phần | Link |
|---|---|
| Grafana: Tổng quan vận hành | http://localhost:3000/d/fog-overview |
| Grafana: Log tập trung | http://localhost:3000/d/fog-logs |
| Grafana: Hệ giám sát, cảnh báo & trace | http://localhost:3000/d/fog-observability |
| Grafana: Container & máy chủ | http://localhost:3000/d/fog-containers |
| Grafana: Fog vs Monolithic | http://localhost:3000/d/fog-vs-mono-001 |
| Prometheus: target | http://localhost:9090/targets |
| Prometheus: luật cảnh báo | http://localhost:9090/alerts |
| Alertmanager | http://localhost:9193 |
| AIOps: topology | http://localhost:9109/topology |
| AIOps: phân bố thành phần | http://localhost:9109/placement |
| AIOps: metrics engine | http://localhost:9109/metrics |
| AIOps: JSON topology | http://localhost:9109/api/topology |
| Metrics gateway gw-01 … gw-08 | http://localhost:9091/metrics … http://localhost:9098/metrics |
| Alloy (pipeline log biên) | http://localhost:12345 |

### Phía cloud (EC2 13.55.158.135, Elastic IP cố định)

| Thành phần | Link |
|---|---|
| Storm UI | http://13.55.158.135:8080 |
| Web chủ nhà | http://13.55.158.135:9000 |
| Jaeger (trace end-to-end) | http://13.55.158.135:16686 |
| Storm exporter (metrics cloud) | http://13.55.158.135:8000/metrics |
| Alloy cloud | http://13.55.158.135:12345 |
| SSH | `ssh -i ~/.ssh/storm.pem ec2-user@13.55.158.135` |

### CI/CD GitOps (GitHub)

| Thành phần | Link |
|---|---|
| Repo, nhánh `ci-gitops` | https://github.com/Potato1476/stormsmarthome2/tree/ci-gitops |
| Tất cả lượt chạy Actions | https://github.com/Potato1476/stormsmarthome2/actions |
| Workflow CD (build + promote) | https://github.com/Potato1476/stormsmarthome2/actions/workflows/cd.yml |
| Workflow CI (test) | https://github.com/Potato1476/stormsmarthome2/actions/workflows/ci.yml |
| Manifest cloud (tag image mong muốn) | https://github.com/Potato1476/stormsmarthome2/blob/ci-gitops/deploy/cloud/images.env |
| Manifest gateway | https://github.com/Potato1476/stormsmarthome2/blob/ci-gitops/deploy/gateway/images.env |
| Lịch sử promote (mỗi commit = một lần triển khai) | https://github.com/Potato1476/stormsmarthome2/commits/ci-gitops/deploy/cloud/images.env |
| Image GHCR | https://github.com/Potato1476?tab=packages&repo_name=stormsmarthome2 |
| Tài liệu GitOps | [deploy/README.md](deploy/README.md) |

---

## 2. Lịch chuẩn bị

### Tối nay (bắt buộc)

- [ ] **Giải phóng ổ EC2.** Ổ đang đầy 96% (còn 1,4 GB). Khi có data, MySQL ghi binlog khoảng **1,1 GB mỗi 6–7 phút**. Không dọn thì bật data khoảng 10 phút là ổ đầy và MySQL dừng ghi, hỏng bước ①, ③, ⑥. Xem lệnh ở [mục 7](#7-dọn-binlog-mysql-trên-ec2).
- [ ] Sạc laptop, tắt thông báo hệ thống, tắt tự ngủ: `caffeinate -d &`.
- [ ] Kiểm tra `.env.demo` có `DEMO_WEB_USER` / `DEMO_WEB_PASS`.

### Sáng mai, khoảng 30 phút trước giờ demo

Publisher chạy 3 giờ tính từ lúc chạy bước 0. Đừng chạy quá sớm.

```bash
cd ~/stormsmarthome2
open -a Docker            # đợi Docker Desktop lên
./demo.sh 0               # bật EC2, cloud, 8 gateway, AIOps, publisher 40 nhà
```

Kết thúc đúng là thấy dòng `SẴN SÀNG — mở 4 tab` và `Cloud do GitOps quản lý · Synced …`.

### 15 phút trước

```bash
./demo.sh 1               # phải thấy ~250 bản tin/s, 40/40 nhà có dữ liệu
ssh -i ~/.ssh/storm.pem ec2-user@13.55.158.135 'df -h / | tail -1'   # ổ còn dư > 3 GB
```

- Mở đủ 6 tab ở [mục 1](#tab-chính-khi-trình-bày), phóng chữ terminal lên khoảng 18 pt.
- Slack: mở sẵn kênh vận hành và kênh nhà 1. Xoá tin nhắn thử cũ nếu muốn màn hình sạch.

### Không được làm trong lúc demo

- **Không push lên `ci-gitops`.** Push code (trừ tài liệu, script demo) sẽ kích hoạt CD. Khoảng 3–5 phút sau, agent trên EC2 thay iot-data-api, home-web và nộp lại topology, làm cloud gián đoạn khoảng 1 phút.
- Không chạy `./demo.sh 9` (tắt EC2) trước khi hội đồng hỏi xong.

---

## 3. Kịch bản trình bày (khoảng 10 phút)

Thiếu thời gian thì giữ **① ② ③ ⑤**. Menu tương tác: `./demo.sh`.

| Bước | Lệnh | Thời lượng | Mở tab | Chứng minh |
|---|---|---|---|---|
| ① | `./demo.sh 1` | 10 s | Topology, Storm UI | 8 gateway, cloud chỉ còn 1 bolt |
| ② | `./demo.sh 2` | 2–3 phút | Topology | Bản tin thô dừng tại biên, chỉ (count, sum) qua WAN |
| ③ | `./demo.sh 3` | 4–5 phút | Grafana Tổng quan | Mất WAN 90 s, mất 0 lô, 0 dòng trùng |
| ④ | `VICTIM=gw-01 ./demo.sh 4` | 15 s | Slack | Crash, Docker tự dựng lại, báo người dùng |
| ⑤ | `./demo.sh 5` | 1 phút | Slack | Cảnh báo tại biên vào đúng kênh từng nhà |
| ⑥ | `./demo.sh 6` | 15 s | Web chủ nhà | Web chủ nhà và trợ lý hỏi đáp |
| ⑦ | `./demo.sh 7` | 40 s | Topology | MAPE-K giãn chu kỳ 60 → 240 s |
| ⑧ | `VICTIM=gw-01 ./demo.sh 8` | 60 s | Slack, Topology | Gateway treo, AIOps tự chẩn đoán và restart |
| ⑨ | xem [mục 4](#4-demo-cicd-gitops) | 2 phút | GitHub Actions | CI/CD GitOps |

### ① Hệ đang chạy

> "Mỗi gateway là một Storm LocalCluster phục vụ 5 nhà, giống một Raspberry Pi đặt tại khu dân cư. Phần nặng (gộp, lọc, cảnh báo) chạy tại biên, nên đám mây chỉ còn một bolt hợp nhất."

Chỉ vào tab **Topology**: các node xanh là biên, phần sau WAN là mây. Ô gateway ở dải trên cùng bấm vào được để xem riêng từng gateway.

### ② Drop tại biên

> "10 bản tin thô vào, lên mây chỉ còn 1 bản ghi (count, sum) cho mỗi cửa sổ. Trung bình tính lại trên mây khớp đúng. Lưu lượng WAN giảm khoảng 84% so với gửi thô."

Trên Topology, chỉ vào cạnh **spout-rawdata → bolt-ingest**: số bản tin bỏ (shard, property ≠ 1) và tỉ lệ nén GZIP.

### ③ Mất WAN

> "Gateway lưu tạm rồi chuyển tiếp. Trong lúc mất mạng, hàng đợi dâng lên. Khi có mạng lại, hàng đợi xả về 0, DB không hụt phút nào, không có dòng trùng nhờ khoá idempotent."

Tab Grafana: panel **Hàng đợi store-and-forward**.

### ④ Crash (tầng 1: Docker)

> "Process chết thì Docker restart policy dựng lại trong khoảng 6 giây. AIOps không làm gì, chỉ phát hiện qua RestartCount và báo người dùng, cả kênh vận hành lẫn kênh của các nhà mà gateway đó phục vụ."

### ⑤ Cảnh báo tại biên

> "Cảnh báo sinh ngay tại gateway bằng EWMA z-score cộng ngưỡng cứng, không phải chờ lên mây. Có 3 kịch bản: quá tải thì CRITICAL, tải cao nhưng ổn định thì không báo, tủ lạnh tăng đột biến thì WARNING."

Khoảng 3 phút sau sẽ có 3 tin "device silent" từ plug 90/91/92. Đó là kênh phát hiện thiết bị im lặng, chạy đúng thiết kế.

### ⑥ Web chủ nhà

> "Dữ liệu thật đi qua toàn pipeline tới web. Tiền điện tính theo bậc thang EVN. Trợ lý trả lời dựa trên dữ liệu của chính nhà đó."

### ⑦ MAPE-K

> "Khi mây quá tải, AIOps ra lệnh cho 8 gateway giãn chu kỳ gửi lô 60 → 240 s, nâng GZIP lên 9, giữ cửa sổ tinh tại biên. Đây là dời việc xử lý về biên một cách động."

Tab Topology: cạnh vàng "AIOps dời về biên", nhãn "AIOps giãn ×4".

### ⑧ Gateway treo (tầng 2: AIOps)

> "Treo khác chết. Docker vẫn báo `running/healthy`, vì kernel vẫn bắt tay TCP hộ, nên restart policy không bao giờ kích hoạt. AIOps đối chiếu 3 nguồn (Prometheus, probe HTTP, Docker API). Xác nhận 30 giây thì restart, khoảng 60 giây là khôi phục, rồi báo Slack."

Ý chốt: **3 tầng phục hồi**.
- Crash: Docker, khoảng 6 s.
- Treo: AIOps, khoảng 1 phút.
- Hết ngân sách (3 lần/giờ): leo thang cho người, kèm chẩn đoán.

---

## 4. Demo CI/CD GitOps

**Cách an toàn (khuyên dùng): chiếu lại lượt đã chạy, không push trực tiếp.**

1. Mở https://github.com/Potato1476/stormsmarthome2/actions/workflows/cd.yml và bấm vào lượt xanh gần nhất. Chỉ 3 job: **test → image ×5 → promote**.
2. Mở lịch sử promote: https://github.com/Potato1476/stormsmarthome2/commits/ci-gitops/deploy/cloud/images.env
   > "Mỗi commit `deploy: promote sha-…` là một lần triển khai. Git là nguồn sự thật. Rollback chỉ là `git revert`."
3. Chứng minh máy chủ đang chạy đúng bản trong Git:

```bash
ssh -i ~/.ssh/storm.pem ec2-user@13.55.158.135 \
  'cat /opt/stormsmarthome2-gitops/.gitops-state/cloud/status.json; echo;
   docker ps --format "{{.Names}}  {{.Image}}" | grep ghcr;
   sudo journalctl -u gitops-agent@cloud -n 15 --no-pager -o cat'
```

Số đo ngày 16/12: push lúc 16:25:30, test và build 5 image mất 1 phút 41 giây, EC2 chạy bản mới lúc 16:28:51. **Tổng khoảng 3 phút 20 giây, không thao tác tay.**

Cần thấy `"status":"Synced"`, image `ghcr.io/potato1476/stormsmarthome2/...:sha-xxxxxxx` trùng với `images.env`, và log rolling update, health check, topology ACTIVE.

> "Không có Kubernetes nên không dùng ArgoCD, nhưng làm đúng mô hình của nó. Agent trên EC2 tự kéo trạng thái mong muốn từ Git mỗi 60 giây, theo kiểu pull-based. EC2 không phải mở cổng nào cho CI. Agent thay từng container, chờ healthy, lỗi thì rollback và báo Slack. Ai sửa tay container trên máy thì agent tự đưa về đúng bản trong Git, tức là có phát hiện drift."

**Nếu hội đồng muốn xem live** (khoảng 5 phút, chỉ làm cuối buổi): đổi một dòng chữ nhỏ ở web chủ nhà, rồi `git commit` và `git pull --rebase potato2 ci-gitops && git push potato2 ci-gitops`. Trong lúc chờ, theo dõi Actions và `journalctl -fu gitops-agent@cloud`.

---

## 5. Câu hỏi dự kiến

| Câu hỏi | Trả lời ngắn |
|---|---|
| Tại sao Prometheus không biết gateway treo? | Prometheus biết (`up=0`), nhưng chỉ cảnh báo, không sửa. Docker thì không biết vì healthcheck TCP vẫn qua. AIOps ghép cả hai và hành động. Trong k8s, liveness probe HTTP giải quyết đúng việc này. |
| Phát hiện container chết bằng gì? | `RestartCount` tăng qua Docker Engine API, tương đương `kube_pod_container_status_restarts_total`. Bắt được cả crash ngắn lọt giữa hai lần scrape 5 s. |
| AIOps có restart nhầm không? | Không bao giờ restart dựa trên một nguồn. Prometheus đỏ nhưng probe HTTP xanh nghĩa là đứt đường giám sát, nên không động vào. Giới hạn 3 lần/giờ, có chế độ bảo trì. |
| Sao không dùng K8s/ArgoCD? | Gateway là Raspberry Pi 3 (1 GB RAM), không gánh nổi k3s cùng Storm. GitOps cho compose giữ đúng nguyên lý: Git là nguồn sự thật, triển khai kiểu pull-based, có rollback và phát hiện drift. |
| Mất WAN lâu thì sao? | Lô được ghi nối vào file hàng đợi trên đĩa gateway, không giới hạn số lô. Giới hạn thực tế là dung lượng đĩa, mà lô đã gộp nên rất nhỏ. Có WAN lại thì xả hết, không trùng nhờ khoá idempotent. Cảnh báo vẫn chạy tại biên vì không cần mây. Hướng cải tiến: đặt trần dung lượng cho hàng đợi. |
| Số liệu giảm WAN? | Khoảng 84% byte qua WAN so với gửi thô (đo bằng counter thật trên trang Topology). |
| AIOps có tắt thiết bị khi tiêu thụ quá cao không? | Hiện chỉ cảnh báo. Thiết kế mở rộng là ngắt plug qua lệnh MQTT, nhưng cần xác nhận của chủ nhà và danh sách thiết bị được phép ngắt (không ngắt tủ lạnh, thiết bị y tế). |

---

## 6. Sự cố và cách xử lý

| Triệu chứng | Làm gì |
|---|---|
| Không vào Storm UI / web | `./demo.sh 0` (bật lại EC2, cloud, nộp topology) |
| Topology không ACTIVE | `./demo.sh 0` |
| Bước ① báo 0 bản tin/s | Publisher đã hết 3 giờ hoặc đã bị dừng: `./demo.sh 0` |
| Gateway không healthy | `docker ps --format '{{.Names}} {{.Status}}' \| grep gw-` rồi `docker logs --tail 30 gw-01` |
| Trang Topology trắng | `docker logs --tail 20 fog-aiops`; `docker restart fog-aiops` |
| Engine báo CRITICAL dù không làm gì | Đã biết: `bolt-cloud-merge` có lúc capacity > 1 (độ trễ 2–4 s). Engine chạy chế độ `observe` nên không tự hành động. Giải thích đây là tín hiệu thật từ Storm UI. |
| MySQL lỗi / web không có số mới | Kiểm tra ổ EC2: `ssh … 'df -h /'`. Nếu đầy thì làm [mục 7](#7-dọn-binlog-mysql-trên-ec2) |
| Dữ liệu thiết bị thử lẫn vào web | `bash tools/demo/clean_test_devices.sh` |
| GitOps báo Degraded | `ssh … 'sudo journalctl -u gitops-agent@cloud -n 50'`. Agent đã tự rollback về image trước, hệ vẫn chạy. |
| Muốn tạm dừng GitOps | `ssh … 'sudo systemctl stop gitops-agent@cloud'` (bật lại: `start`) |

---

## 7. Dọn binlog MySQL trên EC2

Binlog chỉ phục vụ replication và khôi phục theo thời điểm. Hệ thống không dùng cả hai. Xoá binlog không làm mất dữ liệu bảng, nhưng **không lấy lại được**.

```bash
ssh -i ~/.ssh/storm.pem ec2-user@13.55.158.135 '
  cd ~/stormsmarthome2 && set -a && . ./.env.cloud && set +a
  docker exec -e MYSQL_PWD="$MYSQL_ROOT_PASSWORD" cloud-mysql mysql -uroot -e "
    PURGE BINARY LOGS BEFORE NOW();
    SET PERSIST binlog_expire_logs_seconds = 3600;"
  df -h / | tail -1'
```

`binlog_expire_logs_seconds = 3600` giữ binlog tối đa 1 giờ, nên ổ không đầy lại trong lúc demo.

---

## 8. Sau buổi bảo vệ

```bash
./demo.sh 9              # dừng gateway → publisher → cloud → tắt EC2
```

Sau đó:
- Đóng security group (đang mở 0.0.0.0/0): xem cuối [DEMO_RUNBOOK.md](DEMO_RUNBOOK.md).
- Merge `ci-gitops` vào `main`, rồi đổi `GITOPS_BRANCH=main` trong `/etc/default/gitops-agent` trên EC2: `sudo systemctl restart gitops-agent@cloud`.
