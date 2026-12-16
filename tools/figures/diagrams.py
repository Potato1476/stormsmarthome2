#!/usr/bin/env python3
"""
Sơ đồ kiến trúc và sơ đồ khái niệm của đồ án: matplotlib, xuất PDF vector.

Mọi khối và mũi tên được đặt bằng toạ độ tường minh (đơn vị inch trên trang in),
không dùng bố cục tự động, để kiểm soát được khoảng cách, canh hàng và cỡ chữ.
Cùng bảng màu và cỡ chữ với biểu đồ (tools/figures/style.py).

Chạy: .venv-aiops/bin/python tools/figures/diagrams.py
"""
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch

from style import (BLUE, F_BLUE, F_GRAY, F_GREEN, F_ORANGE, F_PURPLE, F_RED, F_WHITE, F_YELLOW,
                   FOG1, FOG8, FS, FS_S, GRAY, INK, MONO, MUTED, save)

LH = 1.24 / 72          # chiều cao một dòng chữ theo cỡ chữ (inch/pt)


class Box:
    def __init__(self, x, y, w, h):
        self.x, self.y, self.w, self.h = x, y, w, h
        self.l, self.r, self.b, self.t = x, x + w, y, y + h
        self.cx, self.cy = x + w / 2, y + h / 2

    def left(self, f=0.5): return (self.l, self.b + self.h * f)
    def right(self, f=0.5): return (self.r, self.b + self.h * f)
    def top(self, f=0.5): return (self.l + self.w * f, self.t)
    def bottom(self, f=0.5): return (self.l + self.w * f, self.b)


def canvas(w, h):
    fig = plt.figure(figsize=(w, h), layout="none")
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, w)
    ax.set_ylim(0, h)
    ax.axis("off")
    return fig, ax


def box(ax, x, y, w, h, title=None, body=(), fc=F_WHITE, ec=INK, fs=8.0, tfs=None, align="center",
        lw=0.8, color=INK, ls="-", round_=0.05, italic_last=False):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle=f"round,pad=0,rounding_size={round_}",
                                fc=fc, ec=ec, lw=lw, ls=ls, zorder=2))
    body = [body] if isinstance(body, str) else list(body)
    tfs = min(tfs, 8.8) if tfs else fs
    fs = min(fs, 8.2)
    heights = ([tfs * LH] if title else []) + [fs * LH] * len(body)
    yy = y + h / 2 + sum(heights) / 2
    tx, ha = (x + w / 2, "center") if align == "center" else (x + 0.09, "left")
    lines = ([(title, tfs, "bold", "normal")] if title else []) + [(s, fs, "normal", "normal") for s in body]
    if italic_last and body:
        lines[-1] = (lines[-1][0], fs, "normal", "italic")
    for (s, size, weight, style), hh in zip(lines, heights):
        yy -= hh / 2
        ax.text(tx, yy, s, ha=ha, va="center_baseline", fontsize=size, fontweight=weight, fontstyle=style,
                color=color, zorder=3)
        yy -= hh / 2
    return Box(x, y, w, h)


def group(ax, x, y, w, h, label, ec=GRAY, fc=F_GRAY, fs=8.0, loc="left"):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=0.08",
                                fc=fc, ec=ec, lw=0.8, zorder=1))
    fs = min(fs, 8.2)
    if loc == "left":
        ax.text(x + 0.09, y + h - 0.13, label, ha="left", va="center", fontsize=fs, fontweight="bold", color=ec, zorder=3)
    else:
        ax.text(x + w / 2, y + h - 0.13, label, ha="center", va="center", fontsize=fs, fontweight="bold", color=ec, zorder=3)
    return Box(x, y, w, h)


def label(ax, x, y, s, fs=7.8, color=MUTED, ha="center", va="center", bg=None, italic=False, bold=False):
    kw = {"bbox": {"fc": bg, "ec": "none", "pad": 1.2}} if bg else {}
    fs = min(fs, 8.2)
    ax.text(x, y, s, ha=ha, va=va, fontsize=fs, color=color, zorder=5, fontstyle="italic" if italic else "normal",
            fontweight="bold" if bold else "normal", linespacing=1.15, **kw)


def vdots(ax, x, y, gap=0.07):
    """Dấu ba chấm dọc (phông Times không có ký tự ⋮)."""
    ax.plot([x] * 3, [y - gap, y, y + gap], ".", color=INK, ms=2.6, zorder=5)


def arrow(ax, p, q, text=None, color=INK, ls="-", lw=0.9, rad=0.0, lpos=0.5, loff=(0, 0.075), bg=None,
          both=False, lha="center", lcolor=None, head=7):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle="<|-|>" if both else "-|>", mutation_scale=head,
                                 shrinkA=0, shrinkB=0, connectionstyle=f"arc3,rad={rad}",
                                 color=color, lw=lw, ls=ls, zorder=4))
    if text:
        x = p[0] + (q[0] - p[0]) * lpos + loff[0]
        y = p[1] + (q[1] - p[1]) * lpos + loff[1]
        label(ax, x, y, text, color=lcolor or MUTED, bg=bg, ha=lha)


def path(ax, pts, text=None, color=INK, ls="-", lw=0.9, lat=None, bg=None, lha="center", lcolor=None):
    """Đường gấp khúc vuông góc qua các điểm, mũi tên ở đoạn cuối."""
    xs, ys = zip(*pts[:-1])
    ax.plot(xs, ys, color=color, lw=lw, ls=ls, zorder=4, solid_capstyle="round")
    arrow(ax, pts[-2], pts[-1], color=color, ls=ls, lw=lw)
    if text and lat:
        label(ax, lat[0], lat[1], text, color=lcolor or MUTED, bg=bg, ha=lha)


# ═════════════════════════ CHƯƠNG 2: KHÁI NIỆM ═════════════════════════════

def iot_3tier():
    fig, ax = canvas(4.6, 2.75)
    w, h, x = 2.25, 0.62, 0.1
    tiers = [(0.12, "Tầng cảm nhận", ["ổ cắm đo điện, cảm biến,", "thiết bị chấp hành"], F_GREEN),
             (1.065, "Tầng mạng", ["giao thức MQTT, gateway,", "đường truyền WAN"], F_BLUE),
             (2.01, "Tầng ứng dụng", ["lưu trữ, phân tích, dự báo,", "hiển thị, cảnh báo"], F_ORANGE)]
    bs = [box(ax, x, y, w, h, t, b, fc=fc, tfs=FS) for y, t, b, fc in tiers]
    for lo, hi in zip(bs, bs[1:]):
        arrow(ax, lo.top(), hi.bottom(), "dữ liệu", loff=(0.24, 0))
    n1 = box(ax, 2.95, bs[2].cy - 0.26, 1.55, 0.52, None, ["Monolithic: tổng hợp", "dữ liệu tại đây"],
             fc=F_RED, ec=MONO, color=MONO, ls=(0, (3, 2)))
    n2 = box(ax, 2.95, bs[1].cy - 0.26, 1.55, 0.52, None, ["Fog: tổng hợp", "dữ liệu tại đây"],
             fc=F_GREEN, ec=FOG8, color=FOG8, ls=(0, (3, 2)))
    for n, b, c in ((n1, bs[2], MONO), (n2, bs[1], FOG8)):
        ax.plot([b.r, n.l], [b.cy, n.cy], color=c, lw=0.8, ls=(0, (3, 2)), zorder=4)
    save(fig, "iot_3tier")


def mqtt_pubsub():
    fig, ax = canvas(5.0, 1.95)
    p1 = box(ax, 0.1, 1.25, 1.25, 0.5, "Publisher", "ổ cắm nhà 0", fc=F_GREEN)
    p2 = box(ax, 0.1, 0.2, 1.25, 0.5, "Publisher", "ổ cắm nhà 39", fc=F_GREEN)
    vdots(ax, p1.cx, 0.975)
    br = group(ax, 1.95, 0.1, 1.3, 1.75, "MQTT broker", ec=BLUE, fc=F_BLUE, loc="center")
    for i, t in enumerate(["iot-data", "fog-data", "fog-control"]):
        box(ax, 2.08, 1.17 - i * 0.44, 1.04, 0.32, None, t, fs=FS_S, round_=0.04)
    s1 = box(ax, 3.85, 1.25, 1.05, 0.5, "Subscriber", "Storm spout", fc=F_ORANGE)
    s2 = box(ax, 3.85, 0.2, 1.05, 0.5, "Subscriber", "fog-aiops", fc=F_ORANGE)
    arrow(ax, p1.right(), (br.l, p1.cy), "publish")
    arrow(ax, p2.right(), (br.l, p2.cy), "publish")
    arrow(ax, (br.r, s1.cy), s1.left(), "subscribe")
    arrow(ax, (br.r, s2.cy), s2.left(), "subscribe")
    save(fig, "mqtt_pubsub")


def efc():
    fig, ax = canvas(6.1, 1.75)
    w, h, y = 1.72, 0.8, 0.82
    data = [("Edge: thiết bị", ["ổ cắm, cảm biến;", "năng lực rất hạn chế"], F_GREEN),
            ("Fog: gateway", ["Raspberry Pi, mini-PC trong LAN;", "chạy tiếp khi mất WAN"], F_BLUE),
            ("Cloud: trung tâm dữ liệu", ["năng lực gần như vô hạn;", "cách nguồn một đoạn WAN"], F_ORANGE)]
    xs = [0.12, 2.19, 4.26]
    bs = [box(ax, x, y, w, h, t, b, fc=fc, tfs=FS) for x, (t, b, fc) in zip(xs, data)]
    arrow(ax, bs[0].right(), bs[1].left())
    arrow(ax, bs[1].right(), bs[2].left())
    arrow(ax, (5.9, 0.5), (0.2, 0.5), color=FOG8, lw=1.0)
    label(ax, 0.2, 0.36, "gần nguồn dữ liệu hơn, độ trễ thấp hơn", ha="left", color=FOG8, fs=FS_S)
    arrow(ax, (0.2, 0.2), (5.9, 0.2), color=FOG1, lw=1.0)
    label(ax, 5.9, 0.06, "năng lực tính toán và lưu trữ lớn hơn", ha="right", color=FOG1, fs=FS_S)
    save(fig, "efc")


def storm_cluster():
    fig, ax = canvas(3.1, 2.55)
    nim = box(ax, 0.95, 2.0, 1.2, 0.45, "Nimbus", "điều phối, phân công", fc=F_BLUE)
    zk = box(ax, 0.95, 1.2, 1.2, 0.45, "ZooKeeper", "trạng thái cụm", fc=F_YELLOW)
    arrow(ax, nim.bottom(), zk.top(), both=True)
    for x, name in ((0.08, "Supervisor 1"), (1.62, "Supervisor 2")):
        g = group(ax, x, 0.08, 1.4, 0.82, name, ec=FOG8, fc=F_GREEN)
        box(ax, x + 0.12, 0.17, 1.16, 0.44, None, ["worker (JVM)", "executor × n"])
        arrow(ax, zk.bottom(0.3 if x < 1 else 0.7), g.top(), both=True, ls=(0, (2, 2)))
    save(fig, "storm_cluster")


def storm_topo():
    fig, ax = canvas(2.7, 1.6)
    ax.add_patch(Circle((0.4, 0.8), 0.3, fc=F_GREEN, ec=INK, lw=0.8, zorder=2))
    ax.text(0.4, 0.8, "Spout", ha="center", va="center", fontsize=FS_S, fontweight="bold", zorder=3)
    a = box(ax, 1.1, 0.6, 0.62, 0.4, "Bolt A")
    b = box(ax, 2.0, 1.1, 0.62, 0.4, "Bolt B")
    c = box(ax, 2.0, 0.1, 0.62, 0.4, "Bolt C")
    arrow(ax, (0.7, 0.8), a.left(), "shuffle")
    arrow(ax, a.right(0.75), b.left(), "fields", loff=(-0.1, 0.1))
    arrow(ax, a.right(0.25), c.left(), "shuffle", loff=(-0.12, -0.11))
    save(fig, "storm_topo")


def tuple_tree():
    fig, ax = canvas(4.6, 2.3)
    sp = box(ax, 0.8, 1.8, 0.7, 0.4, "Spout", fc=F_GREEN)
    a = box(ax, 0.8, 1.0, 0.7, 0.4, "Bolt A")
    c = box(ax, 0.1, 0.12, 0.7, 0.4, "Bolt C")
    b = box(ax, 1.5, 0.12, 0.7, 0.4, "Bolt B")
    ack = box(ax, 3.2, 0.94, 1.25, 0.52, "Acker", "theo dõi cây tuple", fc=F_BLUE)
    arrow(ax, sp.bottom(), a.top(), "tuple gốc", loff=(0.3, 0))
    arrow(ax, a.bottom(0.3), c.top(), "không neo", ls=(0, (4, 2)), loff=(-0.32, 0.02))
    arrow(ax, a.bottom(0.7), b.top(), "có neo", loff=(0.24, 0.02))
    kw = {"ls": (0, (1, 2)), "color": BLUE, "lcolor": BLUE}
    arrow(ax, sp.right(), ack.top(0.3), rad=-0.22, **kw)
    label(ax, 2.05, 1.83, "khởi tạo cây", color=BLUE)
    arrow(ax, a.right(), ack.left(), "ack", loff=(0, 0.08), **kw)
    arrow(ax, b.right(), ack.bottom(0.3), "ack", rad=0.22, loff=(0.36, -0.2), **kw)
    label(ax, 4.48, 1.95, "đủ ack trong 120 s: hoàn thành\nquá 120 s: fail", fs=FS_S, ha="right")
    save(fig, "tuple_tree")


# ═════════════════════════ CHƯƠNG 3: KIẾN TRÚC ═════════════════════════════

def arch_mono():
    fig, ax = canvas(6.1, 1.95)
    group(ax, 0.05, 0.18, 1.3, 1.25, "40 nhà")
    pub = box(ax, 0.15, 0.33, 1.1, 0.72, "Publisher MQTT ×40", ["bộ dữ liệu DEBS,", "≈ 10 msg/s mỗi nhà"], fc=F_GREEN)
    group(ax, 2.3, 0.1, 3.75, 1.77, "AWS EC2 t3.large (2 vCPU, 7,8 GB): pipeline tập trung", ec=FOG1, fc=F_ORANGE)
    mq = box(ax, 2.42, 0.48, 0.82, 0.42, "Mosquitto", "broker")
    stm = box(ax, 3.55, 0.33, 1.22, 0.72, "Apache Storm", ["topology iot-smarthome", "1 spout + 32 bolt"], fc=F_RED, ec=MONO)
    db = box(ax, 5.08, 0.48, 0.85, 0.42, "MySQL", "ghi đồng bộ")
    pr = box(ax, 3.55, 1.24, 0.95, 0.36, "Prometheus")
    gf = box(ax, 4.88, 1.24, 0.8, 0.36, "Grafana")
    arrow(ax, pub.right(), mq.left(), lw=1.2)
    label(ax, 1.825, 0.99, "WAN:\nbản tin thô,\nQoS 0")
    arrow(ax, mq.right(), stm.left(), lw=1.2)
    arrow(ax, stm.right(), db.left(), lw=1.2)
    arrow(ax, stm.top(0.39), pr.bottom(), "metric", ls=(0, (1, 2)), loff=(0.2, 0))
    arrow(ax, pr.right(), gf.left(), ls=(0, (1, 2)))
    save(fig, "arch_mono")


def arch_fog():
    fig, ax = canvas(6.1, 4.5)
    PUR = "#7A4FA3"
    dot = (0, (1, 2))
    # ── Hộ gia đình
    group(ax, 0.05, 3.3, 0.9, 1.12, "40 nhà")
    pub = box(ax, 0.10, 3.43, 0.80, 0.72, "Publisher × 40", ["bộ dữ liệu DEBS,", "≈ 10 msg/s/nhà"], fs=FS_S - 0.5)
    # ── Tầng biên
    group(ax, 1.1, 0.85, 2.75, 3.57, "Tầng biên: 1 Raspberry Pi 3 + 7 gateway (1 vCPU, 1 GB)", ec=FOG8, fc=F_GREEN)
    lmq = box(ax, 1.2, 3.58, 0.8, 0.42, "Mosquitto", "cục bộ")
    gw = box(ax, 2.6, 3.25, 1.15, 0.75, "gw-01 … gw-08", ["Bolt_ingest: tích lũy,", "nén, gửi lô mỗi 60 s"], ec=FOG8, lw=1.2)
    q = box(ax, 1.2, 2.6, 0.8, 0.42, "queue.jsonl", "đệm trên đĩa")
    otel = box(ax, 2.9, 2.6, 0.85, 0.42, "OTel Collector", "hàng đợi đĩa", fc=F_PURPLE)
    group(ax, 1.2, 0.95, 2.55, 1.35, "Giám sát và AIOps", ec=BLUE, fc=F_BLUE)
    prom = box(ax, 1.28, 1.6, 1.14, 0.4, "Prometheus", "luật SLO")
    aiops = box(ax, 2.53, 1.6, 1.14, 0.4, "fog-aiops", "MAPE-K")
    graf = box(ax, 1.28, 1.03, 1.14, 0.4, "Grafana")
    rca = box(ax, 2.53, 1.03, 1.14, 0.4, "fog-rca", "agent LLM")
    # ── Tầng đám mây
    group(ax, 4.25, 0.85, 1.8, 3.57, "AWS EC2 t3.large", ec=FOG1, fc=F_ORANGE)
    cmq = box(ax, 4.35, 3.58, 1.6, 0.42, "Mosquitto", "đám mây")
    jg = box(ax, 4.35, 2.6, 0.6, 0.42, "Jaeger", fc=F_PURPLE)
    stm = box(ax, 5.05, 2.55, 0.9, 0.52, "Apache Storm", "Bolt_cloudMerge", ec=FOG1, lw=1.2)
    db = box(ax, 4.35, 1.95, 1.6, 0.4, "MySQL", "các bảng fog_*")
    api = box(ax, 4.35, 1.45, 1.6, 0.34, "API Express")
    web = box(ax, 4.35, 0.95, 1.6, 0.34, "Giao diện Next.js")
    # ── Ngoài hệ
    owner = box(ax, 4.6, 0.1, 1.1, 0.48, "Chủ nhà", "trình duyệt", fc=F_GRAY)
    slack = box(ax, 2.53, 0.1, 1.14, 0.48, "Slack", "cảnh báo, chẩn đoán", fc=F_GRAY)
    # ── Luồng dữ liệu chính
    arrow(ax, pub.right(), lmq.left(), lw=1.3)
    arrow(ax, lmq.right(), (gw.l, lmq.cy), lw=1.3)
    arrow(ax, (gw.r, lmq.cy), (cmq.l, lmq.cy), "WAN", lw=1.3, loff=(0, 0.09), bg="white", lcolor=INK)
    arrow(ax, (stm.cx, cmq.b), stm.top(), lw=1.3)
    arrow(ax, stm.bottom(), (stm.cx, db.t), lw=1.3)
    arrow(ax, api.top(), db.bottom())
    arrow(ax, web.top(), api.bottom())
    arrow(ax, owner.top(), web.bottom(), "HTTP", loff=(0.2, 0))
    # ── Store-and-forward
    path(ax, [(gw.l, 3.33), (1.45, 3.33), (1.45, q.t)], color=FOG1)
    path(ax, [(1.75, q.t), (1.75, 3.45), (gw.l, 3.45)], color=FOG1)
    label(ax, 1.81, 3.17, "ghi khi mất WAN,\nxả khi có lại", ha="left", color=FOG1, fs=FS_S - 1)
    # ── Giám sát, điều khiển
    path(ax, [(2.68, gw.b), (2.68, 2.45), (2.36, 2.45), (2.36, prom.t)], ls=dot, color=BLUE)
    label(ax, 2.31, 2.45, "metric", ha="right", color=BLUE, fs=FS_S - 1)
    arrow(ax, (2.8, aiops.t), (2.8, gw.b), color=FOG8)
    label(ax, 2.85, 2.43, "fog-control", ha="left", color=FOG8, fs=FS_S - 1)
    arrow(ax, prom.right(), aiops.left(), ls=dot, color=BLUE)
    arrow(ax, prom.bottom(), graf.top(), ls=dot, color=BLUE)
    arrow(ax, aiops.bottom(), rca.top(), "sự cố", ls=dot, color=BLUE, loff=(0.27, 0), lcolor=BLUE)
    arrow(ax, rca.bottom(), slack.top())
    # ── Truy vết
    arrow(ax, (3.4, gw.b), (3.4, otel.t), "span", ls=dot, color=PUR, loff=(0.16, 0), lcolor=PUR)
    arrow(ax, otel.right(), jg.left(), "span", ls=dot, color=PUR, loff=(0, 0.08), lcolor=PUR, bg="white")
    arrow(ax, stm.left(), jg.right(), ls=dot, color=PUR)
    save(fig, "arch_fog")


def mono_topo():
    fig, ax = canvas(6.1, 2.35)
    sp = box(ax, 0.08, 0.92, 0.95, 0.5, "Spout_data", "lọc property=1", fc=F_GREEN)
    db = box(ax, 5.2, 0.92, 0.82, 0.5, "MySQL", "ghi đồng bộ", fc=F_ORANGE)
    cols = [("split", 1.42), ("avg", 2.36), ("sum", 3.3), ("forecast", 4.24)]
    rows = [("1", 1.72), ("5", 1.22), (None, 0.72), ("120", 0.22)]
    for name, x in cols:
        label(ax, x + 0.36, 2.2, f"tầng {name}", fs=FS_S, bold=True, color=INK)
    for w, y in rows:
        prev = None
        for name, x in cols:
            if w is None:
                vdots(ax, x + 0.36, y + 0.17)
                continue
            b = box(ax, x, y, 0.72, 0.34, None, f"{name}-{w}", fc=F_WHITE)
            if prev:
                arrow(ax, prev.right(), b.left())
            else:
                arrow(ax, sp.right(0.8 if y > 1.5 else 0.55 if y > 1 else 0.2), b.left())
            prev = b
        if prev:
            arrow(ax, prev.right(), db.left(0.8 if y > 1.5 else 0.55 if y > 1 else 0.2))
    label(ax, 3.05, 0.06, "8 cửa sổ (1, 5, 10, 15, 20, 30, 60, 120 phút) × 4 tầng = 32 bolt, nối bằng shuffleGrouping", fs=FS_S)
    save(fig, "mono_topo")


def saf_sm():
    fig, ax = canvas(5.0, 1.75)
    on = box(ax, 0.3, 0.5, 1.45, 0.6, "ONLINE", "gửi lô → MQTT", fc=F_GREEN, ec=FOG8, tfs=FS)
    off = box(ax, 3.25, 0.5, 1.45, 0.6, "OFFLINE", "gửi lô → ghi queue.jsonl", fc=F_ORANGE, ec=FOG1, tfs=FS)
    arrow(ax, on.right(0.72), off.left(0.72), "gửi lỗi (mất WAN)", loff=(0, 0.09))
    arrow(ax, off.left(0.28), on.right(0.28), "kết nối lại: drainQueue() xả tuần tự,\nxoá mục sau khi gửi thành công", loff=(0, -0.2))
    for b, t in ((on, "gửi thành công"), (off, "tích lũy 6 lô/phút mỗi gateway")):
        arrow(ax, b.top(0.36), b.top(0.64), rad=-1.5)
        label(ax, b.cx, b.t + 0.5, t)
    save(fig, "saf_sm")


def bolt_mapping():
    fig, ax = canvas(6.1, 3.05)
    group(ax, 0.08, 0.1, 1.5, 2.85, "Monolithic: 32 bolt", ec=MONO, fc=F_RED)
    label(ax, 0.83, 2.52, "mỗi chức năng một executor,\nnối bằng tuple qua hàng đợi", fs=FS_S - 0.5, color=MONO)
    names = ["split-w ×8", "avg-w ×8", "sum-w ×8", "forecast-w ×8"]
    bs = [box(ax, 0.3, 1.82 - i * 0.52, 1.06, 0.36, None, n) for i, n in enumerate(names)]
    gw = box(ax, 2.75, 1.68, 3.25, 1.27, "Fog gateway: Bolt_ingest",
             ["• lọc và phân loại cửa sổ (thay split)", "• tích lũy (count, sum) cho 6 cửa sổ (nửa đầu của avg)",
              "• phát hiện bất thường EWMA, cảnh báo", "không tuple nội bộ; mỗi 60 s gửi một lô nén"],
             fc=F_GREEN, ec=FOG8, align="left", tfs=FS, italic_last=True)
    cl = box(ax, 2.75, 0.1, 3.25, 1.42, "Fog cloud: Bolt_cloudMerge",
             ["• hợp nhất lô; avg = sum / count (nửa sau của avg)", "• roll-up household, house (thay sum)",
              "• suy cửa sổ 60 và 120 phút từ cửa sổ 30 phút", "• dự báo (thay forecast), ghi DB",
              "chạy theo lô mỗi 60 s; capacity 5-20 % ở tải đỉnh"],
             fc=F_ORANGE, ec=FOG1, align="left", tfs=FS, italic_last=True)
    arrow(ax, bs[0].right(), gw.left(0.62), color=FOG8)
    arrow(ax, bs[1].right(0.7), gw.left(0.3), "tích lũy", color=FOG8, loff=(-0.1, 0.1), lcolor=FOG8)
    arrow(ax, bs[1].right(0.3), cl.left(0.85), "phép chia", color=FOG1, loff=(0.12, 0.08), lcolor=FOG1)
    arrow(ax, bs[2].right(), cl.left(0.55), color=FOG1)
    arrow(ax, bs[3].right(), cl.left(0.25), color=FOG1)
    save(fig, "bolt_mapping")


def mapek():
    fig, ax = canvas(5.0, 2.35)
    group(ax, 0.08, 1.2, 4.84, 1.07, "fog-controller: nằm ngoài luồng dữ liệu (data path)", ec=BLUE, fc=F_BLUE)
    m = box(ax, 0.16, 1.3, 1.42, 0.62, "Monitor", ["truy vấn Prometheus 15 s", "(lỗi, mức sử dụng bolt)"], fs=FS_S - 1.0)
    ap = box(ax, 1.79, 1.3, 1.42, 0.62, "Analyze + Plan", ["máy trạng thái có trễ:", "nâng mức sau 2 chu kỳ,", "hạ mức sau 8 chu kỳ"], fs=FS_S - 1.0)
    e = box(ax, 3.42, 1.3, 1.42, 0.62, "Execute", ["phát chế độ (retained)", "lên chủ đề fog-control"], fs=FS_S - 1.0)
    cl = box(ax, 0.16, 0.12, 1.42, 0.62, "Đám mây", ["Storm, MySQL;", "trạng thái tải"], fc=F_ORANGE, ec=FOG1)
    gw = box(ax, 3.42, 0.12, 1.42, 0.62, "Gateway", ["Spout_trigger: chu kỳ gửi lô", "60 → 120 → 240 s"], fc=F_GREEN, ec=FOG8, fs=FS_S - 0.8)
    arrow(ax, m.right(), ap.left())
    arrow(ax, ap.right(), e.left())
    arrow(ax, e.bottom(), gw.top(), "NORMAL, DEGRADED,\nCRITICAL", loff=(-0.62, 0))
    arrow(ax, gw.left(), cl.right(), "lô theo chu kỳ mới", loff=(0, 0.1))
    arrow(ax, cl.top(), m.bottom(), "tín hiệu\ntrạng thái tải", loff=(0.38, 0))
    save(fig, "mapek")


def aiops():
    fig, ax = canvas(6.1, 3.45)
    group(ax, 0.08, 2.38, 5.94, 1.0, "Vòng nhanh: bộ xử lý thống kê, chu kỳ 15 s, không phụ thuộc WAN", ec=BLUE, fc=F_BLUE)
    w = 1.34
    xs = [0.2, 1.67, 3.14, 4.61]
    mon = box(ax, xs[0], 2.47, w, 0.62, "Monitor", ["độ sâu hàng đợi,", "độ trễ gửi lô"])
    an = box(ax, xs[1], 2.47, w, 0.62, "Analyze", ["ngưỡng cố định, z-EWMA,", "CUSUM, dự báo Holt"])
    pl = box(ax, xs[2], 2.47, w, 0.62, "Plan + Execute", ["trạng thái có trễ 2/8 chu kỳ;", "chế độ và 4 tham số"], fc=F_ORANGE, fs=FS_S - 1.2)
    kn = box(ax, xs[3], 2.47, w, 0.62, "Knowledge", ["đường cơ sở, quyết định,", "sự cố (JSONL)"], fs=FS_S - 0.6)
    for a, b in ((mon, an), (an, pl), (pl, kn)):
        arrow(ax, a.right(), b.left())
    gw = box(ax, 0.2, 1.22, 1.66, 0.62, "Gateway", ["giãn chu kỳ gửi lô ×1, ×2, ×4;", "mức GZIP, cửa sổ, drain"], fc=F_GREEN, ec=FOG8, fs=FS_S - 0.6)
    slo = box(ax, 2.35, 1.22, 1.6, 0.62, "Prometheus: SLO", ["freshness 99 %, delivery 99,9 %;", "burn-rate đa cửa sổ"])
    otel = box(ax, 0.2, 0.15, 1.66, 0.62, "OpenTelemetry", ["vết biên → đám mây → DB,", "lưu tại Jaeger"], fc=F_PURPLE)
    slack = box(ax, 2.35, 0.21, 1.45, 0.5, "Slack", "một thông báo mỗi sự cố", fc=F_GRAY)
    group(ax, 4.38, 0.08, 1.64, 1.0, "Vòng chậm", ec=FOG1, fc=F_ORANGE)
    rca = box(ax, 4.46, 0.17, 1.48, 0.62, "Tác tử chẩn đoán (LLM)", ["LLM chỉ đọc, RAG,", "thứ tự khởi phát"], tfs=FS_S - 0.3)
    arrow(ax, gw.top(0.25), mon.bottom(0.3), "số đo", ls=(0, (4, 2)), loff=(-0.2, -0.12))
    path(ax, [pl.bottom(), (pl.cx, 2.1), (gw.l + 1.66 * 0.75, 2.1), gw.top(0.75)], "lệnh điều khiển (fog-control)",
         lat=(2.6, 2.17), color=FOG8, lcolor=FOG8)
    arrow(ax, gw.right(), slo.left(), "chỉ số", ls=(0, (1, 2)))
    arrow(ax, gw.bottom(), otel.top(), "đoạn vết", ls=(0, (1, 2)), loff=(0.24, 0))
    arrow(ax, (slack.cx, slo.b), slack.top(), "cảnh báo", loff=(0.27, 0))
    arrow(ax, (5.55, kn.b), (5.55, rca.t), "sự cố kết thúc", loff=(-0.48, 0.3))
    arrow(ax, rca.left(), slack.right(), "chẩn đoán", loff=(-0.06, 0.08))
    save(fig, "aiops")


def deploy_tiers():
    fig, ax = canvas(4.2, 3.2)
    group(ax, 0.08, 1.28, 4.04, 1.84, "Máy trạm thực nghiệm", ec=GRAY, fc=F_GRAY)
    pub = box(ax, 0.22, 2.3, 1.62, 0.55, "40 tiến trình publisher", "bộ dữ liệu DEBS, ≈ 10 msg/s mỗi nhà", fs=FS_S - 0.5)
    lmq = box(ax, 2.55, 2.3, 1.4, 0.55, "Mosquitto cục bộ", "chủ đề iot-data")
    gw = box(ax, 0.22, 1.4, 3.73, 0.62, "Gateway (Docker, mỗi container 1 vCPU, 1 GB)",
             "kịch bản 8-GW: gw-01 … gw-08, mỗi gateway 5 nhà; kịch bản 1-GW: gw-single, 40 nhà",
             fc=F_GREEN, ec=FOG8, fs=FS_S - 0.5, tfs=FS_S)
    group(ax, 0.08, 0.08, 4.04, 0.78, "AWS EC2 t3.large, ap-southeast-1 (2 vCPU, 7,8 GB)", ec=FOG1, fc=F_ORANGE)
    box(ax, 0.22, 0.16, 3.73, 0.4, None, "Mosquitto  →  Storm (Bolt_cloudMerge)  →  MySQL  →  ứng dụng web", fs=FS_S)
    arrow(ax, pub.right(), lmq.left(), "MQTT")
    arrow(ax, lmq.bottom(), (lmq.cx, gw.t))
    arrow(ax, (2.1, gw.b), (2.1, 0.86), "WAN: lô GZIP qua MQTT, mỗi 60 s", loff=(0.95, 0), bg="white")
    save(fig, "deploy_tiers")


ALL = (iot_3tier, mqtt_pubsub, efc, storm_cluster, storm_topo, tuple_tree, arch_mono, arch_fog,
       mono_topo, saf_sm, bolt_mapping, mapek, aiops, deploy_tiers)

if __name__ == "__main__":
    for fn in ALL:
        fn()
