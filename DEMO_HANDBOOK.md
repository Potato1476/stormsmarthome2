# Demo handbook

Chạy tại thư mục repo: `cd ~/stormsmarthome2`

## Kịch bản và lệnh

| # | Kịch bản | Lệnh |
|---|---|---|
| 0 | Dựng toàn bộ hạ tầng (EC2, cloud, 8 gateway, AIOps, data 40 nhà chạy 3 giờ) | `./demo.sh 0` |
| 1 | Kiến trúc đang chạy: 8 gateway, cloud chỉ còn 1 bolt | `./demo.sh 1` |
| 2 | Bản tin thô bị drop tại biên, chỉ (count, sum) qua WAN | `./demo.sh 2` |
| 3 | Mất WAN 90 s: lưu tạm và chuyển tiếp, không mất, không trùng | `./demo.sh 3` |
| 4 | Gateway crash → Docker tự dựng lại → Slack báo người dùng | `VICTIM=gw-01 ./demo.sh 4` |
| 5 | Cảnh báo tại biên → Slack đúng kênh từng nhà | `./demo.sh 5` |
| 6 | Web chủ nhà + trợ lý hỏi đáp | `./demo.sh 6` |
| 7 | MAPE-K giãn chu kỳ gửi lô 60 → 240 s | `./demo.sh 7` |
| 8 | Gateway treo → AIOps chẩn đoán, restart, báo Slack | `VICTIM=gw-01 ./demo.sh 8` |
| 9 | CI/CD GitOps: xem trạng thái triển khai trên EC2 | lệnh bên dưới |
| — | Kết thúc: dừng tất cả, tắt EC2 | `./demo.sh 9` |
| — | Kết thúc nhưng giữ EC2 chạy | `KEEP_EC2=1 ./demo.sh 9` |

Menu tương tác: `./demo.sh`

Lệnh cho kịch bản 9:

```bash
ssh -i ~/.ssh/storm.pem ec2-user@13.55.158.135 \
  'cat /opt/stormsmarthome2-gitops/.gitops-state/cloud/status.json; echo;
   docker ps --format "{{.Names}}  {{.Image}}" | grep ghcr;
   sudo journalctl -u gitops-agent@cloud -n 15 --no-pager -o cat'
```

## Link

### Laptop (tầng biên)

| Trang | Link |
|---|---|
| Grafana: Tổng quan vận hành (admin / admin) | http://localhost:3000/d/fog-overview |
| Grafana: Log tập trung | http://localhost:3000/d/fog-logs |
| Grafana: Giám sát, cảnh báo & trace | http://localhost:3000/d/fog-observability |
| Grafana: Container & máy chủ | http://localhost:3000/d/fog-containers |
| Grafana: Fog vs Monolithic | http://localhost:3000/d/fog-vs-mono-001 |
| AIOps: topology biên → WAN → mây | http://localhost:9109/topology |
| AIOps: phân bố thành phần | http://localhost:9109/placement |
| Prometheus | http://localhost:9090/targets |
| Prometheus: cảnh báo | http://localhost:9090/alerts |
| Alertmanager | http://localhost:9193 |
| Metrics gateway gw-01 … gw-08 | http://localhost:9091/metrics … http://localhost:9098/metrics |

### EC2 (tầng cloud)

| Trang | Link |
|---|---|
| Storm UI | http://13.55.158.135:8080 |
| Web chủ nhà (tài khoản trong `.env.demo`) | http://13.55.158.135:9000 |
| Jaeger (trace) | http://13.55.158.135:16686 |

### CI/CD GitOps

| Trang | Link |
|---|---|
| GitHub Actions | https://github.com/Potato1476/stormsmarthome2/actions |
| Workflow CD | https://github.com/Potato1476/stormsmarthome2/actions/workflows/cd.yml |
| Manifest image cloud | https://github.com/Potato1476/stormsmarthome2/blob/ci-gitops/deploy/cloud/images.env |
| Lịch sử triển khai | https://github.com/Potato1476/stormsmarthome2/commits/ci-gitops/deploy/cloud/images.env |
| Image GHCR | https://github.com/Potato1476?tab=packages&repo_name=stormsmarthome2 |
