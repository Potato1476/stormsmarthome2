#!/usr/bin/env python3
"""
Bước ② — Bản tin thô bị drop tại gateway, chỉ (count, sum) đi qua WAN (CT 1, 2, 3).

  1. Phát 10 bản tin thô (1 bản/giây) của một thiết bị thử: nhà 2, plug ngẫu nhiên
     100–199 mỗi lần chạy (chạy lại không bị cộng dồn lát cũ) → gw-01. Chỉ 10 bản để
     kênh SILENCE (cần ≥ 11 mẫu) không báo "device silent" lên Slack sau demo.
  2. Bắt lô gateway gửi lên cloud (topic fog/agg/gw-01, GZIP) ngay trên đường WAN;
     nếu cloud không với tới được thì đọc lô từ hàng đợi lưu tạm queue.jsonl.
  3. Giải nén, chỉ ra: thiết bị thử chỉ còn 1 bản ghi/lát thời gian với count = số
     bản tin, avg = sum/count khớp trung bình bản tin thô, và không giá trị thô nào
     có mặt trong lô.
  4. So số byte: bản tin thô của 5 nhà thuộc gw-01 trong một chu kỳ 60 s (cái mà
     Monolithic phải gửi qua WAN) với các lô GZIP gw-01 thực gửi trong chu kỳ đó.
"""
import gzip
import json
import os
import random
import re
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
BROKER = "local-mqtt"
GW, GW_HOUSES = "gw-01", set(range(0, 5))
HOUSE, HH, PLUG = 2, 0, random.randint(100, 199)
N_READINGS = 10
TIMEOUT_S = 180

B, G, Y, C, R, N = "\033[1m", "\033[32m", "\033[33m", "\033[36m", "\033[31m", "\033[0m"


def cloud_ip():
    for line in open(os.path.join(ROOT, ".env.gateway")):
        if line.startswith("CLOUD_PUBLIC_IP="):
            return line.split("=", 1)[1].strip()
    return ""


def vn(x, d=1):
    return f"{x:,.{d}f}".replace(",", "_").replace(".", ",").replace("_", ".")


def reader(cmd, sink, parse):
    p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
    sink["proc"] = p
    for line in p.stdout:
        item = parse(line.rstrip("\n"))
        if item is not None:
            sink["items"].append(item)


def parse_raw(line):
    try:
        t, payload = line.split(" ", 1)
        f = payload.split(",")
        return float(t), int(f[6]), len(payload.encode())
    except (ValueError, IndexError):
        return None


def parse_batch(line):
    try:
        t, hexpayload = line.split(" ", 1)
        blob = bytes.fromhex(hexpayload)
        return float(t), len(blob), json.loads(gzip.decompress(blob))
    except Exception:
        return None


def flushes(batches):
    """Gom lô thành các lần flush (6 lô/cửa sổ đến cách nhau < 5 s)."""
    groups = []
    for t, size, obj in sorted(batches, key=lambda b: b[0]):
        if groups and t - groups[-1]["t"] < 5:
            groups[-1]["items"].append((size, obj))
        else:
            groups.append({"t": t, "items": [(size, obj)]})
    return groups


def queue_batches(start_lines):
    out = subprocess.run(["docker", "exec", GW, "sh", "-c",
                          f"tail -n +{start_lines + 1} /var/fog-queue/{GW}/queue.jsonl"],
                         capture_output=True, text=True).stdout
    items = []
    for line in out.splitlines():
        try:
            obj = json.loads(line)
            items.append((obj["flushTimestamp"] / 1000, len(gzip.compress(line.encode())), obj))
        except Exception:
            pass
    return items


def main():
    ip = cloud_ip()
    online = subprocess.run(["nc", "-z", "-w", "4", ip, "1883"], capture_output=True).returncode == 0
    q0 = int(subprocess.run(["docker", "exec", GW, "sh", "-c",
                             f"cat /var/fog-queue/{GW}/queue.jsonl 2>/dev/null | wc -l"],
                            capture_output=True, text=True).stdout.strip() or 0)

    print(f"\n{B}{C}━━━ ② BẢN TIN THÔ BỊ DROP TẠI GATEWAY — CHỈ (count, sum) ĐI QUA WAN ━━━{N}")
    src = f"topic fog/agg/{GW} trên broker cloud {ip}" if online else f"hàng đợi lưu tạm queue.jsonl của {GW} (cloud không với tới được)"
    print(f"{C}▸{N} Nguồn lô để soi: {src}")

    raw = {"items": []}
    bat = {"items": []}
    threading.Thread(target=reader, daemon=True, args=(
        ["docker", "exec", BROKER, "mosquitto_sub", "-h", "localhost", "-t", "iot-data", "-F", "%U %p"],
        raw, parse_raw)).start()
    if online:
        threading.Thread(target=reader, daemon=True, args=(
            ["docker", "exec", BROKER, "mosquitto_sub", "-h", ip, "-t", f"fog/agg/{GW}", "-q", "1", "-F", "%U %x"],
            bat, parse_batch)).start()
    time.sleep(1.5)

    pub = subprocess.Popen(["docker", "exec", "-i", BROKER, "mosquitto_pub", "-h", "localhost",
                            "-t", "iot-data", "-q", "1", "-l"], stdin=subprocess.PIPE, text=True)
    sent = []
    print(f"{C}▸{N} Phát {N_READINGS} bản tin thô của thiết bị thử (nhà {HOUSE}, plug {PLUG}) vào {GW}, 1 bản/giây:")
    t0 = time.time()
    for i in range(N_READINGS):
        now = time.time()
        v = round(random.uniform(820, 880), 1)
        pub.stdin.write(f"_,{int(now)},{v},1,{PLUG},{HH},{HOUSE}\n")
        pub.stdin.flush()
        sent.append((int(now), v))
        print(f"\r   {i + 1:2d}/{N_READINGS}  {vn(v)} W", end="", flush=True)
        time.sleep(max(0.0, t0 + i + 1 - time.time()))
    pub.stdin.close()
    print()
    sent_at = time.time()

    def device_records(obj):
        return [r for r in obj.get("deviceRecords", [])
                if r["houseId"] == HOUSE and r["plugId"] == PLUG and r["householdId"] == HH]

    print(f"{C}▸{N} Chờ lần flush kế tiếp của {GW} (chu kỳ 60 s)...", flush=True)
    deadline, target = time.time() + TIMEOUT_S, None
    while time.time() < deadline:
        items = bat["items"] if online else queue_batches(q0)
        for g in reversed(flushes(items)):
            if g["t"] < sent_at:
                break
            w1 = [r for s, o in g["items"] if o["windowSizeMin"] == 1 for r in device_records(o)]
            if sum(r["count"] for r in w1) >= N_READINGS:
                target = g
                break
        if target:
            break
        time.sleep(2)
    if not target:
        print(f"{R}✘{N} Không bắt được lô chứa đủ {N_READINGS} bản tin trong {TIMEOUT_S} s.")
        sys.exit(1)

    def all_groups():
        return flushes(bat["items"] if online else queue_batches(q0))
    # Lô 1 phút tới trước; đợi các lô còn lại của cùng lần flush rồi đọc lại nhóm
    time.sleep(4)
    target = next((g for g in all_groups() if abs(g["t"] - target["t"]) < 1), target)
    sizes = sum(s for s, _ in target["items"])
    unzipped = sum(len(json.dumps(o)) for _, o in target["items"])
    nrec = sum(len(o["deviceRecords"]) for _, o in target["items"])
    ndev = len({(r["houseId"], r["householdId"], r["plugId"]) for _, o in target["items"] for r in o["deviceRecords"]})
    print(f"\n{G}✔{N} Bắt được lần flush lúc {datetime.fromtimestamp(target['t']):%H:%M:%S}: "
          f"{len(target['items'])} lô (1 lô/cửa sổ), {nrec} bản ghi của {ndev} thiết bị, "
          f"GZIP {vn(sizes / 1024)} kB (giải nén {vn(unzipped / 1024)} kB)")

    # (a) Thiết bị thử trong lô: mỗi cửa sổ, mỗi lát thời gian chỉ còn 1 bản ghi (count, sum)
    print(f"\n{B}Thiết bị thử trong lô gửi lên cloud{N} (so với {N_READINGS} bản tin thô đã phát):")
    print(f"   {'Cửa sổ':<8}{'Lát':>6}{'count':>8}{'sum (W)':>14}{'avg = sum/count':>18}{'TB bản tin thô':>17}  Khớp")
    all_ok = True
    for size, obj in sorted(target["items"], key=lambda x: x[1]["windowSizeMin"]):
        w = obj["windowSizeMin"]
        for r in sorted(device_records(obj), key=lambda r: r["sliceIndex"]):
            vals = [v for ts, v in sent if ((ts * 1000) % 86400000) // (w * 60000) == r["sliceIndex"]]
            exp = sum(vals) / len(vals) if vals else float("nan")
            avg = r["sum"] / r["count"]
            ok = len(vals) == r["count"] and abs(avg - exp) < 0.01
            all_ok &= ok
            print(f"   {str(w) + ' phút':<8}{r['sliceIndex']:>6}{int(r['count']):>8}{vn(r['sum']):>14}"
                  f"{vn(avg, 2):>18}{vn(exp, 2):>17}  {'✔' if ok else '✘'}")

    # (b) Bản tin thô không còn tồn tại riêng: mỗi lát thời gian chỉ 1 bản ghi (count, sum)
    w1 = [r for _, o in target["items"] if o["windowSizeMin"] == 1 for r in device_records(o)]
    slices = {((ts * 1000) % 86400000) // 60000 for ts, _ in sent}
    present = len(w1) != len(slices)
    print(f"\n{G if not present else R}{'✔' if not present else '✘'}{N} {N_READINGS} bản tin thô → "
          f"{len(w1)} bản ghi (count, sum) ở cửa sổ 1 phút ({len(slices)} lát thời gian). "
          f"Bản tin thô đã bị drop tại gateway sau khi cộng vào bộ tích lũy.")

    # (c) Byte qua WAN trong cùng một chu kỳ flush: cần 2 lần flush liên tiếp
    groups = all_groups()
    idx = next(i for i, g in enumerate(groups) if abs(g["t"] - target["t"]) < 1)
    pair = (groups[idx - 1], groups[idx]) if idx > 0 else None
    if not pair:
        print(f"\n{C}▸{N} Chờ thêm 1 chu kỳ flush để so byte qua WAN...", flush=True)
        end = time.time() + 90
        while time.time() < end and not pair:
            time.sleep(2)
            groups = all_groups()
            later = [g for g in groups if g["t"] > target["t"] + 5]
            if later:
                time.sleep(2)
                groups = all_groups()
                later = [g for g in groups if g["t"] > target["t"] + 5]
                pair = (target, later[0])
    for st in (raw, bat):
        if st.get("proc"):
            st["proc"].terminate()
    if pair:
        lo, hi = pair[0]["t"], pair[1]["t"]
        sizes = sum(sz for sz, _ in pair[1]["items"])
        nb = len(pair[1]["items"])
        raw_b = sum(sz for t, h, sz in raw["items"] if lo < t <= hi and h in GW_HOUSES)
        raw_n = sum(1 for t, h, sz in raw["items"] if lo < t <= hi and h in GW_HOUSES)
        print(f"\n{B}Byte qua WAN trong 1 chu kỳ flush ({vn(hi - lo, 0)} s) của {GW} (5 nhà):{N}")
        print(f"   Monolithic — gửi nguyên {vn(raw_n, 0)} bản tin thô : {vn(raw_b / 1024)} kB")
        print(f"   Fog        — gửi {nb} lô GZIP (count, sum)  : {vn(sizes / 1024)} kB")
        if sizes:
            print(f"   {G}→ giảm {vn(raw_b / sizes)} lần{N} (đồ án đo trên cả 8 gateway: ≈ 5 lần, 1.949 → 390,8 kB/phút)")
    else:
        print(f"\n{Y}!{N} Không bắt được 2 lần flush liên tiếp để so byte.")

    print(f"\n{G if all_ok and not present else R}{B}Kết luận: "
          f"{'ĐẠT' if all_ok and not present else 'CHƯA ĐẠT'}{N} — {N_READINGS} bản tin thô vào, "
          f"chỉ (count, sum) theo lát thời gian đi lên cloud.")
    out = os.path.join(ROOT, "results", "demo", f"edge_drop_{datetime.now():%Y%m%d_%H%M%S}.json")
    json.dump({"sent": sent, "flush": [o for _, o in target["items"]]}, open(out, "w"))
    print(f"   Lô đã giải nén lưu tại {os.path.relpath(out, ROOT)}")
    sys.exit(0 if all_ok and not present else 1)


if __name__ == "__main__":
    main()
