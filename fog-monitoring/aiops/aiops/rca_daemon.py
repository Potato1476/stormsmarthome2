"""
RCA DAEMON — vòng chậm của tầng AIOps, chạy trong container riêng (fog-rca).

Watch /data/incidents.jsonl (volume chung với engine — engine KHÔNG biết daemon
tồn tại, không có API call nào lọt vào vòng điều khiển 15 s). Mỗi incident
RESOLVE mới → chạy RCA agent (rca.py) → lưu /data/rca/<incident>.json + đẩy
report_vi lên Slack. Đã xử lý rồi thì bỏ qua (idempotent, sống sót restart).

Fail-safe: thiếu ANTHROPIC_API_KEY → daemon chỉ log cảnh báo mỗi giờ và không
làm gì; lỗi API → incident được đánh dấu failed, thử lại tối đa 2 lần rồi bỏ.

Chạy:  python -u -m aiops.rca_daemon
"""
import json
import os
import time

from .execute import SlackIncidentNotifier
from .knowledge import KnowledgeStore
from .rca import CONTEXT_MODES, PrometheusSource, build_context, diagnose, pick_provider

DATA_DIR = os.environ.get("DATA_DIR", "/data")
PROM = os.environ.get("PROM_URL", "http://fog-prometheus:9090")
POLL_SEC = float(os.environ.get("RCA_POLL_SEC", "30"))
# Ngữ cảnh bổ sung cho agent (Phase P6): none | rag | rag_causal. Mặc định none
# = đúng hành vi đã đánh giá 11/11; bật chỉ sau khi đọc results/remeasure/aiops/rca_p6/.
RCA_CONTEXT = os.environ.get("RCA_CONTEXT", "none")
if RCA_CONTEXT not in CONTEXT_MODES:
    raise SystemExit(f"RCA_CONTEXT phải thuộc {CONTEXT_MODES}, nhận '{RCA_CONTEXT}'")
MAX_ATTEMPTS = 2


def load_processed(rca_dir):
    return {fn[:-5] for fn in os.listdir(rca_dir) if fn.endswith(".json")}


def read_incidents(path):
    if not os.path.exists(path):
        return []
    out = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if line:
                try:
                    out.append(json.loads(line))
                except json.JSONDecodeError:
                    pass
    return out


def load_json(path, default):
    try:
        with open(path) as f:
            return json.load(f)
    except Exception:
        return default


def main():
    rca_dir = os.path.join(DATA_DIR, "rca")
    os.makedirs(rca_dir, exist_ok=True)
    incidents_path = os.path.join(DATA_DIR, "incidents.jsonl")
    slack = SlackIncidentNotifier(os.environ.get("SLACK_WEBHOOK_URL", ""))
    print(f"[rca-daemon] watch {incidents_path} mỗi {POLL_SEC}s | "
          f"provider: {pick_provider() or 'THIẾU KEY — chỉ quan sát'}", flush=True)

    attempts = {}
    last_warn = 0.0
    while True:
        try:
            if pick_provider() is None:
                if time.time() - last_warn > 3600:
                    print("[rca-daemon] ⚠ thiếu API key (GEMINI_API_KEY/"
                          "ANTHROPIC_API_KEY) — RCA tạm dừng", flush=True)
                    last_warn = time.time()
                time.sleep(POLL_SEC)
                continue

            processed = load_processed(rca_dir)
            for inc in read_incidents(incidents_path):
                iid = inc.get("id")
                if not iid or iid in processed or attempts.get(iid, 0) >= MAX_ATTEMPTS:
                    continue
                attempts[iid] = attempts.get(iid, 0) + 1
                print(f"[rca-daemon] chẩn đoán {iid} (lần {attempts[iid]})...", flush=True)

                # Thời gian tương đối quanh incident cho tool query_metrics:
                # lấy epoch mở incident làm mốc, cho agent nhìn trước/sau 15'.
                t0 = float(inc.get("opened_at", time.time()))
                inc_rel = dict(inc)
                inc_rel["opened_at_rel"] = 0
                inc_rel["resolved_at_rel"] = int(
                    float(inc.get("resolved_at") or time.time()) - t0)
                source = PrometheusSource(PROM, t0_epoch=t0)

                ctx = build_context(inc_rel, source, mode=RCA_CONTEXT,
                                    store=KnowledgeStore(DATA_DIR))
                diagnosis, usage, _ = diagnose(inc_rel, source, extra_context=ctx)
                record = {"incident": inc, "diagnosis": diagnosis, "usage": usage,
                          "ts": int(time.time())}
                with open(os.path.join(rca_dir, f"{iid}.json"), "w") as f:
                    json.dump(record, f, ensure_ascii=False, indent=1)
                if diagnosis:
                    slack._post(f":mag: *[AIOps-RCA] {iid}* "
                                f"({diagnosis['root_cause']}, {diagnosis['confidence']}, "
                                f"${usage['cost_usd']})\n\n{diagnosis['report_vi']}")
                    print(f"[rca-daemon] ✔ {iid}: {diagnosis['root_cause']} "
                          f"(${usage['cost_usd']}, {usage['wall_sec']}s)", flush=True)
                else:
                    print(f"[rca-daemon] ✗ {iid}: agent không chốt được", flush=True)
        except Exception as e:
            print(f"[rca-daemon] lỗi vòng lặp (bỏ qua): {e}", flush=True)
        time.sleep(POLL_SEC)


if __name__ == "__main__":
    main()
