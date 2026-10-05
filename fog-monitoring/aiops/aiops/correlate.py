"""
CORRELATE — gom sự kiện thô thành INCIDENT có vòng đời (open → update → resolve).

Bài học đo được từ thử nghiệm anomaly 2026-07-05: 94 cảnh báo thô cho 20 sự
cố thật — người vận hành bị "bão cảnh báo" và các cảnh báo thật chìm nghỉm.
Nguyên tắc AIOps: KHÔNG đẩy sự kiện thô cho con người; mỗi sự cố hạ tầng chỉ
sinh đúng MỘT incident, kèm bằng chứng tích luỹ và tự đóng khi hồi phục.

Đo được: alert-noise reduction = (số sự kiện thô) / (số incident).
"""
import time


class Incident:
    _seq = 0

    def __init__(self, opened_at, mode, evidence):
        Incident._seq += 1
        self.id = f"INC-{int(opened_at)}-{Incident._seq}"
        self.opened_at = opened_at
        self.resolved_at = None
        self.peak_mode = mode
        self.evidence = list(evidence)      # [assessment.as_dict()] lúc mở
        self.raw_events = len(evidence)     # tổng sự kiện thô đã gom vào incident này
        self.peaks = {}                     # signal -> giá trị xấu nhất quan sát được

    def update(self, mode, abnormal):
        from .plan import LEVELS
        if LEVELS.index(mode) > LEVELS.index(self.peak_mode):
            self.peak_mode = mode
        self.raw_events += len(abnormal)
        for a in abnormal:
            v = a.value if a.value is not None else 0.0
            if a.name not in self.peaks or v > self.peaks[a.name]:
                self.peaks[a.name] = v

    def resolve(self, ts):
        self.resolved_at = ts

    @property
    def duration_sec(self):
        end = self.resolved_at if self.resolved_at else time.time()
        return end - self.opened_at

    def opening_evidence_short(self, limit=4):
        return self.evidence[:limit]

    def as_dict(self):
        return {"id": self.id, "opened_at": self.opened_at,
                "resolved_at": self.resolved_at, "peak_mode": self.peak_mode,
                "raw_events": self.raw_events, "peaks": self.peaks,
                "opening_evidence": self.evidence}


class IncidentManager:
    """Một incident đang mở tại một thời điểm (sự cố hạ tầng fog là toàn cục)."""

    def __init__(self):
        self.active = None
        self.closed = []
        self.total_raw_events = 0

    def observe(self, ts, mode, assessments):
        """Trả về danh sách thông báo [("OPEN"|"RESOLVE", incident)] cho executor."""
        abnormal = [a for a in assessments.values() if a.severity != "NONE"]
        self.total_raw_events += len(abnormal)
        notifications = []

        if self.active is None:
            if mode != "NORMAL":
                self.active = Incident(ts, mode, [a.as_dict() for a in abnormal])
                notifications.append(("OPEN", self.active))
        else:
            self.active.update(mode, abnormal)
            if mode == "NORMAL" and not abnormal:
                self.active.resolve(ts)
                self.closed.append(self.active)
                notifications.append(("RESOLVE", self.active))
                self.active = None
        return notifications

    @property
    def incident_count(self):
        return len(self.closed) + (1 if self.active else 0)

    def noise_reduction(self):
        """Tỉ lệ nén sự kiện thô -> incident (∞ khi chưa có incident nào)."""
        n = self.incident_count
        return (self.total_raw_events / n) if n else float("inf")
