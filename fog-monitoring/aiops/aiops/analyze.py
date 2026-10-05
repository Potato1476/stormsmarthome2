"""
ANALYZE — chấm điểm mỗi tín hiệu vận hành bằng 4 lớp phát hiện xếp chồng:

  1. Rào tuyệt đối (guard-rail) — vượt crit_abs/warn_abs là báo ngay,
     không phụ thuộc lịch sử (giống hard-ceiling của detector biên).
  2. Z-score một phía trên baseline EWMA học động — bắt đột biến so với
     "bình thường CỦA CHÍNH HỆ NÀY", không cần người vận hành đặt ngưỡng.
  3. CUSUM — bắt trôi chậm (mỗi bước nhỏ hơn ngưỡng z nhưng cộng dồn xấu đi).
  4. Dự báo Holt — nếu quỹ đạo hiện tại SẼ chạm crit_abs trong `horizon`
     chu kỳ tới thì báo PREDICTIVE (leo thang sớm, trước khi sự cố chín).

Mỗi vòng poll trả về SignalAssessment cho từng tín hiệu; mức nặng nhất
quyết định "phiếu" đưa sang PLAN.
"""
from .baseline import Cusum, OnlineBaseline
from .forecast import HoltForecaster

# Mức nghiêm trọng của MỘT tín hiệu tại MỘT thời điểm
NONE, PREDICTIVE, WARNING, CRITICAL = "NONE", "PREDICTIVE", "WARNING", "CRITICAL"
_ORDER = {NONE: 0, PREDICTIVE: 1, WARNING: 2, CRITICAL: 3}


def worst(severities):
    return max(severities, key=lambda s: _ORDER[s], default=NONE)


class SignalAssessment:
    def __init__(self, name, value, z, severity, detector, detail):
        self.name = name
        self.value = value
        self.z = z
        self.severity = severity
        self.detector = detector  # GUARD | ZSCORE | CUSUM | FORECAST | ""
        self.detail = detail
        # Số chu kỳ dự báo còn lại trước khi tín hiệu chạm crit_abs (None = không
        # có quỹ đạo chạm). Tính ĐỘC LẬP với các lớp severity: kể cả khi z-score
        # đã báo WARNING, chính crit_eta mới cho policy proactive biết CRITICAL
        # sắp chín để hành động nặng SỚM (đo được: thiếu trường này thì
        # proactive trùng hệt reactive trong mọi kịch bản).
        self.crit_eta = None

    def as_dict(self):
        return {"signal": self.name, "value": self.value, "z": round(self.z, 2),
                "severity": self.severity, "detector": self.detector, "detail": self.detail,
                "crit_eta": self.crit_eta}


class SignalAnalyzer:
    """Trạng thái phân tích cho MỘT tín hiệu (baseline + cusum + forecaster)."""

    def __init__(self, name, spec, ewma_alpha=0.1, warmup=12,
                 cusum_k=0.5, cusum_h=8.0, horizon=8):
        self.name = name
        self.spec = spec
        self.baseline = OnlineBaseline(alpha=ewma_alpha, warmup=warmup)
        self.cusum = Cusum(k=cusum_k, h=cusum_h)
        self.forecaster = HoltForecaster() if spec.forecastable else None
        self.horizon = horizon  # số chu kỳ poll nhìn trước

    def observe(self, value):
        a = self._assess(value)
        if self.forecaster and self.spec.crit_abs is not None:
            eta = self.forecaster.steps_to(self.spec.crit_abs)
            # chỉ giữ dự báo TRONG horizon — quỹ đạo xa không phải bằng chứng
            a.crit_eta = eta if eta is not None and eta <= self.horizon else None
        return a

    def _assess(self, value):
        if value is None:  # thiếu metric: không kết luận gì được
            return SignalAssessment(self.name, None, 0.0, NONE, "", "no data")

        mean, std = self.baseline.mean, self.baseline.std
        was_ready = self.baseline.ready
        z = self.baseline.observe(value)
        drift = was_ready and self.cusum.observe(value, mean, std)
        if self.forecaster:
            self.forecaster.observe(value)

        # 1. Rào tuyệt đối
        if self.spec.crit_abs is not None and value >= self.spec.crit_abs:
            return SignalAssessment(self.name, value, z, CRITICAL, "GUARD",
                    f"{value:.1f}{self.spec.unit} >= crit {self.spec.crit_abs}")
        if self.spec.warn_abs is not None and value >= self.spec.warn_abs:
            return SignalAssessment(self.name, value, z, WARNING, "GUARD",
                    f"{value:.1f}{self.spec.unit} >= warn {self.spec.warn_abs}")

        # 2. Đột biến z-score (một phía: chỉ chiều tăng là xấu)
        if was_ready and z >= self.spec.z_threshold:
            return SignalAssessment(self.name, value, z, WARNING, "ZSCORE",
                    f"z={z:.1f} vs baseline {mean:.1f}{self.spec.unit}")

        # 3. Trôi chậm CUSUM (latched: còn drift là còn báo — xem baseline.Cusum)
        if drift:
            return SignalAssessment(self.name, value, z, WARNING, "CUSUM",
                    f"drift tích luỹ vượt {self.cusum.h}σ")

        # 4. Dự báo chạm ngưỡng nguy hiểm trong horizon
        if self.forecaster and self.spec.crit_abs is not None:
            steps = self.forecaster.steps_to(self.spec.crit_abs)
            if steps is not None and steps <= self.horizon:
                return SignalAssessment(self.name, value, z, PREDICTIVE, "FORECAST",
                        f"dự báo chạm {self.spec.crit_abs}{self.spec.unit} "
                        f"sau ~{steps:.0f} chu kỳ (trend {self.forecaster.trend:+.2f}/chu kỳ)")

        return SignalAssessment(self.name, value, z, NONE, "", "")


class Analyzer:
    """Tập SignalAnalyzer cho toàn bộ tín hiệu + quy tắc gộp thành 'phiếu' mức hệ."""

    def __init__(self, signals, **kwargs):
        self.analyzers = {name: SignalAnalyzer(name, spec, **kwargs)
                          for name, spec in signals.items()}

    def observe(self, sample):
        return {name: a.observe(sample.get(name)) for name, a in self.analyzers.items()}

    @staticmethod
    def vote(assessments, include_predictive=True):
        """Mức nặng nhất trong các tín hiệu -> phiếu NORMAL/DEGRADED/CRITICAL.

        PREDICTIVE và WARNING đều bỏ phiếu DEGRADED (hành động sớm nhưng ôn hoà);
        CRITICAL thật bỏ phiếu CRITICAL. Với include_predictive (proactive),
        một tín hiệu ĐANG bất thường mà quỹ đạo Holt cho thấy SẼ chạm ngưỡng
        nguy hiểm trong horizon cũng bỏ phiếu CRITICAL — hành động nặng trước
        khi sự cố chín. Policy reactive tắt cả hai đường dự báo này."""
        sev = worst([a.severity for a in assessments.values()])
        if sev == CRITICAL:
            return "CRITICAL"
        if include_predictive and any(
                a.severity != NONE and a.crit_eta is not None
                for a in assessments.values()):
            return "CRITICAL"
        if sev == WARNING or (sev == PREDICTIVE and include_predictive):
            return "DEGRADED"
        return "NORMAL"

    def snapshot(self):
        return {name: a.baseline.snapshot() for name, a in self.analyzers.items()}

    def restore(self, snaps):
        for name, snap in (snaps or {}).items():
            if name in self.analyzers:
                self.analyzers[name].baseline.restore(snap)
