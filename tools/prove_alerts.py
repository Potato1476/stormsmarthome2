#!/usr/bin/env python3
"""
DEMO CẢNH BÁO TẠI GATEWAY — 3 tình huống sát thực tế, đo từng chặng, xuất báo cáo.

Ba thiết bị thử phát song song, 1 bản đo/giây (nhịp gần với ổ cắm DEBS):

  A. QUÁ TẢI NGUY HIỂM (nhà 1, plug 91) — bình nóng lạnh chạy ~1500 W rồi vọt
     lên 4000 W, giữ 10 s: vượt trần ổ cắm 16 A (3500 W).
     Kỳ vọng: 1 cảnh báo CRITICAL tới Slack; các bản đo quá tải sau đó bị nén
     bởi cooldown (không spam).
  B. THIẾT BỊ LỚN CHẠY BÌNH THƯỜNG (nhà 0, plug 90) — giữ ổn định ~2800 W như
     plug 0:0:11 của DEBS. Kỳ vọng: KHÔNG có cảnh báo nào (kiểm tra âm).
  C. LỆCH THÓI QUEN (nhà 3, plug 92) — tủ lạnh ~120 W bỗng vọt 720 W (máy nén
     kẹt). Chưa vượt trần nhưng lệch mạnh so với chính nó. Kỳ vọng: cảnh báo
     WARNING do bộ EWMA z-score phát hiện, tới Slack.

Với mỗi cảnh báo, công cụ kiểm từng chặng:
  phát hiện (log ALERT) → bus cục bộ fog-alerts/<nhà> → Slack xác nhận HTTP 2xx
  (dòng [SlackNotifier] DELIVERED), cùng metric trước/sau.

Dùng (local-mqtt + gateway đang chạy, ALERT_HARD_CEILING_W=3500 trong .env.gateway):
  python3 tools/prove_alerts.py
Kết quả: results/alert_proof/<thời điểm>/report.md + log thô.

Sau khi demo, các plug thử ngừng phát nên ~2 phút sau gateway sẽ gửi cảnh báo
"device silent" cho chúng — đó là kênh phát hiện thiết bị im lặng, hoạt động đúng.
"""
import json
import os
import random
import re
import subprocess
import sys
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BROKER = "local-mqtt"
BASELINE_S = 25          # > ALERT_WARMUP (20 mẫu) để bộ z-score có nền
EVENT_S = 10             # thời gian giữ quá tải ở kịch bản A
TIMEOUT_S = 25           # chờ Slack xác nhận sau khi phát xong


def env_value(path, key, default):
    try:
        for line in open(os.path.join(ROOT, path)):
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return default


CEILING_W = float(env_value(".env.gateway", "ALERT_HARD_CEILING_W", "2500"))

SCENARIOS = [
    {"id": "A", "name": "Quá tải nguy hiểm", "house": 1, "plug": 91,
     "story": "Bình nóng lạnh ~1500 W vọt lên 4000 W, giữ 10 s (vượt trần ổ 16 A)",
     "expect": "CRITICAL", "base": 1500, "noise": 60},
    {"id": "B", "name": "Thiết bị lớn chạy bình thường", "house": 2, "plug": 90,
     "story": "Thiết bị ~2800 W chạy ổn định suốt phiên (như plug 0:0:11 trong DEBS)",
     "expect": None, "base": 2800, "noise": 60},
    {"id": "C", "name": "Lệch thói quen", "house": 3, "plug": 92,
     "story": "Tủ lạnh ~120 W bỗng vọt 720 W trong 1 nhịp (máy nén kẹt)",
     "expect": "WARNING", "base": 120, "noise": 6},
]


def value_at(sc, t):
    """Công suất của kịch bản tại giây t; nhiễu đều ±noise (không đủ lệch để bị báo)."""
    if sc["id"] == "A" and t >= BASELINE_S:
        return 4000 + random.uniform(-40, 40)
    if sc["id"] == "C" and t == BASELINE_S:
        return 720.0
    return sc["base"] + random.uniform(-sc["noise"], sc["noise"])


def sh(cmd, check=True):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if check and r.returncode != 0:
        sys.exit(f"[demo] Lỗi khi chạy {' '.join(cmd)}:\n{r.stderr.strip()}")
    return r.stdout


def running_gateways():
    names = sh(["docker", "ps", "--format", "{{.Names}}"]).split()
    if BROKER not in names:
        sys.exit("[demo] local-mqtt chưa chạy. Bật gateway trước: ./demo.sh")
    gws = sorted(n for n in names if re.fullmatch(r"gw-(\d\d|single)", n))
    if not gws:
        sys.exit("[demo] Không có gateway nào đang chạy (gw-01..08 / gw-single).")
    return gws


def scrape(gws):
    """Counter cảnh báo của từng gateway (wget có sẵn trong image mosquitto)."""
    want = ("fog_gateway_alerts_fired_total", "fog_gateway_alerts_delivered_total",
            "fog_gateway_alerts_delivery_failed_total", "fog_gateway_alerts_suppressed_total")
    out = {}
    for gw in gws:
        txt = sh(["docker", "exec", BROKER, "wget", "-qO-", f"http://{gw}:9091/metrics"], check=False)
        out[gw] = {m: int(float(l.rsplit(" ", 1)[1])) for l in txt.splitlines()
                   for m in want if l.startswith(m + "{")}
    return out


def total(snap, metric):
    return sum(v.get(metric, 0) for v in snap.values())


def gateway_logs(gw, since):
    r = subprocess.run(["docker", "logs", "--since", since, gw], capture_output=True, text=True)
    return r.stdout + r.stderr


def route_label(house):
    """Kênh Slack đích của một nhà (che URL, chỉ để 6 ký tự cuối)."""
    try:
        cfg = json.load(open(os.path.join(ROOT, "fog-gateway", "config", "alert-routes.json")))
    except Exception:
        return "SLACK_WEBHOOK_URL"
    url = cfg.get("routes", {}).get(str(house))
    if url:
        return f"kênh riêng nhà {house} (…{url[-6:]})"
    d = cfg.get("default", "")
    return f"kênh mặc định (…{d[-6:]})" if d else "SLACK_WEBHOOK_URL"


DELIVERED_RE = re.compile(
    r"\[SlackNotifier\] (DELIVERED|FAILED) gw=(\S+) house=(\d+) hh=(\d+) plug=(\d+) "
    r"severity=(\S+) value=([\d.]+) http=(-?\d+) alert_ts=(\d+) acked_ts=(\d+) "
    r"detect_to_ack_ms=(\d+) post_ms=(\d+)")
ALERT_RE = re.compile(r"ALERT (\w+) house=(\d+) hh=(\d+) plug=(\d+) (.*)")


def main():
    if CEILING_W != 3500:
        print(f"[demo] Chú ý: ALERT_HARD_CEILING_W={CEILING_W:.0f} (khuyến nghị 3500). "
              "Kịch bản B có thể bị báo nhầm.")
    gws = running_gateways()
    out_dir = os.path.join(ROOT, "results", "alert_proof", datetime.now().strftime("%Y%m%d_%H%M%S"))
    os.makedirs(out_dir, exist_ok=True)
    print(f"[demo] Gateway: {', '.join(gws)} · trần {CEILING_W:.0f} W")

    before = scrape(gws)
    since = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    bus_path = os.path.join(out_dir, "local_bus.log")
    bus_file = open(bus_path, "w")
    sub = subprocess.Popen(["docker", "exec", BROKER, "mosquitto_sub", "-h", "localhost",
                            "-t", "fog-alerts/#", "-F", "%U %t %p"],
                           stdout=bus_file, stderr=subprocess.DEVNULL)
    pub = subprocess.Popen(["docker", "exec", "-i", BROKER, "mosquitto_pub", "-h", "localhost",
                            "-t", "iot-data", "-q", "1", "-l"],
                           stdin=subprocess.PIPE, text=True)
    time.sleep(1.5)

    # Phát song song 3 thiết bị, 1 bản đo/giây. Định dạng Spout_rawData:
    # "_,timestamp(s),value,property,plugId,householdId,houseId"
    trigger_ms, feed = {}, []
    duration = BASELINE_S + EVENT_S
    print(f"[demo] Phát {duration} s: {BASELINE_S} s dữ liệu nền (gateway học thói quen), "
          f"sự kiện bắt đầu ở giây {BASELINE_S}...")
    t0 = time.time()
    for t in range(duration):
        now = time.time()
        for sc in SCENARIOS:
            v = value_at(sc, t)
            pub.stdin.write(f"_,{int(now)},{v:.1f},1,{sc['plug']},0,{sc['house']}\n")
            feed.append((int(now * 1000), sc["id"], round(v, 1)))
            if t == BASELINE_S and sc["expect"]:
                trigger_ms[sc["id"]] = int(now * 1000)
        pub.stdin.flush()
        time.sleep(max(0.0, t0 + t + 1 - time.time()))
    pub.stdin.close()
    pub.wait(timeout=10)

    plugs = {sc["plug"] for sc in SCENARIOS}
    expected = {sc["plug"] for sc in SCENARIOS if sc["expect"]}
    gw_log, deadline = "", time.time() + TIMEOUT_S
    while time.time() < deadline:
        gw_log = "".join(gateway_logs(g, since) for g in gws)
        if {int(m.group(5)) for m in DELIVERED_RE.finditer(gw_log)} >= expected:
            break
        time.sleep(1)
    time.sleep(2)
    sub.terminate()
    bus_file.close()
    after = scrape(gws)

    alerts, acks, bus = {}, {}, {}
    for line in gw_log.splitlines():
        m = ALERT_RE.search(line)
        if m and int(m.group(4)) in plugs:
            alerts.setdefault(int(m.group(4)), []).append((m.group(1), m.group(5).strip()))
    for m in DELIVERED_RE.finditer(gw_log):
        if int(m.group(5)) in plugs:
            acks.setdefault(int(m.group(5)), []).append(m)
    for line in open(bus_path):
        try:
            t, topic, body = line.split(" ", 2)
            a = json.loads(body)
        except ValueError:
            continue
        if int(a.get("plugId", -1)) in plugs:
            bus.setdefault(int(a["plugId"]), []).append((float(t), topic))

    rows, ok_all = [], True
    for sc in SCENARIOS:
        p = sc["plug"]
        al, ak, bs = alerts.get(p, []), acks.get(p, []), bus.get(p, [])
        route = route_label(sc["house"])
        if sc["expect"] is None:
            ok = not al and not ak
            rows.append({**sc, "ok": ok, "route": route, "latency": "—",
                         "detected": "không có (đúng kỳ vọng)" if ok else f"{len(al)} cảnh báo nhầm: {al[0][0]}",
                         "bus": "—" if not bs else f"{len(bs)} bản tin",
                         "slack": "không gửi" if not ak else f"{len(ak)} tin"})
        else:
            first = ak[0] if ak else None
            trig = trigger_ms.get(sc["id"], 0)
            ok = (bool(al) and al[0][0] == sc["expect"] and bool(bs)
                  and bool(first and first.group(1) == "DELIVERED") and len(ak) == 1)
            rows.append({**sc, "ok": ok, "route": route,
                         "detected": f"{al[0][0]} — {al[0][1]}" if al else "không phát hiện",
                         "bus": f"{bs[0][1]} (+{int(bs[0][0] * 1000 - trig)} ms)" if bs else "—",
                         "slack": f"HTTP {first.group(8)}, {len(ak)} tin" if first else "không có phản hồi",
                         "latency": f"{int(first.group(10)) - trig} ms" if first else "—"})
        ok_all &= rows[-1]["ok"]

    open(os.path.join(out_dir, "gateway.log"), "w").write(
        "\n".join(l for l in gw_log.splitlines() if "ALERT" in l or "SlackNotifier" in l))
    json.dump({"before": before, "after": after}, open(os.path.join(out_dir, "metrics.json"), "w"), indent=2)
    with open(os.path.join(out_dir, "feed.csv"), "w") as f:
        f.write("ts_ms,scenario,value_w\n" + "\n".join(f"{a},{b},{c}" for a, b, c in feed) + "\n")

    verdict = "ĐẠT" if ok_all else "CHƯA ĐẠT"
    rep = [f"# Demo cảnh báo tại gateway — {datetime.now():%Y-%m-%d %H:%M:%S}", "",
           f"**Kết luận: {verdict}** — {sum(r['ok'] for r in rows)}/{len(rows)} kịch bản đúng kỳ vọng.", "",
           f"Gateway {', '.join(gws)} · trần tuyệt đối {CEILING_W:.0f} W (ổ cắm 16 A) · "
           f"{BASELINE_S} s dữ liệu nền rồi tạo sự kiện · 1 bản đo/giây/thiết bị.", "",
           "| Kịch bản | Tình huống | Kỳ vọng | Gateway phát hiện | Bus `fog-alerts` | Slack | Sự kiện → Slack xác nhận | Kênh | Kết quả |",
           "|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        rep.append(f"| {r['id']}. {r['name']} | {r['story']} | {r['expect'] or 'không báo'} | {r['detected']} "
                   f"| {r['bus']} | {r['slack']} | {r['latency']} | {r['route']} | {'✅' if r['ok'] else '❌'} |")
    rep += ["", "## Metric Prometheus của gateway (trước → sau)", "",
            "| Metric | Trước | Sau | Chênh |", "|---|---|---|---|"]
    for m in ("fog_gateway_alerts_fired_total", "fog_gateway_alerts_delivered_total",
              "fog_gateway_alerts_delivery_failed_total", "fog_gateway_alerts_suppressed_total"):
        b, a = total(before, m), total(after, m)
        rep.append(f"| `{m}` | {b} | {a} | {a - b:+d} |")
    rep += ["", "`alerts_suppressed_total` tăng ở kịch bản A: quá tải kéo dài 10 s nhưng chỉ gửi 1 tin "
            "(cooldown theo thiết bị), tránh spam kênh Slack.", "",
            "## Bằng chứng thô", "",
            "- `feed.csv`: toàn bộ bản đo đã phát (thời điểm, kịch bản, công suất).",
            "- `local_bus.log`: bản tin JSON trên topic `fog-alerts/#` (cột 1 = unix time).",
            "- `gateway.log`: dòng `ALERT` (phát hiện) và `[SlackNotifier] DELIVERED ... http=200` (Slack nhận).",
            "- `metrics.json`: counter cảnh báo từng gateway trước và sau.",
            "- Chụp kênh Slack tại thời điểm trên để đối chiếu nội dung tin nhắn.", ""]
    open(os.path.join(out_dir, "report.md"), "w").write("\n".join(rep))

    print("\n" + "\n".join(rep[:8 + len(rows)]))
    print(f"\n[demo] Báo cáo: {os.path.relpath(out_dir, ROOT)}/report.md")
    print("[demo] Lưu ý: khoảng 3 phút nữa Slack sẽ nhận thêm 3 cảnh báo WARNING \"device silent\" "
          "của plug 90/91/92 — kênh SILENCE phát hiện thiết bị thử ngừng gửi, đúng thiết kế.")
    sys.exit(0 if ok_all else 1)


if __name__ == "__main__":
    main()
