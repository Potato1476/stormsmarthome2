#!/usr/bin/env python3
"""So sánh KẾT QUẢ PI THẬT (1 lần chạy) với BASELINE PI GIẢ LẬP (nhiều lần chạy).

Vì bên Pi thật chỉ có n=1, không thể làm kiểm định thống kê. Thay vào đó công cụ
này dùng *đường bao* (min..max) của baseline làm thước đo:

  • Nếu giá trị Pi thật NẰM TRONG đường bao baseline → không có bằng chứng lệch;
    dao động nội tại của baseline đã đủ giải thích.
  • Nếu NẰM NGOÀI → có bằng chứng lệch, và mức lệch được tính so với biên gần nhất
    (không so với median, để không phóng đại).

Mỗi metric còn được gắn mức TIN CẬY dựa trên độ dao động của chính baseline
(max/min). Metric dao động quá lớn thì 1 lần chạy không kết luận được gì — đó là
giới hạn của dữ liệu, không phải của Pi.

Dùng:
  tools/compare_pi_vs_sim.py --pi results/remeasure/kb1pi/summary_fog_run1.csv \
      --baseline results/remeasure/kb1b --label "Pi 3 that vs 1 gateway gia lap"
"""
import argparse, csv, glob, os, statistics as st

METRICS = [
    ("tup_per_s",      "Throughput (tuple/s)",        "cao hon = tot hon"),
    ("wan_kb_per_min", "Bang thong WAN (KB/phut)",    "thap hon = tot hon"),
    ("gwcap_max",      "Capacity bolt gateway (0..1)", "thap hon = con du tai"),
    ("cap_max",        "Capacity bolt Cloud (0..1)",  "thap hon = Cloud nhan roi"),
    ("lat_p95_ms",     "Do tre p95 (ms)",             "thap hon = tot hon"),
    ("fail_per_s",     "Tuple fail/s",                "0 = khong mat du lieu"),
]

# Ngưỡng tin cậy theo độ dao động baseline (max/min).
#
# CẠM BẪY đã gặp khi tự kiểm thử công cụ này: với n nhỏ, đường bao baseline HẸP
# GIẢ TẠO. Lấy 3 lần chạy của kb1b làm baseline thì lat_p95 chỉ dao động 2x, và
# lần chạy thứ tư (743 ms) hiện ra "cao hơn 371x" như một bằng chứng mạnh —
# trong khi gộp đủ 4 lần thì chính metric đó dao động 517x, tức vô dụng với n=1.
# Vì vậy n < 5 luôn bị hạ một bậc tin cậy.
def reliability(lo, hi, n):
    if lo <= 0:
        return "KHONG DUNG DUOC", "baseline co lan = 0 -> ty le vo nghia"
    r = hi / lo
    if r <= 1.5:   lvl, why = "TIN DUOC",    f"baseline dao dong {r:.2f}x"
    elif r <= 3.0: lvl, why = "THAN TRONG",  f"baseline dao dong {r:.1f}x"
    else:          return "KHONG DUNG DUOC", f"baseline dao dong {r:.0f}x -> n=1 khong ket luan duoc"
    if n < 5:
        down = {"TIN DUOC": "THAN TRONG", "THAN TRONG": "KHONG DUNG DUOC"}[lvl]
        return down, f"{why}, nhung n={n} < 5 nen duong bao co the hep gia tao"
    return lvl, why

def load(path):
    return {int(r["houses"]): r for r in csv.DictReader(open(path))}

def load_baseline(d):
    files = sorted(glob.glob(os.path.join(d, "summary_*run*.csv")))
    if not files:
        raise SystemExit(f"Khong tim thay summary_*run*.csv trong {d}")
    rows = {}
    for f in files:
        for r in csv.DictReader(open(f)):
            rows.setdefault(int(r["houses"]), []).append(r)
    return rows, files

def fnum(x):
    try:
        v = float(x)
        return None if v != v else v          # loc NaN
    except (TypeError, ValueError):
        return None

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pi", required=True)
    ap.add_argument("--baseline", required=True)
    ap.add_argument("--label", default="Pi that vs Pi gia lap")
    a = ap.parse_args()

    pi = load(a.pi)
    base, files = load_baseline(a.baseline)

    print(f"# {a.label}\n")
    print(f"- Pi that: `{a.pi}` (n=1)")
    print(f"- Baseline gia lap: `{a.baseline}` (n={len(files)})")
    print(f"- Cac nac chung: {sorted(set(pi) & set(base))}\n")

    for h in sorted(set(pi) & set(base)):
        print(f"## {h} nha\n")
        print("| Metric | Pi that | Baseline min..max | Baseline median | Ket qua | Tin cay |")
        print("|---|---:|---:|---:|---|---|")
        for key, name, _ in METRICS:
            pv = fnum(pi[h].get(key))
            bv = [x for x in (fnum(r.get(key)) for r in base[h]) if x is not None]
            if pv is None or not bv:
                print(f"| {name} | — | — | — | thieu du lieu | — |")
                continue
            lo, hi, med = min(bv), max(bv), st.median(bv)
            rel, why = reliability(lo, hi, len(bv))
            if lo <= pv <= hi:
                verdict = "trong duong bao — khong co bang chung lech"
            elif pv > hi:
                verdict = f"CAO hon bien tren {pv/hi:.2f}x" if hi > 0 else "cao hon bien tren"
            else:
                verdict = f"THAP hon bien duoi {lo/pv:.2f}x" if pv > 0 else "thap hon bien duoi"
            print(f"| {name} | {pv:,.3f} | {lo:,.3f} .. {hi:,.3f} | {med:,.3f} | {verdict} | {rel} ({why}) |")
        print()

    print("## Cach doc bang\n")
    print("- **TIN DUOC**: baseline on dinh giua cac lan chay, nen lech o Pi that la that.")
    print("- **THAN TRONG**: chi ket luan khi muc lech lon hon han dao dong baseline.")
    print("- **KHONG DUNG DUOC**: baseline dao dong qua lon; 1 lan chay khong the")
    print("  phan biet 'Pi that cham hon' voi 'hom nay chay cham'. Can >= 3 lan chay")
    print("  moi ket luan truc nay.")

if __name__ == "__main__":
    main()
