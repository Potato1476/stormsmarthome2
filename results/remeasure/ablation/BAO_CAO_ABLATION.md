# Thí nghiệm tách yếu tố (ablation) — 2026-12-21/22

Cùng EC2 m7i-flex.large (2 vCPU), cùng tải 40 nhà × SPEED=10 (≈ 250 bản tin/s), lượt 6 phút, bỏ 90 s đầu.
Cấu hình: A Monolithic gốc (setDebug(true), allGrouping ×4) · A1 tắt debug · A2 tắt debug + đếm 1 lần (SPLIT_PARALLELISM=4)
· B cùng mã gateway chạy TRÊN EC2 (cộng dồn ở đám mây) · C gateway ở biên (Docker local 1 vCPU), chỉ lô GZIP lên EC2.
Độ trễ = thời điểm tổng count của lát 1 phút đạt giá trị cuối − cuối lát (poll 5 s) — không dùng updatedAt vì gateway gửi lại mọi lát đang giữ (3 h) ở mỗi flush.
Đợt 2 (lượt 4–5): CPU theo container từ cgroup, tắt Loki/Alloy (Loki chạm giới hạn RAM ăn tới 100% một lõi ở đợt 1).

Tái lập: tools/ablation_env.sh, ablation_run.sh, ablation_measure.py, ablation_poll.py, ablation_report.py.
Lượt cloudacc hỏng do máy Mac ngủ: invalid_mac_sleep.jsonl. Lượt mono 3 bị dừng trước khi đo xong độ trễ.

| Cấu hình | n | CPU toàn EC2 (%/2 vCPU) | Storm lỗi/s | WAN vào (kB/phút) | bản tin xử lý/s | trễ hoàn tất p50 (s) | trễ max (s) |
|---|---|---|---|---|---|---|---|
| A  Monolithic gốc (debug bật, ×4) | 3/1 | 99.6 ± 0.3 | 107.62 ± 63.47 | 1963 ± 548 | 868 | 714.4 | 1000.2 |
| A1 Monolithic tắt debug (×4) | 5/4 | 75.2 ± 10.1 | 0.00 ± 0.00 | 1640 ± 8 | 982 ± 25 | 27.6 ± 13.6 | 30.0 ± 13.5 |
| A2 Monolithic tắt debug, đếm 1 lần | 5/4 | 80.0 ± 7.3 | 0.00 ± 0.00 | 1640 ± 9 | 241 ± 9 | 36.1 ± 15.7 | 39.7 ± 16.6 |
| B  Cộng dồn tại đám mây | 5/4 | 56.8 ± 20.8 | 0.00 ± 0.00 | 1648 ± 15 | 228 ± 6 | 67.9 ± 29.8 | 73.9 ± 28.8 |
| C  Cộng dồn tại biên (Fog) | 5/5 | 37.7 ± 22.6 | 0.00 ± 0.00 | 267 ± 29 | 233 ± 11 | 73.9 ± 25.0 | 86.9 ± 25.2 |

**Đợt 2 (CPU theo container, cgroup; tắt Loki/Alloy), % của 1 vCPU:**

| Cấu hình | n | CPU toàn EC2 | supervisor (Storm) | gw-cloudacc | MySQL | Storm+gw+MySQL | trễ p50 |
|---|---|---|---|---|---|---|---|
| Nền (không tải) | 1 | 13.2 | 5.2 | 0.0 | 19.0 | 24.2 | — |
| A  Monolithic gốc (debug bật, ×4) | 2 | 99.4 ± 0.1 | 132.8 ± 16.3 | 0.0 ± 0.0 | 43.2 ± 7.3 | 176.1 ± 23.5 | 714.4 |
| A1 Monolithic tắt debug (×4) | 2 | 72.2 ± 3.1 | 106.0 ± 5.9 | 0.0 ± 0.0 | 31.9 ± 0.1 | 137.9 ± 6.1 | 16.1 ± 5.7 |
| A2 Monolithic tắt debug, đếm 1 lần | 2 | 75.6 ± 1.3 | 111.3 ± 2.1 | 0.0 ± 0.0 | 33.0 ± 0.7 | 144.3 ± 2.8 | 22.5 ± 0.7 |
| B  Cộng dồn tại đám mây | 2 | 34.3 ± 2.0 | 7.3 ± 0.4 | 27.6 ± 1.1 | 36.5 ± 2.2 | 71.4 ± 3.7 | 42.2 ± 0.9 |
| C  Cộng dồn tại biên (Fog) | 2 | 21.2 ± 1.4 | 7.4 ± 0.2 | 0.0 ± 0.0 | 33.0 ± 3.0 | 40.5 ± 3.2 | 72.0 ± 39.2 |

**GZIP (B và C):**

| Cấu hình | JSON trước nén (kB/phút) | sau GZIP (kB/phút) | tỉ lệ | dữ liệu thô vào EC2 ở A/B (kB/phút) |
|---|---|---|---|---|
| B  Cộng dồn tại đám mây | 3219 ± 374 | 221 ± 25 | 6.9% | 1643 |
| C  Cộng dồn tại biên (Fog) | 3286 ± 353 | 225 ± 23 | 6.9% | 1643 |

## Kết luận
- CPU xử lý luồng trên đám mây: A2 111% → B 35% → C 7% (% một lõi). ≈ 3/4 mức giảm do tái cấu trúc (cộng dồn), ≈ 1/4 do vị trí.
- Lưu lượng Internet chỉ giảm ở C: 1.643 → 225 kB/phút (−86%). Không nén, lô JSON = 3.286 kB/phút (gấp 2 dữ liệu thô) → cần cả phân bố lẫn GZIP.
- Độ trễ: B ≈ C (42–100 s, phụ thuộc pha flush 60 s); A2 22 s. Vị trí không đổi độ trễ; Fog chậm hơn Monolithic tắt debug.
- Quá tải của Monolithic trong đồ án (CPU 99%, 35–154 lỗi/s, trễ ≈ 700 s) do setDebug(true); tắt debug: 0 lỗi.
- Monolithic gốc đếm mỗi bản tin 4 lần (allGrouping vào 4 task split): mọi count là bội số của 4.
- Hạn chế: lượt ngắn 6 phút với gateway mới khởi động; lô JSON tăng dần theo thời gian chạy vì gửi lại mọi lát giữ tới 3 h.
