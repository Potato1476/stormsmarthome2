#!/usr/bin/env python3
"""
Tổng hợp số liệu đo "chắc chắn".

  step  <ts.tsv> <steps.tsv> <skip_s> <step_dur> <mode>
        → in CSV/ stdout: với MỖI nấc, tính p50/p95/max (capacity, latency) trên
          giai đoạn ổn định (bỏ skip_s đầu nấc) + throughput + WAN KB/min.

  mean  <out_dir> <mode>
        → đọc summary_<mode>_run*.csv, gộp theo số nhà, in mean±std mỗi chỉ số.
"""
import sys, glob, os, csv, statistics as st


def pct(xs, p):
    xs = sorted(v for v in xs if v == v)  # bỏ nan
    if not xs:
        return float('nan')
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * (p / 100.0)
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def f(x):
    try:
        return float(x)
    except Exception:
        return float('nan')


def counter_rate(points):
    """Rate (đơn vị/giây) của counter TÍCH LUỸ từ list (epoch, value).

    Chống "stat flapping": khi Storm quá tải, Storm UI/exporter thỉnh thoảng trả
    tổng thiếu (counter sụt 1-5% rồi bật lại ~60s/lần — KHÔNG phải reset về 0,
    đã kiểm chứng per-bolt 2026-07-03). Cách delta 2 điểm đầu-cuối kẹp max(,0)
    cũ cho rate=0 giả ở nấc quá tải. Ở đây dùng đường bao max (cummax): chỉ tính
    đỉnh mới, bỏ qua các cú sụt-hồi. Trả (rate, n_flaps) — n_flaps = số lần sụt,
    để lộ bất ổn trong summary thay vì che giấu nó.
    """
    pts = [(e, v) for e, v in points if v == v]
    if len(pts) < 2:
        return float('nan'), 0
    flaps = sum(1 for (_, a), (_, b) in zip(pts, pts[1:]) if b < a)
    hi0 = hi = pts[0][1]
    for _, v in pts:
        hi = max(hi, v)
    dur = max(pts[-1][0] - pts[0][0], 1e-9)
    return (hi - hi0) / dur, flaps


def cmd_step(ts_file, steps_file, skip, step_dur, mode):
    rows = []
    with open(ts_file) as fh:
        r = csv.DictReader(fh, delimiter='\t')
        for d in r:
            rows.append({k: f(v) for k, v in d.items()})
    steps = []
    with open(steps_file) as fh:
        r = csv.DictReader(fh, delimiter='\t')
        for d in r:
            steps.append((int(float(d['houses'])), float(d['step_start']), float(d['step_end'])))

    out = csv.writer(sys.stdout)
    out.writerow(["houses", "msg_per_s", "cap_p50", "cap_p95", "cap_max",
                  "lat_p50_ms", "lat_p95_ms", "lat_max_ms", "gwcap_max",
                  "spout_per_s", "fail_per_s", "ack_per_s", "ack_flaps",
                  "tup_per_s", "wan_kb_per_min", "n_samples"])
    for houses, s, e in steps:
        seg = [x for x in rows if s + skip <= x['epoch'] <= e]
        cap = [x['cap'] for x in seg]
        lat = [x['lat'] for x in seg]
        gwc = [x['gwcap'] for x in seg]
        wan = [(x['epoch'], x['wan_rx']) for x in seg if x['wan_rx'] == x['wan_rx']]
        if len(wan) >= 2:
            (e0, r0), (e1, r1) = wan[0], wan[-1]
            mins = max((e1 - e0) / 60.0, 1e-9)
            wan_kbm = round((r1 - r0) / 1024.0 / mins, 1)
        else:
            wan_kbm = float('nan')
        # Các counter tích luỹ → rate qua counter_rate (chống flapping).
        # spout_per_s = msg/s hệ THỰC tiêu thụ (cùng đơn vị tải vào — throughput
        # chính cho báo cáo). ack/tup = chỉ số nội bộ có fan-out, chỉ so tương đối.
        ack_per_s, ack_flaps = counter_rate((x['epoch'], x['ack']) for x in seg)
        spout_per_s, _ = counter_rate((x['epoch'], x.get('spout', float('nan'))) for x in seg)
        fail_per_s, _ = counter_rate((x['epoch'], x.get('fail', float('nan'))) for x in seg)
        tup_per_s, _ = counter_rate((x['epoch'], x['tup']) for x in seg)
        out.writerow([houses, houses * 10,
                      round(pct(cap, 50), 4), round(pct(cap, 95), 4), round(max([c for c in cap if c == c], default=float('nan')), 4),
                      round(pct(lat, 50), 3), round(pct(lat, 95), 3), round(max([l for l in lat if l == l], default=float('nan')), 3),
                      round(max([g for g in gwc if g == g], default=float('nan')), 4),
                      round(spout_per_s, 1), round(fail_per_s, 2),
                      round(ack_per_s, 1), ack_flaps,
                      round(tup_per_s, 1), wan_kbm, len(seg)])


def cmd_mean(out_dir, mode):
    files = sorted(glob.glob(os.path.join(out_dir, f"summary_{mode}_run*.csv")))
    if not files:
        print(f"[agg] Không thấy summary_{mode}_run*.csv trong {out_dir}", file=sys.stderr)
        sys.exit(1)
    by_house = {}   # houses -> col -> [values across runs]
    cols = None
    for fp in files:
        with open(fp) as fh:
            r = csv.DictReader(fh)
            cols = r.fieldnames
            for d in r:
                h = d['houses']
                bag = by_house.setdefault(h, {c: [] for c in cols})
                for c in cols:
                    bag[c].append(f(d[c]))
    metric_cols = [c for c in cols if c not in ('houses', 'msg_per_s', 'n_samples')]
    out = csv.writer(sys.stdout)
    header = ["houses", "msg_per_s", "n_runs"]
    for c in metric_cols:
        header += [f"{c}_mean", f"{c}_std", f"{c}_ci95"]   # ci95 = half-width of 95% CI
    out.writerow(header)
    for h in sorted(by_house, key=lambda x: int(float(x))):
        bag = by_house[h]
        row = [h, bag['msg_per_s'][0] if bag.get('msg_per_s') else '', len(files)]
        for c in metric_cols:
            vals = [v for v in bag[c] if v == v]
            mean = round(st.mean(vals), 2) if vals else float('nan')
            # population std for description; sample std for the CI (unbiased)
            sd = round(st.pstdev(vals), 2) if len(vals) > 1 else 0.0
            ci = round(ci95_halfwidth(vals), 2)
            row += [mean, sd, ci]
        out.writerow(row)


# two-sided t critical values @ 95% for df=1..10, then normal approx
_T95 = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571,
        6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262, 10: 2.228}


def ci95_halfwidth(vals):
    """Half-width of the 95% confidence interval of the mean (t-based, small n)."""
    n = len(vals)
    if n < 2:
        return float('nan')
    sd = st.stdev(vals)            # sample std (n-1)
    t = _T95.get(n - 1, 1.96)
    return t * sd / (n ** 0.5)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__); sys.exit(1)
    if sys.argv[1] == "step":
        _, _, ts_file, steps_file, skip, step_dur, mode = sys.argv
        cmd_step(ts_file, steps_file, float(skip), float(step_dur), mode)
    elif sys.argv[1] == "mean":
        cmd_mean(sys.argv[2], sys.argv[3])
    else:
        print(__doc__); sys.exit(1)
