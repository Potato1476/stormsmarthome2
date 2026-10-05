"""
POLICY — chiến lược phân bố thành phần xử lý Fog–Cloud.

Đây là chỗ "mode" trở thành "quyết định phân bố": thay vì một mode toàn cục
áp mặc định đồng loạt, policy chọn TỔ HỢP NÚM theo đúng tín hiệu nào đang ốm
— vì hành động đúng cho "WAN nghẽn" khác hành động đúng cho "cloud yếu":

  WAN/queue ốm    → chuyển phần phục vụ dữ liệu tinh về BIÊN: windows=coarse,
                    drain=normal_only (không bơm lại vào WAN ốm), gzip=9
                    (đổi CPU biên lấy byte WAN); flush giữ nhịp để cửa sổ thô
                    vẫn tươi.
  Cloud yếu       → giảm ÁP LỰC XỬ LÝ lên mây: giãn flush ×2/×4 (ít lần
                    merge+ghi DB hơn mỗi phút); cửa sổ vẫn đầy đủ nếu WAN khoẻ.
  Cả hai / CRITICAL → cả hai nhóm hành động.

Hai biến thể đem so sánh định lượng (tools/aiops_policy_replay.py):

  ReactivePolicy  — chỉ hành động khi tín hiệu ĐÃ bất thường (guard/z/CUSUM).
  ProactivePolicy — thêm lớp dự báo: PREDICTIVE (Holt báo sắp chạm ngưỡng
                    nguy hiểm) được đối xử như WARNING → hành động sớm hơn,
                    đổi lấy rủi ro leo thang hụt (false preemption).

Actions phát trong payload fog-control v2; gateway (AdaptiveFlushState) đã
hiểu và có mặc định an toàn khi thiếu trường.
"""

# Tín hiệu thuộc nhóm "đường lên mây" (WAN + hàng đợi) vs "sức khoẻ mây"
WAN_SIGNALS = ("queue_depth", "flush_latency_ms")
CLOUD_SIGNALS = ("cloud_capacity", "cloud_fail_rate")

NORMAL_ACTIONS = {"flush_mult": 1, "gzip_level": 6, "windows": "all", "drain": "always"}


def _sick(assessments, names, levels):
    return any(assessments[n].severity in levels
               for n in names if n in assessments)


class ReactivePolicy:
    """Hành động khi tín hiệu đã bất thường; bỏ qua lớp dự báo."""

    name = "reactive"
    TRIGGER_LEVELS = ("WARNING", "CRITICAL")

    def decide(self, mode, assessments):
        if mode == "NORMAL":
            return dict(NORMAL_ACTIONS)
        wan_sick = _sick(assessments, WAN_SIGNALS, self.TRIGGER_LEVELS)
        cloud_sick = _sick(assessments, CLOUD_SIGNALS, self.TRIGGER_LEVELS)
        if not wan_sick and not cloud_sick:
            # leo thang do hysteresis giữ mode nhưng tín hiệu đã dịu: mặc định mode
            wan_sick = cloud_sick = True
        actions = dict(NORMAL_ACTIONS)
        if wan_sick:
            actions.update({"gzip_level": 9, "windows": "coarse", "drain": "normal_only"})
        if cloud_sick:
            actions["flush_mult"] = 4 if mode == "CRITICAL" else 2
        elif mode == "CRITICAL":
            actions["flush_mult"] = 4   # CRITICAL luôn giãn nhịp, kể cả chỉ WAN ốm
        return actions


class ProactivePolicy(ReactivePolicy):
    """Reactive + lớp dự báo: PREDICTIVE kích hoạt hành động như WARNING."""

    name = "proactive"
    TRIGGER_LEVELS = ("PREDICTIVE", "WARNING", "CRITICAL")


POLICIES = {p.name: p for p in (ReactivePolicy, ProactivePolicy)}


def make_policy(name):
    return POLICIES.get(name, ProactivePolicy)()
