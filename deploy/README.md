# CI/CD kiểu GitOps cho docker compose

Hệ thống chạy bằng docker compose (không có Kubernetes), nên không dùng được ArgoCD. Thư mục này làm đúng nguyên lý của ArgoCD nhưng cho compose:
**Git là nguồn sự thật**, và một agent trên mỗi máy chủ tự **kéo** (pull) trạng thái mong muốn về rồi đồng bộ.

```
 dev push code
      │
      ▼
 GitHub Actions ── test (Java + Python) ── build image ──▶ GHCR  ghcr.io/<owner>/stormsmarthome2/<tên>:sha-xxxxxxx
      │                                                        ▲
      └── promote: commit tag mới vào deploy/<tầng>/images.env │ docker pull
                                                               │
 EC2 cloud   : gitops-agent@cloud   ── git fetch mỗi 60 s ─────┤──▶ rolling update iot-data-api, home-web, topology Storm
 Máy gateway : gitops-agent@gateway ── git fetch mỗi 60 s ─────┘──▶ rolling update gw-01..08, fog-aiops
```

| Khái niệm ArgoCD | Ở đây |
|---|---|
| Application manifest | `deploy/<tầng>/images.env` + `compose.override.yml` |
| Image Updater | job `promote` trong [.github/workflows/cd.yml](../.github/workflows/cd.yml) |
| Sync (pull-based) | [agent/gitops-agent.sh](agent/gitops-agent.sh), mỗi `GITOPS_INTERVAL` giây |
| Self-heal / phát hiện drift | container chạy image khác với Git → agent tự đưa về |
| Health / Degraded | chờ container `healthy` 10 s liên tục; lỗi → **rollback** về image trước + báo Slack |
| Sync status | `.gitops-state/<tầng>/status.json`: `Synced` / `Degraded` / `OutOfSync` |
| Rollback | `git revert <commit promote>`, agent tự triển khai lại bản cũ |

## Các file

| File | Vai trò |
|---|---|
| `cloud/images.env`, `gateway/images.env` | Tag image mong muốn. **Chỉ CI sửa.** Giá trị `unset` nghĩa là chưa quản lý, agent bỏ qua. |
| `cloud/compose.override.yml` | Ghép lên `docker-compose.cloud.yml`: dùng image GHCR thay vì build tại chỗ. Topology chạy bằng image `fog-cloud-topology` có sẵn jar, không cần file jar build tay trên EC2. |
| `gateway/compose.override.yml` | Ghép lên `docker-compose.gateway.yml`: 8 gateway và fog-aiops/fog-rca dùng image GHCR. |
| `agent/gitops-agent.sh` | Agent đồng bộ. Chạy được trên Linux và macOS (bash 3.2). |
| `agent/gitops-agent@.service`, `agent/install.sh` | Cài agent thành dịch vụ systemd. |

## Cài lần đầu

**1. Cho GHCR public** (một lần, để máy chủ pull không cần đăng nhập). Sau lần chạy CD đầu tiên, vào GitHub → Packages → từng package → Package settings → Change visibility → Public.
Nếu muốn giữ private thì trên máy chủ chạy `docker login ghcr.io` bằng một PAT có quyền `read:packages`.

**2. Trên EC2 (tầng cloud):**

```bash
scp deploy/agent/install.sh ubuntu@<ip>:~
ssh ubuntu@<ip> 'sudo ./install.sh --target cloud \
   --repo https://github.com/Potato1476/stormsmarthome2.git --branch main \
   --dir /opt/stormsmarthome2-gitops --env-from ~/stormsmarthome2/.env.cloud'
```

Agent clone repo vào một thư mục riêng. Project compose vẫn là `stormsmarthome2`, nên volume MySQL/Loki của bản cài tay cũ được dùng lại.
Thư mục cũ `~/stormsmarthome2` có thể giữ làm bản dự phòng.

**3. Máy gateway:**

- Linux / Raspberry Pi: dùng install.sh như trên với `--target gateway`.
- Laptop macOS (demo): chạy tay trong một clone riêng:

```bash
deploy/agent/gitops-agent.sh --target gateway --env-file .env.gateway --branch main --loop 60
```

## Quy trình hằng ngày

1. Sửa code, rồi `git push` lên `main`.
2. CD chạy test, build 5 image `sha-<commit>` và đẩy commit `deploy: promote sha-…`.
3. Trong vòng 60 s, agent thấy revision mới. Nó pull image rồi thay **từng** container, chờ healthy mới sang container tiếp theo, và báo `:rocket:` lên Slack ops.
4. Nếu một container không healthy sau 180 s, agent tự rollback service đó về image trước, đánh dấu `Degraded` và báo `:x:`.

Xem trạng thái:

```bash
cat .gitops-state/cloud/status.json
journalctl -fu gitops-agent@cloud
```

Chạy thử không thay đổi gì: thêm `--once --dry-run`.

## Lưu ý vận hành

- **Gateway và AIOps**: khi agent thay gateway, mỗi container chỉ ngừng vài giây và Docker báo `exited` rồi `running`. Engine AIOps coi đó là lần khởi động lại do người vận hành (RestartCount không tăng), nên không gửi cảnh báo sai.
  Muốn chắc chắn hơn trong lúc triển khai lớn thì bật bảo trì: `docker exec fog-aiops touch /data/maintenance`.
- **Topology Storm**: khi `FOG_CLOUD_TOPO_IMAGE` đổi, agent chạy `storm kill fog-cloud`, nộp lại bằng image mới, rồi chờ trạng thái `ACTIVE` trên Storm UI. Dữ liệu đến trong khoảng ~30 s này vẫn nằm trong hàng đợi offline của gateway và được xả lại sau.
- **Ổ đĩa**: agent chỉ giữ `KEEP_IMAGES=2` bản mới nhất của mỗi image GHCR.
- **Bí mật** (`.env.*`, webhook, `alert-routes.json`) không bao giờ nằm trong Git. install.sh chép chúng từ máy, và `git reset --hard` của agent không động tới file bị gitignore.
