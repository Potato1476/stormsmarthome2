"""
RCA AGENT — tầng chẩn đoán nguyên nhân gốc bằng LLM agent (độc lập nhà cung cấp).

Vị trí trong kiến trúc "hai vòng trí tuệ":

  Vòng NHANH (engine.py, 15 s/chu kỳ): thống kê cục bộ, chi phí ~0, GIỮ TOÀN
  QUYỀN quyết định an toàn (mode, actions). Không phụ thuộc WAN hay API ngoài.

  Vòng CHẬM (file này, theo incident): LLM agent điều tra incident ĐÃ ĐÓNG —
  truy vấn metrics/decisions/baselines qua tool read-only, chẩn đoán nguyên
  nhân gốc, viết báo cáo tiếng Việt, ĐỀ XUẤT (không thực thi) hành động.

THIẾT KẾ ĐỘC LẬP NHÀ CUNG CẤP: bộ tool spec (JSON Schema) + vòng lặp tool
là chung; mỗi nhà cung cấp chỉ là một backend mỏng. Chọn qua env:
  RCA_PROVIDER=gemini|anthropic  (mặc định: tự phát hiện theo key có mặt)
  GEMINI_API_KEY / GOOGLE_API_KEY  → Gemini (SDK google-genai)
  ANTHROPIC_API_KEY                → Claude (SDK anthropic)
  RCA_MODEL  (mặc định gemini-2.5-pro / claude-opus-4-8)

GUARDRAILS (bất biến, ghi trong đồ án):
  - Mọi tool đều READ-ONLY; không có đường nào từ agent tới actuator.
  - Vòng lặp bị chặn (RCA_MAX_ITERATIONS) + max_tokens bị chặn.
  - API key chỉ đọc từ env; không log, không ghi file.
  - Agent lỗi/timeout → hệ vận hành bình thường (RCA là tầng phụ, fail-safe).
  - Mọi khẳng định phải kèm số liệu từ tool results; evidence được script
    kiểm chứng độc lập (aiops_rca_eval.py).

Dùng:
  python -m aiops.rca --dry-run          # in prompt + schema, không gọi API
  (lập trình) diagnose(incident, source) # trả về (diagnosis, usage, n_calls)
"""
import argparse
import json
import os
import time

MAX_ITERATIONS = int(os.environ.get("RCA_MAX_ITERATIONS", "8"))
MAX_TOKENS = int(os.environ.get("RCA_MAX_TOKENS", "16000"))

# Giá niêm yết USD / 1M token (in, out) — để báo cáo chi phí mỗi chẩn đoán
PRICES = {
    "gemini-3.6-flash": (0.0, 0.0),          # chưa tra giá — cost báo 0, xem note
    "gemini-3.5-flash-lite": (0.30, 2.50),
    "gemini-3.1-flash-lite": (0.0, 0.0),
    "claude-opus-4-8": (5.0, 25.0),
}

SYSTEM_PROMPT = """Bạn là kỹ sư vận hành trực cấp 1 (L1 SRE) của một hệ thống phân tích dữ liệu IoT thời gian thực kiến trúc Fog–Cloud. Nhiệm vụ: điều tra MỘT incident đã được vòng điều khiển thống kê phát hiện và đóng, chẩn đoán nguyên nhân gốc, và viết báo cáo tiếng Việt cho người vận hành.

## Kiến trúc hệ thống (bối cảnh cố định)

- 8 gateway biên (fog) nhận dữ liệu smart-plug 40 nhà qua MQTT local, tổng hợp gia tăng theo 6 cửa sổ (1,5,10,15,20,30 phút), flush lên cloud mỗi 60 s qua WAN (MQTT, GZIP).
- Store-and-forward: WAN/cloud hỏng → batch vào hàng đợi đĩa, xả lại khi hồi phục (0% mất dữ liệu).
- Vòng điều khiển MAPE-K thống kê (poll 15 s) theo dõi các tín hiệu và tự chuyển mode NORMAL/DEGRADED/CRITICAL (hysteresis: 2 phiếu leo thang, 8 phiếu hạ thang), kèm 4 núm phân bố (flush ×1/×2/×4, GZIP 6/9, cửa sổ all/coarse, drain always/normal_only).

## Ngữ nghĩa tín hiệu và số đo chuẩn (từ thực nghiệm)

- queue_depth (batch): độ sâu hàng đợi store-and-forward. Bình thường = 0 tuyệt đối. WAN đứt hẳn → tăng tuyến tính ~0,8 batch/s (đo được: 1440 batch sau 30 phút outage); hồi phục xả ~10,5 batch/s. Rào: WARN >= 30, CRIT >= 300.
- flush_latency_ms: thời gian một lần flush lên cloud. Nền ~800 ms. Cloud suy thoái/nghẽn → tăng (trôi dần = cloud degradation; queue vẫn 0 nghĩa là WAN còn sống). WAN đứt hẳn → publish timeout ~10 000 ms. Rào: WARN >= 5000, CRIT >= 15000.
- cloud_capacity (0..1): capacity bolt merge phía cloud. Nền ~0,05. Rào 0,60/0,85.
- cloud_fail_rate (fail/s): tuple fail phía cloud. Nền 0.
- Phân biệt then chốt: queue tăng nhanh (~0,8/s) + flush kẹt ở mức timeout ~10 s = WAN ĐỨT HẲN. Queue tăng chậm + flush cao bất thường nhưng dao động (1,5–3,5 s) = WAN SUY THOÁI (còn qua được, kém). flush trôi TĂNG DẦN + queue = 0 = CLOUD SUY THOÁI (WAN sống, cloud yếu đi).

## Quy tắc điều tra (bắt buộc)

1. Dùng tool để lấy dữ liệu TRƯỚC khi kết luận: query_metrics cho các tín hiệu quanh incident (trước sự cố + trong sự cố + sau khi đóng), read_decisions cho hành vi controller, read_baselines cho nền đã học.
2. MỌI khẳng định trong chẩn đoán phải kèm con số cụ thể lấy từ tool results. Không được suy diễn số liệu không có trong dữ liệu. Nếu dữ liệu không đủ kết luận, root_cause = "unknown" và nói rõ thiếu gì.
3. Nếu dữ liệu cho thấy KHÔNG có bất thường thực sự (blip lành vài chục giây rồi tự hết, biên độ nhỏ), root_cause = "no_incident".
4. recommended_actions chỉ là ĐỀ XUẤT cho người vận hành (bạn không có quyền thực thi). Đề xuất phải khả thi trong hệ này (4 núm phân bố, restart container, kiểm tra tc/netem, kiểm tra cloud EC2...).
5. Kết thúc BẮT BUỘC bằng đúng một lần gọi submit_diagnosis. report_vi viết markdown tiếng Việt, ngắn gọn, dẫn số liệu, cấu trúc: Tóm tắt → Dòng thời gian → Nguyên nhân gốc → Bằng chứng → Khuyến nghị."""


# ─────────────────────────── nguồn dữ liệu (inject) ──────────────────────────

class OfflineTraceSource:
    """MetricsSource từ trace đã ghi (list dict {t, <signal>...}) — cho eval/replay."""

    SIGNALS = ("queue_depth", "flush_latency_ms", "cloud_capacity", "cloud_fail_rate")

    def __init__(self, rows):
        self.rows = rows

    def query(self, signal, start_rel, end_rel):
        if signal not in self.SIGNALS:
            return {"error": f"tín hiệu không tồn tại; hợp lệ: {list(self.SIGNALS)}"}
        pts = [(r["t"], round(float(r[signal]), 2)) for r in self.rows
               if start_rel <= r["t"] <= end_rel]
        if len(pts) > 80:  # giảm mẫu tiết kiệm token
            step = len(pts) // 80 + 1
            pts = pts[::step]
        return {"signal": signal, "points": pts, "n": len(pts)}

    def full_points(self, signal, start_rel, end_rel):
        """Đủ độ phân giải, KHÔNG giảm mẫu — cho bằng chứng khởi phát (evidence.py):
        giảm mẫu làm lệch mốc khởi phát vài bước, đủ để đảo thứ tự hai tín hiệu."""
        return [(r["t"], float(r[signal])) for r in self.rows if start_rel <= r["t"] <= end_rel]


class PrometheusSource:
    """MetricsSource live: range query Prometheus, t_rel tính từ epoch t0."""

    QUERIES = {
        "queue_depth": "max(fog_gateway_store_queue_size)",
        "flush_latency_ms": "max(fog_gateway_flush_latency_ms)",
        "cloud_capacity": "max(bolts_process_latency)",
        "cloud_fail_rate": "sum(rate(topology_stats_failed[2m]))",
    }

    def __init__(self, prom_url, t0_epoch, step_sec=15):
        self.prom_url = prom_url.rstrip("/")
        self.t0 = t0_epoch
        self.step = step_sec

    def _range(self, signal, start_rel, end_rel):
        import urllib.parse
        import urllib.request
        expr = self.QUERIES.get(signal)
        if not expr:
            raise KeyError(f"tín hiệu không tồn tại; hợp lệ: {list(self.QUERIES)}")
        url = (self.prom_url + "/api/v1/query_range?"
               + urllib.parse.urlencode({
                   "query": expr, "start": self.t0 + start_rel,
                   "end": self.t0 + end_rel, "step": self.step}))
        with urllib.request.urlopen(url, timeout=10) as r:
            res = json.load(r)["data"]["result"]
        return [] if not res else [(int(float(ts) - self.t0), float(v)) for ts, v in res[0]["values"]]

    def query(self, signal, start_rel, end_rel):
        try:
            pts = [(t, round(v, 2)) for t, v in self._range(signal, start_rel, end_rel)]
        except KeyError as e:
            return {"error": str(e.args[0])}
        except Exception as e:
            return {"error": f"prometheus query lỗi: {e}"}
        n = len(pts)
        # GIẢM MẪU ĐỀU như OfflineTraceSource. Bản trước cắt cụt pts[:120] — 120
        # điểm × 15 s = 30 phút đầu — nên với sự cố ≥ 30' trên hệ thật agent không
        # bao giờ thấy giai đoạn phục hồi (bản eval offline giảm mẫu nên không lộ).
        if n > 120:
            pts = pts[::n // 120 + 1]
        return {"signal": signal, "points": pts, "n": n}

    def full_points(self, signal, start_rel, end_rel):
        """Đủ độ phân giải, không giảm mẫu — cho evidence.onset_order()."""
        try:
            return self._range(signal, start_rel, end_rel)
        except Exception:
            return []


# ───────────────── bộ tool dùng chung (spec + closure) ───────────────────────

ROOT_CAUSES = ["wan_outage", "wan_degradation", "cloud_degradation",
               "edge_overload", "device_fault", "no_incident", "unknown"]

TOOL_SPECS = {
    "query_metrics": {
        "description": ("Đọc chuỗi thời gian một tín hiệu vận hành trong khoảng "
                        "[start_rel, end_rel] giây (thời gian tương đối của phiên đo)."),
        "schema": {"type": "object", "additionalProperties": False,
                   "properties": {
                       "signal": {"type": "string",
                                  "enum": list(OfflineTraceSource.SIGNALS)},
                       "start_rel": {"type": "integer"},
                       "end_rel": {"type": "integer"}},
                   "required": ["signal", "start_rel", "end_rel"]},
    },
    "read_decisions": {
        "description": ("Đọc nhật ký quyết định của controller (đổi mode, phiếu, "
                        "bằng chứng từng tín hiệu) trong window_sec giây quanh incident."),
        "schema": {"type": "object", "additionalProperties": False,
                   "properties": {"window_sec": {"type": "integer"}},
                   "required": ["window_sec"]},
    },
    "read_baselines": {
        "description": ("Đọc baseline EWMA đã học của từng tín hiệu (mean/variance/"
                        "count) — cho biết 'bình thường của hệ này' là gì."),
        "schema": {"type": "object", "additionalProperties": False, "properties": {}},
    },
    "submit_diagnosis": {
        "description": ("Chốt chẩn đoán cuối cùng. Gọi đúng MỘT lần, sau khi đã "
                        "điều tra bằng các tool khác. evidence: mỗi mục PHẢI chứa "
                        "con số cụ thể lấy từ tool results."),
        "schema": {"type": "object", "additionalProperties": False,
                   "properties": {
                       "root_cause": {"type": "string", "enum": ROOT_CAUSES},
                       "confidence": {"type": "string",
                                      "enum": ["low", "medium", "high"]},
                       "evidence": {"type": "array", "items": {"type": "string"}},
                       "impact": {"type": "string"},
                       "recommended_actions": {"type": "array",
                                               "items": {"type": "string"}},
                       "report_vi": {"type": "string"}},
                   "required": ["root_cause", "confidence", "evidence", "impact",
                                "recommended_actions", "report_vi"]},
    },
}


def build_tool_fns(incident, source, decisions, baselines, sink):
    """Closure 4 tool read-only quanh dữ liệu MỘT incident. `sink` nhận diagnosis."""

    def query_metrics(signal, start_rel, end_rel):
        return json.dumps(source.query(signal, int(start_rel), int(end_rel)),
                          ensure_ascii=False)

    def read_decisions(window_sec):
        lo = incident.get("opened_at_rel", 0) - int(window_sec)
        hi = incident.get("resolved_at_rel", 10 ** 9) + int(window_sec)
        sel = [d for d in decisions if lo <= d.get("t_rel", 0) <= hi]
        return json.dumps(sel[:40], ensure_ascii=False)

    def read_baselines():
        return json.dumps(baselines, ensure_ascii=False)

    def submit_diagnosis(root_cause, confidence, evidence, impact,
                         recommended_actions, report_vi):
        if root_cause not in ROOT_CAUSES:
            return f"root_cause không hợp lệ; chọn một trong: {ROOT_CAUSES}"
        sink["diagnosis"] = {
            "root_cause": root_cause, "confidence": confidence,
            "evidence": list(evidence), "impact": impact,
            "recommended_actions": list(recommended_actions),
            "report_vi": report_vi,
        }
        return "Đã ghi nhận chẩn đoán. Kết thúc phiên điều tra."

    return {"query_metrics": query_metrics, "read_decisions": read_decisions,
            "read_baselines": read_baselines, "submit_diagnosis": submit_diagnosis}


# ─────────────────────────────── backends ────────────────────────────────────

def pick_provider():
    p = os.environ.get("RCA_PROVIDER", "").lower()
    if p in ("gemini", "anthropic"):
        return p
    if os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY"):
        return "gemini"
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    return None


def default_model(provider):
    return os.environ.get("RCA_MODEL") or (
        "gemini-3.5-flash-lite" if provider == "gemini" else "claude-opus-4-8")


def call_tool(fns, name, args):
    """Gọi tool an toàn: lỗi trở thành THÔNG ĐIỆP cho model tự sửa, không sập phiên.

    Model gọi tool thiếu/thừa tham số là chuyện thường (đo được: khi không lấy
    được dữ liệu, model có xu hướng gọi thẳng submit_diagnosis với args thiếu).
    Ném TypeError ra ngoài sẽ giết cả phiên chẩn đoán; trả lỗi về cho model thì
    nó gọi lại đúng."""
    fn = fns.get(name)
    if fn is None:
        return f"LỖI: tool '{name}' không tồn tại. Hợp lệ: {list(fns)}"
    try:
        return fn(**(args or {}))
    except TypeError as e:
        return (f"LỖI gọi tool '{name}': {e}. "
                f"Hãy gọi lại với ĐẦY ĐỦ tham số bắt buộc: "
                f"{TOOL_SPECS[name]['schema'].get('required', [])}")
    except Exception as e:
        return f"LỖI khi chạy tool '{name}': {type(e).__name__}: {e}"


def _retryable(fn, tries=3, base_sleep=20):
    """Gọi API chịu rate-limit (429/RESOURCE_EXHAUSTED): backoff rồi thử lại."""
    for k in range(tries):
        try:
            return fn()
        except Exception as e:
            msg = str(e)
            if k < tries - 1 and ("429" in msg or "RESOURCE_EXHAUSTED" in msg
                                  or "rate" in msg.lower()):
                wait = base_sleep * (k + 1)
                print(f"[rca] rate-limit — chờ {wait}s rồi thử lại...", flush=True)
                time.sleep(wait)
                continue
            raise


def _run_gemini(model, user_msg, fns, usage, sink):
    from google import genai
    from google.genai import types

    client = genai.Client()  # key từ env GEMINI_API_KEY / GOOGLE_API_KEY
    decls = [types.FunctionDeclaration(
                name=n, description=TOOL_SPECS[n]["description"],
                parameters_json_schema=TOOL_SPECS[n]["schema"])
             for n in TOOL_SPECS]
    config = types.GenerateContentConfig(
        system_instruction=SYSTEM_PROMPT,
        tools=[types.Tool(function_declarations=decls)],
        automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        max_output_tokens=MAX_TOKENS,
    )
    contents = [types.Content(role="user", parts=[types.Part(text=user_msg)])]

    for _ in range(MAX_ITERATIONS):
        resp = _retryable(lambda: client.models.generate_content(
            model=model, contents=contents, config=config))
        um = resp.usage_metadata
        if um:
            usage["input_tokens"] += um.prompt_token_count or 0
            usage["output_tokens"] += ((um.candidates_token_count or 0)
                                       + (um.thoughts_token_count or 0))
        usage["n_calls"] += 1
        fcalls = resp.function_calls or []
        if resp.candidates:
            contents.append(resp.candidates[0].content)
        if not fcalls:
            break
        parts = []
        for fc in fcalls:
            out = call_tool(fns, fc.name, fc.args)
            parts.append(types.Part.from_function_response(
                name=fc.name, response={"result": out}))
        contents.append(types.Content(role="user", parts=parts))
        if sink.get("diagnosis") is not None:
            break


def _run_anthropic(model, user_msg, fns, usage, sink):
    import anthropic

    client = anthropic.Anthropic()  # key từ env ANTHROPIC_API_KEY
    tools = [{"name": n, "description": TOOL_SPECS[n]["description"],
              "input_schema": TOOL_SPECS[n]["schema"]} for n in TOOL_SPECS]
    messages = [{"role": "user", "content": user_msg}]

    for _ in range(MAX_ITERATIONS):
        resp = _retryable(lambda: client.messages.create(
            model=model, max_tokens=MAX_TOKENS, thinking={"type": "adaptive"},
            system=SYSTEM_PROMPT, tools=tools, messages=messages))
        usage["input_tokens"] += resp.usage.input_tokens
        usage["output_tokens"] += resp.usage.output_tokens
        usage["n_calls"] += 1
        if resp.stop_reason != "tool_use":
            break
        messages.append({"role": "assistant", "content": resp.content})
        results = []
        for block in resp.content:
            if block.type == "tool_use":
                results.append({"type": "tool_result", "tool_use_id": block.id,
                                "content": call_tool(fns, block.name, block.input)})
        messages.append({"role": "user", "content": results})
        if sink.get("diagnosis") is not None:
            break


CONTEXT_MODES = ("none", "rag", "rag_causal")


def build_context(incident, source, mode="none", store=None, exclude=None, k=3):
    """Khối ngữ cảnh bổ sung đặt trước lệnh điều tra (Phase P6).

    mode='none'       → chuỗi rỗng: agent chạy đúng như bản gốc
    mode='rag'        → + k incident đã đóng giống nhất kèm chẩn đoán đã chốt
                        (KnowledgeStore.search_similar)
    mode='rag_causal' → + thứ tự khởi phát tín hiệu tính TẤT ĐỊNH (evidence.py)

    Ca tương tự chỉ là THAM KHẢO: dặn rõ agent không được dùng chẩn đoán cũ làm
    bằng chứng cho incident này — nếu không, truy xuất biến thành sao chép đáp án.
    """
    from .evidence import onset_order
    if mode not in CONTEXT_MODES:
        raise ValueError(f"mode phải thuộc {CONTEXT_MODES}")
    blocks = []
    if mode in ("rag", "rag_causal") and store is not None:
        hits = store.search_similar(incident, k=k, exclude=exclude)
        blocks.append(
            "## Incident tương tự trong quá khứ (CHỈ THAM KHẢO)\n"
            "Đây là các incident ĐÃ ĐÓNG có dấu vân tay gần nhất, kèm chẩn đoán đã chốt. "
            "KHÔNG được dùng chúng làm bằng chứng cho incident hiện tại: kết luận phải dựa "
            "trên dữ liệu của chính incident này lấy qua tool. Nếu dữ liệu hiện tại mâu "
            "thuẫn với ca cũ, tin dữ liệu hiện tại.\n```json\n"
            + json.dumps(hits, ensure_ascii=False, indent=1) + "\n```"
            if hits else
            "## Incident tương tự trong quá khứ\nKhông có incident đã chẩn đoán nào trong kho.")
    if mode == "rag_causal":
        opened = incident.get("opened_at_rel", 0)
        resolved = incident.get("resolved_at_rel", opened)
        signals = list(OfflineTraceSource.SIGNALS)
        by_t = {}
        for s in signals:
            for t, v in source.full_points(s, opened - 600, resolved):
                by_t.setdefault(t, {"t": t})[s] = v
        # Engine mở incident SAU khi sự cố bắt đầu (trễ phát hiện ≥ 1 chu kỳ poll),
        # nên nền dừng 60 s trước lúc mở để không lẫn mẫu đầu của chính sự cố.
        ev = onset_order(sorted(by_t.values(), key=lambda r: r["t"]), signals,
                         baseline_end=opened - 60)
        blocks.append(
            "## Bằng chứng khởi phát (tính tất định trên dữ liệu thật, KHÔNG phải suy đoán)\n"
            "Tín hiệu nào lệch khỏi nền (9 phút, dừng 1 phút trước lúc mở incident), và "
            "lệch theo thứ tự nào. Khởi phát có thể SỚM HƠN lúc mở incident — đó là độ "
            "trễ phát hiện của engine, không phải mâu thuẫn. "
            "Dùng bảng này cho thứ tự sự kiện; không tự suy ra thứ tự trái với nó. "
            "'simultaneous' = khởi phát cách nhau ≤ 1 bước lấy mẫu → KHÔNG có quan hệ "
            "trước-sau giữa chúng.\n```json\n"
            + json.dumps(ev, ensure_ascii=False, indent=1) + "\n```")
    return "\n\n".join(blocks)


def diagnose(incident, source, decisions=None, baselines=None, extra_context=""):
    """Chạy agent trên MỘT incident. Trả về (diagnosis|None, usage, n_calls).

    extra_context: khối từ build_context(); rỗng = hành vi gốc.
    Lỗi API không raise ra ngoài — RCA là tầng phụ fail-safe."""
    provider = pick_provider()
    if provider is None:
        print("[rca] không có API key (GEMINI_API_KEY/GOOGLE_API_KEY/"
              "ANTHROPIC_API_KEY) — bỏ qua", flush=True)
        return None, {"input_tokens": 0, "output_tokens": 0, "n_calls": 0,
                      "wall_sec": 0.0, "cost_usd": 0.0, "model": None}, 0
    model = default_model(provider)

    sink = {}
    fns = build_tool_fns(incident, source, decisions or [], baselines or {}, sink)
    user_msg = ("Điều tra incident sau và chốt chẩn đoán bằng submit_diagnosis.\n\n"
                "```json\n" + json.dumps(incident, ensure_ascii=False, indent=1)
                + "\n```")
    if extra_context:
        user_msg += "\n\n" + extra_context
    usage = {"input_tokens": 0, "output_tokens": 0, "n_calls": 0, "model": model}
    t0 = time.time()
    try:
        (_run_gemini if provider == "gemini" else _run_anthropic)(
            model, user_msg, fns, usage, sink)
    except Exception as e:
        print(f"[rca] API lỗi ({type(e).__name__}): {e} — bỏ qua incident này",
              flush=True)
    usage["wall_sec"] = round(time.time() - t0, 1)
    pin, pout = PRICES.get(model, (0.0, 0.0))
    usage["cost_usd"] = round(usage["input_tokens"] / 1e6 * pin
                              + usage["output_tokens"] / 1e6 * pout, 4)
    return sink.get("diagnosis"), usage, usage["n_calls"]


# ─────────────────────────────── CLI ─────────────────────────────────────────

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dry-run", action="store_true",
                    help="in system prompt + schema tool, không gọi API")
    args = ap.parse_args()
    if args.dry_run:
        print("══════ SYSTEM PROMPT ══════\n" + SYSTEM_PROMPT)
        print("\n══════ TOOLS ══════")
        for n, spec in TOOL_SPECS.items():
            print(f"\n▶ {n}: {spec['description']}")
            print(json.dumps(spec["schema"], ensure_ascii=False, indent=1))
        provider = pick_provider()
        print(f"\nprovider={provider or 'CHƯA CÓ KEY'} "
              f"model={default_model(provider) if provider else '—'} "
              f"max_iterations={MAX_ITERATIONS}")
        return
    print("Chạy live cần incident thật — dùng aiops_rca_eval.py hoặc rca_daemon.py.")


if __name__ == "__main__":
    main()
