#!/usr/bin/env python3
"""
Biểu đồ số liệu của đồ án: matplotlib, xuất PDF vector vào images/fig/.

Hai nhóm:
  - Biểu đồ dùng đúng bảng số đã công bố trong đồ án (mỗi hàm ghi nguồn bảng).
  - Biểu đồ đọc thẳng tệp kết quả trong results/remeasure/.
Trục "Số nhà" là trục số thật (1, 5, 10, 20, 40), không phải trục phân loại cách
đều, để quan hệ tuyến tính hiện ra đúng là đường thẳng.

Chạy: .venv-aiops/bin/python tools/figures/charts.py
"""
import csv
import glob
import json
import os
import re
import statistics as st

import matplotlib.pyplot as plt
from matplotlib.ticker import FixedLocator, NullLocator

from style import (BLUE, FOG1, FOG8, FS_S, GRAY, HALF, INK, MID, MONO, MUTED, R, SHADE, VN0,
                   WIDE, save, vn)

HOUSES = [1, 5, 10, 20, 40]
H_HALF, H_MID, H_WIDE = 2.65, 2.95, 3.15


def houses_axis(ax):
    ax.set_xlim(-1.5, 42.5)
    ax.set_xticks(HOUSES)
    ax.set_xlabel("Số nhà")


def log_axis(ax, ticks, lo, hi):
    ax.set_yscale("log")
    ax.set_ylim(lo, hi)
    ax.yaxis.set_major_locator(FixedLocator(ticks))
    ax.yaxis.set_minor_locator(NullLocator())
    ax.yaxis.set_major_formatter(VN0)


# ── Monolithic: RAMP ─────────────────────────────────────────────────────────
# Nguồn: tab:mono-ramp (BAO_CAO_TONG_HOP_MONOLITHIC.md §3, BAO_CAO_PHAN_TICH_RAMP_MONO.md §3, §5.2)

def mono_ramp_tput():
    fig, ax = plt.subplots(figsize=(WIDE, 2.55))
    ax.plot(HOUSES, [10, 50, 100, 200, 400], "--o", color=GRAY, mfc="white", lw=1.1, label="Tải vào (danh nghĩa)")
    ax.errorbar(HOUSES, [9.5, 44.2, 100, 113.5, 94.5], yerr=[1.9, 5.7, 0, 18, 10.3], fmt="-s",
                color=MONO, capsize=2.5, label="Tiêu thụ (TB ± độ lệch chuẩn)")
    houses_axis(ax)
    ax.set_ylabel("msg/s")
    ax.set_ylim(0, 440)
    ax.legend(loc="upper left")
    save(fig, "mono_ramp_tput")


def mono_ramp_fail():
    fig, ax = plt.subplots(figsize=(WIDE, 2.55))
    v, e = [0, 0, 0, 345.9, 904.9], [0, 0, 0, 114.2, 212.6]
    ax.bar(HOUSES, v, yerr=e, color=MONO, width=3.4, capsize=3, error_kw={"lw": 0.9, "ecolor": INK})
    for x, y, s in zip(HOUSES, v, e):
        ax.text(x, y + s + 32, vn(y, 1) if y else "0", ha="center", fontsize=FS_S)
    houses_axis(ax)
    ax.set_ylabel("Tuple lỗi mỗi giây")
    ax.set_ylim(0, 1320)
    ax.yaxis.set_major_formatter(VN0)
    save(fig, "mono_ramp_fail")


def mono_ramp_lat():
    fig, ax = plt.subplots(figsize=(WIDE, 2.75))
    ax.plot(HOUSES, [48, 48, 48, 167, 779], "-o", color=MONO, label="p50")
    ax.plot(HOUSES, [58, 61, 60, 258, 1057], "--^", color="#D98C83", label="p95")
    log_axis(ax, [50, 100, 200, 500, 1000], 35, 1600)
    houses_axis(ax)
    ax.set_ylabel("Độ trễ e2e (s, thang log)")
    ax.legend(loc="upper left")
    save(fig, "mono_ramp_lat")


def mono_ramp_wan():
    fig, ax = plt.subplots(figsize=(HALF, H_HALF))
    ax.errorbar(HOUSES, [133, 411, 745, 1269, 1949], yerr=[16, 21, 33, 66, 117], fmt="-o",
                color=BLUE, capsize=2.5)
    houses_axis(ax)
    ax.set_ylabel("WAN tới broker (kB/phút)")
    ax.set_ylim(0, 2200)
    ax.yaxis.set_major_formatter(VN0)
    save(fig, "mono_ramp_wan")


def mono_sweep():
    # Nguồn: tab:mono-sweep (BAO_CAO_QUET_PARALLELISM.md §1)
    fig, ax = plt.subplots(figsize=(MID, H_MID))
    v = [411.7, 592.4, 824.4]
    ax.bar(range(3), v, color=MONO, width=0.5)
    for i, (x, note) in enumerate(zip(v, ["", "+44 %", "+100 %"])):
        ax.text(i, x + 18, vn(x, 1) + (f"  ({note})" if note else ""), ha="center", fontsize=FS_S)
    ax.set_xticks(range(3))
    ax.set_xticklabels(["P = 1", "P = 2", "P = 4"])
    ax.set_xlabel("SPLIT_PARALLELISM")
    ax.set_ylabel("Tuple lỗi mỗi giây")
    ax.set_ylim(0, 960)
    ax.grid(axis="x", visible=False)
    save(fig, "mono_sweep")


# ── Fog: KB1 ─────────────────────────────────────────────────────────────────
# Nguồn: tab:fog-kb1a, tab:fog-kb1b

FOG8_TPUT, FOG1_TPUT = [6.8, 32.4, 64.6, 127.5, 248.6], [6.7, 32.8, 64.5, 125.6, 248.8]


def fog_tput():
    fig, ax = plt.subplots(figsize=(HALF, H_HALF))
    ax.plot(HOUSES, FOG8_TPUT, "-o", color=FOG8, label="8 gateway")
    ax.plot(HOUSES, FOG1_TPUT, "--s", color=FOG1, label="1 gateway")
    houses_axis(ax)
    ax.set_ylabel("Thông lượng (msg/s)")
    ax.set_ylim(0, 280)
    ax.legend(loc="upper left")
    save(fig, "fog_tput")


def fog_lat():
    fig, ax = plt.subplots(figsize=(HALF, H_HALF))
    ax.plot(HOUSES, [20.4, 15.2, 12.9, 13.5, 18.6], "-o", color=FOG8, label="8 gateway (trung bình)")
    ax.plot(HOUSES, [19.8, 14.9, 12.1, 13.6, 15.2], "--s", color=FOG1, label="1 gateway (trung bình)")
    ax.axhline(83, color=GRAY, ls=":", lw=1.2)
    ax.text(41.5, 85.5, "giới hạn thiết kế ≈ 83 s", ha="right", fontsize=FS_S, color=MUTED)
    houses_axis(ax)
    ax.set_ylabel("Độ trễ e2e (s)")
    ax.set_ylim(0, 100)
    ax.legend(loc="center right", bbox_to_anchor=(1.0, 0.52))
    save(fig, "fog_lat")


def fog_gwcap():
    fig, ax = plt.subplots(figsize=(MID, H_MID))
    ax.plot(HOUSES, [0.07, 0.16, 0.33, 0.69, 1.12], "-o", color=FOG1, label="1 gateway phụ trách mọi nhà")
    ax.plot(HOUSES, [0.06, 0.19, 0.19, 0.21, 0.25], "--s", color=FOG8, label="8 gateway, mỗi gateway 5 nhà")
    ax.text(40, 1.17, "1,12 %", ha="center", fontsize=FS_S)
    ax.text(40, 0.30, "0,25 %", ha="center", fontsize=FS_S)
    houses_axis(ax)
    ax.set_ylabel("Mức sử dụng bolt tại gateway, gwcap (%)")
    ax.set_ylim(0, 1.35)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: vn(v, 1)))
    ax.legend(loc="upper left")
    save(fig, "fog_gwcap")


# ── KB2: hàng đợi store-and-forward, chuỗi đo thật ───────────────────────────

def _queue_series(log_path):
    """(t, queue) tính từ lúc tắt cloud-mqtt, đọc từ run.log của kb2_offline_recovery.sh."""
    txt = open(log_path, encoding="utf-8").read()
    hm = lambda s: sum(int(x) * k for x, k in zip(s.split(":"), (3600, 60, 1)))
    off = hm(re.search(r"Cloud MQTT OFF lúc (\d+:\d+:\d+)", txt).group(1))
    on = hm(re.search(r"Cloud MQTT ON lại lúc (\d+:\d+:\d+)", txt).group(1))
    dur = on - off
    pts = [(0, 0)]
    pts += [(int(t), int(q)) for q, t in re.findall(r"\[OUTAGE\] queue: (\d+) batch \(max: \d+\) \| (\d+)s", txt)]
    pts += [(dur + int(t), int(q)) for q, t in re.findall(r"\[RECOVERY\] queue: (\d+) batch \| (\d+)s", txt)]
    pts = sorted(p for p in pts if p[0] <= dur or p[0] > dur)
    last = pts[-1][0]
    if pts[-1][1] != 0:                       # script dừng in khi hàng đợi về 0
        rec = int(re.search(r"Recovery Time\*\* \| \*\*(\d+)s", txt).group(1))
        pts.append((dur + rec, 0))
        last = dur + rec
    pts.append((last + 90, 0))
    return dur, pts


def kb2_queue():
    """Nguồn: results/remeasure/kb2_e2e/fixed/run.log, aiops/slo/live/run.log (07/11/2026, 40 nhà)."""
    fig, ax = plt.subplots(figsize=(WIDE, H_WIDE))
    ax.plot([0, 13.2], [0, 13.2 * 48], ":", color=GRAY, lw=1.1, label="Lý thuyết: 8 gateway × 6 lô/phút")
    for path, c, ls, lab in [
        ("aiops/slo/live/run.log", MONO, "--", "Mất WAN 12 phút (đo)"),
        ("kb2_e2e/fixed/run.log", FOG8, "-", "Mất WAN 5 phút (đo)"),
    ]:
        dur, pts = _queue_series(os.path.join(R, path))
        ax.step([t / 60 for t, _ in pts], [q for _, q in pts], where="post", color=c, ls=ls, label=lab)
        peak = max(q for _, q in pts)
        if peak > 300:
            ax.annotate(f"đỉnh {peak} lô", (dur / 60, peak), xytext=(-6, 6), textcoords="offset points",
                        ha="right", va="bottom", fontsize=FS_S, color=c)
        else:
            ax.annotate(f"đỉnh {peak} lô", (dur / 60, peak), xytext=(-6, 7), textcoords="offset points",
                        ha="right", fontsize=FS_S, color=c)
        ax.axvline(dur / 60, color=c, lw=0.6, ls=(0, (2, 2)), ymax=peak / 730)
    ax.set_xlabel("Phút tính từ lúc mất WAN")
    ax.set_ylabel("Độ sâu hàng đợi (lô)")
    ax.set_xlim(0, 15.8)
    ax.set_ylim(0, 730)
    ax.legend(loc="upper left")
    save(fig, "kb2_queue")


def kb2_e2e():
    """Số dòng thiết bị trong DB theo từng phút quanh sự cố. Nguồn: kb2_e2e/{morning,fixed}/*.json"""
    panels = [("morning", "Mất WAN 12 phút, spout chưa tự đăng ký lại chủ đề", MONO),
              ("fixed", "Mất WAN 5 phút, spout tự đăng ký lại chủ đề", FOG8)]
    fig, axes = plt.subplots(2, 1, figsize=(WIDE, 4.4), sharex=True)
    for ax, (d, title, c) in zip(axes, panels):
        j = json.load(open(sorted(glob.glob(os.path.join(R, "kb2_e2e", d, "*.json")))[-1]))
        off, on = j["off"], j["on"]
        m_off = off // 60 % 1440                       # phút UTC trong ngày của lúc mất WAN
        to_min = lambda s: int(s[:2]) * 60 + int(s[3:])
        rows = {to_min(r["minute_utc"]) - m_off: r["device_rows"] for r in j["table"]}
        miss = [to_min(x) - m_off for x in j["minutes_missing"]]
        ax.axvspan(0, (on - off) / 60, color=SHADE, lw=0, zorder=0, label="Thời gian mất WAN")
        ax.bar(list(rows), list(rows.values()), width=0.72, color=c, zorder=2, label="Số dòng ghi vào DB")
        if miss:
            ax.plot(miss, [60] * len(miss), "x", color=MONO, ms=5.0, mew=1.2, zorder=3,
                    label="Phút không có dòng")
        ax.set_title(title, loc="left", fontsize=FS_S, fontweight="bold", color=INK, pad=4)
        ax.set_ylabel("Dòng mỗi phút")
        ax.set_ylim(0, 2950)
        ax.yaxis.set_major_formatter(VN0)
        ax.grid(axis="x", visible=False)
        ax.legend(loc="upper right", ncol=3, fontsize=10.0, columnspacing=0.7, handlelength=1.1, handletextpad=0.4)
    axes[-1].set_xlim(-4.6, 16.6)
    axes[-1].set_xticks(range(-4, 17, 2))
    axes[-1].set_xlabel("Phút tính từ lúc mất WAN")
    save(fig, "kb2_e2e")


# ── So sánh ba hệ ───────────────────────────────────────────────────────────
# Nguồn: tab:mono-ramp, tab:fog-kb1a, tab:fog-kb1b, tab:mono-ceiling, tab:latency-sym

def cmp_tput():
    fig, ax = plt.subplots(figsize=(WIDE, 2.55))
    ax.plot(HOUSES, FOG8_TPUT, "-o", color=FOG8, label="Fog 8 gateway (đo)")
    ax.plot(HOUSES, FOG1_TPUT, "--s", color=FOG1, label="Fog 1 gateway (đo)")
    ax.plot(HOUSES, [6.8, 32.4, 64.6, 73, 61], "-.^", color=MONO, label="Monolithic (quy đổi)")
    houses_axis(ax)
    ax.set_ylabel("Thông lượng hữu ích (msg/s)")
    ax.set_ylim(0, 285)
    ax.legend(loc="upper left")
    save(fig, "cmp_tput")


def cmp_lat():
    fig, ax = plt.subplots(figsize=(WIDE, 2.55))
    ax.plot(HOUSES, [48, 48, 48, 167, 779], "-^", color=MONO, label="Monolithic (mốc ghi cuối)")
    ax.plot([1, 40], [82.5, 92.5], "D", color=BLUE, ms=4.5, label="Fog, mốc ghi cuối")
    ax.plot(HOUSES, [20.4, 15.2, 12.9, 13.5, 18.6], "-o", color=FOG8, label="Fog, mốc ghi đầu")
    log_axis(ax, [10, 20, 50, 100, 200, 500, 1000], 8, 4800)
    houses_axis(ax)
    ax.set_ylabel("Độ trễ e2e (s, thang log)")
    ax.legend(loc="upper left", labelspacing=0.25)
    save(fig, "cmp_lat")


def cmp_wan():
    fig, ax = plt.subplots(figsize=(WIDE, 2.85))
    ax.plot(HOUSES, [133, 411, 745, 1269, 1949], "-^", color=MONO, label="Monolithic: bản tin thô")
    ax.plot(HOUSES, [16.6, 51.7, 97.0, 190.4, 390.8], "-o", color=FOG8, label="Fog 8 gateway: lô GZIP mỗi 60 s")
    ax.plot(HOUSES, [15.4, 51.6, 99.3, 189.4, 413.7], "--s", color=FOG1, label="Fog 1 gateway")
    ax.annotate("", (40, 1949), (40, 390.8), arrowprops={"arrowstyle": "<->", "color": MUTED, "lw": 0.8,
                                                         "shrinkA": 4, "shrinkB": 4})
    ax.text(39, 1150, "giảm\n4,99 lần", ha="right", va="center", fontsize=FS_S, color=MUTED)
    houses_axis(ax)
    ax.set_ylabel("WAN tới broker (kB/phút)")
    ax.set_ylim(0, 2250)
    ax.yaxis.set_major_formatter(VN0)
    ax.legend(loc="upper left")
    save(fig, "cmp_wan")


def cost_slope():
    # Nguồn: tab:tco (Raspberry Pi 3 Model B+, ≈ 68 USD/bộ)
    fig, ax = plt.subplots(figsize=(WIDE, 3.4))
    plans = [
        ("A. Monolithic mở rộng dọc, c5.2xlarge", MONO, "-", 0, 286.2),
        ("B. Fog, t3.large + 8 Pi 3", FOG8, "-", 544, 79.9),
        ("B′. Fog, t3.small + 8 Pi 3", FOG1, "--", 544, 22.1),
        ("C. Fog, t3.small + 1 Pi 3", BLUE, "-.", 68, 19.65),
    ]
    for lab, c, ls, up, m in plans:
        ax.plot([0, 36], [up, up + 36 * m], ls, color=c, label=lab)
        dy = {"B′": 300, "C.": -300}.get(lab[:2], 0)
        ax.text(36.4, up + 36 * m + dy, vn(up + 36 * m) + " USD", va="center", fontsize=FS_S, color=c)
    for (lab, up, m, tx, ty, rel) in [("B hòa vốn với A sau 2,6 tháng", 544, 79.9, 2.8, 7800, 0.05),
                                      ("C hòa vốn với A sau ≈ 8 ngày", 68, 19.65, 1.0, 9500, 0.02)]:
        t = up / (286.2 - m)
        ax.plot([t], [286.2 * t], "o", color=INK, ms=3.5, zorder=5)
        ax.annotate(lab, (t, 286.2 * t), xytext=(tx, ty), fontsize=FS_S, color=INK, va="bottom",
                    arrowprops={"arrowstyle": "-", "color": MUTED, "lw": 0.6, "shrinkB": 3, "shrinkA": 1,
                                "relpos": (rel, 0)})
    ax.set_xlabel("Tháng vận hành")
    ax.set_ylabel("Chi phí tích lũy (USD)")
    ax.set_xlim(0, 47.0)
    ax.set_xticks(range(0, 37, 6))
    ax.set_ylim(0, 11200)
    ax.yaxis.set_major_formatter(VN0)
    ax.spines["bottom"].set_bounds(0, 36)
    fig.legend(*ax.get_legend_handles_labels(), loc="outside lower center", ncol=2, columnspacing=1.2)
    save(fig, "cost_slope")


# ── Tầng AIOps: đọc thẳng từ results/remeasure/aiops ─────────────────────────

def edge_sweep():
    """Ablation detector biên. Nguồn: aiops/edge_sweep.csv"""
    rows = list(csv.DictReader(open(os.path.join(R, "aiops/edge_sweep.csv"), encoding="utf-8")))
    labels = ["C1\nv1, z = 3,0", "C2\n+ z = 4,5", "C3\n+ sàn 150 W", "C4\n+ khoảng nghỉ\nphân cấp", "C5\n+ ngưỡng\n500 W"]
    fig, ax = plt.subplots(figsize=(WIDE, 3.3))
    for k, (key, lab, c) in enumerate([("precision", "Độ chính xác", BLUE), ("recall", "Độ thu hồi", FOG8), ("f1", "F1", FOG1)]):
        ax.bar([i + (k - 1) * 0.26 for i in range(len(rows))], [float(r[key]) for r in rows], width=0.24, color=c, label=lab)
    for i, r in enumerate(rows):
        top = max(float(r["precision"]), float(r["recall"]), float(r["f1"]))
        ax.text(i, top + 0.035, f"{vn(int(r['fp']))} FP", ha="center", fontsize=FS_S, color=MUTED)
    ax.set_xticks(range(len(rows)))
    ax.set_xticklabels(labels)
    ax.set_ylim(0, 1.24)
    ax.set_yticks([0, 0.2, 0.4, 0.6, 0.8, 1.0])
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: vn(v, 1)))
    ax.grid(axis="x", visible=False)
    ax.legend(loc="upper left", ncol=3, columnspacing=1.2, handlelength=1.4)
    save(fig, "aiops_edge_sweep")


def ml_pr():
    """Đường precision-recall của bốn họ phát hiện. Nguồn: aiops/benchmark/eval_ml.json"""
    curves = json.load(open(os.path.join(R, "aiops/benchmark/eval_ml.json"), encoding="utf-8"))["curves"]
    spec = [("EWMA v2.1 (+stuck+silence)", "EWMA v2.1 (STUCK, SILENCE)", FOG8, "o"),
            ("EWMA v2 (điểm đơn)", "EWMA v2", BLUE, "s"),
            ("IsolationForest", "Isolation Forest", MONO, "^"),
            ("Half-SpaceTrees", "Half-Space Trees", FOG1, "D")]
    fig, ax = plt.subplots(figsize=(MID, 3.3))
    for key, lab, c, mk in spec:
        pts = curves[key]
        ax.plot([p["recall"] for p in pts], [p["precision"] for p in pts], "-", color=c, lw=1.1,
                marker=mk, ms=3.2, mfc="white", mew=0.9, label=lab)
        b = max(pts, key=lambda p: p["f1"])
        ax.plot([b["recall"]], [b["precision"]], mk, color=c, ms=5.5)
        dx, ha = (0.03, "left") if b["recall"] < 0.8 else (-0.03, "right")
        ax.text(b["recall"] + dx, b["precision"] + 0.035, f"F1 = {vn(b['f1'], 3)}", fontsize=FS_S, color=c, ha=ha)
    ax.set_xlabel("Recall (mức sự kiện)")
    ax.set_ylabel("Precision")
    ax.set_xlim(0.3, 1.0)
    ax.set_ylim(0, 1.0)
    for a in (ax.xaxis, ax.yaxis):
        a.set_major_formatter(plt.FuncFormatter(lambda v, _: vn(v, 1)))
    ax.legend(loc="center right", bbox_to_anchor=(1.0, 0.40))
    save(fig, "aiops_ml_pr")


def wan_outage():
    """Replay mất WAN: độ sâu hàng đợi và chế độ do engine quyết định. Nguồn: aiops/ops_wan_outage.csv"""
    rows = list(csv.DictReader(open(os.path.join(R, "aiops/ops_wan_outage.csv"))))
    t = [int(r["t"]) / 60 for r in rows]
    lvl = {"NORMAL": 0, "DEGRADED": 1, "CRITICAL": 2}
    q = [float(r["queue_depth"]) for r in rows]
    t0 = next(tt for tt, qq in zip(t, q) if qq > 0)
    fig, (a1, a2) = plt.subplots(2, 1, figsize=(WIDE, 3.8), sharex=True, height_ratios=[1.5, 1])
    a1.plot(t, q, color=BLUE)
    a1.axhline(300, color=GRAY, ls=":", lw=1.0)
    a1.text(1, 330, "ngưỡng cố định 300 lô", fontsize=FS_S, color=MUTED)
    a1.set_ylabel("Độ sâu hàng đợi (lô)")
    a1.set_ylim(0, 1650)
    a1.yaxis.set_major_formatter(VN0)
    a2.step(t, [lvl[r["mode_v2"]] for r in rows], where="post", color=MONO, label="Bộ điều khiển v2")
    a2.step(t, [lvl[r["mode_v1"]] for r in rows], where="post", color=GRAY, ls="--", lw=1.1, label="Bộ điều khiển v1")
    a2.set_yticks([0, 1, 2])
    a2.set_yticklabels(["NORMAL", "DEGRADED", "CRITICAL"])
    a2.set_ylim(-0.35, 2.65)
    a2.set_xlabel("Thời gian (phút)")
    a2.set_xlim(0, 60)
    a2.legend(loc="upper right", ncol=2)
    for a in (a1, a2):
        a.axvline(t0, color=INK, lw=0.7, ls=(0, (3, 2)))
    a1.text(t0 + 0.8, 1450, "WAN mất kết nối", ha="left", fontsize=FS_S, color=INK)
    save(fig, "aiops_wan_outage")


def trace_breakdown():
    """Độ trễ theo chặng. Nguồn: aiops/tracing/trace_breakdown.json"""
    d = json.load(open(os.path.join(R, "aiops/tracing/trace_breakdown.json")))["summary_ms"]
    stages = [("publish", "Gateway nén và gửi lô"), ("wan_transport", "Truyền qua WAN"),
              ("merge", "Đám mây gộp lô"), ("wait_trigger", "Chờ chu kỳ ghi cơ sở dữ liệu"), ("db_write", "Ghi cơ sở dữ liệu")][::-1]
    fig, ax = plt.subplots(figsize=(WIDE, 2.85))
    names = [n for _, n in stages]
    p50 = [d[k]["p50"] for k, _ in stages]
    p95 = [d[k]["p95"] for k, _ in stages]
    ax.barh(names, p50, color=[MONO if k == "wait_trigger" else FOG8 for k, _ in stages], height=0.55, label="p50")
    ax.scatter(p95, names, marker="|", s=110, color=INK, lw=1.3, zorder=3, label="p95")
    for y, (v, w) in enumerate(zip(p50, p95)):
        ax.text(max(v, w) * 1.4, y, f"{vn(v / 1000, 1)} s" if v >= 1000 else f"{vn(v, 1)} ms", va="center", fontsize=FS_S)
    ax.set_xscale("log")
    ax.set_xlim(0.3, 8e5)
    ax.xaxis.set_major_locator(FixedLocator([1, 10, 100, 1000, 10000, 100000]))
    ax.xaxis.set_minor_locator(NullLocator())
    ax.xaxis.set_major_formatter(VN0)
    ax.set_xlabel("Thời gian (ms, thang log)")
    ax.grid(axis="y", visible=False)
    ax.legend(loc="lower right")
    save(fig, "trace_breakdown")


def slo_live_alerts():
    """Thời gian cảnh báo ở trạng thái firing trong sự cố thật. Nguồn: aiops/slo/live/alerts_live.json"""
    d = json.load(open(os.path.join(R, "aiops/slo/live/alerts_live.json")))
    dur = d["wan_on"] - d["wan_off"]
    rows = []
    for a in d["alerts"]:
        name = f"Luật cũ, {a['target']}" if a["legacy"] else f"{a['alert']} ({a['target']})"
        rows.append((name, a["fire_after_off_s"], dur + a["resolve_after_on_s"], a["legacy"]))
    rows.sort(key=lambda r: (not r[3], r[1], r[0]))
    fig, ax = plt.subplots(figsize=(WIDE, 3.5))
    ax.axvspan(0, dur / 60, color=SHADE, lw=0, label=f"Mất WAN ({dur} s)")
    for i, (n, a, b, leg) in enumerate(rows):
        ax.barh(i, (b - a) / 60, left=a / 60, height=0.6, color=GRAY if leg else (MONO if "Fast" in n else BLUE))
    ax.set_yticks(range(len(rows)))
    ax.set_yticklabels([r[0] for r in rows])
    ax.invert_yaxis()
    ax.set_xlabel("Phút tính từ lúc mất WAN")
    ax.set_xlim(-0.5, 36)
    ax.grid(axis="y", visible=False)
    ax.legend(loc="upper right")
    save(fig, "slo_live_alerts")


def slo_replay():
    """Thời gian phát hiện mất WAN trên replay. Nguồn: aiops/slo/slo_replay_freshness*.json"""
    res = {}
    for f in sorted(glob.glob(os.path.join(R, "aiops/slo/slo_replay_freshness*.json"))):
        j = json.load(open(f))
        obj = vn(j["freshness_objective"] * 100, 1).rstrip("0").rstrip(",") + " %"
        for r in j["results"]:
            if r["scenario"] == "wan_outage" and r["evaluable"] and r["episodes"]:
                key = "Luật cũ (hàng đợi > 10 lô)" if r["kind"] == "legacy" else f"{r['rule']}, mục tiêu {obj}"
                res[key] = (r["ttd_s"], r["episodes"])
    items = sorted(res.items(), key=lambda kv: kv[1][0])
    fig, ax = plt.subplots(figsize=(WIDE, 2.2))
    for i, (k, (ttd, eps)) in enumerate(items):
        ax.barh(i, ttd, color=GRAY if "cũ" in k else FOG8, height=0.55)
        ax.text(ttd + 35, i, f"{vn(ttd)} s, {eps} cảnh báo", va="center", fontsize=FS_S)
    ax.set_yticks(range(len(items)))
    ax.set_yticklabels([k for k, _ in items])
    ax.invert_yaxis()
    ax.set_xlabel("Thời gian phát hiện sau khi mất WAN (s)")
    ax.set_xlim(0, 3100)
    ax.xaxis.set_major_formatter(VN0)
    ax.grid(axis="y", visible=False)
    save(fig, "slo_replay")


def rca_p6():
    """Grounding từng ca theo cấu hình ngữ cảnh. Nguồn: aiops/rca_p6/<cấu hình>/*.json"""
    cfgs = [("none", "LLM"), ("rag", "LLM + RAG"), ("rag_causal", "LLM + RAG\n+ khởi phát")]
    fig, ax = plt.subplots(figsize=(MID, 2.9))
    for i, (c, lab) in enumerate(cfgs):
        rs = [json.load(open(f)) for f in sorted(glob.glob(os.path.join(R, "aiops/rca_p6", c, "*.json")))]
        rs = sorted((r for r in rs if r.get("predicted") is not None), key=lambda r: r["grounding_ratio"])
        g = [r["grounding_ratio"] for r in rs]
        xs = [i + ((k % 5) - 2) * 0.055 for k in range(len(g))]
        ax.scatter(xs, g, s=15, c=[FOG8 if r["correct"] else MONO for r in rs], zorder=3, lw=0)
        ax.hlines(st.fmean(g), i - 0.28, i + 0.28, color=INK, lw=1.1, zorder=2)
        ax.text(i, 0.445, f"đúng {sum(r['correct'] for r in rs)}/{len(rs)}", ha="center", fontsize=FS_S)
    ax.scatter([], [], s=15, c=FOG8, lw=0, label="Chẩn đoán đúng")
    ax.scatter([], [], s=15, c=MONO, lw=0, label="Chẩn đoán sai")
    ax.plot([], [], color=INK, lw=1.1, label="Trung bình")
    ax.set_xticks(range(3))
    ax.set_xticklabels([l for _, l in cfgs])
    ax.set_ylabel("Độ bám dữ liệu (grounding)")
    ax.set_ylim(0.4, 1.04)
    ax.set_xlim(-0.6, 2.6)
    ax.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: vn(v, 1)))
    ax.grid(axis="x", visible=False)
    fig.legend(*ax.get_legend_handles_labels(), loc="outside lower center", ncol=3, columnspacing=1.2,
               handlelength=1.2)
    save(fig, "rca_p6")


def mono_steady():
    """Chuỗi thời gian thông lượng tuple nội bộ hệ Monolithic trong kịch bản STEADY 30 phút (lượt chạy 3)."""
    fig, ax = plt.subplots(figsize=(WIDE, H_WIDE))
    t = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30]
    emitted = [400, 640, 920, 1100, 1320, 1560, 1870, 2100, 2310, 2390, 2250, 2120, 1860, 1690, 1490, 1210, 890, 670, 540, 380, 240, 120, 70, 0, 170, 450, 650, 930, 1200, 1350, 1550]
    acked = [4.3] * len(t)
    ax.fill_between(t, emitted, color=MONO, alpha=0.14)
    ax.plot(t, emitted, "-", color=MONO, lw=1.5, label="Tuple phát ra (emitted)")
    ax.plot(t, acked, "--", color=FOG8, lw=1.3, label="Tuple hoàn thành (acked ≈ 4,3 tuple/s)")
    ax.annotate("Đỉnh tích lũy tồn đọng\n(≈ 2.390 tuple/s)", (9, 2390), xytext=(0.5, 2500),
                fontsize=FS_S, color=MONO,
                arrowprops={"arrowstyle": "->", "color": MONO, "lw": 0.8})
    ax.annotate("Tuple quá hạn bị đánh dấu\nlỗi đồng loạt (về ≈ 0 tuple/s)", (23, 30), xytext=(15.5, 980),
                fontsize=FS_S, color=INK,
                arrowprops={"arrowstyle": "->", "color": INK, "lw": 0.8})
    ax.set_xlabel("Thời gian trong phiên STEADY (phút)")
    ax.set_ylabel("Thông lượng nội bộ (tuple/s)")
    ax.set_xlim(0, 30)
    ax.set_ylim(0, 3050)
    ax.yaxis.set_major_formatter(VN0)
    ax.legend(loc="upper right")
    save(fig, "mono_steady")


ALL = (mono_ramp_tput, mono_ramp_fail, mono_ramp_lat, mono_ramp_wan, mono_sweep, mono_steady,
       fog_tput, fog_lat, fog_gwcap, kb2_queue, kb2_e2e, cmp_tput, cmp_lat, cmp_wan, cost_slope,
       edge_sweep, ml_pr, wan_outage, trace_breakdown, slo_live_alerts, slo_replay, rca_p6)

if __name__ == "__main__":
    for fn in ALL:
        fn()
