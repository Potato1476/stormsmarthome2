# PROMPT — Hoàn thiện đồ án: Web application người dùng + tầng AIOps

**Phạm vi:** hai phần việc độc lập nhau, dùng chung một nền dữ liệu.

| Phần | Nội dung | Mục |
|---|---|---|
| **A** | Nền dữ liệu dùng chung — schema, công thức, bẫy đã kiểm chứng | 1–4 |
| **B** | Web application cho chủ nhà | 5–8 |
| **C** | Cải tiến tầng AIOps theo xu hướng | 9–13 |
| **D** | Tiêu chí hoàn thành chung và bàn giao | 14 |

**Cách thực thi:** làm theo **giai đoạn (phase)**, mỗi giai đoạn có cổng kiểm
riêng. Không làm song song nhiều giai đoạn. Hết mỗi giai đoạn phải chạy test và
báo cáo trước khi sang giai đoạn sau.

| Phase | Việc | Cổng kiểm |
|---|---|---|
| P1 | Đọc và đối chiếu toàn bộ mục 2 với code thật | Báo cáo lệch (nếu có) |
| P2 | Web: thiết bị + bảng điều khiển + biểu đồ (5.1–5.3) | `npm test` + đối chiếu SQL |
| P3 | Web: dự báo, ngưỡng, biểu giá, tài khoản (5.4–5.8) | `npm test` |
| P4 | AIOps: SLO + burn-rate thay cảnh báo ngưỡng thô (mục 10) | replay, so số cảnh báo |
| P5 | AIOps: OpenTelemetry + tracing (mục 11) | trace thật end-to-end |
| P6 | AIOps: RCA có truy xuất + nhân quả (mục 12) | `aiops_rca_eval.py` 11 case |

---

# PHẦN A — NỀN DỮ LIỆU DÙNG CHUNG

> Dán toàn bộ file này cho coding agent.
>
> **Mọi con số và tên trường dưới đây đã được kiểm chứng trên database thật**
> (MySQL `iotdata_fog` trên EC2, sau khi bắn 5 nhà × 10 msg/s trong 6 phút qua
> đủ đường ống Gateway → Cloud, ngày 2026-11-07). Không có mục nào là phỏng đoán.

---

## 0. Bối cảnh

```
house-*.csv → publisher → MQTT(iot-data) → 8 Gateway Storm (biên, gom theo cửa sổ)
    → MQTT cloud → Cloud Storm topology → MySQL iotdata_fog (bảng fog_*)
        → web app Express (cloud/webapp/iot-data-api, cổng 9000)
```

Nhiệm vụ: hoàn thiện web app cho **chủ nhà** theo dõi và quản lý thiết bị điện
trong căn hộ của mình.

---

## 1. LUẬT BẮT BUỘC

1. **Chỉ dùng trường và bảng có thật** ở mục 2. Không thêm cột, không tạo thêm
   bảng `fog_*`, không sửa schema do topology sinh.
2. **Không sinh dữ liệu giả.** Không seed, không mock, không `Math.random()`.
   Màn hình chưa có dữ liệu thì hiện trạng thái rỗng kèm lời giải thích.
3. **Không bịa chức năng.** Trước khi làm, phải chỉ được nó đọc cột nào bảng nào.
   Không truy được về schema thì không làm, và ghi vào mục "đã bỏ".
4. **Phạm vi dữ liệu lấy từ phiên đăng nhập**, không từ tham số URL. Mỗi tài
   khoản gắn đúng một `(house_id, household_id)`.
5. Mâu thuẫn giữa prompt và code thật ⇒ **tin code thật** và báo lại.

---

## 2. SỰ THẬT VỀ DỮ LIỆU

### 2.1. Bản tin thô (MQTT topic `iot-data`) — 7 trường CSV, không header

| Vị trí | Tên | Ví dụ | Ý nghĩa |
|---|---|---|---|
| f[0] | id | `1` | số thứ tự, không dùng |
| f[1] | timestamp | `1377986401` | epoch **giây** |
| f[2] | value | `68.451` | giá trị đo |
| f[3] | property | `0`/`1` | **0 = work (kWh luỹ kế), 1 = load (công suất W)** |
| f[4] | plugId | `11` | ổ cắm = **thiết bị** |
| f[5] | householdId | `0` | căn hộ |
| f[6] | houseId | `0` | toà nhà |

Nguồn: `fog-gateway/.../storm/Spout_rawData.java:88-102`

**Spout loại bỏ `property != 1`.** Toàn hệ **chỉ có công suất W**, tuyệt đối
**không có kWh luỹ kế**. Mọi số kWh phải tự tính từ W (mục 4).

### 2.2. Publisher BIẾN ĐỔI dữ liệu trước khi gửi — đọc kỹ mục này

`send_all.sh` gọi `node index.js -f <file> -s <speed> -b <broker> -t <topic>`,
**không truyền `-o` cũng không `-d`**, nên rơi vào nhánh mặc định
(`~/iot-data-publisher/index.js:193-197`):

```js
values[1] = Math.floor(new Date().getTime()/1000);                       // timestamp := BÂY GIỜ
values[2] = Math.abs(v + v*(Math.random()*0.2-0.1)).toFixed(3);          // value ±10% ngẫu nhiên
```

Hệ quả bắt buộc phải biết:

- **Ngày/giờ trong DB là thời điểm chạy publisher, KHÔNG phải 2013.** File CSV
  gốc có timestamp 2013-08-31→09-01, nhưng publisher ghi đè bằng giờ hiện tại.
  Kiểm chứng: `SELECT DISTINCT year,month,day FROM fog_device_data` → `2026/11/07`.
- **Giá trị W trong DB đã bị nhiễu ±10% ngẫu nhiên**, không phải số gốc của bộ
  dữ liệu. Chỉ chế độ `-o` mới gửi nguyên dòng. Khi viết tài liệu hoặc nhãn trên
  UI, **không được gọi đây là "số đo gốc"** — nó là số đo đã nhiễu hoá.
- Ba chế độ của publisher: `-o` nguyên bản · `-d` dịch timestamp theo số ngày
  tròn · mặc định timestamp = hiện tại. Chế độ nào cũng nhiễu value trừ `-o`.

### 2.3. Bảng do topology ghi — KHÔNG ĐƯỢC SỬA

Nguồn DDL: `fog-cloud/.../functions/FogDB_store.java:38-100`

```
fog_device_data    (houseId, householdId, deviceId, year, month, day,
                    sliceIndex, sliceGap, sumValue, count, updatedAt,
                    event_ts, firstWrittenAt)
                   PK (houseId,householdId,deviceId,year,month,day,sliceIndex,sliceGap)
fog_household_data (houseId, householdId, year, month, day, sliceIndex,
                    sliceGap, sumValue, count, updatedAt)
fog_house_data     (houseId, year, month, day, sliceIndex, sliceGap,
                    sumValue, count, updatedAt)
fog_forecast       (level, keyStr, sliceGap, forecastValue, updatedAt)
```

Ngữ nghĩa đã kiểm chứng:

- **`sumValue`/`count` mang nghĩa KHÁC NHAU tuỳ bảng** — đây là bẫy nặng nhất
  của cả hệ, đã kiểm chứng trên DB thật và trong `Bolt_cloudMerge.java`:

  | Bảng | `sumValue` | `count` | Công suất |
  |---|---|---|---|
  | `fog_device_data` | tổng các **số đo** W | số **mẫu** | `sumValue / count` |
  | `fog_household_data`, `fog_house_data` | Σ công suất TB **từng thiết bị** | số **thiết bị** | **`sumValue`** |

  Code gộp: `acc[1] += devAvg; acc[0] += 1;` (`rollupToHousehold()`).
  Ví dụ thật bảng thiết bị: `deviceId=11, sliceGap=1, sliceIndex=308,
  sumValue=3072.07, count=6` → `512.01 W`. Ví dụ thật bảng hộ (hộ 0/0, lát 30
  phút): `count=10` thiết bị, `sumValue≈290` → cả hộ **290 W**, không phải 29 W.

  **Áp `sumValue/count` lên bảng gộp là chia tổng cho số thiết bị** — hoá đơn
  thấp hơn thực tế đúng bằng số thiết bị lần. Web app cũ dính đúng lỗi này,
  bị `seed-demo.js` che (dữ liệu giả sinh dòng hộ theo kiểu bảng thiết bị).
  Đã sửa bằng `energy.fromRollup()` áp tại `home-repo.getHouseholdSlices()`.
  **Bất biến bắt buộc kiểm:** kWh cả hộ = Σ kWh các thiết bị của hộ.
- `count` rất nhỏ (**2–6 mẫu** cho lát 1 phút ở tốc độ 10 msg/s/nhà). Đừng giả
  định mỗi lát có hàng trăm mẫu.
- `sumValue = 0` với `count > 0` là **thiết bị đang tắt (0 W)** — dữ liệu có
  thật, không phải thiếu. Phân biệt với **không có dòng nào** = thiếu dữ liệu.
- `sliceGap` = độ dài lát, **phút**. Giá trị **thật có trong DB: 1, 5, 10, 15,
  20, 30, 60, 120** (tám mức). Chú ý: `.env.gateway` chỉ khai
  `GATEWAY_WINDOWS=1,5,10,15,20,30` — hai mức **60 và 120 do tầng Cloud sinh
  thêm**. Đừng lấy danh sách từ file env.
- `sliceIndex` = chỉ số lát **trong ngày** = `timeInDay / (sliceGap*60000)`
  (`Bolt_ingest.java:184`) ⇒ miền `0 .. (1440/sliceGap - 1)`. Ví dụ thật:
  `sliceGap=1` → `sliceIndex` 303–308; `sliceGap=30` → `sliceIndex` 10.
- `deviceId` ở DB = `plugId` ở bản tin thô.
- **`deviceId` KHÔNG unique toàn cục.** Nhiều căn hộ cùng có `deviceId` 0,1,2…
  **Luôn phải scope theo `(houseId, householdId)`** trong mọi truy vấn và mọi
  khoá React/DOM. Đây là lỗi dễ gây lẫn dữ liệu giữa các nhà.
- `year/month/day` là **VARCHAR** (`'2026'`,`'11'`,`'07'`) — zero-pad, so sánh
  dạng chuỗi, đừng so như số.
- **`year/month/day/sliceIndex` đều theo GIỜ UTC**
  (`Instant.ofEpochSecond(ts).atZone(ZoneOffset.UTC)`, `Bolt_ingest.java:174`).
  ⇒ `sliceIndex = 0` là 00:00 UTC = **07:00 giờ Việt Nam**. Dùng lại
  `services/timezone.js` (`DISPLAY_TZ_OFFSET_HOURS`, mặc định 7), **đừng cộng
  trừ giờ rải rác trong code**. Hệ quả: một ngày theo giờ Việt Nam **vắt qua hai
  giá trị `day`** trong DB — truy vấn theo ngày địa phương phải lấy cả hai rồi cắt.
- `event_ts`, `firstWrittenAt`, `updatedAt` là **mốc hạ tầng để đo hệ thống** —
  không đem ra cho người dùng, không dùng làm thời gian sinh hoạt.

### 2.4. `fog_forecast` — cấu trúc thật, khác với suy đoán thông thường

`keyStr` là khoá ghép **bao gồm cả lát thời gian**, không phải khoá thiết bị ổn định:

| level | định dạng `keyStr` | ví dụ thật |
|---|---|---|
| `device` | `houseId:householdId:deviceId:year:month:day:sliceIndex` | `0:0:11:2026:11:07:304` |
| `household` | `houseId:householdId:year:month:day:sliceIndex` | `0:0:2026:11:07:10` |
| `house` | `houseId:year:month:day:sliceIndex` | `0:2026:11:07:303` |

- `sliceGap` trong `fog_forecast` chỉ có **1, 5, 10, 15, 20, 30** (không có 60/120).
- Đây là **giá trị dự báo cho từng lát**, không phải "dự báo ngày mai". Trình bày
  đúng bản chất: so sánh dự báo với thực đo của cùng lát.
- **Rất nhiều dòng có `forecastValue = 0`** (ví dụ `0:0:0:...` toàn 0). Phải xử lý
  0 như giá trị thật, và không vẽ biểu đồ dự báo nếu toàn 0.
- **KHÔNG dùng dòng `level='household'`/`'house'`.** `Bolt_cloudMerge.forecastAndSave()`
  lấy `cs[1]/cs[0]` cho mọi level, mà ở bảng gộp `cs[0]` là số thiết bị — nên dòng
  mức hộ là dự báo của **trung bình MỘT thiết bị**. Đo thật (hộ 0/0, lát 10, 30 phút):
  `household = 28,83` · `Σ device = 288,25` · thực đo cả hộ `288,26`.
  ⇒ Dự báo cả hộ = **Σ dự báo mức thiết bị**. Topology cố ý giữ đối xứng với
  `Bolt_forecast` của bản Monolithic (để so sánh hiệu năng) nên không sửa ở Java.

### 2.5. Bảng của web app — tạo/sửa thoải mái

Nguồn: `cloud/webapp/iot-data-api/db/schema-user.sql` (index.js tự chạy, idempotent)

```
account      (account_id, username, password_hash, full_name, house_id,
              household_id, role, created_at, last_login_at)
             password_hash dạng "scrypt$<salt hex>$<hash hex>"
user_device  (house_id, household_id, device_id, name, category, room,
              rated_watt, is_essential, updated_at)
tariff       (tariff_id, name, authority_ref, effective_from, vat_percent)
tariff_tier  (tariff_id, tier_no, kwh_from, kwh_to, price_vnd)
assistant_log(id, house_id, household_id, ask_date, question_hash, question,
              answer, tools_used, input_tokens, output_tokens, cost_usd,
              from_cache, created_at)
user_setting (house_id, household_id, display_name, monthly_budget_vnd,
              alert_power_watt, tariff_id, updated_at)
```

`user_device` là chỗ **duy nhất** gắn danh tính người-đọc-được cho `deviceId`.

### 2.6. Cấu trúc nhà thật trong dữ liệu

`SHOW TABLES` trên DB thật trả về **đúng 10 bảng**: 4 bảng `fog_*` + 6 bảng trên.

- Một `houseId` là **toà nhà**, chứa nhiều `householdId` (căn hộ).
- Số thiết bị mỗi căn hộ **không đều**: đo thật trên `houseId=0` cho
  `householdId` 0→7 lần lượt có **10, 12, 7, 4, 3, 3, 13, 9** thiết bị.
  UI phải chịu được từ 3 đến 13+ thiết bị, không hard-code số lượng.
- `deviceId` không liên tục (ví dụ household 0 có `0,2,3,4,5,6,7,8,9,11` —
  thiếu 1 và 10). **Không giả định dãy liên tục từ 0.**

### 2.7. ĐÃ KIỂM CHỨNG LÀ KHÔNG TỒN TẠI

`iot-db.js` (code cũ) đọc/ghi **bốn bảng không có trong database**:

| Bảng | Ai tạo | Ai đọc/ghi |
|---|---|---|
| `device_notification` | chỉ `seed-demo.js` | `/api/getdevicenotification` |
| `household_notification` | không ai | `/api/gethouseholdnotification` |
| `house_notification` | không ai | `/api/gethousenotification` |
| `forecast_meta_data` | không ai (DDL bị comment ở `iot-db.js:54`) | `/api/getforecastmetadata` + INSERT lúc khởi động — **lỗi âm thầm mỗi lần chạy** |

Topology **không ghi vào bảng nào trong bốn bảng này**. ⇒ **Không xây tính năng
nào dựa vào chúng.** Nếu sửa, chỉ sửa theo hướng trả về rỗng một cách tử tế,
**không được tạo bảng rồi seed**.

**Lỗi bảo mật kèm theo:** 11 câu SQL trong `iot-db.js` nối chuỗi trực tiếp tham
số từ URL (`where house_id="${house_id}" ... limit ${offset}, ${limit}`) ⇒ SQL
injection. Code mới **bắt buộc** dùng placeholder `?` của `mysql2`. Ba endpoint
notification là ứng viên sửa tự nhiên: vừa đọc bảng không tồn tại vừa bị chèn.

Cảnh báo tới người dùng phải tính **tại chỗ** từ `fog_*` so với
`user_setting.alert_power_watt` và `user_device.rated_watt`.

---

## 3. CÁI ĐÃ CÓ — mở rộng, không viết lại

- `index.js` — Express + socket.io + pm2, cổng 9000, tự chạy `schema-user.sql`
- `routes/auth.js` — `GET /me`, `POST /login`, `POST /logout`
- `routes/home.js` — `GET /summary` `/devices` `/timeline` `/insights` `/alerts`
  `/settings` `/assistant/status`; `PUT /devices/:deviceId` `/settings`;
  `POST /assistant/ask`
- `services/` — `energy.js`, `tariff.js`, `insights.js`, `timezone.js`,
  `auth.js`, `assistant*.js`; test có sẵn: `services.test.js`, `timezone.test.js`
- `public/home.html`, `public/login.html`, `public/static/home/`
  (`api.js`, `app.css`, `chart.js`, `format.js`, `home.js`, `tokens.css`)
- API cũ trong `index.js` (`/api/query`, `/api/getmeta`, `/api/queryforecast`,
  `/api/querybyweek`, …) — **giữ nguyên**, trừ ba endpoint notification ở mục 2.7

Ràng buộc kỹ thuật: **Node 22** (`Dockerfile`), Express 4, `mysql2`, vanilla JS
phía client (không framework), pm2. `@google/genai` yêu cầu Node ≥ 22.

---

## 4. CÔNG THỨC — chỗ dễ sai nhất

```
avg_watt  = sumValue / count            bảng thiết bị (count = 0 ⇒ bỏ lát, KHÔNG coi là 0 W)
avg_watt  = sumValue                    bảng hộ/nhà — count là số thiết bị, xem mục 2.3
kwh_slice = avg_watt × (sliceGap / 60) / 1000
```

kWh là **tích phân xấp xỉ công suất theo thời gian**, phải ghi rõ trên UI là số
**ước tính từ công suất**, không phải số đọc công tơ.

**Tổng theo ngày/tuần/tháng: chỉ dùng MỘT `sliceGap` duy nhất** cho cả phép
tính. Tám mức 1/5/10/…/120 phút **cùng phủ một quãng thời gian** — trộn lại là
đếm trùng và tiền điện sẽ sai nhiều lần.

**Tiền điện bậc thang:** lấy `tariff` còn hiệu lực mới nhất
(`effective_from <= ngày cuối kỳ`), hoặc `user_setting.tariff_id` nếu có; luỹ
tiến qua `tariff_tier` theo `kwh_from`/`kwh_to` (`kwh_to IS NULL` = bậc cuối);
cộng VAT `vat_percent`. **Không hard-code giá điện.**

---

# PHẦN B — WEB APPLICATION CHO CHỦ NHÀ

## 5. TÍNH NĂNG CẦN LÀM — mỗi mục kèm nguồn dữ liệu

### 5.1. Danh sách & hồ sơ thiết bị
- `SELECT DISTINCT deviceId FROM fog_device_data WHERE houseId=? AND householdId=?`
- LEFT JOIN `user_device` lấy `name/category/room/rated_watt/is_essential`
- Chưa đặt tên ⇒ hiện `Thiết bị #<deviceId>`, **không bịa tên**
- Sửa được 5 trường trên (ghi `user_device`); mở rộng `PUT /devices/:deviceId`

### 5.2. Bảng điều khiển tiêu thụ
- Công suất mới nhất mỗi thiết bị: lát `(year,month,day,sliceIndex)` lớn nhất
  với `sliceGap=1`, giá trị `sumValue/count`
- Điện năng & tiền theo ngày/tuần/tháng: mục 4, từ `fog_device_data` (thiết bị)
  và `fog_household_data` (cả hộ)
- Xếp hạng tiêu thụ giữa các thiết bị cùng kỳ

### 5.3. Biểu đồ theo thời gian
- Chọn `sliceGap` theo độ phóng: ngày → 1 hoặc 5; tuần/tháng → 30 hoặc 60
- Trục X dựng từ `year/month/day/sliceIndex` + `sliceGap`, **quy đổi về giờ
  địa phương** qua `timezone.js`
- Lát thiếu ⇒ **ngắt đường**, không nội suy, không điền 0 (vì 0 là giá trị thật)

### 5.4. Dự báo
- Đọc `fog_forecast`, ghép `keyStr` theo đúng định dạng từng `level` (mục 2.4)
- Đối chiếu dự báo vs thực đo **trên cùng `sliceIndex` và cùng `sliceGap`**
- Không có dòng khớp, hoặc toàn `0` ⇒ ẩn mục dự báo, **không tự tính thay**

### 5.5. Ngưỡng và ngân sách
- `user_setting.alert_power_watt`, `monthly_budget_vnd`, `tariff_id`
- Cảnh báo tính tại chỗ: `avg_watt` của lát vượt ngưỡng; hoặc tiền dự kiến vượt
  ngân sách; hoặc `avg_watt` vượt `user_device.rated_watt`

### 5.6. Biểu giá điện
- **CRUD chỉ cho `role='admin'`, KHÔNG phải `'owner'`.** Bảng `tariff` dùng chung cho
  mọi hộ, còn mọi tài khoản mặc định `role='owner'` (`services/auth.js`) — cho owner
  sửa thì bất kỳ chủ hộ nào cũng đổi được giá điện của mọi hộ khác. Chủ hộ chỉ
  **chọn** biểu giá qua `user_setting.tariff_id`. (Đã làm: `routes/admin.js`.)
- Mọi chỗ tính tiền phải dùng `repo.getTariffForHousehold()` — bản cũ gọi thẳng
  `getActiveTariff()` nên lựa chọn của chủ hộ được lưu mà không bao giờ được dùng.
- Biểu giá mới có `effective_from` mới nhất **tự trở thành mặc định của mọi hộ**
  chưa chọn riêng — đúng thiết kế, nhưng quản trị viên phải biết.
- Kiểm hợp lệ trước khi lưu (`tariff.validateTiers`): bậc liền từ 0, không hở,
  không chồng, bậc cuối không có trần; ghi biểu giá + bậc trong một transaction.
- Hiện `authority_ref` để truy nguồn

### 5.7. Tài khoản
- Dùng `routes/auth.js` có sẵn; scrypt đúng định dạng `scrypt$<salt>$<hash>`
- Mỗi tài khoản chỉ thấy `(house_id, household_id)` của mình

### 5.8. Trợ lý (nếu bật)
- `services/assistant*.js` + `assistant_log` (hạn mức + cache theo ngày) đã có
- Thiếu `GEMINI_API_KEY`/`GOOGLE_API_KEY` ⇒ **app vẫn chạy bình thường**, chỉ
  trả lỗi `NO_KEY` khi có người hỏi

---

## 6. NGOÀI PHẠM VI CỦA PHẦN B — không được làm

- **Bật/tắt, điều khiển, hẹn giờ thiết bị.** Đường dữ liệu **một chiều**
  (cảm biến → gateway → cloud → DB). Không có kênh lệnh xuống thiết bị, không có
  bảng trạng thái bật/tắt. "Quản lý" ở đây = **quản lý hồ sơ, ngưỡng, phân tích**.
  UI nên nói rõ "chỉ theo dõi".
- **kWh đọc từ công tơ** — `property=0` bị spout loại, không tồn tại.
- **Mọi thứ dựa vào `device_notification`** (mục 2.7).
- **Suy đoán hãng/model/loại thiết bị** từ `deviceId`.
- **So sánh với nhà lân cận, chi phí carbon, gợi ý dựa trên dữ liệu không có.**
- **Gọi số liệu là "dữ liệu đo gốc"** — nó đã bị nhiễu ±10% (mục 2.2).

---

## 7. TIÊU CHÍ HOÀN THÀNH PHẦN B

1. `npm test` xanh. (Lưu ý: ban đầu `package.json` để `"test": "echo Error && exit 1"`
   — đã sửa thành chạy `services/services.test.js` + `services/timezone.test.js`,
   baseline **24 test đạt**.) Thêm test cho công thức kWh/tiền, biên `sliceIndex`, và
   quy đổi múi giờ vắt ngày.
2. Không có `Math.random`, `mock`, `fake`, `sample data`, `TODO` trong code mới.
3. Mỗi endpoint mới có một dòng chú thích nêu **bảng và cột** nó đọc.
4. Đối chiếu UI với SQL. Lệnh kiểm (DB thật, đã chạy được):
   ```bash
   docker exec cloud-mysql mysql -uroot -p<pass> iotdata_fog -t -e "
     SHOW TABLES;
     SELECT sliceGap, COUNT(*) FROM fog_device_data GROUP BY sliceGap ORDER BY sliceGap;
     SELECT DISTINCT year,month,day FROM fog_device_data;
     SELECT level, COUNT(*) FROM fog_forecast GROUP BY level;
     SELECT houseId, householdId, COUNT(DISTINCT deviceId) FROM fog_device_data
       GROUP BY houseId, householdId;"
   ```
   Số liệu tham chiếu đã đo (5 nhà, 6 phút): `fog_device_data` 4195 dòng,
   `fog_household_data` 574, `fog_house_data` 70, `fog_forecast` 4145
   (device 3769 / household 525 / house 65).
5. Màn hình khi DB rỗng: không trắng, không vỡ, có câu giải thích.
6. Báo lại danh sách những thứ **đã bỏ** vì dữ liệu không đỡ được.

---

## 8. CÁCH LÀM VIỆC PHẦN B

Trước khi code, đọc lại nguồn thật và báo nếu lệch so với mục 2:

```bash
sed -n 30,110p fog-cloud/src/main/java/com/storm/iotdata/fog/functions/FogDB_store.java
sed -n 150,200p fog-gateway/src/main/java/com/storm/iotdata/fog/storm/Bolt_ingest.java
sed -n 85,105p  fog-gateway/src/main/java/com/storm/iotdata/fog/storm/Spout_rawData.java
cat cloud/webapp/iot-data-api/db/schema-user.sql
sed -n 175,200p ~/iot-data-publisher/index.js
```

Làm từng tính năng: nêu nguồn dữ liệu → code → test → chạy test. Không làm hàng
loạt rồi mới kiểm.

---

# PHẦN C — CẢI TIẾN TẦNG AIOPS

## 9. SỰ THẬT VỀ TẦNG AIOPS HIỆN CÓ

Mã nguồn: `fog-monitoring/aiops/` · service `fog-aiops` + `fog-rca`
(compose profile `adaptive`) · python env `.venv-aiops/bin/python`

```
aiops/monitor.py   Monitor  — poll Prometheus theo đặc tả tín hiệu
aiops/baseline.py  Analyze  — EWMA mean/var (West 1979) + CUSUM
aiops/forecast.py  Analyze  — Holt level+trend, ước lượng còn bao lâu chạm ngưỡng
aiops/analyze.py   Analyze  — 4 lớp: guard → z-score → CUSUM → forecast
aiops/plan.py      Plan     — hysteresis 2 phiếu leo / 8 phiếu hạ
aiops/policy.py    Plan     — chiến lược phân bố reactive | proactive (4 núm)
aiops/execute.py   Execute  — MQTT topic fog-control + Slack incident
aiops/correlate.py AIOps    — sự kiện thô → incident OPEN/RESOLVE, có noise_reduction()
aiops/knowledge.py Knowledge— baseline persist + decisions/incidents JSONL ở /data
aiops/engine.py    vòng lặp chính + exporter /metrics cổng 9109
aiops/edge_detector.py  bản Python đối chiếu AnomalyDetector.java (dùng cho replay)
aiops/rca.py       vòng chậm — LLM agent 4 tool chỉ đọc (Gemini/Claude qua env)
aiops/rca_daemon.py  service fog-rca — watch incidents.jsonl → agent → Slack
tests/test_engine.py  28 test đang xanh — KHÔNG được làm đỏ
```

### 9.1. Sáu tín hiệu đang theo dõi — PromQL thật trong `monitor.py`

```promql
max(fog_gateway_store_queue_size)                      # queue_depth
max(fog_gateway_flush_latency_ms)                      # flush_latency_ms
sum(rate(fog_gateway_mqtt_published_total[2m]))        # msg/s
sum(rate(fog_gateway_tuples_processed_total[2m]))      # tuple/s
max(bolts_process_latency)                             # capacity cloud
sum(rate(topology_stats_failed[2m]))                   # fail/s
```

**BẪY TÊN METRIC — đã kiểm chứng trên TSDB thật, đừng "sửa lại":**
exporter `mr4x2/stormexporter:v1.2.2` **tráo tên hai metric**:

- metric tên `bolts_process_latency` **chứa giá trị CAPACITY** (gauge 0..1)
- metric tên `bolts_capacity` **chứa giá trị LATENCY** (ms)

Dùng `bolts_process_latency` cho capacity là **đúng**. Đổi sang `bolts_capacity`
sẽ ghi nhầm latency (idle vẫn ra 2..38, vô nghĩa).

### 9.2. Hợp đồng điều khiển — 4 núm, 3 mode

`policy.py` publish lên topic `fog-control` (retained). Mode: `NORMAL` /
`DEGRADED` / `CRITICAL`. Bốn núm:

```python
NORMAL_ACTIONS = {"flush_mult": 1, "gzip_level": 6, "windows": "all", "drain": "always"}
# WAN/queue ốm  → {"gzip_level": 9, "windows": "coarse", "drain": "normal_only"}
# Cloud yếu     → flush_mult = 2 (DEGRADED) hoặc 4 (CRITICAL)
```

**Gateway đọc hợp đồng này. Không được đổi tên núm hay thêm núm mới** mà không
sửa đồng bộ phía Java — nếu đổi, phải nêu rõ file Java nào cần sửa.

### 9.3. Metric tầng AIOps tự phơi (cổng 9109, `engine.py`)

```
fog_aiops_mode                    gauge   NORMAL=0 DEGRADED=1 CRITICAL=2
fog_aiops_incidents_total         counter
fog_aiops_raw_events_total        counter
fog_aiops_signal_value{signal=}   gauge
fog_aiops_signal_z{signal=}       gauge
```

**Thêm metric mới phải theo đúng tiền tố `fog_aiops_`** và khai `# TYPE`.

### 9.4. Cảnh báo Prometheus hiện có — `fog-monitoring/prometheus/alert-rules.yml`

Đúng **4 luật, đều là ngưỡng thô**:

```promql
up{tier="gateway"} == 0 and max_over_time(up{tier="gateway"}[15m]) == 1   # GatewayDown
sum by (gateway_id) (fog_gateway_store_queue_size) > 10                   # OfflineQueueGrowing
sum(rate(topology_stats_failed[5m])) > 50                                 # CloudTupleFailures
up{job="cloud-storm-exporter"} == 0                                       # CloudExporterDown
```

### 9.5. Công cụ đo đã có — DÙNG LẠI, đừng viết mới

```
tools/aiops_replay.py         replay offline engine trên dữ liệu đã ghi
tools/aiops_policy_replay.py  so sánh policy reactive vs proactive
tools/aiops_benchmark.py      benchmark engine
tools/aiops_ml_benchmark.py   benchmark detector (đối chứng IForest/HST)
tools/aiops_rca_eval.py       đánh giá RCA agent, 11 case có nhãn, ~$0,11
tools/kb_aiops.sh             kịch bản AIOps
tools/kb_aiops_campaign.sh    chạy nhiều lần, gộp kết quả
tools/kb_chaos.sh             tiêm sập tiến trình
tools/kb_adapt.sh             đo hiệu quả closed-loop
tools/measure_ramp.sh         đo ramp đối xứng fog/mono
tools/compare_pi_vs_sim.py    so 1 lần chạy với đường bao baseline nhiều lần chạy
```

### 9.6. GIỚI HẠN THỐNG KÊ — bắt buộc tuân thủ khi báo cáo kết quả

Đo trên baseline 9 lần chạy (`results/remeasure/kb1a` 5 lần, `kb1b` 4 lần), độ
dao động **giữa các lần chạy** của chính hệ khi không đổi gì:

| Metric | max/min giữa các lần chạy | Kết luận được với n=1? |
|---|---|---|
| `tup_per_s` throughput | 1,0–1,1× | **Được** |
| `wan_kb_per_min` | 1,2–1,3× | **Được** |
| `gwcap_max` | 2× | Được nếu lệch > 2× |
| `cap_max` cloud | có lần = 0 | Không |
| `lat_p95_ms` độ trễ | **tới 9.070×** | **Không** |

⇒ **Cấm tuyên bố cải thiện độ trễ dựa trên 1 lần chạy.** Muốn kết luận trục độ
trễ phải ≥ 3 lần chạy, và phải báo cả min/median/max, không chỉ một con số.
Dùng `tools/compare_pi_vs_sim.py` làm khuôn so sánh.

---

## 10. PHASE P4 — SLO, error budget và cảnh báo burn-rate

**Vấn đề:** 4 luật ở mục 9.4 là ngưỡng cố định. `queue > 10` không nói được
"hệ có đang vi phạm cam kết với người dùng hay không".

**Phải làm:**

1. Định nghĩa SLI/SLO thành **file cấu hình**, không hard-code. Chỉ dùng SLI đo
   được từ metric đã có ở mục 9.1/9.3. Ví dụ hợp lệ:
   - *Tươi dữ liệu*: tỷ lệ chu kỳ có `fog_gateway_store_queue_size == 0`
   - *Không mất dữ liệu*: `rate(fog_gateway_mqtt_published_total) / rate(fog_gateway_flush_total)`
   - **Không** định nghĩa SLO về độ trễ end-to-end cho tới khi P5 xong — hiện
     chưa đo được đáng tin (mục 9.6).
2. Sinh luật Prometheus **burn-rate hai cửa sổ** (ngắn 5m + dài 1h), ngưỡng
   14,4× cho sự cố nhanh và 6× cho sự cố âm ỉ, kèm `for:` chống nhiễu.
3. Thêm metric `fog_aiops_slo_*` vào exporter 9109 theo đúng quy ước 9.3.
4. **Giữ nguyên 4 luật cũ** song song, gắn label `legacy="true"` để so sánh.

**Cổng kiểm P4:** chạy `tools/aiops_replay.py` trên dữ liệu đã ghi, báo bảng:
số cảnh báo luật cũ vs burn-rate, số cảnh báo trùng, số sự cố thật bị bỏ sót.
Không được dùng dữ liệu mới sinh ra để tự chứng minh.

---

## 11. PHASE P5 — OpenTelemetry và tracing phân tán

**Vấn đề đã đo:** độ trễ hiện không đo được đáng tin (mục 9.6). Thêm vào đó,
`measure_ramp.sh` phải ghi chú rằng `complete_latency` **không dùng được** vì
topology phát tuple không anchor, còn `bolts_execute_latency` là gauge trung
bình all-time mà exporter chỉ làm mới ~60 s.

**Phải làm:**

1. Nhúng OpenTelemetry SDK (Java) vào `fog-gateway` và `fog-cloud`. Span tối
   thiểu: `ingest` (nhận bản tin thô) → `aggregate` → `flush` → `publish`
   (biên); `consume` → `merge` → `db_write` (mây). Truyền `trace_id` qua
   **MQTT user property hoặc trường trong payload** — phải nêu rõ chọn cách nào
   và vì sao, vì nó làm thay đổi định dạng bản tin giữa hai tầng.
2. OTel Collector cạnh Prometheus; backend Jaeger **hoặc** Tempo.
3. **Sampling 1–5%**, cấu hình được. Lý do bắt buộc: thiết bị biên là lớp
   1 GB RAM / 1 vCPU; tracing 100% sẽ làm sai lệch chính số liệu đang đo.
4. Đo chi phí của chính tracing: chạy ramp có và không có tracing, báo chênh
   lệch `tup_per_s` và RAM. Nếu tracing làm giảm throughput > 5% thì hạ sampling.

**Cổng kiểm P5:** chụp một trace hoàn chỉnh đi hết biên → mây → DB, kèm bảng
phân tách độ trễ theo chặng. Đây là thứ bản hiện tại **không có**.

**Không được:** thay thế hay xoá metric Prometheus hiện có; đổi tên metric ở
mục 9.1; bỏ ghi chú về bẫy tráo tên.

---

## 12. PHASE P6 — RCA có truy xuất và suy luận nhân quả

**Vấn đề:** `knowledge.py` chỉ **ghi** JSONL nối tiếp, không có truy xuất. Agent
mỗi lần chẩn đoán đều bắt đầu từ số không, không học từ 11 sự cố đã gán nhãn.
Và phản biện nặng nhất với RCA bằng LLM là "nó chỉ kể một câu chuyện nghe hợp lý".

**Phải làm, hai phần tách biệt:**

1. **Truy xuất (RAG):** thêm `KnowledgeStore.search_similar(incident, k)` —
   nhúng vector hoặc đối sánh đặc trưng trên các incident cũ, trả k ca giống
   nhất để đưa vào ngữ cảnh agent. Phải đo được: chi phí USD/báo cáo trước và
   sau (hiện tại **0,009 USD**, trung bình 40 s).
2. **Nhân quả:** trước khi gọi LLM, xếp hạng nguyên nhân bằng kiểm định trên
   chuỗi 6 tín hiệu ở mục 9.1 (Granger hoặc PC algorithm trên đồ thị phụ thuộc
   thành phần). LLM **chỉ diễn giải** danh sách đã có bằng chứng thống kê, không
   tự do phỏng đoán. Ghi cả bằng chứng vào báo cáo để người đọc kiểm lại được.

**Cổng kiểm P6:** chạy `tools/aiops_rca_eval.py` trên **đúng 11 case có nhãn**
(gồm 2 ca nhiễu lành thử báo động giả), báo bảng so sánh ba cấu hình:
LLM đơn thuần · LLM + RAG · LLM + RAG + nhân quả — theo số ca đúng, chi phí USD,
thời gian. Bản hiện tại đạt **11/11**; nếu cấu hình mới thấp hơn thì nói thẳng
là không cải thiện, **không được chỉnh tập test cho vừa kết quả**.

---

## 13. NGOÀI PHẠM VI CỦA PHẦN C

- **eBPF** cho quan sát biên — quá nặng cho lớp thiết bị 1 GB RAM.
- **Tương quan cảnh báo** — `correlate.py` đã làm, có `noise_reduction()`.
- **Hành động tự động mới** ngoài 4 núm ở mục 9.2 nếu chưa sửa phía Java.
- **Học liên kết (federated learning)** — ngoài phạm vi đồ án, nêu như hướng mở.
- **Mọi tuyên bố cải thiện độ trễ với n=1** (mục 9.6).

---

# PHẦN D — BÀN GIAO

## 14. TIÊU CHÍ HOÀN THÀNH CHUNG

1. `npm test` (web) và `.venv-aiops/bin/python -m pytest fog-monitoring/aiops/tests`
   đều xanh. **28 test engine đang xanh — không được làm đỏ.**
2. Không có `Math.random`, `mock`, `fake`, `sample data`, `TODO` trong code mới
   (trừ chỗ publisher vốn đã nhiễu hoá — mục 2.2, không sửa).
3. Mỗi endpoint/module mới có một dòng chú thích nêu **bảng/metric và cột** nó đọc.
4. Mỗi phase có một file kết quả trong `results/` kèm **lệnh tái lập**.
5. Mọi con số trong báo cáo phải nêu **n (số lần chạy)**. Trục nào n=1 thì ghi rõ
   "chưa kết luận được" theo mục 9.6.
6. Cuối cùng báo cáo ba danh sách: **đã làm** · **đã bỏ và vì sao** ·
   **đã phát hiện sai trong prompt này** (nếu có — tin code thật hơn prompt).
