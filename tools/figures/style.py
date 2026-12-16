"""
Phong cách dùng chung cho mọi hình của đồ án (biểu đồ lẫn sơ đồ).

Nguyên tắc kích thước: bề rộng vùng chữ của đồ án là 15,5 cm (A4, lề 3 + 2,5 cm)
= 6,10 inch. Mỗi hình được tạo ĐÚNG kích thước in của nó rồi nhúng vào LaTeX với
tỉ lệ 1:1 (width = frac × \\textwidth), nên cỡ chữ trong mọi hình bằng nhau trên
trang in, không phụ thuộc hình to hay nhỏ.
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt                     # noqa: E402
from matplotlib.ticker import FuncFormatter         # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
OUT = os.path.join(ROOT, "images", "fig")
R = os.path.join(ROOT, "results", "remeasure")

TEXTWIDTH = 6.10                                    # inch

# Bề rộng chuẩn (inch) và hệ số \textwidth tương ứng khi nhúng
HALF = 2.90      # hình con trong subfigure 0,48\textwidth
MID = 3.80       # 0,62
WIDE = 5.00      # 0,82
FULL = 6.10      # 1,00

# Bảng màu: mỗi hệ một màu cố định xuyên suốt đồ án
MONO = "#B5382A"     # Monolithic
FOG8 = "#2A7F53"     # Fog 8 gateway
FOG1 = "#C8731C"     # Fog 1 gateway
BLUE = "#2B5591"
GRAY = "#6F7B83"
INK = "#1F2933"
MUTED = "#52606D"
GRID = "#E4E7EB"
SHADE = "#F4DAD6"    # vùng sự cố

# Nền nhạt cho khối trong sơ đồ
F_GREEN, F_BLUE, F_ORANGE, F_RED = "#E8F3EC", "#EAF0F8", "#FBEFE2", "#FAEAE7"
F_GRAY, F_PURPLE, F_YELLOW, F_WHITE = "#F1F3F5", "#F1ECF7", "#FFF8E1", "#FFFFFF"

FS = 12.0        # cỡ chữ chuẩn trong hình (pt)
FS_S = 11.0      # chú thích / nhãn trục / legend (pt)

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": FS, "axes.titlesize": FS, "axes.labelsize": FS,
    "xtick.labelsize": FS_S, "ytick.labelsize": FS_S, "legend.fontsize": FS_S,
    "axes.edgecolor": INK, "axes.labelcolor": INK, "text.color": INK,
    "xtick.color": INK, "ytick.color": INK,
    "axes.linewidth": 0.7, "xtick.major.width": 0.7, "ytick.major.width": 0.7,
    "xtick.major.size": 3, "ytick.major.size": 3,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "grid.color": GRID, "grid.linewidth": 0.6, "axes.axisbelow": True,
    "legend.frameon": False, "legend.handlelength": 2.2, "legend.borderaxespad": 0.3,
    "lines.linewidth": 1.4, "lines.markersize": 4,
    "pdf.fonttype": 42, "ps.fonttype": 42,
    "figure.constrained_layout.use": True,
    "savefig.bbox": "standard", "savefig.pad_inches": 0,
})


def vn(x, nd=0):
    """Số kiểu Việt Nam: dấu phẩy thập phân, dấu chấm hàng nghìn."""
    s = f"{x:,.{nd}f}"
    return s.replace(",", " ").replace(".", ",").replace(" ", ".")


VN0 = FuncFormatter(lambda v, _: vn(v, 0))
VN1 = FuncFormatter(lambda v, _: vn(v, 1))


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    fig.savefig(os.path.join(OUT, name + ".pdf"))
    plt.close(fig)
    w, h = fig.get_size_inches()
    print(f"  {name:<22} {w:.2f} x {h:.2f} in  ->  {w / TEXTWIDTH:.2f} textwidth")
