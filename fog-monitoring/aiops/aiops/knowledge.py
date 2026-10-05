"""
KNOWLEDGE — chữ K của MAPE-K, phần v1 chưa từng có chỗ lưu.

Ba loại tri thức, ghi xuống volume /data để sống sót qua restart:

  knowledge.json  — baseline EWMA đã học của từng tín hiệu (mean/var/count).
                    Engine khởi động lại KHÔNG phải học lại từ đầu (tránh
                    khoảng mù warmup ~3 phút sau mỗi restart).
  decisions.jsonl — mỗi lần ĐỔI mode: lúc nào, vì sao, bằng chứng gì.
  incidents.jsonl — mỗi incident đã đóng: thời lượng, mode đỉnh, số sự kiện
                    thô đã gom, giá trị đỉnh từng tín hiệu.

JSONL append-only: đọc lại được bằng một dòng pandas/jq — dữ liệu cho phần
đánh giá của đồ án và cho việc chỉnh ngưỡng về sau.
"""
import json
import os
import time


class KnowledgeStore:

    def __init__(self, data_dir="/data"):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.baseline_path = os.path.join(data_dir, "knowledge.json")
        self.decisions_path = os.path.join(data_dir, "decisions.jsonl")
        self.incidents_path = os.path.join(data_dir, "incidents.jsonl")

    def load_baselines(self):
        try:
            with open(self.baseline_path) as f:
                return json.load(f).get("baselines", {})
        except FileNotFoundError:
            return {}
        except Exception as e:
            print(f"[aiops.knowledge] không đọc được baseline cũ: {e}", flush=True)
            return {}

    def save_baselines(self, snapshot):
        tmp = self.baseline_path + ".tmp"
        with open(tmp, "w") as f:
            json.dump({"saved_at": int(time.time()), "baselines": snapshot}, f)
        os.replace(tmp, self.baseline_path)

    def _append(self, path, record):
        with open(path, "a") as f:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")

    def record_decision(self, mode_from, mode_to, vote, assessments):
        self._append(self.decisions_path, {
            "ts": int(time.time()), "from": mode_from, "to": mode_to, "vote": vote,
            "evidence": [a.as_dict() for a in assessments.values()
                         if a.severity != "NONE"]})

    def record_incident(self, incident):
        self._append(self.incidents_path, incident.as_dict())
