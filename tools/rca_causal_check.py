#!/usr/bin/env python3
"""
RCA-CAUSAL-CHECK — Granger có đặt bài toán đúng trên tín hiệu hạ tầng không?

Chạy kiểm định Granger (OLS + F-test, độ trễ p) cả hai chiều flush_latency ↔
queue_depth trên ĐÚNG các trace mà tools/aiops_rca_eval.py dùng (cùng seed,
cùng gen_trace), trên chuỗi SAI PHÂN BẬC 1 (Granger cần chuỗi dừng; queue tăng
tuyến tính thì không dừng). Đặt cạnh kết quả aiops.evidence.onset_order().

Đây là công cụ phân tích chạy trên máy dev (cần numpy/scipy trong .venv-aiops);
image fog-rca KHÔNG cần — evidence.py chỉ dùng thư viện chuẩn.

Chạy: .venv-aiops/bin/python tools/rca_causal_check.py
"""
import os
import sys

import numpy as np
from scipy import stats

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "fog-monitoring", "aiops"))
sys.path.insert(0, os.path.join(ROOT, "tools"))

from aiops.evidence import onset_order                     # noqa: E402
from aiops_rca_eval import SCENARIOS, SEED, gen_trace       # noqa: E402

LAG = 2


def granger(x, y, p=LAG):
    """x có Granger-gây ra y không? Trả (F, p_value) hoặc lý do không xác định."""
    x, y = np.diff(np.asarray(x, float)), np.diff(np.asarray(y, float))
    if np.var(x) == 0:
        return "không xác định: biến nguyên nhân có phương sai 0"
    if np.var(y) == 0:
        return "không xác định: biến kết quả có phương sai 0"
    n = len(y) - p
    Y = y[p:]
    lag_y = np.column_stack([y[p - i:-i] for i in range(1, p + 1)])
    lag_x = np.column_stack([x[p - i:-i] for i in range(1, p + 1)])
    Xr = np.column_stack([np.ones(n), lag_y])
    Xu = np.column_stack([Xr, lag_x])
    rss = lambda X: float(np.sum((Y - X @ np.linalg.lstsq(X, Y, rcond=None)[0]) ** 2))
    rss_r, rss_u = rss(Xr), rss(Xu)
    dfd = n - Xu.shape[1]
    if rss_u <= 1e-12 or dfd <= 0:
        return "không xác định: mô hình khớp tuyệt đối (chuỗi tất định)"
    F = ((rss_r - rss_u) / p) / (rss_u / dfd)
    return F, float(stats.f.sf(F, p, dfd))


def fmt(r):
    return r if isinstance(r, str) else f"F={r[0]:8.2f}  p={r[1]:.3g}" + ("  *" if r[1] < 0.05 else "")


def main():
    print(f"Granger độ trễ {LAG}, trên sai phân bậc 1, cửa sổ = 10 phút trước sự cố → hết sự cố\n")
    for name, (label, _total, fault) in SCENARIOS.items():
        for s in range(3 if name != "benign_blip" else 2):
            rows = gen_trace(name, SEED + s)
            start = (fault[0] - 600) if fault else 600
            end = fault[1] if fault else rows[-1]["t"]
            w = [r for r in rows if start <= r["t"] <= end]
            q = [r["queue_depth"] for r in w]
            fl = [r["flush_latency_ms"] for r in w]
            o = onset_order(w, ["flush_latency_ms", "queue_depth"],
                            baseline_end=fault[0] if fault else 1200)
            order = (" = ".join(o["simultaneous"][0]) + "  (đồng thời)") if o["simultaneous"] else \
                " → ".join(x["signal"] for x in o["onsets"]) or "không tín hiệu nào lệch nền"
            print(f"{name}_s{s}  [nhãn: {label}]")
            print(f"   flush → queue : {fmt(granger(fl, q))}")
            print(f"   queue → flush : {fmt(granger(q, fl))}")
            print(f"   onset_order   : {order}"
                  + (f"   | không khởi phát: {', '.join(o['no_onset'])}" if o["no_onset"] else ""))
    print("\n* = p < 0,05")


if __name__ == "__main__":
    main()
