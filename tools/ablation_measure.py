#!/usr/bin/env python3
"""
ABLATION — tách riêng đóng góp của (1) tái cấu trúc 32 bolt -> cộng dồn,
(2) vị trí đặt xử lý (gateway hay đám mây), (3) nén GZIP.

Ba cấu hình chạy trên CÙNG một EC2 (m7i-flex.large, 2 vCPU / 8 GB), cùng cụm
Storm 2.1.0, cùng MySQL, cùng tải 40 nhà × SPEED=10 (dữ liệu DEBS):

  A  mono   : topology gốc 32 bolt (commit 5c5ddaa^), dữ liệu thô -> EC2
  B  cloudacc: CÙNG mã gateway (Bolt_ingest cộng dồn) nhưng chạy TRÊN EC2,
               dữ liệu thô -> EC2 (cộng dồn tại đám mây)
  C  fog    : gateway chạy tại biên (máy local), chỉ lô GZIP -> EC2

  A vs B : cùng vị trí (đám mây), khác cách xử lý   -> tác động của tái cấu trúc
  B vs C : cùng cách xử lý, khác vị trí              -> tác động của phân bố
  C      : json_bytes vs gzip_bytes                   -> tác động của GZIP

Mỗi lượt: phát dữ liệu DUR giây; bỏ SKIP giây đầu; lấy hai ảnh chụp cách nhau
WIN giây trong giai đoạn ổn định và tính hiệu (delta):
  - CPU toàn máy EC2 (/proc/stat) và lưu lượng vào card mạng (rx bytes)
  - Storm: tuple lỗi (topology_stats_failed, all-time) và spout emitted
  - Gateway (B, C): tuple đã xử lý, byte JSON trước nén và byte sau GZIP
  - docker stats của EC2 ở giữa giai đoạn (CPU từng container)

Dùng:
  python3 tools/ablation_measure.py --config mono --run 1
"""
import argparse, json, os, re, subprocess, sys, time, urllib.request

EC2 = os.environ.get("EC2", "13.55.158.135")
KEY = os.path.expanduser(os.environ.get("KEY", "~/.ssh/storm.pem"))
IFACE = os.environ.get("IFACE", "enp39s0")
PUB_DIR = os.path.expanduser(os.environ.get("PUB_DIR", "~/iot-data-publisher"))
OUT = os.environ.get("OUT", "results/remeasure/ablation")


# CPU tích luỹ của từng container (cgroup v2, micro-giây) -> CPU trung bình đúng
# trên cả cửa sổ đo, thay cho một ảnh chụp docker stats.
CG = ("docker ps --no-trunc --format '{{.ID}} {{.Names}}' | while read id n; do "
      "f=/sys/fs/cgroup/system.slice/docker-$id.scope/cpu.stat; "
      "[ -f $f ] && echo \"CG $n $(awk '/^usage_usec/{print $2}' $f)\"; done; ")


def ssh(cmd, timeout=60):
    r = subprocess.run(["ssh", "-i", KEY, "-o", "LogLevel=ERROR", "-o", "ConnectTimeout=15",
                        f"ec2-user@{EC2}", cmd], capture_output=True, text=True, timeout=timeout)
    return r.stdout


def prom_text(url):
    try:
        return urllib.request.urlopen(url, timeout=10).read().decode()
    except Exception:
        return ""


def psum(text, name, filt=None):
    tot = 0.0
    for line in text.splitlines():
        if not line.startswith(name + "{") and not line.startswith(name + " "):
            continue
        if filt and filt not in line:
            continue
        try:
            tot += float(line.rsplit(" ", 1)[1])
        except ValueError:
            pass
    return tot


def snapshot(cfg):
    s = {"t": time.time()}
    raw = ssh(f"head -1 /proc/stat; cat /sys/class/net/{IFACE}/statistics/rx_bytes "
              f"/sys/class/net/{IFACE}/statistics/tx_bytes; " + CG
              + ("curl -s localhost:9091/metrics | grep -E '^fog_gateway_(tuples_processed_total|payload_(json|gzip)_bytes_total)'"
                 if cfg == "cloudacc" else "true"))
    lines = [l for l in raw.splitlines() if not l.startswith("CG ")]
    s["cg"] = {l.split()[1]: int(l.split()[2]) for l in raw.splitlines() if l.startswith("CG ")}
    cpu = [int(x) for x in lines[0].split()[1:]]
    s["cpu_total"] = sum(cpu[:8]); s["cpu_idle"] = cpu[3] + cpu[4]
    s["rx"] = int(lines[1]); s["tx"] = int(lines[2])
    ex = prom_text(f"http://{EC2}:8000/metrics")
    s["failed"] = psum(ex, "topology_stats_failed", 'window=":all-time"')
    s["spout_data"] = psum(ex, "spouts_emitted", "spout-data")
    s["spout_agg"] = psum(ex, "spouts_emitted", "spout-aggregated")
    gw = "\n".join(lines[3:]) if cfg == "cloudacc" else (
        prom_text("http://localhost:9091/metrics") if cfg == "fog" else "")
    s["gw_tuples"] = psum(gw, "fog_gateway_tuples_processed_total")
    s["gw_json"] = psum(gw, "fog_gateway_payload_json_bytes_total")
    s["gw_gzip"] = psum(gw, "fog_gateway_payload_gzip_bytes_total")
    return s


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True, choices=["mono", "mono_nodebug", "mono_fair", "cloudacc", "fog"])
    ap.add_argument("--run", type=int, required=True)
    ap.add_argument("--dur", type=int, default=360)
    ap.add_argument("--skip", type=int, default=90)
    ap.add_argument("--win", type=int, default=240)
    a = ap.parse_args()
    os.makedirs(OUT, exist_ok=True)
    broker = "localhost" if a.config == "fog" else EC2
    env = dict(os.environ, BROKER_HOST=broker, SPEED="10", DURATION=str(a.dur))
    t_pub = time.time()
    pub = subprocess.Popen(["./send_all.sh"], cwd=PUB_DIR, env=env,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    print(f"[{a.config} run{a.run}] publisher -> {broker} (40 nhà × 10), chờ {a.skip}s ổn định", flush=True)
    time.sleep(a.skip)
    s0 = snapshot(a.config)
    time.sleep(a.win / 2)
    dstats = ssh("docker stats --no-stream --format '{{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}'")
    while time.time() < s0["t"] + a.win:
        time.sleep(1)
    s1 = snapshot(a.config)
    dt = s1["t"] - s0["t"]
    cpu_util = 100.0 * (1 - (s1["cpu_idle"] - s0["cpu_idle"]) / max(1, s1["cpu_total"] - s0["cpu_total"]))
    res = {
        "config": a.config, "run": a.run, "dur": a.dur, "t_pub_start": t_pub, "t0": s0["t"], "t1": s1["t"], "dt_s": round(dt, 1),
        "ec2_cpu_pct": round(cpu_util, 2),
        "wan_rx_kB_per_min": round((s1["rx"] - s0["rx"]) / 1024 / dt * 60, 1),
        "wan_tx_kB_per_min": round((s1["tx"] - s0["tx"]) / 1024 / dt * 60, 1),
        "storm_failed_per_s": round((s1["failed"] - s0["failed"]) / dt, 2),
        "spout_data_per_s": round((s1["spout_data"] - s0["spout_data"]) / dt, 2),
        "spout_agg_per_s": round((s1["spout_agg"] - s0["spout_agg"]) / dt, 3),
        "gw_tuples_per_s": round((s1["gw_tuples"] - s0["gw_tuples"]) / dt, 2),
        "gw_json_kB_per_min": round((s1["gw_json"] - s0["gw_json"]) / 1024 / dt * 60, 1),
        "gw_gzip_kB_per_min": round((s1["gw_gzip"] - s0["gw_gzip"]) / 1024 / dt * 60, 1),
        "cpu_by_container_pct": {k: round((s1["cg"][k] - s0["cg"].get(k, 0)) / 1e6 / dt * 100, 1)
                                 for k in s1["cg"] if k in s0["cg"]},
        "docker_stats_mid": dstats.strip().splitlines(),
    }
    print(json.dumps({k: v for k, v in res.items() if k != "docker_stats_mid"}, ensure_ascii=False), flush=True)
    with open(f"{OUT}/runs.jsonl", "a") as f:
        f.write(json.dumps(res, ensure_ascii=False) + "\n")
    pub.wait()
    print(f"[{a.config} run{a.run}] publisher xong", flush=True)


if __name__ == "__main__":
    main()
