"""
EVIDENCE — bằng chứng thống kê TẤT ĐỊNH đưa cho RCA agent trước khi nó lập luận
(Phase P6). LLM chỉ diễn giải bảng này, không tự phỏng đoán thứ tự sự kiện.

VÌ SAO LÀ THỨ TỰ KHỞI PHÁT, KHÔNG PHẢI GRANGER:
Kiểm định Granger (và PC algorithm) cần chuỗi dừng, có phương sai, có độ trễ
trước-sau giữa các biến. Tín hiệu hạ tầng ở đây thường không thoả:
  • WAN đứt hẳn: queue và flush latency nhảy CÙNG một tick → không có độ trễ
    nào để Granger bắt.
  • Cloud suy thoái: queue = 0 suốt sự cố → phương sai 0, kiểm định không xác định.
(Đã kiểm trên đúng các trace của bộ đánh giá: tools/rca_causal_check.py.)
Cách AIOps dùng thực tế cho tình huống này là "tín hiệu nào lệch khỏi nền
TRƯỚC": tín hiệu khởi phát sớm hơn là ứng viên nguyên nhân, khởi phát cùng lúc
thì KHÔNG được bịa ra thứ tự. Nền học từ cửa sổ trước sự cố.

Chỉ dùng thư viện chuẩn — image fog-rca không có numpy.
"""
import statistics


def onset_order(rows, signals, baseline_end, k=4.0, min_sustain=3, rel_floor=0.05):
    """Thứ tự các tín hiệu lệch khỏi nền.

    rows         [{"t": giây, <signal>: giá trị, ...}] theo thứ tự thời gian
    signals      tên tín hiệu cần xét
    baseline_end t (giây) kết thúc cửa sổ nền — thường là lúc mở incident
    k            ngưỡng lệch = max(k·σ_nền, rel_floor·|trung bình nền|, 1e-9)
    min_sustain  số mẫu LIÊN TIẾP phải vượt ngưỡng — chặn blip một mẫu
    Hai khởi phát cách nhau ≤ một bước lấy mẫu được coi là ĐỒNG THỜI: với
    nhịp poll 15 s không thể phân định thứ tự nhỏ hơn thế.
    """
    rows = sorted(rows, key=lambda r: r["t"])
    step = (rows[1]["t"] - rows[0]["t"]) if len(rows) > 1 else 0
    onsets, no_onset = [], []
    for s in signals:
        base = [float(r[s]) for r in rows if r["t"] < baseline_end and r.get(s) is not None]
        after = [(r["t"], float(r[s])) for r in rows if r["t"] >= baseline_end and r.get(s) is not None]
        if len(base) < 2 or not after:
            no_onset.append(s)
            continue
        mean, sd = statistics.fmean(base), statistics.pstdev(base)
        thr = max(k * sd, rel_floor * abs(mean), 1e-9)
        run, found = [], None
        for t, v in after:
            if abs(v - mean) > thr:
                run.append((t, v))
                if len(run) >= min_sustain:
                    found = run[0]
                    break
            else:
                run = []
        if found is None:
            no_onset.append(s)
            continue
        peak = max((v for _, v in after), key=lambda v: abs(v - mean))
        onsets.append({"signal": s, "onset_rel": found[0],
                       "direction": "up" if found[1] > mean else "down",
                       "baseline_mean": round(mean, 3), "baseline_sd": round(sd, 3),
                       "peak": round(peak, 3)})
    onsets.sort(key=lambda o: o["onset_rel"])

    simultaneous, i = [], 0
    while i < len(onsets):
        group = [onsets[i]["signal"]]
        j = i + 1
        while j < len(onsets) and onsets[j]["onset_rel"] - onsets[i]["onset_rel"] <= step:
            group.append(onsets[j]["signal"])
            j += 1
        if len(group) > 1:
            simultaneous.append(group)
        i = j
    return {
        "method": f"lệch khỏi nền > max({k}σ, {int(rel_floor * 100)}% trung bình) trong "
                  f"≥ {min_sustain} mẫu liên tiếp; cách nhau ≤ {step}s coi là đồng thời",
        "onsets": onsets, "simultaneous": simultaneous, "no_onset": no_onset,
    }
