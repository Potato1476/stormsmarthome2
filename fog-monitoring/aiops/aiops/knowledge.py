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
import math
import os
import time

# ── Truy xuất incident tương tự (Phase P6) ───────────────────────────────────
# Dấu vân tay CHỈ dựng từ trường đã có trong incident (correlate.Incident.as_dict):
# đỉnh từng tín hiệu, thời lượng, mode đỉnh, tín hiệu nào mở incident. Không
# nhúng vector văn bản: incident ở đây là số đo, so sánh số đo trực tiếp vừa
# giải thích được vừa không cần thêm dịch vụ hay thư viện ngoài vào image.
SIGNALS = ("queue_depth", "flush_latency_ms", "cloud_capacity", "cloud_fail_rate")
MODES = {"NORMAL": 0, "DEGRADED": 1, "CRITICAL": 2}


def _opened(inc):
    return inc.get("opened_at", inc.get("opened_at_rel")) or 0


def _resolved(inc):
    return inc.get("resolved_at", inc.get("resolved_at_rel")) or _opened(inc)


def fingerprint(inc):
    """Incident → vector đặc trưng. Đỉnh lấy log1p vì các tín hiệu chênh nhau
    vài bậc độ lớn (queue ~10³ batch, capacity ~10⁻¹) — so tuyến tính thì
    flush latency át hết mọi thứ khác. Tín hiệu không có đỉnh → 0, không đoán."""
    peaks = inc.get("peaks") or {}
    opening = {e.get("signal") for e in inc.get("opening_evidence") or []}
    fp = {}
    for s in SIGNALS:
        fp[f"peak:{s}"] = math.log1p(max(0.0, float(peaks.get(s) or 0.0)))
        fp[f"open:{s}"] = 1.0 if s in opening else 0.0
    fp["duration"] = math.log1p(max(0.0, _resolved(inc) - _opened(inc)))
    fp["mode"] = float(MODES.get(inc.get("peak_mode"), 0))
    return fp


def similarity(a, b):
    """1 / (1 + khoảng cách Euclid) trên dấu vân tay: 1 = trùng khớp, → 0 khi khác xa."""
    keys = set(a) | set(b)
    return 1.0 / (1.0 + math.sqrt(sum((a.get(k, 0.0) - b.get(k, 0.0)) ** 2 for k in keys)))


class KnowledgeStore:

    def __init__(self, data_dir="/data"):
        self.data_dir = data_dir
        os.makedirs(data_dir, exist_ok=True)
        self.baseline_path = os.path.join(data_dir, "knowledge.json")
        self.decisions_path = os.path.join(data_dir, "decisions.jsonl")
        self.incidents_path = os.path.join(data_dir, "incidents.jsonl")
        self.remediations_path = os.path.join(data_dir, "remediations.jsonl")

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

    def record_remediation(self, event):
        """Mỗi sự kiện khắc phục (ACT/ESCALATE/RECOVER/SELF_HEALED/MONITORING_GAP):
        dữ liệu để đo MTTR theo tầng (Docker vs AIOps vs người) và chỉnh ngân sách."""
        self._append(self.remediations_path, event)

    def search_similar(self, incident, k=3, exclude=None):
        """k incident ĐÃ ĐÓNG giống `incident` nhất, kèm chẩn đoán đã chốt.

        Đọc incidents.jsonl + rca/<id>.json (do rca_daemon ghi). Chỉ trả ca ĐÃ
        CÓ chẩn đoán: giá trị của truy xuất là kết luận của ca cũ, một incident
        chưa ai chẩn đoán không cho agent thêm gì. Không bao giờ trả về chính
        `incident` — đó là dạng rò rỉ đáp án đơn giản nhất. `exclude`: tập mã
        cần loại thêm (dùng khi đánh giá để chặn rò rỉ giữa các case).
        """
        if not os.path.exists(self.incidents_path):
            return []
        skip = set(exclude or ()) | {incident.get("id")}
        target = fingerprint(incident)
        hits = []
        with open(self.incidents_path) as f:
            for line in f:
                try:
                    past = json.loads(line)
                except ValueError:
                    continue
                if past.get("id") in skip:
                    continue
                try:
                    with open(os.path.join(self.data_dir, "rca", f"{past['id']}.json")) as g:
                        diag = json.load(g).get("diagnosis") or {}
                except (OSError, ValueError, KeyError):
                    continue
                if not diag.get("root_cause"):
                    continue
                hits.append({
                    "id": past["id"],
                    "similarity": round(similarity(target, fingerprint(past)), 3),
                    "peak_mode": past.get("peak_mode"),
                    "duration_sec": round(_resolved(past) - _opened(past)),
                    "peaks": past.get("peaks") or {},
                    "diagnosis": {"root_cause": diag.get("root_cause"),
                                  "confidence": diag.get("confidence")},
                })
        hits.sort(key=lambda h: h["similarity"], reverse=True)
        return hits[:k]
