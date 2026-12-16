import type { Metadata, Viewport } from 'next';
import { Inter } from 'next/font/google';
import './globals.css';

// Inter có bộ ký tự tiếng Việt; thiếu subset này chữ có dấu sẽ rơi sang phông dự phòng.
const inter = Inter({ subsets: ['latin', 'vietnamese'], variable: '--font-inter', display: 'swap' });

export const metadata: Metadata = {
  title: 'Điện nhà tôi',
  description: 'Tiền điện, thiết bị và cảnh báo của gia đình bạn, tính từ số đo thật.',
};

export const viewport: Viewport = { themeColor: '#0F142B', width: 'device-width', initialScale: 1 };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="vi" className={inter.variable}>
      <body className="font-sans">{children}</body>
    </html>
  );
}
