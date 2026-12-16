# TÀI LIỆU BÀN GIAO SẢN PHẨM
## Hệ giám sát năng lượng smart-home kiến trúc Fog–Cloud, vận hành bằng AIOps

*Bản 1.0 · 07/2026 · Bản xem trực quan có sơ đồ: xem Artifact kèm theo · Số liệu đối chiếu: `results/remeasure/`*

Hệ thu thập điện năng theo thời gian thực từ các hộ gia đình, phân tích ngay tại thiết bị biên đặt trong nhà, và chỉ đẩy dữ liệu đã tổng hợp lên đám mây. Ba nhóm người dùng, ba giao diện khác nhau — và một nguyên tắc xuyên suốt: **mất mạng thì nhà vẫn được bảo vệ**.

---

## 1. Ai dùng cái gì

Khách hàng không dùng "hệ thống" — mỗi vai trò chạm vào đúng một vài thứ. Đây là toàn bộ bề mặt sản phẩm.

### Hộ gia đình (người dùng cuối, 40 nhà)
| Điểm chạm | Mô tả | Địa chỉ kỹ thuật |
|---|---|---|
| Web theo dõi điện năng | Biểu đồ tiêu thụ theo thiết bị/hộ/nhà, theo tuần, kèm dự báo và lịch sử thông báo | `<máy chủ mây>:9000` (`iot-data-api`) |
| Cảnh báo an toàn điện | Mỗi nhà một kênh Slack riêng; quá tải/chập điện báo trong <1 s | `fog-gateway/config/alert-routes.json` |
| Tự động hoá tại nhà | Thiết bị nghe kênh MQTT nội bộ để tự ngắt aptomat — **chạy cả khi mất Internet** | topic `fog-alerts/<house_id>` @ broker local |

### Kỹ sư vận hành (quản trị cụm, 1–2 người)
| Điểm chạm | Mô tả | Địa chỉ kỹ thuật |
|---|---|---|
| Bảng giám sát Grafana | Thông lượng, độ trễ, hàng đợi, sức khoẻ từng gateway | `localhost:3000` (admin/admin) |
| Kênh Slack sự cố | Hệ tự mở/tự đóng phiếu sự cố kèm bằng chứng số liệu | webhook admin trong `.env.gateway` |
| Báo cáo chẩn đoán AI | Bản tường trình tiếng Việt sau mỗi sự cố: dòng thời gian, nguyên nhân gốc, khuyến nghị | service `fog-rca` → Slack |

### Kỹ thuật triển khai (cài đặt & bảo trì)
| Điểm chạm | Mô tả |
|---|---|
| Triển khai một lệnh | Docker Compose, profile `multi`/`single`/`adaptive` |
| Bộ kịch bản nghiệm thu | `tools/kb2_offline_recovery.sh`, `tools/kb_aiops_campaign.sh`, `tools/kb_chaos.sh` |
| Số liệu thô Prometheus | `localhost:9090`; metrics tầng AIOps tại `:9109` |

---

## 2. Sơ đồ hệ thống

```
TRONG NHÀ    [Ổ cắm thông minh] ─── đo công suất từng thiết bị
             [Bộ ngắt tự động]  ◄── nghe topic fog-alerts/<nhà>       ★ điểm chạm
                     │ mạng nội bộ trong nhà
                     ▼
BIÊN         [Bộ thu phát nội bộ :1883]
(8 gateway)  [Máy xử lý biên :9091–9099] ─ tổng hợp 6 khung thời gian
                                          ─ phát hiện bất thường tức thì (<1 s)
                                          ─ nén + đẩy lên mây mỗi 60 s
             [Hàng đợi dự phòng trên đĩa] ─ mất mạng thì ghi, có mạng thì gửi bù
                     │
        ═════════════╪═════════ INTERNET (chỉ dữ liệu đã tổng hợp, đã nén) ═════════
                     ▼
ĐÁM MÂY      [Máy gộp dữ liệu] → [Kho dữ liệu :3306] → [Dịch vụ web :9000]  ★ điểm chạm
                     │
                     │ số liệu vận hành thu về mỗi 15 s
                     ▼
VẬN HÀNH     [Bảng giám sát :3000]              ★ điểm chạm
(AIOps)      [Bộ điều khiển tự thích ứng]  ─ học mức bình thường, tự chỉnh phân bố
             [Trợ lý chẩn đoán AI]         ─ báo cáo tiếng Việt   ★ điểm chạm
```

★ = nơi con người thực sự nhìn vào hoặc thao tác. Mọi thứ còn lại chạy ngầm.

---

## 3. Luồng chạy thường ngày

Từ lúc một thiết bị điện bật lên đến lúc chủ nhà nhìn thấy số liệu:

1. **Ổ cắm gửi số đo** — phát công suất liên tục vào bộ thu phát trong nhà. Dữ liệu chưa rời khỏi nhà.
2. **Gateway biên xử lý ngay** — cộng dồn theo 6 khung thời gian (1, 5, 10, 15, 20, 30 phút), đồng thời soi từng số đo tìm bất thường. Toàn bộ nằm trong nhà, không cần Internet.
3. **Nếu có nguy hiểm — báo động tức thì** — quá tải, chập điện, cảm biến kẹt giá trị hay thiết bị mất tín hiệu đều đi thẳng ra hai hướng: kênh Slack của nhà đó và bộ ngắt tự động trong nhà. Độ trễ **dưới 1 giây**.
4. **Mỗi 60 giây, gửi bản tổng hợp lên mây** — chỉ số liệu đã cộng dồn và nén, không phải từng số đo thô. Đây là lý do đường truyền nhẹ và chi phí thấp.
5. **Chủ nhà xem trên trang web** — máy chủ gộp dữ liệu, ghi vào kho không trùng lặp, dịch vụ web hiển thị biểu đồ theo thiết bị/tuần kèm dự báo.

---

## 4. Khi có sự cố: hệ tự xử lý trước, người vào sau

Ví dụ đã kiểm thử — **đứt Internet 30 phút**, không ai can thiệp trong lúc sự cố:

| Thời điểm | Ai | Việc gì |
|---|---|---|
| phút 0 | *(sự cố)* | Đường truyền đứt. **Đo và cảnh báo trong nhà không gián đoạn.** |
| +0 s | Gateway biên | Chuyển sang ghi đĩa, không mất dữ liệu |
| +15 s | Bộ điều khiển | Phát hiện lệch so với mức đã tự học → mở **đúng một** phiếu sự cố Slack |
| +4 phút | Bộ điều khiển | Tự giãn nhịp gửi, tăng nén, chuyển phân tích chi tiết về phục vụ tại biên — giảm **8 lần** số lần cố gửi vào đường truyền đang chết |
| phút 30 | *(tự phục hồi)* | Internet trở lại → gửi bù 1.440 bản tồn đọng trong **137 giây**, mất dữ liệu **0%**, tự đóng phiếu |
| +40 s | Trợ lý AI | Gửi báo cáo tiếng Việt: dòng thời gian, nguyên nhân gốc (phân biệt đứt mạng vs máy chủ mây yếu), khuyến nghị |

> **Điều khách hàng cần nhớ:** suốt 30 phút mất mạng, các hộ gia đình **vẫn được bảo vệ an toàn điện** vì phát hiện nguy hiểm diễn ra ngay trong nhà. Kỹ sư vận hành nhận đúng một thông báo mở, một thông báo đóng và một báo cáo — không phải trực máy.

---

## 5. Ba chế độ vận hành

Hệ tự chuyển; kỹ sư không cần thao tác. Bảng này để đọc hiểu khi nhìn bảng giám sát.

| Chế độ | Khi nào | Hệ làm gì | Người dùng thấy gì |
|---|---|---|---|
| **BÌNH THƯỜNG** | Mọi thứ trong mức đã học | Gửi mỗi 60 s, đủ 6 khung thời gian | Dữ liệu tươi nhất, không thông báo |
| **SUY GIẢM** | Đường truyền/máy chủ mây bắt đầu yếu | Giãn nhịp ×2, nén mạnh hơn, ưu tiên khung lớn | Một phiếu sự cố mở; dữ liệu chi tiết chậm hơn vài chục phút |
| **NGUY CẤP** | Mất kết nối hoặc mây quá tải nặng | Giãn nhịp ×4, giữ dữ liệu tại biên, ngừng dội vào đường truyền hỏng | Phiếu nâng mức; **cảnh báo an toàn điện trong nhà vẫn chạy bình thường** |

---

## 6. Cam kết năng lực, đã đo

| Hạng mục | Kết quả | Điều kiện đo |
|---|---|---|
| Cảnh báo an toàn điện tại nhà | **< 1 giây** | Đo tại biên, không phụ thuộc Internet |
| Mất dữ liệu khi đứt mạng | **0 %** | Đứt 30 phút, 1.440 bản tồn, gửi bù hết trong 137 s |
| Phát hiện sự cố hạ tầng | **15 giây** | Đứt đường truyền; tự phát hiện, không cần người |
| Tự phục hồi khi sập tiến trình | **6,6 giây** | 5 lần tiêm sập trong 600 s chạy tải đỉnh |
| Độ chính xác phát hiện thiết bị lỗi | **F1 0,78** | Dữ liệu điện năng thật, 48 lỗi tiêm thuộc 4 loại |
| Chẩn đoán nguyên nhân sự cố | **11/11** | 11 sự cố có nhãn, gồm 2 ca nhiễu lành thử báo động giả |
| Chi phí một báo cáo chẩn đoán | **0,009 USD** | Trung bình 40 s cho bản tường trình đầy đủ |
| Số nhà trên một gateway | **40 nhà** | Trần đã kiểm chứng của gateway đơn |

---

## 7. Triển khai và vận hành

### Dựng cụm biên (8 gateway, kèm tầng AIOps)
```bash
docker compose -f docker-compose.gateway.yml --env-file .env.gateway \
  --profile multi --profile adaptive up -d
```
Bỏ `--profile adaptive` nếu chỉ chạy phần thu thập, không cần tự thích ứng.

### Dựng cụm đám mây
```bash
docker compose -f docker-compose.cloud.yml --env-file .env.cloud up -d
```

### Kiểm tra sau khi dựng
- **Bảng giám sát** — `localhost:3000` (admin/admin), bảng "Fog comparison"
- **Trang của hộ gia đình** — `<máy chủ mây>:9000`, chọn nhà và xem biểu đồ
- **Cảnh báo** — kiểm tra kênh Slack đã nhận tin thử

### Nghiệm thu bằng kịch bản sự cố
```bash
./tools/kb2_offline_recovery.sh
CLOUD_IP=<ip> KEY=~/.ssh/storm.pem RUNS=3 ./tools/kb_aiops_campaign.sh
```

### Cấu hình cần điền trước khi chạy
- **`.env.gateway`** — địa chỉ máy chủ mây, webhook Slack, khoá dịch vụ AI (`GEMINI_API_KEY` hoặc `ANTHROPIC_API_KEY`) cho trợ lý chẩn đoán
- **`fog-gateway/config/alert-routes.json`** — ánh xạ mã nhà → kênh Slack riêng

---

## 8. Phạm vi và giới hạn

Phần này thuộc về bàn giao trung thực — những gì hệ **chưa** làm, và điều kiện để các con số ở trên còn đúng:

- **Quy mô đã kiểm chứng là 40 nhà trên 8 gateway.** Kiến trúc mở rộng theo chiều ngang, nhưng mốc 500–1.000 nhà là suy rộng, chưa đo.
- **Sức chịu mất mạng đã đo tới 30 phút.** Dài hơn phụ thuộc dung lượng đĩa gateway — cần tính lại theo phần cứng lắp đặt thực tế.
- **Trợ lý chẩn đoán bao 4 loại sự cố hạ tầng** (đứt mạng, mạng suy giảm, mây yếu, nhiễu lành). Quá tải tại biên, hỏng thiết bị và sự cố kép chưa có kịch bản kiểm thử.
- **Trợ lý chỉ đọc và đề xuất, không tự hành động.** Mọi thay đổi ngoài ba chế độ đều cần người duyệt — ràng buộc thiết kế, không phải hạn chế tạm thời.
- **Trợ lý cần Internet.** Mất mạng thì phần chẩn đoán tạm ngưng và chạy bù sau; thu thập, cảnh báo và tự thích ứng vẫn hoạt động.
- **Dữ liệu gửi cho dịch vụ AI là số liệu vận hành** (độ sâu hàng đợi, độ trễ), không bao gồm số liệu tiêu thụ điện của từng hộ.
