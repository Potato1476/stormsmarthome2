/**
 * Ảnh nội thất phủ toàn màn hình. Ảnh gốc sáng (chụp ban ngày) nên được phủ
 * một lớp tối nhiều tầng để chữ trắng trên khung kính đọc được và tông chung
 * trầm, ấm như phòng buổi tối.
 */
export function Backdrop() {
  return (
    <div aria-hidden className="absolute inset-0 -z-10 overflow-hidden">
      <div
        className="absolute inset-0 scale-105 bg-cover bg-top"
        style={{ backgroundImage: 'url(/bg/living-room.jpg)', filter: 'saturate(0.7) brightness(0.62)' }}
      />
      <div className="absolute inset-0 bg-gradient-to-br from-[#0F142B]/[0.92] via-[#0F142B]/[0.8] to-[#21160C]/[0.72]" />
      <div className="absolute inset-0 bg-[radial-gradient(60%_50%_at_78%_30%,rgba(232,170,100,0.18),transparent_70%)]" />
    </div>
  );
}
