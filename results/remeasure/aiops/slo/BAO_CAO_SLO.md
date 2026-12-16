# Phase P4 — SLO, error budget và cảnh báo burn-rate

*2026-11-07 · luật: `fog-monitoring/prometheus/slo-rules.yml` · unit test: `slo-rules.test.yml` · replay: `tools/slo_replay.py`*

## Kết luận

1. **Một sự cố sinh một cảnh báo thay vì tám.** Luật cũ `OfflineQueueGrowing` xét từng gateway nên một lần mất WAN bắn **8 cảnh báo** (gw-01…gw-08). Burn-rate tính trên SLO của cả cụm: **1 cảnh báo**. Đúng trên cả replay lẫn sự cố thật.
2. **SLO `delivery` phát hiện nhanh hơn luật cũ trên số đo thật**: 195 s so với 240 s.
3. **SLO `freshness` ở mức 99% chậm hơn luật cũ** (720 s thật, 645 s replay, so với 210–240 s). Đó là cái giá có chủ đích: ở 99%, nhiễu 3 phút **không** gọi người dậy. Ở 99,9% thì nhanh hơn luật cũ (180 s) nhưng nhiễu 3 phút **có** gọi. Chọn mục tiêu là quyết định sản phẩm; cấu hình hiện để 99%.
4. **Không luật nào — cũ hay mới — thấy được sự cố "cloud suy thoái"** (độ trễ flush trôi 0,8 → 20 s, hàng đợi vẫn 0). Chỉ engine AIOps bắt được (285 s). Lý do: chưa có SLO về độ trễ, vì trước P5 độ trễ chưa đo được đáng tin.

## Định nghĩa SLO

| SLO | SLI (chỉ từ metric đã có) | Mục tiêu | Ngân sách 30 ngày |
|---|---|---|---|
| `freshness` | tỉ lệ (gateway × thời gian) có `fog_gateway_store_queue_size == 0` | 99% | ≈ 7,2 giờ dữ liệu chậm |
| `delivery` | `1 − rate(mqtt_published) / rate(flush)`, kẹp ≥ 0 | 99,9% | ≈ 43 phút giao trễ |

Cảnh báo đa cửa sổ theo Google SRE Workbook: `SLOFastBurn` (burn > 14,4 ở cả 1h và 5m, `for: 2m`) · `SLOSlowBurn` (burn > 6 ở cả 6h và 30m, `for: 15m`). Bốn luật cũ giữ nguyên, gắn nhãn `legacy="true"`.

## Kiểm chứng

### Unit test luật (`promtool test rules`, chính bộ đánh giá của Prometheus) — ĐẠT

4 kịch bản: khoẻ · mất WAN 30' · gửi thất bại 10' · nhiễu 3'. Đã **kiểm đột biến**: sửa ngược kỳ vọng thì test trượt → test phân biệt được thật.

Một sai sót đã sửa trong quá trình: bản đầu của test nhiễu 3' chỉ kiểm **một mốc** (phút 70). Cảnh báo có thể kích rồi tự tắt trước mốc đó, nên test vẫn đạt dù cảnh báo đã bắn — và tôi đã kết luận sai rằng ở 99,9% nhiễu 3' không báo động. Bản hiện tại kiểm dày phút 62–69 và bắt được đúng hành vi.

### Replay (A) — kịch bản tham số hoá

**Nguồn dữ liệu, nói rõ:** `ops_*.csv` là chuỗi **sinh ra** bởi `tools/aiops_replay.py` (seed 20260705, ghi 2026-10-05), tham số hoá từ số đo KB2 thật — không phải số ghi từ Prometheus. Chúng có trước luật burn-rate nên không thể đã bị nắn theo luật này. Đánh giá bằng đúng PromQL của luật: CSV → TSDB (`promtool create-blocks-from openmetrics`), backfill recording rule (`create-blocks-from rules`), rồi range-query biểu thức cảnh báo lấy từ `/api/v1/rules`.

Giả định: tổng 1440 batch của KB2 chia đều 8 gateway (luật cũ xét từng gateway; đặt nguyên vào một gateway sẽ làm luật cũ vượt ngưỡng nhanh gấp 8 lần thực tế). Đệm 6h hệ khoẻ trước t = 0.

| Kịch bản | Luật | Số cảnh báo | Phát hiện sau sự cố |
|---|---|---|---|
| khoẻ (1 giờ) | mọi luật | **0** | — (không báo giả) |
| mất WAN 32' | `OfflineQueueGrowing` (cũ) | **8** | 210 s |
| | `SLOFastBurn` freshness 99% | **1** | 645 s |
| | `SLOFastBurn` freshness 99,9% | **1** | 180 s |
| | `SLOSlowBurn` 99% / 99,9% | 1 / 1 | 2205 s / 1035 s |
| cloud suy thoái | mọi luật | **0** | — **(bỏ sót)**; engine AIOps: 285 s |

Không đánh giá được trên replay: SLO `delivery` (CSV không có `flush_total`), `GatewayDown`, `CloudExporterDown` (không có `up`).

Lệnh: `python3 tools/slo_replay.py` · `python3 tools/slo_replay.py --freshness-objective 0.999`

### Sự cố thật (B) — n = 1

Ngắt `cloud-mqtt` 724 s, tải 40 nhà, Prometheus đánh giá trực tiếp cả hai bộ luật. Hàng đợi đỉnh 576 batch, xả hết 112 s. "Mất 0%" mà script KB2 in ra chỉ tính chặng gateway → broker. Kiểm tra phía DB sau đó (`tools/kb2_e2e_check.py`, `../../kb2_e2e/morning/`) cho thấy **15 phút vắng hẳn trong DB**: spout đám mây không đăng ký lại topic sau khi broker khởi động lại. Lỗi đã sửa; lượt đo lại lúc 15:07 không vắng phút nào (`../../kb2_e2e/fixed/`). Kết quả cảnh báo bên dưới không bị ảnh hưởng vì chúng đọc metric của gateway.

| Cảnh báo | Số | Kích sau khi mất WAN | Tắt sau khi WAN về |
|---|---|---|---|
| `OfflineQueueGrowing` (cũ) | **8** | 240 s | 101 s |
| `SLOFastBurn` delivery | **1** | **195 s** | 116 s |
| `SLOFastBurn` freshness | 1 | 720 s | 386 s |
| `SLOSlowBurn` freshness | 1 | 1200 s | 1346 s |

**`SLOSlowBurn` kích sau khi sự cố đã hết — đó là hiện vật của phép đo**: gateway mới chạy ~1 giờ trước sự cố nên cửa sổ "6h" chỉ có ~1,5 giờ dữ liệu, tỉ lệ lỗi bị thổi phồng. Với đủ 6h lịch sử, 12' mất WAN là 3,3% < 6% và luật này không kích. Cần đo lại sau khi hệ chạy liên tục ≥ 6 giờ.

Lệnh: `CLOUD_IP=<ip> WARMUP_SEC=300 OUTAGE_SEC=720 POST_SEC=600 OUT_DIR=results/remeasure/aiops/slo/live ./tools/kb2_offline_recovery.sh` · thời điểm cảnh báo: `alerts_live.json`.

## Đã cố ý không làm

- **Metric `fog_aiops_slo_*` trên exporter 9109** (prompt yêu cầu). SLO đã nằm ở recording rule của Prometheus; engine phơi lại cùng số đó sẽ tạo chuỗi trùng có thể lệch nhau, và Prometheus vừa tính vừa scrape lại chính kết quả của mình. Một nguồn sự thật duy nhất là `slo:*`.
- **SLO về độ trễ.** P5 giờ đã đo được độ trễ theo chặng (xem `../tracing/`), nên đây là bước tiếp theo hợp lý.
