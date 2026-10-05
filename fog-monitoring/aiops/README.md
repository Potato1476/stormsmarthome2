# fog-aiops — tầng AIOps (MAPE-K v2)

Thay thế `fog-monitoring/controller` (v1). Khác biệt cốt lõi: v1 theo dõi 2
metric cloud bất động (fail=0 cấu trúc, capacity≈0) nên không bao giờ tự kích
hoạt; v2 theo dõi tín hiệu gateway **có phản hồi** (queue depth — KB2 đo
0→1440 khi WAN đứt; flush latency) với baseline EWMA học động + CUSUM + dự
báo Holt, gom sự kiện thành incident và lưu tri thức.

```
aiops/monitor.py    Monitor  — poll Prometheus (đặc tả tín hiệu + rào tuyệt đối)
aiops/baseline.py   Analyze  — EWMA mean/var (West 1979, trùng detector Java) + CUSUM
aiops/forecast.py   Analyze  — Holt level+trend, ước lượng "còn bao lâu chạm ngưỡng"
aiops/analyze.py    Analyze  — 4 lớp: guard → z-score → CUSUM → forecast
aiops/plan.py       Plan     — hysteresis 2 phiếu leo / 8 phiếu hạ (kế thừa v1)
aiops/execute.py    Execute  — MQTT fog-control (hợp đồng v1) + Slack incident
aiops/correlate.py  (AIOps)  — sự kiện thô → incident OPEN/RESOLVE
aiops/knowledge.py  Knowledge— baseline persist + decisions/incidents JSONL (/data)
aiops/policy.py     Plan     — chiến lược phân bố reactive/proactive (4 núm)
aiops/engine.py     vòng lặp chính + exporter /metrics :9109
aiops/edge_detector.py  bản Python đối chiếu của AnomalyDetector.java (cho replay)
aiops/rca.py        VÒNG CHẬM — LLM agent chẩn đoán nguyên nhân gốc (4 tool
                    chỉ đọc; backend Gemini/Claude chọn bằng env)
aiops/rca_daemon.py service fog-rca — watch incidents.jsonl → agent → Slack
```

Vòng chậm (RCA agent) cần một API key trong `.env.gateway`:

```
GEMINI_API_KEY=...        # hoặc ANTHROPIC_API_KEY
RCA_MODEL=gemini-3.5-flash-lite   # tuỳ chọn
```

Thiếu key thì `fog-rca` chỉ quan sát, engine vẫn chạy bình thường (fail-safe).
Đánh giá agent: `.venv-aiops/bin/python tools/aiops_rca_eval.py` (11 case có
nhãn, ~$0,11) → `results/remeasure/aiops/rca/`.

Chạy trong compose (profile `adaptive`, service `fog-aiops`):

```bash
ADAPTIVE_FLUSH_ENABLED=true docker compose -f docker-compose.gateway.yml \
  --env-file .env.gateway --profile multi --profile adaptive up -d --build
```

Đánh giá offline (không cần EC2): `python3 tools/aiops_replay.py`
→ `results/remeasure/aiops/` (bảng ablation detector + 3 kịch bản MAPE-K).

Đo live end-to-end (sự cố thật, không injection): `./tools/kb_aiops.sh`

Báo cáo số liệu: `results/remeasure/aiops/BAO_CAO_AIOPS.md`.
Đồ án: mục "Tầng AIOps" (Chương 3) + "Đánh giá tầng AIOps" (Chương 5).
