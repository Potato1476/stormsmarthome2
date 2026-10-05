"""
Bản Python ĐỐI CHIẾU của detector biên (Java) — dùng cho replay/đánh giá offline.

Cùng công thức, cùng thứ tự cập nhật với:
  fog-gateway/.../anomaly/AnomalyDetector.java  (EWMA West + hard ceiling
                                                 + z-score + spike floor)
  fog-gateway/.../storm/Bolt_ingest.detectAndAlert  (cooldown phân cấp severity)

Mọi thay đổi thuật toán phải sửa CẢ HAI nơi; unit test Java và replay Python
cùng chấm trên một kịch bản chuẩn để phát hiện lệch.
"""

MIN_STD = 1.0  # watts — trùng AnomalyDetector.MIN_STD

SEV_NONE, SEV_WARNING, SEV_CRITICAL = 0, 1, 2


class EdgeAnomalyResult:
    def __init__(self, anomaly, severity, type_, value, mean, z):
        self.anomaly = anomaly
        self.severity = severity
        self.type = type_      # NORMAL | HARD_CEILING | Z_SCORE
        self.value = value
        self.mean = mean
        self.z = z


class EdgeAnomalyDetector:
    """Port 1-1 của AnomalyDetector.java (v2: có spike floor)."""

    def __init__(self, alpha=0.3, z_threshold=3.0, hard_ceiling=2500.0,
                 warmup=20, spike_floor_w=0.0):
        self.alpha = alpha
        self.z_threshold = z_threshold
        self.hard_ceiling = hard_ceiling
        self.warmup = warmup
        self.spike_floor_w = spike_floor_w
        self.states = {}  # device_key -> [mean, variance, count]

    def update(self, device_key, value):
        s = self.states.setdefault(device_key, [0.0, 0.0, 0])
        mean_before, var_before, count_before = s
        std_before = max(var_before, 0.0) ** 0.5

        # observe (West 1979) — luôn cập nhật, kể cả khi có anomaly
        if s[2] == 0:
            s[0] = value
        else:
            diff = value - s[0]
            incr = self.alpha * diff
            s[0] += incr
            s[1] = (1 - self.alpha) * (s[1] + diff * incr)
        s[2] += 1

        if self.hard_ceiling > 0 and value >= self.hard_ceiling:
            return EdgeAnomalyResult(True, SEV_CRITICAL, "HARD_CEILING",
                                     value, mean_before, 0.0)

        if count_before >= self.warmup:
            std = max(std_before, MIN_STD)
            z = (value - mean_before) / std
            over_floor = (self.spike_floor_w <= 0
                          or abs(value - mean_before) >= self.spike_floor_w)
            if abs(z) >= self.z_threshold and over_floor:
                return EdgeAnomalyResult(True, SEV_WARNING, "Z_SCORE",
                                         value, mean_before, z)
            return EdgeAnomalyResult(False, SEV_NONE, "NORMAL", value, mean_before, z)

        return EdgeAnomalyResult(False, SEV_NONE, "NORMAL", value, mean_before, 0.0)


class CooldownGate:
    """Port của logic cooldown trong Bolt_ingest.detectAndAlert.

    severity_aware=False -> hành vi v1 (cooldown mù, nuốt cả CRITICAL).
    severity_aware=True  -> v2: cảnh báo severity CAO HƠN vượt qua cooldown."""

    def __init__(self, cooldown_sec=60, severity_aware=True):
        self.cooldown_sec = cooldown_sec
        self.severity_aware = severity_aware
        self.last_at = {}   # device_key -> ts
        self.last_sev = {}  # device_key -> severity

    def admit(self, device_key, ts, severity):
        """True nếu cảnh báo được phát; False nếu bị suppress."""
        last = self.last_at.get(device_key)
        in_cooldown = last is not None and ts - last < self.cooldown_sec
        if in_cooldown:
            escalates = (self.severity_aware
                         and severity > self.last_sev.get(device_key, SEV_NONE))
            if not escalates:
                return False
        self.last_at[device_key] = ts
        self.last_sev[device_key] = severity
        return True
