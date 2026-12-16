#!/usr/bin/env python3
"""
TRACE-BREAKDOWN — phân tách độ trễ theo chặng từ trace OpenTelemetry (Phase P5).

Đọc trace qua API của Jaeger, ghép từng chuỗi
    gateway.flush_batch → [gateway.drain_publish] → cloud.receive → cloud.merge
và nối tới cloud.db_write qua SPAN LINK (ghi DB theo nhịp trigger, gộp nhiều batch).

Các chặng (ms):
  publish        thời lượng span gateway.flush_batch (gzip + publish MQTT QoS1)
  queue_wait     flush_batch kết thúc → drain_publish bắt đầu (chỉ có khi đã mất WAN)
  wan_transport  publish xong → cloud.receive bắt đầu  ⚠ HAI đồng hồ khác máy
  merge          thời lượng cloud.merge
  wait_trigger   cloud.merge xong → cloud.db_write bắt đầu (chờ nhịp ghi DB)
  db_write       thời lượng cloud.db_write
  end_to_end     flush_batch bắt đầu → db_write kết thúc

⚠ wan_transport và end_to_end tính chéo đồng hồ gateway (Mac) và cloud (EC2):
chúng chứa cả độ lệch đồng hồ giữa hai máy. Chặng cùng máy thì không.

Chạy: python3 tools/trace_breakdown.py [--jaeger http://<cloud>:16686] [--lookback 1h]
"""
import argparse
import json
import os
import statistics as st
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def get(base, path, **params):
    with urllib.request.urlopen(f"{base}{path}?{urllib.parse.urlencode(params)}", timeout=30) as r:
        return json.load(r)["data"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--jaeger", default="http://52.77.149.208:16686")
    ap.add_argument("--lookback", default="1h")
    ap.add_argument("--out", default=os.path.join(ROOT, "results/remeasure/aiops/tracing"))
    a = ap.parse_args()

    traces = get(a.jaeger, "/api/traces", service="fog-gateway", limit=2000, lookback=a.lookback)
    db = get(a.jaeger, "/api/traces", service="fog-cloud", operation="cloud.db_write",
             limit=2000, lookback=a.lookback)

    # spanID của cloud.merge → span cloud.db_write đã link tới nó
    db_by_merge = {}
    for t in db:
        for s in t["spans"]:
            if s["operationName"] != "cloud.db_write":
                continue
            for ref in s.get("references", []):
                if ref["refType"] == "FOLLOWS_FROM" or ref.get("traceID") != s["traceID"]:
                    db_by_merge[ref["spanID"]] = s

    rows, complete_example = [], None
    for t in traces:
        by = {}
        for s in t["spans"]:
            by.setdefault(s["operationName"], []).append(s)
        fb = (by.get("gateway.flush_batch") or [None])[0]
        rc = (by.get("cloud.receive") or [None])[0]
        mg = (by.get("cloud.merge") or [None])[0]
        if not (fb and rc and mg):
            continue
        dr = (by.get("gateway.drain_publish") or [None])[0]
        dw = db_by_merge.get(mg["spanID"])
        end = lambda s: s["startTime"] + s["duration"]          # micro-giây
        sent_at = end(dr) if dr else end(fb)
        row = {
            "trace_id": t["traceID"],
            "publish": fb["duration"] / 1000,
            "queue_wait": (dr["startTime"] - end(fb)) / 1000 if dr else 0.0,
            "wan_transport": (rc["startTime"] - sent_at) / 1000,
            "merge": mg["duration"] / 1000,
            "wait_trigger": (dw["startTime"] - end(mg)) / 1000 if dw else None,
            "db_write": dw["duration"] / 1000 if dw else None,
            "end_to_end": (end(dw) - fb["startTime"]) / 1000 if dw else None,
        }
        rows.append(row)
        if dw and complete_example is None:
            complete_example = {"trace_id": t["traceID"], "spans": [
                {"op": s["operationName"], "service": t["processes"][s["processID"]]["serviceName"],
                 "start_ms": round((s["startTime"] - fb["startTime"]) / 1000, 1),
                 "duration_ms": round(s["duration"] / 1000, 1)}
                for s in sorted([fb, dr, rc, mg, dw], key=lambda x: x["startTime"] if x else 0) if s]}

    os.makedirs(a.out, exist_ok=True)
    stages = ["publish", "queue_wait", "wan_transport", "merge", "wait_trigger", "db_write", "end_to_end"]
    summary = {}
    for k in stages:
        v = sorted(r[k] for r in rows if r[k] is not None)
        if v:
            summary[k] = {"n": len(v), "p50": round(st.median(v), 1),
                          "p95": round(v[int(0.95 * (len(v) - 1))], 1), "max": round(v[-1], 1)}
    json.dump({"traces_complete": len(rows), "with_db_write": sum(r["db_write"] is not None for r in rows),
               "summary_ms": summary, "example_trace": complete_example},
              open(os.path.join(a.out, "trace_breakdown.json"), "w"), indent=1)

    print(f"Chuỗi đủ gateway→cloud: {len(rows)} | nối được tới db_write: "
          f"{sum(r['db_write'] is not None for r in rows)}\n")
    print(f"{'chặng':15} {'n':>5} {'p50 ms':>9} {'p95 ms':>9} {'max ms':>9}")
    for k in stages:
        if k in summary:
            s = summary[k]
            print(f"{k:15} {s['n']:>5} {s['p50']:>9} {s['p95']:>9} {s['max']:>9}")
    if complete_example:
        print(f"\nVí dụ một trace hoàn chỉnh ({complete_example['trace_id']}):")
        for s in complete_example["spans"]:
            print(f"  +{s['start_ms']:>9} ms  {s['service']:12} {s['op']:22} {s['duration_ms']:>8} ms")
    print(f"\n→ {os.path.join(a.out, 'trace_breakdown.json')}")


if __name__ == "__main__":
    main()
