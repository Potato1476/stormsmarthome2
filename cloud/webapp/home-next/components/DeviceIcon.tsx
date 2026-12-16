import { AirVent, CookingPot, Lamp, Plug, Refrigerator, ShowerHead, Tv, WashingMachine } from 'lucide-react';

const MAP: Record<string, typeof Plug> = {
  'dieu-hoa': AirVent, 'tu-lanh': Refrigerator, 'may-giat': WashingMachine,
  'binh-nong-lanh': ShowerHead, bep: CookingPot, 'chieu-sang': Lamp, 'giai-tri': Tv,
};

/** Biểu tượng theo loại thiết bị chủ nhà khai; chưa khai thì là ổ cắm. */
export function DeviceIcon({ category, size = 18 }: { category: string; size?: number }) {
  const Icon = MAP[category] ?? Plug;
  return <Icon size={size} strokeWidth={1.7} />;
}
