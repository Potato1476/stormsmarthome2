#!/usr/bin/env python3
"""
KB2-E2E-CHECK — mất dữ liệu đo ở ĐẦU CUỐI (trong DB), không ở phía gateway.

Vì sao cần: chỉ số "Data Loss" của kb2_offline_recovery.sh tính bằng
flush_total − mqtt_published_total của gateway, tức chỉ chứng minh batch tới
được BROKER. Đến 2026-11-07, Spout_aggregated không đăng ký lại topic sau khi
cloud-mqtt khởi động lại, nên mọi dữ liệu sau một lần KB2 không vào DB — phép
đo phía gateway không thấy. Công cụ này đếm thẳng trong fog_device_data.

Cách đo: publisher ghi timestamp = thời điểm gửi, nên mỗi phút đồng hồ có một
sliceIndex (sliceGap = 1) trong DB. Với mỗi phút trong [OFF − 5', ON + 5'],
đếm số (nhà, hộ, thiết bị) có dòng. Phút sinh ra TRONG lúc mất WAN chỉ có mặt
nếu batch đã xếp hàng ở gateway được xả và cloud ghi được. So với trung vị các
phút trước sự cố; phút nào thấp hơn đáng kể là lỗ hổng dữ liệu.

Hai phút ở biên (phút đầu khởi động publisher, phút cuối chưa flush) bị loại.

Chạy: python3 tools/kb2_e2e_check.py --off <epoch> --on <epoch> [--out dir]
"""
import argparse
import json
import os
import statistics as st
import subprocess
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def sql(query, cloud_ip, key):
    pw = [l.split("=", 1)[1].strip() for l in open(os.path.join(ROOT, ".env.cloud"))
          if l.startswith("MYSQL_ROOT_PASSWORD=")][0]
    out = subprocess.run(
        ["ssh", "-i", key, "-o", "StrictHostKeyChecking=no", "-o", "LogLevel=ERROR",
         f"ec2-user@{cloud_ip}",
         f"docker exec cloud-mysql mysql -uroot -p'{pw}' iotdata_fog -N -B -e \"{query}\""],
        capture_output=True, text=True, check=True).stdout
    return [l.split("\t") for l in out.strip().splitlines() if l and "Using a password" not in l]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--off", type=int, required=True)
    ap.add_argument("--on", type=int, required=True)
    ap.add_argument("--cloud-ip", default="52.77.149.208")
    ap.add_argument("--key", default=os.path.expanduser("~/.ssh/storm.pem"))
    ap.add_argument("--out", default=os.path.join(ROOT, "results/remeasure/kb2_e2e"))
    a = ap.parse_args()

    lo, hi = a.off - 300, a.on + 300
    days = sorted({datetime.fromtimestamp(t, timezone.utc).strftime("%Y-%m-%d") for t in (lo, hi)})
    cond = " OR ".join(f"(year='{d[:4]}' AND month='{d[5:7]}' AND day='{d[8:]}')" for d in days)
    rows = sql("SELECT year, month, day, sliceIndex, COUNT(*) FROM fog_device_data "
               f"WHERE sliceGap=1 AND count>0 AND ({cond}) GROUP BY year, month, day, sliceIndex",
               a.cloud_ip, a.key)
    per_min = {}
    for y, m, d, idx, n in rows:
        t = int(datetime(int(y), int(m), int(d), tzinfo=timezone.utc).timestamp()) + int(idx) * 60
        if lo <= t < hi:
            per_min[t] = int(n)
    mins = sorted(per_min)[1:-1]                    # bỏ hai phút biên
    before = [per_min[t] for t in mins if t + 60 <= a.off]
    ref = st.median(before) if before else 0
    table = []
    for t in mins:
        phase = "trước" if t + 60 <= a.off else ("TRONG sự cố" if t < a.on else "sau")
        table.append({"minute_utc": datetime.fromtimestamp(t, timezone.utc).strftime("%H:%M"),
                      "phase": phase, "device_rows": per_min[t],
                      "ratio_to_baseline": round(per_min[t] / ref, 3) if ref else None})
    during = [r for r in table if r["phase"] == "TRONG sự cố"]
    holes = [r for r in table if r["ratio_to_baseline"] is not None and r["ratio_to_baseline"] < 0.9]
    # Phút VẮNG HẲN trong DB cũng là lỗ hổng — quét đủ cửa sổ cần có dữ liệu,
    # không chỉ khoảng giữa phút đầu và phút cuối có mặt: bản đầu làm vậy nên bỏ
    # sót đúng trường hợp tệ nhất (mọi phút sau sự cố đều vắng).
    first = (lo // 60 + 1) * 60
    expected = range(first + 60, (hi // 60) * 60 - 60, 60)
    missing = [datetime.fromtimestamp(t, timezone.utc).strftime("%H:%M")
               for t in expected if t not in per_min]
    missing_during = [m for t, m in zip(expected, [datetime.fromtimestamp(t, timezone.utc).strftime("%H:%M") for t in expected])
                      if t not in per_min and a.off <= t + 60 and t < a.on]
    res = {"off": a.off, "on": a.on, "baseline_median_rows_per_min": ref,
           "minutes_checked": len(table), "minutes_during_outage": len(during),
           "minutes_below_90pct": len(holes), "minutes_missing": missing,
           "minutes_missing_during_outage": missing_during, "table": table}
    os.makedirs(a.out, exist_ok=True)
    path = os.path.join(a.out, f"kb2_e2e_{a.off}.json")
    json.dump(res, open(path, "w"), ensure_ascii=False, indent=1)

    print(f"Nền trước sự cố: {ref} dòng thiết bị/phút\n")
    print(f"{'phút UTC':9} {'giai đoạn':12} {'dòng':>6} {'so với nền':>11}")
    for r in table:
        print(f"{r['minute_utc']:9} {r['phase']:12} {r['device_rows']:>6} {r['ratio_to_baseline']!s:>11}")
    print(f"\nPhút trong sự cố có mặt trong DB: {len(during)} | phút < 90% nền: {len(holes)}")
    print(f"Phút VẮNG HẲN: {len(missing)} ({', '.join(missing) or 'không'}) — "
          f"trong đó thuộc lúc mất WAN: {len(missing_during)}")
    print(f"→ {path}")


if __name__ == "__main__":
    main()
