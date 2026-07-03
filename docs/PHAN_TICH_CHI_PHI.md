# PHÂN TÍCH CHI PHÍ — MONOLITHIC SCALE-UP vs FOG SCALE-OUT

*Soạn 2026-07-03 · Đầu vào là SỐ ĐO THẬT của hệ Monolithic (results/remeasure, mono repo) +
giá thị trường tháng 7/2026 · Tỷ giá giả định 1 USD = 26.000 VND · Giá AWS on-demand Linux,
region ap-southeast-1 (Singapore — nơi 2 EC2 của đồ án đang chạy)*

---

## 1. Câu hỏi chi phí mà đồ án trả lời

Số đo thực nghiệm đã chốt: hệ Monolithic trên **t3.large (2 vCPU/8GB)** có trần xử lý
**~110–120 msg/s**, trong khi yêu cầu bài toán là **400 msg/s (40 nhà)** — tại đó hệ chỉ tiêu
thụ ~24% tải, fail ~900 tuple/s, dữ liệu trễ hàng chục phút. Có hai con đường thoát:

- **Con đường A — Scale-UP cloud (giữ kiến trúc mono):** thuê máy ảo to hơn.
- **Con đường B — Scale-OUT về biên (kiến trúc fog):** giữ nguyên cloud nhỏ, đẩy phần tính
  toán nặng về các gateway giá rẻ (Raspberry Pi) đặt tại hộ dân.

## 2. Đơn giá (tháng 7/2026, nguồn ở §7)

| Hạng mục | Đơn giá | Ghi chú |
|---|---:|---|
| EC2 t3.large (2 vCPU/8GB) — máy hiện tại | $0.1056/giờ ≈ **$77.1/tháng** | 730h/tháng |
| EC2 c5.2xlarge (8 vCPU/16GB) | $0.392/giờ ≈ **$286.2/tháng** | Ứng viên scale-up (xem §3) |
| EC2 t3.small (2 vCPU/2GB) | ≈ $0.0264/giờ ≈ **$19.3/tháng** | Ứng viên scale-DOWN cho cloud fog |
| Raspberry Pi 5 8GB | **$80** (MSRP) | ≈ 2,1 triệu VND |
| Phụ kiện mỗi Pi (nguồn 27W, thẻ SD, vỏ tản nhiệt) | ≈ $32 | → trọn bộ ≈ **$112/gateway** |
| Điện Pi 5 (idle 2.7–3W, tải gateway ~5W, đỉnh 11.6W) | 5W × 24/7 ≈ 3.6 kWh/tháng | × 2.500đ/kWh ≈ **9.000đ/Pi/tháng** |

## 3. Con đường A — mono cần máy to cỡ nào cho 400 msg/s?

Từ số đo: 2 vCPU → trần ~115 msg/s. Cần ~3.5× năng lực → tối thiểu **8 vCPU** (c5.2xlarge),
*với giả định lạc quan là throughput tuyến tính theo số core*. Giả định này đã bị chính số đo
nghi ngờ: quét parallelism cho thấy thêm song song trên cùng khối tài nguyên làm fail TĂNG
(GC/điều phối/khoá DB không tuyến tính), và MySQL + broker cùng máy cũng phải to theo. Tức là
**$286/tháng là CẬN DƯỚI** của con đường A; thực tế có thể phải lên c5.4xlarge ($572/tháng).

## 4. Con đường B — fog: cloud giữ nguyên (hoặc nhỏ đi) + 8 Pi

Số đo fog (kỳ vọng, sẽ xác nhận khi đo KB1): cloud chỉ còn nhận batch nén mỗi 60s và ghi DB —
capacity gần 0 → **giữ t3.large là dư dả**, thậm chí hạ được xuống t3.small. Chi phí một lần:
8 gateway × $112 = **$896**.

## 5. Bảng TCO và điểm hoà vốn

**TCO 36 tháng cho bài toán 40 nhà / 400 msg/s** (chưa tính băng thông uplink — xem §6):

| Phương án | Trả trước | Chi phí tháng | TCO 12 tháng | TCO 36 tháng |
|---|---:|---:|---:|---:|
| A. Mono scale-up (c5.2xlarge) | $0 | $286.2 | $3.434 | **$10.303** |
| B. Fog (t3.large + 8 Pi + điện) | $896 | $77.1 + $2.8 = $79.9 | $1.855 | **$3.772** |
| B′. Fog tối ưu (t3.small + 8 Pi + điện) | $896 | $19.3 + $2.8 = $22.1 | $1.161 | **$1.691** |

- **Điểm hoà vốn của khoản đầu tư 8 con Pi**: chênh lệch vận hành A−B = $206.3/tháng →
  hoà vốn sau **$896 ÷ $206.3 ≈ 4.3 tháng**. Từ tháng thứ 5 trở đi fog rẻ hơn tuyệt đối.
- 36 tháng: fog tiết kiệm **$6.531 (−63%)**; bản tối ưu B′ tiết kiệm **$8.612 (−84%)**.
- Chưa kể: con đường A mua máy to là mua cho ĐỈNH tải — 24/7 trả tiền cho năng lực chỉ dùng
  lúc cao điểm; con đường B đặt năng lực xử lý cạnh nguồn dữ liệu, mua một lần.

## 6. Chi phí băng thông uplink (khía cạnh hộ dân / mạng di động)

Lưu ý trung thực: **AWS không thu phí data VÀO EC2** — chi phí WAN của mono không nằm ở hoá
đơn AWS mà ở **đường lên của hộ dân/ISP** (đặc biệt khi gateway nối 4G/LTE, phổ biến với IoT):

| | Mono (raw từng msg) | Fog (batch GZIP 60s) |
|---|---:|---:|
| Lưu lượng đo được tại broker cloud | ~81 B/msg → **~2.1 GB/tháng/nhà** | giảm ~92–93% (số kế thừa, xác nhận lại khi đo KB1) → **~0.15–0.17 GB/tháng/nhà** |
| Trên gói data 4G IoT (~50.000đ/GB) | ~105.000đ/nhà/tháng | ~8.000đ/nhà/tháng |
| 40 nhà / 36 tháng | ~151 triệu đồng | ~11.5 triệu đồng |

Fog còn kèm store-and-forward: mất mạng không mất dữ liệu — mono mất mạng là mất trắng
(QoS0 raw).

## 7. Độ nhạy & các yếu tố làm lệch (đưa vào "threats to validity")

1. **Reserved/Savings Plan** giảm ~30–40% giá EC2 cho cả hai phương án → KHÔNG đổi kết luận
   tương đối (fog vẫn rẻ hơn ~2.5–6×), chỉ kéo dài điểm hoà vốn lên ~6–7 tháng.
2. **Giả định tuyến tính** ở §3 thiên vị CÓ LỢI cho mono; thực tế mono thường cần máy to hơn nữa.
3. **Chi phí vận hành đội Pi**: hỏng hóc phần cứng (~5%/năm → dự phòng ~$45/năm), công thay
   thế — đã được giảm thiểu bằng chính Cải tiến 7 (self-healing + alert hạ tầng, MTTR giây,
   không cần người trực).
4. Pi 5 dùng điện lưới hộ dân (9.000đ/tháng/nhà) — không đáng kể nhưng đã tính.
5. Giá Pi biến động theo nguồn cung; dùng MSRP + phụ kiện thực tế VN ≈ 2.9 triệu/bộ.
6. Nếu tải tăng tiếp (80 nhà): mono phải nhảy bậc máy tiếp theo (×2 chi phí tháng); fog chỉ
   mua thêm Pi ($112/5 nhà) — **độ dốc chi phí biên** là khác biệt kiến trúc, không phải con số
   một lần.

## 8. Câu chốt cho đồ án

> *"Với cùng yêu cầu 40 nhà (400 msg/s), kiến trúc Monolithic buộc phải thuê máy ảo tối thiểu
> 8 vCPU (~$286/tháng, cận dưới lạc quan), trong khi kiến trúc Fog giữ nguyên cloud 2 vCPU
> (~$77/tháng) cộng khoản đầu tư một lần 8 Raspberry Pi (~$896) — hoà vốn sau ~4.3 tháng và
> tiết kiệm ~63% TCO sau 3 năm (84% nếu tối ưu cloud xuống t3.small). Đồng thời lưu lượng
> đường lên mỗi hộ giảm ~13 lần, tương đương tiết kiệm ~140 triệu đồng chi phí 4G cho 40 hộ
> trong 3 năm. Quan trọng hơn con số tuyệt đối là độ dốc chi phí: mỗi 5 nhà thêm, mono leo
> thang theo bậc giá máy ảo, còn fog chỉ cộng thêm một thiết bị $112."*

## 9. Nguồn giá

- t3.large ap-southeast-1 $0.1056/h: [Vantage instances](https://instances.vantage.sh/aws/ec2/t3.large), [DoiT Compute](https://compute.doit.com/spot/ap-southeast-1/t3.large)
- c5.2xlarge ap-southeast-1 $0.392/h: [DoiT Compute](https://compute.doit.com/spot/ap-southeast-1/c5.2xlarge), [Holori](https://calculator.holori.com/aws/ec2/c5.2xlarge/ap-southeast-1)
- Bảng giá chính thức: [AWS EC2 On-Demand Pricing](https://aws.amazon.com/ec2/pricing/on-demand/)
- Raspberry Pi 5 8GB $80 MSRP: [CanaKit](https://www.canakit.com/raspberry-pi-5-8gb.html), [Tom's Hardware review](https://www.tomshardware.com/reviews/raspberry-pi-5)
- Điện năng Pi 5 (idle 2.7–3W, full 11.6W): [raspberry.tips đo 2026](https://raspberry.tips/en/raspberrypi-tutorials/raspberry-pi-power-consumption-update-2026-all-models-compared), [Jeff Geerling](https://www.jeffgeerling.com/blog/2024/new-2gb-pi-5-has-33-smaller-die-30-idle-power-savings/)
- Giá điện sinh hoạt VN ~2.500đ/kWh (EVN bậc trung, 2026) — cập nhật theo hoá đơn thực tế khi viết đồ án.
