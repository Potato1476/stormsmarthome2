"""Test cho ngữ cảnh RCA mới (Phase P6): truy xuất incident tương tự + thứ tự khởi phát.

Chạy: .venv-aiops/bin/python -m pytest fog-monitoring/aiops/tests -q
"""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from aiops.evidence import onset_order          # noqa: E402
from aiops.knowledge import KnowledgeStore, fingerprint, similarity  # noqa: E402


def _inc(iid, peaks, mode="CRITICAL", dur=1800, opening=("queue_depth",)):
    return {"id": iid, "opened_at": 1000, "resolved_at": 1000 + dur, "peak_mode": mode,
            "raw_events": 10, "peaks": peaks,
            "opening_evidence": [{"signal": s, "detector": "ZSCORE"} for s in opening]}


WAN = _inc("INC-wan", {"queue_depth": 1440, "flush_latency_ms": 10200})
CLOUD = _inc("INC-cloud", {"flush_latency_ms": 20000}, dur=4500, opening=("flush_latency_ms",))
BLIP = _inc("INC-blip", {"queue_depth": 20}, mode="DEGRADED", dur=60)


# ─── fingerprint / similarity ─────────────────────────────────────────────────

def test_fingerprint_chi_dung_truong_co_that_trong_incident():
    fp = fingerprint(WAN)
    assert set(fp) >= {"peak:queue_depth", "peak:flush_latency_ms", "duration", "mode", "open:queue_depth"}
    assert fp["peak:cloud_capacity"] == 0.0, "tín hiệu không có đỉnh → 0, không đoán"


def test_hai_su_co_cung_loai_giong_nhau_hon_khac_loai():
    wan2 = _inc("INC-wan2", {"queue_depth": 1300, "flush_latency_ms": 9800})
    assert similarity(fingerprint(WAN), fingerprint(wan2)) > similarity(fingerprint(WAN), fingerprint(CLOUD))
    assert similarity(fingerprint(WAN), fingerprint(WAN)) == 1.0


# ─── search_similar ───────────────────────────────────────────────────────────

def _store(tmp_path, incidents, diagnoses):
    ks = KnowledgeStore(str(tmp_path))
    with open(ks.incidents_path, "w") as f:
        for i in incidents:
            f.write(json.dumps(i) + "\n")
    os.makedirs(os.path.join(str(tmp_path), "rca"), exist_ok=True)
    for iid, root in diagnoses.items():
        with open(os.path.join(str(tmp_path), "rca", f"{iid}.json"), "w") as f:
            json.dump({"diagnosis": {"root_cause": root, "confidence": "high"}}, f)
    return ks


def test_tra_ve_ca_giong_nhat_kem_chan_doan_da_chot(tmp_path):
    ks = _store(tmp_path, [CLOUD, BLIP, _inc("INC-wan-old", {"queue_depth": 1200, "flush_latency_ms": 9900})],
                {"INC-cloud": "cloud_degradation", "INC-blip": "no_incident", "INC-wan-old": "wan_outage"})
    hits = ks.search_similar(WAN, k=2)
    assert hits[0]["id"] == "INC-wan-old"
    assert hits[0]["diagnosis"]["root_cause"] == "wan_outage"
    assert hits[0]["similarity"] >= hits[1]["similarity"]


def test_khong_bao_gio_tra_ve_chinh_no(tmp_path):
    """Rò rỉ đáp án đơn giản nhất: incident đang chẩn đoán nằm sẵn trong kho."""
    ks = _store(tmp_path, [WAN, CLOUD], {"INC-wan": "wan_outage", "INC-cloud": "cloud_degradation"})
    assert all(h["id"] != "INC-wan" for h in ks.search_similar(WAN, k=5))


def test_bo_qua_incident_chua_co_chan_doan(tmp_path):
    ks = _store(tmp_path, [CLOUD, BLIP], {"INC-cloud": "cloud_degradation"})
    assert [h["id"] for h in ks.search_similar(WAN, k=5)] == ["INC-cloud"]


def test_loai_tru_theo_ma_khi_danh_gia(tmp_path):
    ks = _store(tmp_path, [CLOUD, BLIP], {"INC-cloud": "cloud_degradation", "INC-blip": "no_incident"})
    assert [h["id"] for h in ks.search_similar(WAN, k=5, exclude={"INC-cloud"})] == ["INC-blip"]


def test_kho_rong_hoac_chua_co_file(tmp_path):
    assert KnowledgeStore(str(tmp_path)).search_similar(WAN, k=3) == []


# ─── onset_order ──────────────────────────────────────────────────────────────

def _rows(fn, n=240, step=15):
    return [{"t": i * step, **fn(i * step)} for i in range(n)]


def test_khoi_phat_flush_truoc_queue():
    """Cloud suy thoái rồi mới nghẽn: flush lệch nền từ t=900, queue từ t=1800."""
    rows = _rows(lambda t: {
        "flush_latency_ms": 800 + (0 if t < 900 else (t - 900) * 5),
        "queue_depth": 0 if t < 1800 else (t - 1800) * 0.5,
    })
    o = onset_order(rows, ["flush_latency_ms", "queue_depth"], baseline_end=900)
    assert [x["signal"] for x in o["onsets"]] == ["flush_latency_ms", "queue_depth"]
    assert o["onsets"][0]["onset_rel"] < o["onsets"][1]["onset_rel"]
    assert o["onsets"][0]["direction"] == "up"


def test_tin_hieu_khong_lech_nen_ghi_ro_khong_khoi_phat():
    rows = _rows(lambda t: {"flush_latency_ms": 800 + (0 if t < 900 else (t - 900) * 5),
                            "queue_depth": 0.0})
    o = onset_order(rows, ["flush_latency_ms", "queue_depth"], baseline_end=900)
    assert [x["signal"] for x in o["onsets"]] == ["flush_latency_ms"]
    assert o["no_onset"] == ["queue_depth"]


def test_cung_tick_thi_bao_dong_thoi_khong_bia_thu_tu():
    """WAN đứt hẳn: hai tín hiệu nhảy cùng một tick → không có quan hệ trước-sau."""
    rows = _rows(lambda t: {"flush_latency_ms": 800 if t < 900 else 9800,
                            "queue_depth": 0 if t < 900 else (t - 900) * 0.8})
    o = onset_order(rows, ["flush_latency_ms", "queue_depth"], baseline_end=900)
    assert o["simultaneous"] == [["flush_latency_ms", "queue_depth"]]


def test_nhieu_ngan_khong_tinh_la_khoi_phat():
    """Một mẫu lệch đơn lẻ (blip 15 s) không phải khởi phát — phải kéo dài."""
    rows = _rows(lambda t: {"queue_depth": 20.0 if t == 1200 else 0.0})
    o = onset_order(rows, ["queue_depth"], baseline_end=900)
    assert o["onsets"] == []
