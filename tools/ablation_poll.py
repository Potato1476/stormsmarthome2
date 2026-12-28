#!/usr/bin/env python3
"""
Đo ĐỘ TRỄ HOÀN TẤT của lát 1 phút, đối xứng cho Monolithic và Fog.

Vì sao không dùng "lần ghi cuối": gateway Fog gửi lại TOÀN BỘ lát còn giữ (3 h) ở
mỗi lần flush, nên updatedAt của một lát cũ cứ tăng mãi dù giá trị không đổi.
Thước đo đối xứng là: thời điểm tổng count của lát (mọi thiết bị) đạt GIÁ TRỊ CUỐI.

Cách đo: chạy song song với ablation_measure.py. Cứ 5 s chụp một lần
  SELECT slice_index, SUM(count) ... WHERE slice_gap=1 AND slice_index IN [i0, i1]
ngay trên EC2 (vòng lặp shell trong một phiên ssh), đến khi mọi lát đứng yên
120 s sau khi publisher dừng (tối đa --max-wait). Với mỗi lát:
  hoàn tất = lần chụp ĐẦU TIÊN mà SUM(count) bằng giá trị cuối
  độ trễ   = hoàn tất − slice_end   (sai số ±5 s do chu kỳ chụp)
Lát được chọn: slice_end ∈ [t_start+60, t_start+dur] (bỏ lát đầu/cuối bị cắt).

  python3 tools/ablation_poll.py --config fog --run 1 --t-start <epoch> &
"""
import argparse, json, os, subprocess, sys, time

EC2 = os.environ.get("EC2", "13.55.158.135")
KEY = os.path.expanduser(os.environ.get("KEY", "~/.ssh/storm.pem"))
OUT = os.path.join(os.path.dirname(__file__), "..", "results", "remeasure", "ablation")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--run", type=int, required=True)
    ap.add_argument("--t-start", type=float, required=True, help="epoch lúc publisher bắt đầu")
    ap.add_argument("--dur", type=int, default=360)
    ap.add_argument("--period", type=int, default=5)
    ap.add_argument("--stable", type=int, default=120)
    ap.add_argument("--max-wait", type=int, default=2400)
    a = ap.parse_args()

    t_end = a.t_start + a.dur
    day0 = int(a.t_start // 86400) * 86400
    i0 = int((a.t_start + 60 - day0) // 60) - 1      # lát có end >= t_start+60
    i1 = int((t_end - day0) // 60) - 1               # lát có end <= t_end
    if a.config.startswith("mono"):
        sql = (f"SELECT slice_index, SUM(count) FROM iotdata.device_data WHERE slice_gap=1 "
               f"AND slice_index BETWEEN {i0} AND {i1} GROUP BY slice_index")
    else:
        sql = (f"SELECT sliceIndex, SUM(count) FROM iotdata_fog.fog_device_data WHERE sliceGap=1 "
               f"AND sliceIndex BETWEEN {i0} AND {i1} GROUP BY sliceIndex")
    loop = (f"while true; do echo T $(date +%s.%N); docker exec cloud-mysql mysql -uuser1 -pUet123 "
            f"-N -e \"{sql}\" 2>/dev/null; sleep {a.period}; done")
    p = subprocess.Popen(["ssh", "-i", KEY, "-o", "LogLevel=ERROR", "-o", "ServerAliveInterval=15",
                          f"ec2-user@{EC2}", loop], stdout=subprocess.PIPE, text=True)

    snaps = []            # [(t, {idx: sum})]
    cur = None
    last_sig, last_change = None, time.time()
    for line in p.stdout:
        parts = line.split()
        if not parts:
            continue
        if parts[0] == "T":
            if cur is not None:
                snaps.append(cur)
                sig = tuple(sorted(cur[1].items()))
                if sig != last_sig:
                    last_sig, last_change = sig, cur[0]
                now = cur[0]
                done = (now > t_end + 150 and now - last_change >= a.stable
                        and len(cur[1]) == i1 - i0 + 1)
                if done or now - t_end > a.max_wait:
                    break
            cur = (float(parts[1]), {})
        elif len(parts) == 2:
            cur[1][int(parts[0])] = float(parts[1])
    p.kill()

    final = snaps[-1][1]
    lat = []
    for idx, v in sorted(final.items()):
        slice_end = day0 + (idx + 1) * 60
        t_done = next(t for t, s in snaps if s.get(idx) == v)
        lat.append(t_done - slice_end)
    lat.sort()
    n = len(lat)
    pct = lambda q: round(lat[min(n - 1, int(q * n))], 1)
    res = {"config": a.config, "run": a.run, "metric": "completion", "slices": n,
           "slice_range": [i0, i1], "msg_per_s": round(sum(final.values()) / (n * 60), 1),
           "lat_p50_s": pct(0.5), "lat_max_s": round(lat[-1], 1),
           "lat_mean_s": round(sum(lat) / n, 1), "lat_all_s": [round(x, 1) for x in lat],
           "stable_after_end_s": round(last_change - t_end, 1),
           "timed_out": snaps[-1][0] - t_end > a.max_wait}
    print(json.dumps(res))
    with open(os.path.join(OUT, "completion.jsonl"), "a") as f:
        f.write(json.dumps(res) + "\n")


if __name__ == "__main__":
    sys.exit(main())
