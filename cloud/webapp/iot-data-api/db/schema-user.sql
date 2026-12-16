-- ============================================================================
-- SCHEMA NGƯỜI DÙNG — các bảng phục vụ trang chủ nhà.
--
-- Nguyên tắc: KHÔNG đụng vào các bảng fog_* (do topology Storm ghi). Toàn bộ
-- bảng ở đây là dữ liệu do người dùng cấu hình hoặc do web app quản lý, nên
-- có thể tạo/xoá độc lập mà không ảnh hưởng đường dữ liệu đo lường.
--
-- Chạy: mysql -u<user> -p<pass> <db> < db/schema-user.sql
--       (index.js cũng tự chạy file này lúc khởi động — idempotent)
-- ============================================================================

-- ── Tài khoản ───────────────────────────────────────────────────────────────
-- Mỗi tài khoản gắn với ĐÚNG MỘT hộ. Toàn bộ API lấy phạm vi dữ liệu từ phiên
-- đăng nhập, không lấy từ tham số URL — nếu không thì đổi con số trên thanh
-- địa chỉ là xem được nhà hàng xóm.
--
-- Mật khẩu lưu dạng băm scrypt (có sẵn trong Node, không cần thư viện ngoài):
-- định dạng "scrypt$<salt hex>$<hash hex>".
CREATE TABLE IF NOT EXISTS account (
  account_id    INT AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(64) NOT NULL,
  password_hash VARCHAR(255) NOT NULL,
  full_name     VARCHAR(80) DEFAULT NULL,
  house_id      INT NOT NULL,
  household_id  INT NOT NULL,
  role          VARCHAR(16) NOT NULL DEFAULT 'owner',
  created_at    BIGINT NOT NULL,
  last_login_at BIGINT DEFAULT NULL,
  UNIQUE KEY uq_account_username (username),
  KEY idx_account_scope (house_id, household_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ── Hồ sơ thiết bị ──────────────────────────────────────────────────────────
-- Topology chỉ biết deviceId là một số. Bảng này gắn cho nó danh tính mà con
-- người đọc được: tên, loại, phòng, công suất định mức (để ước tính và để
-- cảnh báo khi vượt).
CREATE TABLE IF NOT EXISTS user_device (
  house_id      INT NOT NULL,
  household_id  INT NOT NULL,
  device_id     INT NOT NULL,
  name          VARCHAR(80)  NOT NULL,
  category      VARCHAR(32)  NOT NULL DEFAULT 'khac',
  room          VARCHAR(48)  DEFAULT NULL,
  rated_watt    INT          DEFAULT NULL,
  is_essential  TINYINT(1)   NOT NULL DEFAULT 0,
  updated_at    BIGINT       NOT NULL,
  PRIMARY KEY (house_id, household_id, device_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ── Biểu giá điện bậc thang ─────────────────────────────────────────────────
-- Giá điện Việt Nam thay đổi theo quyết định của Bộ Công Thương, nên phải là
-- DỮ LIỆU cấu hình được, không phải hằng số trong code. Mỗi biểu giá có ngày
-- hiệu lực; hệ luôn dùng biểu giá mới nhất còn hiệu lực.
CREATE TABLE IF NOT EXISTS tariff (
  tariff_id     INT AUTO_INCREMENT PRIMARY KEY,
  name          VARCHAR(120) NOT NULL,
  authority_ref VARCHAR(120) DEFAULT NULL,   -- số quyết định, để truy nguồn
  effective_from DATE        NOT NULL,
  vat_percent   DECIMAL(5,2) NOT NULL DEFAULT 8.00,
  UNIQUE KEY uq_tariff_effective (effective_from, name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

CREATE TABLE IF NOT EXISTS tariff_tier (
  tariff_id     INT NOT NULL,
  tier_no       TINYINT NOT NULL,
  kwh_from      INT NOT NULL,        -- cận dưới (đã dùng), tính từ 0
  kwh_to        INT DEFAULT NULL,    -- NULL = bậc cuối, không giới hạn trên
  price_vnd     INT NOT NULL,        -- đồng/kWh, CHƯA VAT
  PRIMARY KEY (tariff_id, tier_no),
  CONSTRAINT fk_tier_tariff FOREIGN KEY (tariff_id)
    REFERENCES tariff(tariff_id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ── Nhật ký và bộ nhớ đệm của trợ lý ────────────────────────────────────────
-- Mỗi lượt hỏi tốn tiền API, nên phải đếm được và chặn được. Bảng này vừa là
-- hạn mức (đếm lượt trong ngày) vừa là bộ nhớ đệm (cùng câu hỏi trong cùng
-- ngày thì trả lại câu trả lời cũ, không gọi API lần nữa).
CREATE TABLE IF NOT EXISTS assistant_log (
  id            BIGINT AUTO_INCREMENT PRIMARY KEY,
  house_id      INT NOT NULL,
  household_id  INT NOT NULL,
  ask_date      DATE NOT NULL,
  question_hash CHAR(40) NOT NULL,      -- SHA1 của câu hỏi đã chuẩn hoá
  question      VARCHAR(500) NOT NULL,
  answer        TEXT,
  tools_used    VARCHAR(255) DEFAULT NULL,
  input_tokens  INT DEFAULT 0,
  output_tokens INT DEFAULT 0,
  cost_usd      DECIMAL(10,6) DEFAULT 0,
  from_cache    TINYINT(1) NOT NULL DEFAULT 0,
  created_at    BIGINT NOT NULL,
  KEY idx_quota (house_id, household_id, ask_date),
  KEY idx_cache (house_id, household_id, ask_date, question_hash)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;

-- ── Thiết lập của từng hộ ───────────────────────────────────────────────────
-- Ngưỡng cảnh báo và mục tiêu tiết kiệm là của riêng từng nhà: một hộ 2 người
-- và một hộ 6 người có định nghĩa "dùng nhiều" hoàn toàn khác nhau.
CREATE TABLE IF NOT EXISTS user_setting (
  house_id          INT NOT NULL,
  household_id      INT NOT NULL,
  display_name      VARCHAR(80)  DEFAULT NULL,
  monthly_budget_vnd INT         DEFAULT NULL,  -- mục tiêu tiền điện/tháng
  alert_power_watt  INT          DEFAULT NULL,  -- ngưỡng công suất tức thời
  tariff_id         INT          DEFAULT NULL,  -- NULL = dùng biểu giá mới nhất
  updated_at        BIGINT       NOT NULL,
  PRIMARY KEY (house_id, household_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci;
