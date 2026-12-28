#!/usr/bin/env python3
"""
AIOPS-RCA-EVAL — đánh giá RCA agent (Claude API) trên bộ incident CÓ NHÃN.

Nguyên tắc "chỉn chu": incident test KHÔNG bịa tay. Mỗi case được sinh bằng
đúng pipeline engine thật (Analyzer 4 lớp + Planner hysteresis +
IncidentManager) chạy trên trace kịch bản có nhãn theo cấu trúc — agent nhận
đúng thứ nó sẽ nhận trong production (incident JSON + tool đọc metrics/
decisions/baselines), còn ta giữ nhãn để chấm.

4 kịch bản (tín hiệu PHÂN BIỆT ĐƯỢC, tham số hoá từ số đo thật):
  wan_outage        WAN đứt hẳn: queue +0,8/s (KB2) + flush timeout ~10 s
                    (MQTT connect timeout) → nhãn wan_outage
  wan_degradation   WAN suy thoái: queue +0,25/s + flush nhiễu 1,5–3,5 s
                    → nhãn wan_degradation
  cloud_degradation Cloud trôi chậm: flush 800ms→20s (1,5%/chu kỳ), queue=0
                    → nhãn cloud_degradation
  benign_blip       2 hiccup WAN 30 s trong 1 h lành → engine vẫn mở incident
                    (2 phiếu leo thang) — nhãn no_incident: agent phải nhận ra
                    đây là blip lành (negative control chống dương tính giả)

Chấm 3 trục:
  1. accuracy  — root_cause dự đoán vs nhãn (+ ma trận nhầm lẫn)
  2. grounding — mọi con số trong evidence phải xuất hiện trong dữ liệu agent
                 THẬT SỰ được xem (tool results + incident JSON), tolerance
                 ±1%: đo hallucination thay vì hứa suông. Số dẫn xuất hợp lệ
                 (hiệu, tổng) có thể trượt → báo tỉ lệ, không phán pass/fail.
  3. cost/lat  — token + USD + wall-clock mỗi chẩn đoán (usage thật của API)

Chạy:
  .venv-aiops/bin/python tools/aiops_rca_eval.py --dry-run     # không gọi API
  .venv-aiops/bin/python tools/aiops_rca_eval.py --limit 2     # thử 2 case
  .venv-aiops/bin/python tools/aiops_rca_eval.py               # full (~$1-2)
Resume: case đã có kết quả thì bỏ qua (xoá results/remeasure/aiops/rca/ để làm lại).
"""
import argparse
import json
import os
import random
import re
import sys
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(ROOT, "fog-monitoring", "aiops"))

from aiops.analyze import Analyzer                      # noqa: E402
from aiops.correlate import IncidentManager             # noqa: E402
from aiops.monitor import Signal                        # noqa: E402
from aiops.plan import Planner                          # noqa: E402
from aiops.rca import CONTEXT_MODES, OfflineTraceSource, build_context, diagnose  # noqa: E402

SEED = 20260725
POLL = 15
OUT_DIR = os.path.join(ROOT, "results/remeasure/aiops/rca")

OPS_SIGNALS = {
    "queue_depth": Signal(query="", warn_abs=30, crit_abs=300,
                          forecastable=True, unit="batch"),
    "flush_latency_ms": Signal(query="", warn_abs=5000, crit_abs=15000,
                               forecastable=True, unit="ms"),
    "cloud_capacity": Signal(query="", warn_abs=0.60, crit_abs=0.85),
    "cloud_fail_rate": Signal(query="", warn_abs=5, crit_abs=50, unit="fail/s"),
}

# (nhãn, tổng thời gian, cửa sổ sự cố)
SCENARIOS = {
    "wan_outage":        ("wan_outage", 3600, (900, 2700)),
    "wan_degradation":   ("wan_degradation", 3600, (900, 2700)),
    "cloud_degradation": ("cloud_degradation", 5400, (900, 5400)),
    "benign_blip":       ("no_incident", 3600, None),
}


def scenario_params(name, seed, vary=False):
    """Tham số kịch bản. vary=False: đúng bộ gốc 11 case (tái lập được).
    vary=True: rút ngẫu nhiên theo seed quanh giá trị đo thật (±~30%), thời điểm
    và độ dài sự cố cũng đổi — case cùng loại không còn gần như trùng nhau."""
    _, total, fault = SCENARIOS[name]
    p = {"total": total, "fault": fault, "q_rate": 0.8, "flush_mu": 9800,
         "deg_q": 0.25, "deg_lo": 1500, "deg_hi": 3500, "growth": 1.015,
         "blips": (1200, 2400), "blip_q": 20.0}
    if not vary:
        return p
    r = random.Random(seed * 7919 + len(name))
    if name in ("wan_outage", "wan_degradation"):
        start = r.randrange(600, 1260, POLL)
        p["fault"] = (start, start + r.randrange(900, 2460, POLL))
        p["total"] = max(3600, p["fault"][1] + 900)
    elif name == "cloud_degradation":
        start = r.randrange(600, 1260, POLL)
        p["total"] = start + r.randrange(3600, 5460, POLL)
        p["fault"] = (start, p["total"])
    p["q_rate"] = r.uniform(0.5, 1.1)
    p["flush_mu"] = r.uniform(8500, 11000)
    p["deg_q"] = r.uniform(0.15, 0.4)
    p["deg_lo"] = r.uniform(1200, 1800)
    p["deg_hi"] = r.uniform(3000, 4500)
    p["growth"] = r.uniform(1.010, 1.020)
    n = r.choice((2, 3))
    p["blips"] = tuple(sorted(r.sample(range(900, 3300, POLL), n)))
    p["blip_q"] = r.uniform(12, 30)
    return p


def gen_trace(name, seed, vary=False):
    """Trace kịch bản, tín hiệu phân biệt được giữa các lớp lỗi."""
    P = scenario_params(name, seed, vary)
    total, fault = P["total"], P["fault"]
    rng = random.Random(seed)
    rows, queue = [], 0.0
    for i in range(total // POLL):
        t = i * POLL
        flush = rng.gauss(800, 80)
        cap = max(0.0, rng.gauss(0.05, 0.01))
        in_fault = fault and fault[0] <= t < fault[1]
        if name == "wan_outage":
            if in_fault:
                queue += P["q_rate"] * POLL              # KB2: +0,8 batch/s
                flush = rng.gauss(P["flush_mu"], 400)    # publish timeout ~10 s
            elif fault and t >= fault[1]:
                queue = max(0.0, queue - 10.5 * POLL)    # KB2: drain 10,5/s
        elif name == "wan_degradation":
            if in_fault:
                queue += P["deg_q"] * POLL               # rò rỉ chậm
                flush = rng.uniform(P["deg_lo"], P["deg_hi"])  # loss/delay, chưa chết
            elif fault and t >= fault[1]:
                queue = max(0.0, queue - 10.5 * POLL)
        elif name == "cloud_degradation" and in_fault:
            k = (t - fault[0]) / POLL
            flush = min(20000, 800 * (P["growth"] ** k)) * rng.uniform(0.95, 1.05)
        elif name == "benign_blip":
            if t in P["blips"]:
                queue = P["blip_q"]                      # hiccup WAN 30 s
            else:
                queue = max(0.0, queue - 10.5 * POLL)
        rows.append({"t": t, "queue_depth": queue, "flush_latency_ms": flush,
                     "cloud_capacity": cap, "cloud_fail_rate": 0.0})
    return rows


def build_case(name, seed, vary=False):
    """Chạy pipeline engine THẬT trên trace → (incidents, decisions, baselines, trace)."""
    trace = gen_trace(name, seed, vary)
    analyzer = Analyzer(OPS_SIGNALS, warmup=12, horizon=8)
    planner = Planner()
    mgr = IncidentManager()
    decisions = []
    for row in trace:
        sample = {k: row[k] for k in OPS_SIGNALS}
        assessments = analyzer.observe(sample)
        vote = Analyzer.vote(assessments)
        prev = planner.mode
        mode, changed = planner.decide(vote)
        if changed:
            decisions.append({"t_rel": row["t"], "from": prev, "to": mode, "vote": vote,
                              "evidence": [a.as_dict() for a in assessments.values()
                                           if a.severity != "NONE"][:4]})
        mgr.observe(row["t"], mode, assessments)
    incidents = [i.as_dict() for i in mgr.closed]
    if mgr.active:  # sự cố kéo tới hết trace (cloud_degradation) — đóng cưỡng bức
        mgr.active.resolve(trace[-1]["t"])
        d = mgr.active.as_dict()
        d["note"] = "incident còn mở khi phiên đo kết thúc (đóng cưỡng bức để phân tích)"
        incidents.append(d)
    for inc in incidents:
        inc["opened_at_rel"] = inc.pop("opened_at")
        inc["resolved_at_rel"] = inc.pop("resolved_at")
    return incidents, decisions, analyzer.snapshot(), trace


NUM_RE = re.compile(r"-?\d+(?:[.,]\d+)?")


def grounding_ratio(diagnosis, served_texts):
    """Tỉ lệ con số trong evidence có mặt trong dữ liệu agent đã được xem (±1%)."""
    corpus = set()
    for txt in served_texts:
        for m in NUM_RE.findall(txt):
            try:
                corpus.add(round(float(m.replace(",", ".")), 2))
            except ValueError:
                pass
    checked = grounded = 0
    for ev in diagnosis.get("evidence", []):
        for m in NUM_RE.findall(ev):
            v = float(m.replace(",", "."))
            checked += 1
            if any(abs(v - c) <= max(0.01 * abs(c), 0.51) for c in corpus):
                grounded += 1
    return (grounded / checked if checked else 1.0), checked


class RecordingSource(OfflineTraceSource):
    """Ghi lại mọi chuỗi tool trả về — làm corpus cho grounding check."""

    def __init__(self, rows, log):
        super().__init__(rows)
        self.log = log

    def query(self, signal, start_rel, end_rel):
        out = super().query(signal, start_rel, end_rel)
        self.log.append(json.dumps(out, ensure_ascii=False))
        return out


def build_kb(cases, baseline_dir):
    """Kho tri thức cho cấu hình RAG: incident của mọi case (id = mã case) +
    chẩn đoán đã chốt lấy từ lần đánh giá gốc — đúng thứ production có trong
    /data (incidents.jsonl + rca/<id>.json do rca_daemon ghi).

    Việc chặn rò rỉ nằm ở `exclude` của run_case, không nằm ở đây."""
    import tempfile
    from aiops.knowledge import KnowledgeStore
    ks = KnowledgeStore(tempfile.mkdtemp(prefix="rca-kb-"))
    os.makedirs(os.path.join(ks.data_dir, "rca"), exist_ok=True)
    with open(ks.incidents_path, "w") as f:
        for case_id, name, seed in cases:
            base = os.path.join(baseline_dir, f"{case_id}.json")
            if not os.path.exists(base):
                continue
            incidents, *_ = build_case(name, seed)
            if not incidents:
                continue
            inc = dict(max(incidents, key=lambda i: i["raw_events"]), id=case_id)
            f.write(json.dumps(inc, ensure_ascii=False) + "\n")
            with open(os.path.join(ks.data_dir, "rca", f"{case_id}.json"), "w") as g:
                json.dump({"diagnosis": json.load(open(base)).get("diagnosis")}, g, ensure_ascii=False)
    return ks


def run_case(case_id, name, seed, dry_run, context="none", kb=None, exclude=None, out_dir=OUT_DIR,
             vary=False):
    label = SCENARIOS[name][0]
    path = os.path.join(out_dir, f"{case_id}.json")
    if os.path.exists(path):
        print(f"[{case_id}] đã có — bỏ qua (resume)")
        return json.load(open(path))

    incidents, decisions, baselines, trace = build_case(name, seed, vary)
    if not incidents:
        print(f"[{case_id}] ⚠ pipeline không sinh incident nào — bỏ qua")
        return None
    incident = max(incidents, key=lambda i: i["raw_events"])  # incident chính

    if dry_run:
        print(f"[{case_id}] nhãn={label} incident={incident['id']} "
              f"({incident['opened_at_rel']}→{incident['resolved_at_rel']}s, "
              f"peak={incident['peak_mode']}, {incident['raw_events']} sự kiện) "
              f"| {len(decisions)} quyết định")
        return None

    served = [json.dumps(incident, ensure_ascii=False),
              json.dumps(decisions, ensure_ascii=False),
              json.dumps(baselines, ensure_ascii=False)]
    source = RecordingSource(trace, served)
    # Ngữ cảnh P6. Khối KHỞI PHÁT nói về chính incident này → vào corpus grounding.
    # Khối CA TƯƠNG TỰ chứa số của incident KHÁC → KHÔNG vào corpus: agent lấy
    # đỉnh của ca cũ làm bằng chứng cho ca này là lỗi bám dữ liệu, phải bị trừ.
    rag_block = build_context(incident, source, "rag", store=kb, exclude=exclude) \
        if context in ("rag", "rag_causal") else ""
    causal_block = build_context(incident, source, "rag_causal", store=None) \
        if context == "rag_causal" else ""
    if causal_block:
        served.append(causal_block)
    extra = "\n\n".join(b for b in (rag_block, causal_block) if b)
    print(f"[{case_id}] nhãn={label} ctx={context} — gọi agent ({incident['id']})...", flush=True)
    diagnosis, usage, n_msg = diagnose(incident, source, decisions, baselines, extra_context=extra)

    result = {"case": case_id, "scenario": name, "seed": seed, "label": label, "vary": vary,
              "incident_id": incident["id"], "context": context,
              "rag_excluded": sorted(exclude or []), "usage": usage, "n_messages": n_msg}
    if diagnosis is None:
        result["predicted"] = None
        result["correct"] = False
        print(f"[{case_id}] ✗ agent không chốt được chẩn đoán")
    else:
        ratio, n_nums = grounding_ratio(diagnosis, served)
        result.update({"predicted": diagnosis["root_cause"],
                       "confidence": diagnosis["confidence"],
                       "correct": diagnosis["root_cause"] == label,
                       "grounding_ratio": round(ratio, 3),
                       "grounded_numbers_checked": n_nums,
                       "diagnosis": diagnosis})
        mark = "✓" if result["correct"] else "✗"
        print(f"[{case_id}] {mark} dự đoán={diagnosis['root_cause']} "
              f"(conf={diagnosis['confidence']}) grounding={ratio:.0%} "
              f"| {usage['input_tokens']}in+{usage['output_tokens']}out "
              f"= ${usage['cost_usd']} | {usage['wall_sec']}s")
    with open(path, "w") as f:
        json.dump(result, f, ensure_ascii=False, indent=1)
    return result


def summarize(results):
    done = [r for r in results if r and r.get("predicted") is not None]
    if not done:
        print("Chưa có kết quả nào."); return
    acc = sum(r["correct"] for r in done) / len(done)
    cost = sum(r["usage"]["cost_usd"] for r in done)
    model = done[0]["usage"].get("model", "?")
    lines = [
        f"# BÁO CÁO ĐÁNH GIÁ RCA AGENT (model: {model})", "",
        f"*{len(done)} case · sinh bởi pipeline engine thật trên kịch bản có nhãn · "
        "chấm tự động bởi aiops_rca_eval.py — không gõ tay số*", "",
        f"- **Accuracy phân loại nguyên nhân gốc: {acc:.0%}** ({sum(r['correct'] for r in done)}/{len(done)})",
        f"- **Grounding (evidence có trong dữ liệu đã xem): trung bình "
        f"{sum(r['grounding_ratio'] for r in done)/len(done):.0%}**",
        f"- **Chi phí: tổng ${cost:.2f}, trung bình ${cost/len(done):.3f}/incident**",
        f"- **Độ trễ chẩn đoán: trung bình "
        f"{sum(r['usage']['wall_sec'] for r in done)/len(done):.0f} s/incident**", "",
        "| Case | Kịch bản (nhãn) | Dự đoán | Đúng | Grounding | Token in/out | USD | Giây |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for r in done:
        lines.append("| {} | {} | {} | {} | {:.0%} | {}/{} | {:.3f} | {:.0f} |".format(
            r["case"], r["label"], r["predicted"], "✓" if r["correct"] else "✗",
            r["grounding_ratio"], r["usage"]["input_tokens"],
            r["usage"]["output_tokens"], r["usage"]["cost_usd"], r["usage"]["wall_sec"]))
    conf = Counter((r["label"], r["predicted"]) for r in done if not r["correct"])
    if conf:
        lines += ["", "## Nhầm lẫn", ""]
        lines += [f"- {a} → dự đoán {b}: {n} lần" for (a, b), n in conf.items()]
    failed = [r for r in results if r and r.get("predicted") is None]
    if failed:
        lines += ["", f"## Không chốt được chẩn đoán: {len(failed)} case (lỗi API/hết vòng lặp)"]
    lines += ["", "## Phương pháp & giới hạn", "",
              "- Incident + decisions sinh bằng đúng Analyzer/Planner/IncidentManager của engine "
              "trên trace kịch bản tất định (seed ghi trong từng case JSON).",
              "- Grounding ±1% trên corpus tool-results; số DẪN XUẤT hợp lệ (hiệu/tổng do agent "
              "tự tính) bị tính là không grounded → con số này là CẬN DƯỚI của độ trung thực.",
              "- Nhãn `edge_overload`/`device_fault` có trong enum nhưng chưa có kịch bản test — "
              "phạm vi đánh giá là 4 lớp sự cố hạ tầng đã đo được trong đồ án.",
              f"- Chi phí tính theo giá niêm yết của model `{model}` (bảng PRICES trong rca.py)."]
    md = "\n".join(lines) + "\n"
    with open(os.path.join(OUT_DIR, "BAO_CAO_RCA.md"), "w") as f:
        f.write(md)
    print("\n" + md)
    print(f"📁 {OUT_DIR}/BAO_CAO_RCA.md")


def wilson(k, n, z=1.96):
    if n == 0:
        return (0.0, 0.0)
    ph = k / n
    d = 1 + z * z / n
    c = (ph + z * z / (2 * n)) / d
    h = z * ((ph * (1 - ph) / n + z * z / (4 * n * n)) ** 0.5) / d
    return (max(0.0, c - h), min(1.0, c + h))


def summarize_ext(results, n_seeds, repeats, context, skipped):
    """Báo cáo bộ mở rộng: nhiều seed tham số ngẫu nhiên × nhiều lần lặp."""
    done = [r for r in results if r and r.get("predicted") is not None]
    failed = [r for r in results if r and r.get("predicted") is None]
    allr = done + failed                       # không chốt được = tính là SAI
    k = sum(r["correct"] for r in allr)
    n = len(allr)
    lo, hi = wilson(k, n)
    cost = sum(r["usage"]["cost_usd"] for r in allr if r.get("usage"))
    model = done[0]["usage"].get("model", "?") if done else "?"
    g = [r["grounding_ratio"] for r in done]
    wall = [r["usage"]["wall_sec"] for r in done]
    L = [f"# ĐÁNH GIÁ RCA AGENT — BỘ MỞ RỘNG (model `{model}`, ngữ cảnh `{context}`)", "",
         f"*{n_seeds} seed/kịch bản × 4 kịch bản, tham số kịch bản rút ngẫu nhiên theo seed "
         f"(thời điểm, độ dài, tốc độ ±~30%), mỗi case chạy {repeats} lần. "
         "Chấm tự động bởi aiops_rca_eval.py — không gõ tay số.*", "",
         f"- **Đúng: {k}/{n} lượt = {k/n:.1%}** (khoảng tin cậy 95% Wilson: {lo:.1%}–{hi:.1%})",
         f"- Lượt không chốt được chẩn đoán (tính là sai): {len(failed)}",
         f"- Case bị bỏ vì engine không mở incident: {len(skipped)}"
         + (f" ({', '.join(skipped)})" if skipped else ""),
         f"- Grounding trung bình: {sum(g)/len(g):.1%} (min {min(g):.0%})" if g else "",
         f"- Chi phí: tổng ${cost:.2f}, ${cost/max(n,1):.4f}/lượt; thời gian TB {sum(wall)/max(len(wall),1):.0f} s/lượt", ""]
    L += ["## Theo kịch bản", "", "| Kịch bản (nhãn) | Đúng | Tỉ lệ | Nhầm thành |", "|---|---|---|---|"]
    for name in SCENARIOS:
        rs = [r for r in allr if r["scenario"] == name]
        if not rs:
            continue
        kk = sum(r["correct"] for r in rs)
        wrong = Counter(str(r["predicted"]) for r in rs if not r["correct"])
        L.append(f"| {name} ({SCENARIOS[name][0]}) | {kk}/{len(rs)} | {kk/len(rs):.0%} | "
                 + (", ".join(f"{a}×{b}" for a, b in wrong.items()) or "—") + " |")
    L += ["", "## Theo lần lặp (độ ổn định của LLM)", "", "| Lần | Đúng |", "|---|---|"]
    for j in range(repeats):
        rs = [r for r in allr if r.get("repeat") == j]
        if rs:
            L.append(f"| {j+1} | {sum(r['correct'] for r in rs)}/{len(rs)} |")
    by_case = {}
    for r in allr:
        by_case.setdefault(r["base_case"], []).append(r["correct"])
    stable = sum(1 for v in by_case.values() if all(v) or not any(v))
    allok = sum(1 for v in by_case.values() if all(v))
    L += ["", f"- Case cho kết quả giống nhau ở mọi lần lặp: {stable}/{len(by_case)}; "
          f"đúng ở mọi lần lặp: {allok}/{len(by_case)}", ""]
    bad = [r for r in allr if not r["correct"]]
    if bad:
        L += ["## Các lượt sai", "", "| Lượt | Nhãn | Dự đoán | Conf |", "|---|---|---|---|"]
        L += [f"| {r['case']} | {r['label']} | {r['predicted']} | {r.get('confidence','-')} |" for r in bad]
        L.append("")
    L += ["## Giới hạn", "",
          "- Trace vẫn sinh tổng hợp theo cùng quy tắc mà system prompt mô tả; tham số được rút "
          "ngẫu nhiên nhưng 4 lớp sự cố vẫn phân biệt được. Bộ này đo độ ổn định và độ phủ tham số, "
          "chưa thay thế được incident thật có nhãn.",
          "- Kho RAG chỉ gồm 11 case gốc, loại trừ mọi case cùng kịch bản (leave-one-scenario-out)."]
    md = "\n".join(x for x in L) + "\n"
    with open(os.path.join(OUT_DIR, "BAO_CAO_RCA_MO_RONG.md"), "w") as f:
        f.write(md)
    print("\n" + md)


def main_ext(args):
    global OUT_DIR
    from concurrent.futures import ThreadPoolExecutor
    context = args.context or "rag_causal"
    OUT_DIR = os.path.join(ROOT, "results/remeasure/aiops/rca_ext", context)
    os.makedirs(OUT_DIR, exist_ok=True)
    orig = [(f"{nm}_s{k}", nm, SEED + k) for nm in ("wan_outage", "wan_degradation", "cloud_degradation")
            for k in range(3)] + [(f"benign_blip_s{k}", "benign_blip", SEED + k) for k in range(2)]
    kb = build_kb(orig, os.path.join(ROOT, "results/remeasure/aiops/rca")) \
        if context in ("rag", "rag_causal") else None
    jobs, skipped = [], []
    for name in SCENARIOS:
        excl = {cid for cid, nm, _ in orig if nm == name}
        for k in range(args.seeds):
            seed = SEED + 1000 + k
            base = f"{name}_v{k}"
            if not build_case(name, seed, vary=True)[0]:
                skipped.append(base)
                continue
            for j in range(args.repeats):
                jobs.append((f"{base}_r{j}", base, j, name, seed, excl))
    print(f"{len(jobs)} lượt ({len(skipped)} case bị bỏ vì không có incident)", flush=True)
    if args.dry_run:
        return

    def one(job):
        cid, base, j, name, seed, excl = job
        try:
            r = run_case(cid, name, seed, False, context=context, kb=kb, exclude=excl,
                         out_dir=OUT_DIR, vary=True)
        except Exception as e:  # lỗi API: ghi lại, tính là sai
            print(f"[{cid}] ✗ lỗi {e!r}", flush=True)
            r = {"case": cid, "scenario": name, "seed": seed, "label": SCENARIOS[name][0],
                 "predicted": None, "correct": False, "error": repr(e)}
        if r is not None:
            r["base_case"], r["repeat"] = base, j
            if "error" not in r:
                with open(os.path.join(OUT_DIR, f"{cid}.json"), "w") as f:
                    json.dump(r, f, ensure_ascii=False, indent=1)
        return r

    with ThreadPoolExecutor(max_workers=args.workers) as ex:
        results = list(ex.map(one, jobs))
    summarize_ext(results, args.seeds, args.repeats, context, skipped)


def main():
    global OUT_DIR
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--context", choices=CONTEXT_MODES, default=None,
                    help="Phase P6: none | rag | rag_causal. Bỏ trống = đánh giá gốc, ghi vào rca/")
    ap.add_argument("--seeds", type=int, default=None,
                    help="Bộ MỞ RỘNG: số seed/kịch bản, tham số rút ngẫu nhiên (ghi vào rca_ext/)")
    ap.add_argument("--repeats", type=int, default=1, help="Bộ mở rộng: số lần chạy mỗi case")
    ap.add_argument("--workers", type=int, default=8, help="Bộ mở rộng: số lượt gọi song song")
    args = ap.parse_args()
    if args.seeds:
        return main_ext(args)
    if args.context is not None:
        # Mỗi cấu hình một thư mục riêng — không ghi đè kết quả đánh giá gốc
        OUT_DIR = os.path.join(ROOT, "results/remeasure/aiops/rca_p6", args.context)
    os.makedirs(OUT_DIR, exist_ok=True)

    cases = []
    for name in ("wan_outage", "wan_degradation", "cloud_degradation"):
        for k in range(3):
            cases.append((f"{name}_s{k}", name, SEED + k))
    for k in range(2):
        cases.append((f"benign_blip_s{k}", "benign_blip", SEED + k))
    if args.limit:
        cases = cases[: args.limit]

    if not args.dry_run:
        from aiops.rca import pick_provider
        if pick_provider() is None:
            print("⚠ Thiếu API key trong môi trường. Một trong:\n"
                  "  export GEMINI_API_KEY=AIza...      (Google AI Studio)\n"
                  "  export ANTHROPIC_API_KEY=sk-ant-...\n"
                  "  (--dry-run chạy được không cần key)")
            sys.exit(1)

    context = args.context or "none"
    kb = None
    if context in ("rag", "rag_causal"):
        kb = build_kb(cases, os.path.join(ROOT, "results/remeasure/aiops/rca"))
    # LEAVE-ONE-SCENARIO-OUT: 11 case sinh từ chỉ 4 loại kịch bản bằng cùng bộ
    # sinh, nên case cùng loại gần như trùng nhau — cho agent xem chẩn đoán của
    # chúng là đưa thẳng đáp án. Loại trừ MỌI case cùng kịch bản (kể cả chính nó).
    by_scenario = {}
    for cid, name, _ in cases:
        by_scenario.setdefault(name, set()).add(cid)
    results = [run_case(cid, name, seed, args.dry_run, context=context, kb=kb,
                        exclude=by_scenario[name], out_dir=OUT_DIR)
               for cid, name, seed in cases]
    if not args.dry_run:
        summarize(results)


if __name__ == "__main__":
    main()
