#!/usr/bin/env python3
"""Tổng hợp results/remeasure/ablation/{runs,completion,latency}.jsonl thành bảng markdown."""
import json, os, statistics as st
from collections import defaultdict

D = os.path.join(os.path.dirname(__file__), "..", "results", "remeasure", "ablation")
ORDER = ["mono", "mono_nodebug", "mono_fair", "cloudacc", "fog"]
NAME = {"mono": "A  Monolithic gốc (debug bật, ×4)", "mono_nodebug": "A1 Monolithic tắt debug (×4)",
        "mono_fair": "A2 Monolithic tắt debug, đếm 1 lần", "cloudacc": "B  Cộng dồn tại đám mây",
        "fog": "C  Cộng dồn tại biên (Fog)"}


def load(f):
    p = os.path.join(D, f)
    return [json.loads(l) for l in open(p)] if os.path.exists(p) else []


def ms(xs, nd=1):
    xs = [x for x in xs if x is not None]
    if not xs:
        return "—"
    if len(xs) == 1:
        return f"{xs[0]:.{nd}f}"
    return f"{st.mean(xs):.{nd}f} ± {st.stdev(xs):.{nd}f}"


def main():
    runs, comp = load("runs.jsonl"), load("completion.jsonl")
    R = defaultdict(list); C = defaultdict(list)
    for r in runs:
        R[r["config"]].append(r)
    for c in comp:
        C[c["config"]].append(c)

    out = []
    out.append("| Cấu hình | n | CPU toàn EC2 (%/2 vCPU) | Storm lỗi/s | WAN vào (kB/phút) | bản tin xử lý/s | trễ hoàn tất p50 (s) | trễ max (s) |")
    out.append("|---|---|---|---|---|---|---|---|")
    for k in ORDER:
        rr, cc = R[k], C[k]
        out.append(f"| {NAME[k]} | {len(rr)}/{len(cc)} | {ms([r['ec2_cpu_pct'] for r in rr])} | "
                   f"{ms([r['storm_failed_per_s'] for r in rr], 2)} | {ms([r['wan_rx_kB_per_min'] for r in rr], 0)} | "
                   f"{ms([c['msg_per_s'] for c in cc], 0)} | {ms([c['lat_p50_s'] for c in cc])} | "
                   f"{ms([c['lat_max_s'] for c in cc])} |")

    out.append("\n**Đợt 2 (CPU theo container, cgroup; tắt Loki/Alloy), % của 1 vCPU:**\n")
    out.append("| Cấu hình | n | CPU toàn EC2 | supervisor (Storm) | gw-cloudacc | MySQL | Storm+gw+MySQL | trễ p50 |")
    out.append("|---|---|---|---|---|---|---|---|")
    for k in ["idle"] + ORDER:
        rr = [r for r in R[k] if "cpu_by_container_pct" in r]
        if not rr:
            continue
        g = lambda name: [r["cpu_by_container_pct"].get(name, 0.0) for r in rr]
        tot = [a + b + c for a, b, c in zip(g("cloud-supervisor"), g("gw-cloudacc"), g("cloud-mysql"))]
        runs_k = {r["run"] for r in rr}
        lat = [c["lat_p50_s"] for c in C[k] if c["run"] in runs_k]
        out.append(f"| {NAME.get(k, 'Nền (không tải)')} | {len(rr)} | {ms([r['ec2_cpu_pct'] for r in rr])} | "
                   f"{ms(g('cloud-supervisor'))} | {ms(g('gw-cloudacc'))} | {ms(g('cloud-mysql'))} | {ms(tot)} | {ms(lat)} |")

    out.append("\n**GZIP (B và C):**\n")
    out.append("| Cấu hình | JSON trước nén (kB/phút) | sau GZIP (kB/phút) | tỉ lệ | dữ liệu thô vào EC2 ở A/B (kB/phút) |")
    out.append("|---|---|---|---|---|")
    raw = st.mean(r["wan_rx_kB_per_min"] for r in R["cloudacc"] + R["mono_fair"] + R["mono_nodebug"])
    for k in ["cloudacc", "fog"]:
        j = [r["gw_json_kB_per_min"] for r in R[k]]; z = [r["gw_gzip_kB_per_min"] for r in R[k]]
        out.append(f"| {NAME[k]} | {ms(j, 0)} | {ms(z, 0)} | {st.mean(z)/st.mean(j)*100:.1f}% | {raw:.0f} |")
    print("\n".join(out))


if __name__ == "__main__":
    main()
