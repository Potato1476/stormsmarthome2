"""
PLAN — máy trạng thái hysteresis, kế thừa nguyên logic đã kiểm chứng của
fog-controller v1 (unit test + KB-ADAPT): leo thang nhanh (2 phiếu liên tiếp),
hạ thang thận trọng (8 phiếu NORMAL liên tiếp ≈ 2 phút, hạ TỪNG bậc).

Đầu vào giờ là phiếu từ Analyzer (baseline động + dự báo) thay vì so ngưỡng
tĩnh trên 2 metric chết — đó là toàn bộ khác biệt giữa "có cơ chế" (v1) và
"tự vận hành được" (v2).
"""

LEVELS = ["NORMAL", "DEGRADED", "CRITICAL"]


class Planner:

    def __init__(self, escalate_votes=2, deescalate_votes=8):
        self.escalate_votes = escalate_votes
        self.deescalate_votes = deescalate_votes
        self.mode = "NORMAL"
        self.up_votes = 0
        self.down_votes = 0

    def decide(self, vote):
        """Một phiếu mức tải -> mode hiện hành (có hysteresis). Trả về (mode, changed)."""
        before = self.mode
        if LEVELS.index(vote) > LEVELS.index(self.mode):
            self.up_votes += 1
            self.down_votes = 0
            if self.up_votes >= self.escalate_votes:
                self.mode, self.up_votes = vote, 0
        elif LEVELS.index(vote) < LEVELS.index(self.mode):
            self.down_votes += 1
            self.up_votes = 0
            if self.down_votes >= self.deescalate_votes:
                self.mode = LEVELS[LEVELS.index(self.mode) - 1]  # hạ từng bậc
                self.down_votes = 0
        else:
            self.up_votes = self.down_votes = 0
        return self.mode, self.mode != before
