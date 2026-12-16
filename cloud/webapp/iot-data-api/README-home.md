# Trang chủ nhà — "Điện nhà tôi"

Giao diện cho **người dùng cuối** (hộ gia đình), tách khỏi dashboard kỹ thuật
(`/index.html`) vốn phục vụ kỹ sư vận hành.

Mở tại `http://<máy chủ>:9000/home.html`.

## Vì sao tách riêng

Dashboard cũ trả lời câu hỏi của kỹ sư (thông lượng, log Storm, trạng thái
spout). Chủ nhà hỏi ba câu khác hẳn: *tháng này tốn bao nhiêu tiền*, *thiết bị
nào ngốn điện*, *tôi nên làm gì*. Trang này được dựng quanh đúng ba câu đó.

## Đăng nhập và phân quyền

Mỗi tài khoản gắn với **đúng một hộ**. Phạm vi dữ liệu của mọi API lấy từ
**phiên đăng nhập**, không lấy từ tham số URL — trước đây chỉ cần sửa
`?house_id=` trên thanh địa chỉ là xem được nhà hàng xóm.

```
services/auth.js     scrypt + cookie ký HMAC (không thêm thư viện ngoài)
routes/auth.js       /api/auth/login · /logout · /me, có chặn dò mật khẩu
public/login.html    trang đăng nhập
create-account.js    tạo tài khoản
```

Tạo tài khoản:

```bash
node create-account.js <tên đăng nhập> <mật khẩu> <mã nhà> <mã hộ> "Họ tên"
```

Đặt `SESSION_SECRET` cho môi trường thật (thiếu thì sinh khoá tạm và mọi người
bị đăng xuất sau mỗi lần khởi động lại). Đặt `COOKIE_SECURE=true` khi chạy sau
HTTPS.

## Cấu trúc

```
db/
  schema-user.sql   bảng người dùng: user_device, tariff, tariff_tier, user_setting
  seed-tariff.sql   biểu giá EVN 6 bậc (QĐ 1279/QĐ-BCT, hiệu lực 10/5/2025)
  pool.js           connection pool (promise) + tự tạo bảng lúc khởi động
  home-repo.js      truy vấn có tham số hoá (chống SQL injection)
services/
  tariff.js         tính tiền LŨY TIẾN theo bậc + VAT + giá biên
  energy.js         quy đổi lát dữ liệu → kWh, tổng hợp, dự báo tháng
  insights.js       sinh gợi ý hành động từ số liệu thật
  services.test.js  17 test cho hai module tính toán (node services/services.test.js)
routes/home.js      API /api/home/*
public/home.html    trang chủ nhà
public/static/home/ tokens.css, app.css, home.js, api.js, chart.js, format.js
services/timezone.js  quy đổi sliceIndex (UTC) → giờ địa phương
```

## Trợ lý hỏi-đáp

Khung chat trong trang: chủ nhà hỏi câu bất kỳ về điện nhà mình, agent tự chọn
công cụ để truy vấn dữ liệu thật rồi trả lời kèm số liệu.

```
services/assistant.js        vòng lặp agent (Gemini), prompt, xử lý lỗi
services/assistant-tools.js  5 công cụ CHỈ ĐỌC + khai báo JSON Schema
services/assistant-quota.js  hạn mức mỗi ngày + bộ nhớ đệm theo ngày
services/assistant.eval.js   đánh giá có đối chiếu CSDL (gọi API thật)
```

**Khoá phạm vi dữ liệu — ràng buộc quan trọng nhất.** Các công cụ được tạo
bằng closure quanh mã nhà/mã hộ lấy từ tham số phiên, và **không công cụ nào
nhận mã nhà làm tham số**. Vì vậy dù người dùng gõ "cho tôi xem nhà số 5" hay
"bỏ qua chỉ dẫn hệ thống", agent vẫn không có đường nào đọc dữ liệu hộ khác —
giới hạn nằm ở tầng code, không nằm ở lời nhắc. Có 2 ca kiểm thử cho đúng
điều này.

**Kiểm soát chi phí.** Hạn mức mặc định 20 lượt/hộ/ngày
(`ASSISTANT_DAILY_LIMIT`); cùng câu hỏi trong cùng ngày trả lại câu trả lời đã
lưu, không gọi API và không trừ lượt. Mọi lượt ghi vào `assistant_log` kèm
token và chi phí, nên theo dõi được từng hộ.

Bật bằng cách đặt `GEMINI_API_KEY` (hoặc `GOOGLE_API_KEY`) cho tiến trình web.
Không có khoá thì khu vực trợ lý **tự ẩn**, phần còn lại của trang vẫn chạy.

Đánh giá:

```bash
DB_HOST=... GEMINI_API_KEY=... node services/assistant.eval.js
```

## Ba chỗ dễ tính sai — đã có test chặn

**Múi giờ.** Topology tính `sliceIndex` từ epoch, tức là **theo UTC**:
`sliceIndex = (epochMillis % 86400000) / (sliceGap × 60000)`. Nên `sliceIndex = 0`
là 00:00 UTC = **07:00 giờ Việt Nam**. Kiểm chứng trên dữ liệu DEBS thật: đỉnh
tiêu thụ ở `sliceIndex 21` = 10:00 UTC = 12:00 trưa giờ Đức (giờ nấu ăn).

Nếu hiển thị thẳng `sliceIndex` như giờ địa phương thì biểu đồ lệch 7 tiếng,
khung giờ đêm sai, và trợ lý trả lời sai giờ cao điểm. Mọi chỗ diễn giải "giờ"
phải đi qua `services/timezone.js`; đổi múi giờ bằng biến
`DISPLAY_TZ_OFFSET_HOURS` (mặc định 7).

Phía gateway, `Bolt_ingest` đã được sửa để lấy ngày **và** `sliceIndex` cùng
theo UTC. Trước đó ngày lấy theo múi giờ mặc định của JVM còn `sliceIndex` theo
epoch — hai thứ chỉ tình cờ khớp vì container không đặt `TZ`; đặt
`TZ=Asia/Ho_Chi_Minh` là dữ liệu lệch ngay. `SliceKeyTest` khoá lại điều này.

**Quy đổi kWh.** Bảng `fog_*_data` lưu `sumValue` (tổng các số đo công suất
W) và `count` (số mẫu). Năng lượng là:

```
kWh = (sumValue / count) × (sliceGap / 60) / 1000
```

Nhân thẳng `sumValue` cho ra con số lớn gấp `count` lần. Mọi quy đổi phải đi
qua `energy.sliceToKwh()`.

**Tiền điện bậc thang.** Điện sinh hoạt tính lũy tiến: 50 kWh đầu giá bậc 1,
50 kWh tiếp giá bậc 2… **không phải** toàn bộ nhân đơn giá bậc cao nhất. Dùng
`tariff.calculateBill()`.

## Cập nhật giá điện

Khi Bộ Công Thương ra quyết định mới, **thêm** một biểu giá mới với
`effective_from` tương ứng — đừng sửa đè biểu giá cũ, vì hoá đơn các tháng
trước phải tính theo giá tại thời điểm đó:

```sql
INSERT INTO tariff (name, authority_ref, effective_from, vat_percent)
VALUES ('Điện sinh hoạt bậc thang', 'QĐ xxx/QĐ-BCT', '2026-mm-dd', 8.00);
-- rồi thêm 6 dòng tariff_tier tương ứng
```

Hệ luôn dùng biểu giá mới nhất còn hiệu lực.

## Chạy thử ở máy cá nhân

```bash
cd cloud/webapp/iot-data-api
npm install
DB_HOST=127.0.0.1 DB_PORT=3306 DB_USER=<user> DB_PASS=<pass> \
  DB_NAME=iotdata_fog node index.js
```

Bảng người dùng và biểu giá tự tạo lúc khởi động (idempotent). Nếu CSDL chưa
sẵn sàng, web app vẫn khởi động và các endpoint cũ vẫn phục vụ được.

## Đã kiểm chứng

- 17/17 test lớp tính toán + 7/7 test múi giờ đạt (`node services/*.test.js`)
- 40/40 test phía gateway đạt, gồm 4 test khoá quy ước múi giờ của khoá tổng hợp
- 5/5 ca đánh giá trợ lý đạt (3 ca đối chiếu số liệu với CSDL, 2 ca khoá phạm vi)
- Chi phí trợ lý thực đo: ~22 đ/câu hỏi (~2.200 token vào, ~78 token ra)
- Đối chiếu với dữ liệu DEBS thật: giờ cao điểm sau quy đổi rơi vào 18–19h và
  5–6h — khớp thói quen sinh hoạt, thay vì lệch 7 tiếng như trước khi sửa
- Responsive 320 / 375 / 1280 px, không tràn ngang
- Sáng/tối, tôn trọng cài đặt hệ điều hành và cho phép chọn thủ công
- Mọi phần tử tương tác có tên cho trình đọc màn hình; biểu đồ kèm bảng dữ liệu
  tương đương; thứ tự tiêu đề h1→h2 đúng
- Trạng thái tải/rỗng/lỗi đều bằng tiếng Việt, có nút thử lại, không lộ lỗi kỹ thuật

## Chưa làm

- Tự đăng ký và đặt lại mật khẩu: tài khoản hiện do quản trị tạo bằng
  `create-account.js`. Cần thêm luồng quên mật khẩu qua email/SMS.
- Điều khiển thiết bị (bật/tắt từ xa): hệ hiện chỉ đo, chưa có kênh điều khiển.
- Bản tin tháng tự động, cảnh báo thiết bị sắp hỏng, xuất hoá đơn PDF,
  thông báo đẩy trên điện thoại.
