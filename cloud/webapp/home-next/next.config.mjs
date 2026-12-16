/**
 * Giao diện Next.js đứng trước API Express (iot-data-api).
 *
 * Mọi đường dẫn Next không tự phục vụ (/api/*, các trang cũ như /index.html)
 * được chuyển tiếp sang Express qua `fallback`. Trình duyệt chỉ thấy một
 * origin, nên cookie phiên do Express đặt vẫn dùng được mà không cần CORS.
 *
 * API_ORIGIN được đọc lúc BUILD (Next ghi rewrites vào routes-manifest):
 * Dockerfile truyền http://iot-data-api:9000, máy dev dùng biến môi trường.
 */
const API_ORIGIN = process.env.API_ORIGIN || 'http://localhost:9000';

/** @type {import('next').NextConfig} */
const nextConfig = {
  output: 'standalone',
  reactStrictMode: true,
  poweredByHeader: false,
  async rewrites() {
    return {
      fallback: [{ source: '/:path*', destination: `${API_ORIGIN}/:path*` }],
    };
  },
};

export default nextConfig;
