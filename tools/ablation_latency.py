#!/usr/bin/env python3
"""
Độ trễ và thông lượng ĐỐI XỨNG cho thí nghiệm ablation, tính trên TOÀN lượt chạy
(đọc runs.jsonl của ablation_measure.py).

Cả Monolithic (Bolt_split) và gateway Fog (Bolt_ingest) tính chỉ số cửa sổ giống
nhau: sliceIndex = (epoch_ms mod 86 400 000) / (gap × 60 000), theo UTC, nên
    slice_end = UTC 00:00 của (year, month, day) + (sliceIndex + 1) × 60 s.

Script chờ tới khi DB NGỪNG thay đổi (hệ đã xả hết phần tồn đọng, hoặc hết thời
gian chờ), rồi lấy mọi cửa sổ 1 phút nằm trọn trong thời gian phát dữ liệu:
  - processed_msg_per_s : tổng count (số bản tin) / số giây của các cửa sổ đó
  - lat_*               : lần ghi cuối − slice_end (mốc ghi cuối, như đồ án)
  - drain_s             : lần ghi cuối cùng − lúc publisher dừng
    mono : iotdata.device_data      (reg_date, count, slice_gap/slice_index)
    fog  : iotdata_fog.fog_device_data (updatedAt, count, sliceGap/sliceIndex)

Dùng:  python3 tools/ablation_latency.py --config mono --run 1 [--max-wait 2400]
"""
import argparse, json, os, statistics, subprocess, time

EC2 = os.environ.get("EC2", "13.55.158.135")
KEY = os.path.expanduser(os.environ.get("KEY", "~/.ssh/storm.pem"))
OUT = os.environ.get("OUT", "results/remeasure/ablation")


def ssh(cmd):
    return subprocess.run(["ssh", "-i", KEY, "-o", "LogLevel=ERROR", f"ec2-user@{EC2}", cmd],
                          capture_output=True, text=True, timeout=180).stdout


def query(sql):
    return ssh("docker exec cloud-mysql mysql -uuser1 -pUet123 -N -B -e \"SET time_zone='+00:00'; "
               + sql.replace('"', '\\"') + "\" 2>/dev/null")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--run", type=int, required=True)
    ap.add_argument("--max-wait", type=int, default=2400)
    ap.add_argument("--stable", type=int, default=120)
    a = ap.parse_args()
    run = [r for r in (json.loads(l) for l in open(f"{OUT}/runs.jsonl"))
           if r["config"] == a.config and r["run"] == a.run][-1]
    ts, dur = run["t_pub_start"], run.get("dur", 360)
    t_end = ts + dur
    lo, hi = int(ts) + 60, int(t_end)
    end_expr = "(UNIX_TIMESTAMP(CONCAT({y},'-',{m},'-',{d},' 00:00:00')) + ({i}+1)*60)"
    if a.config.startswith("mono"):
        se = end_expr.format(y="year", m="month", d="day", i="slice_index")
        wr, tbl, gap = "UNIX_TIMESTAMP(reg_date)", "iotdata.device_data", "slice_gap"
    else:
        se = end_expr.format(y="year", m="month", d="day", i="sliceIndex")
        wr, tbl, gap = "updatedAt/1000", "iotdata_fog.fog_device_data", "sliceGap"
    where = f"{gap}=1 AND {se} BETWEEN {lo} AND {hi}"

    # chờ DB ổn định: tổng count và lần ghi cuối không đổi trong --stable giây
    last, since = None, time.time()
    while True:
        sig = query(f"SELECT COUNT(*), SUM(count), MAX({wr}) FROM {tbl} WHERE {where};").strip()
        now = time.time()
        if sig != last:
            last, since = sig, now
        elif now - since >= a.stable and now > t_end + 150:
            break
        if now - t_end > a.max_wait:
            print("[latency] hết thời gian chờ, hệ vẫn đang ghi"); break
        time.sleep(20)

    rows = [l.split() for l in query(f"SELECT {wr} - {se}, count, {se}, {wr} FROM {tbl} WHERE {where};")
            .strip().splitlines() if l.strip()]
    if not rows:
        print("không có dòng nào"); return
    lat = sorted(float(r[0]) for r in rows)
    mins = len({r[2] for r in rows})
    q = lambda p: lat[min(len(lat) - 1, int(p * len(lat)))]
    res = {"config": a.config, "run": a.run, "rows": len(rows), "minutes": mins,
           "processed_msg_per_s": round(sum(float(r[1]) for r in rows) / (mins * 60), 1),
           "lat_p50_s": round(q(0.5), 1), "lat_p95_s": round(q(0.95), 1),
           "lat_max_s": round(lat[-1], 1), "lat_mean_s": round(statistics.mean(lat), 1),
           "drain_s": round(max(float(r[3]) for r in rows) - t_end, 1)}
    print(json.dumps(res, ensure_ascii=False))
    with open(f"{OUT}/latency.jsonl", "a") as f:
        f.write(json.dumps(res, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
