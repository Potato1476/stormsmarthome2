"""
Baseline học động cho tín hiệu vận hành.

OnlineBaseline — EWMA mean/variance dạng gia tăng (West 1979), cùng công thức
với AnomalyDetector.java tại biên: một thuật toán thống nhất cho cả hai tầng
(thiết bị & hệ thống) — luận điểm "AIOps đồng nhất" của đồ án.

Cusum — phát hiện TRÔI CHẬM (slow drift) mà z-score điểm đơn bỏ lọt: cộng dồn
độ lệch vượt quá k·σ; khi tổng vượt h·σ thì báo drift. Chuẩn hoá theo σ của
baseline nên không cần chỉnh tay cho từng tín hiệu.
"""


class OnlineBaseline:
    """EWMA mean + variance; trả về z-score so với baseline TRƯỚC khi cập nhật."""

    def __init__(self, alpha=0.1, warmup=12, min_std=1e-9):
        self.alpha = alpha
        self.warmup = warmup
        self.min_std = min_std
        self.mean = 0.0
        self.variance = 0.0
        self.count = 0

    @property
    def ready(self):
        return self.count >= self.warmup

    @property
    def std(self):
        return max(self.variance, 0.0) ** 0.5

    def observe(self, x):
        """Chấm điểm x so với baseline hiện tại rồi mới cập nhật (giống Java).

        Trả về z (0.0 khi chưa đủ warmup)."""
        mean_before, std_before, was_ready = self.mean, self.std, self.ready
        if self.count == 0:
            self.mean = x
        else:
            diff = x - self.mean
            incr = self.alpha * diff
            self.mean += incr
            self.variance = (1 - self.alpha) * (self.variance + diff * incr)
        self.count += 1
        if not was_ready:
            return 0.0
        return (x - mean_before) / max(std_before, self.min_std, 1e-9)

    def snapshot(self):
        return {"mean": self.mean, "variance": self.variance, "count": self.count}

    def restore(self, snap):
        self.mean = float(snap.get("mean", 0.0))
        self.variance = float(snap.get("variance", 0.0))
        self.count = int(snap.get("count", 0))


class Cusum:
    """CUSUM một phía (chỉ chiều xấu = tăng), chuẩn hoá theo σ baseline.

    Khi vượt ngưỡng h, trạng thái KHÔNG reset: chừng nào drift còn tiếp diễn
    thì còn báo liên tục — cần thiết để hysteresis 2-phiếu của Planner leo
    thang được (reset ngay sau khi báo làm phiếu đứt quãng, đo được là mode
    không bao giờ đổi dù CUSUM bắt drift sớm hơn rào tuyệt đối ~26 phút).
    Tổng bị chặn trên ở cap·h; khi tín hiệu về bình thường, mỗi chu kỳ tổng
    tự giảm ~k nên cảnh báo tự tắt sau vài phút."""

    def __init__(self, k=0.5, h=8.0, cap=3.0):
        self.k = k          # dải chết (đơn vị σ) — bỏ qua dao động nhỏ
        self.h = h          # ngưỡng báo drift (đơn vị σ tích luỹ)
        self.cap = cap      # chặn trên = cap*h (giới hạn thời gian tự tắt)
        self.s = 0.0

    def observe(self, x, mean, std):
        std = max(std, 1e-9)
        self.s = min(max(0.0, self.s + (x - mean) / std - self.k), self.cap * self.h)
        return self.s >= self.h

    def reset(self):
        self.s = 0.0
