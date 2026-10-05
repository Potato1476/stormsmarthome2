"""
Dự báo xu hướng ngắn hạn — Holt double exponential smoothing (level + trend).

Vai trò AIOps: chuyển hệ từ PHẢN ỨNG (đợi vượt ngưỡng mới hành động) sang
DỰ PHÒNG (hành động khi quỹ đạo tín hiệu SẼ vượt ngưỡng trong horizon tới).
Ví dụ đo thật KB2: queue tăng ~0,8 batch/s khi WAN đứt — Holt bắt được trend
này sau vài mẫu và ước lượng được "còn bao nhiêu giây nữa thì chạm mức nguy
hiểm", cho controller giãn nhịp flush TRƯỚC khi hàng đợi phình to.
"""


class HoltForecaster:

    def __init__(self, alpha=0.5, beta=0.3):
        self.alpha = alpha  # làm mượt level
        self.beta = beta    # làm mượt trend
        self.level = None
        self.trend = 0.0
        self.count = 0

    def observe(self, x):
        if self.level is None:
            self.level = x
        else:
            prev_level = self.level
            self.level = self.alpha * x + (1 - self.alpha) * (self.level + self.trend)
            self.trend = self.beta * (self.level - prev_level) + (1 - self.beta) * self.trend
        self.count += 1

    def forecast(self, steps):
        """Giá trị dự báo sau `steps` chu kỳ poll nữa."""
        if self.level is None:
            return 0.0
        return self.level + steps * self.trend

    def steps_to(self, threshold, max_steps=1000):
        """Số chu kỳ tới khi chạm `threshold` theo trend hiện tại; None nếu không chạm.

        Cần >= 3 mẫu để trend có nghĩa; trend phải dương (tín hiệu đang xấu đi)."""
        if self.level is None or self.count < 3 or self.trend <= 0:
            return None
        if self.level >= threshold:
            return 0
        steps = (threshold - self.level) / self.trend
        return steps if steps <= max_steps else None

    def snapshot(self):
        return {"level": self.level, "trend": self.trend, "count": self.count}
