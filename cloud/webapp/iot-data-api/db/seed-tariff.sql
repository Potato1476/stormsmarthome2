-- ============================================================================
-- SEED BIỂU GIÁ ĐIỆN SINH HOẠT
--
-- Nguồn: Quyết định 1279/QĐ-BCT, hiệu lực 10/05/2025 — biểu giá bán lẻ điện
-- sinh hoạt 6 bậc. Đơn giá CHƯA bao gồm VAT.
--
-- ‼ Giá điện được điều chỉnh định kỳ (tối đa 4 lần/năm khi chi phí đầu vào
--   biến động >= 2%, theo Nghị định 72/2025/NĐ-CP). Khi có quyết định mới,
--   THÊM một biểu giá mới với effective_from tương ứng — đừng sửa đè biểu giá
--   cũ, vì hoá đơn của các tháng trước phải tính theo giá tại thời điểm đó.
--
-- VAT: mặc định 8% theo chính sách giảm thuế đang áp dụng. Sửa vat_percent
-- khi chính sách thay đổi (mức chuẩn là 10%).
-- ============================================================================

INSERT IGNORE INTO tariff (name, authority_ref, effective_from, vat_percent)
VALUES ('Điện sinh hoạt bậc thang', 'QĐ 1279/QĐ-BCT', '2025-05-10', 8.00);

SET @t := (SELECT tariff_id FROM tariff
           WHERE authority_ref = 'QĐ 1279/QĐ-BCT' AND effective_from = '2025-05-10');

INSERT IGNORE INTO tariff_tier (tariff_id, tier_no, kwh_from, kwh_to, price_vnd) VALUES
  (@t, 1,   0,   50, 1984),
  (@t, 2,  50,  100, 2050),
  (@t, 3, 100,  200, 2380),
  (@t, 4, 200,  300, 2998),
  (@t, 5, 300,  400, 3350),
  (@t, 6, 400, NULL, 3460);
