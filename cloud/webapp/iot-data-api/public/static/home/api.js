/**
 * Lớp gọi API.
 *
 * Không còn truyền mã nhà/mã hộ lên máy chủ: phạm vi dữ liệu do phiên đăng
 * nhập quyết định. Trình duyệt không có cách nào yêu cầu dữ liệu hộ khác.
 *
 * Mọi lỗi mạng hay lỗi máy chủ được quy về một loại lỗi có thông điệp tiếng
 * Việt đọc được — chủ nhà không bao giờ thấy "TypeError: failed to fetch".
 */

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.name = 'ApiError';
    this.status = status;
  }
}

async function request(path, { method = 'GET', body } = {}) {
  let res;
  try {
    res = await fetch(path, {
      method,
      headers: body ? { 'Content-Type': 'application/json' } : undefined,
      body: body ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError('Không kết nối được máy chủ. Kiểm tra kết nối mạng rồi thử lại.', 0);
  }

  // Phiên hết hạn giữa chừng: đưa về trang đăng nhập thay vì hiện lỗi khó hiểu
  if (res.status === 401 && !path.startsWith('/api/auth')) {
    location.replace('/login.html');
    throw new ApiError('Phiên đã hết hạn.', 401);
  }

  if (!res.ok) {
    let msg = 'Máy chủ gặp sự cố. Vui lòng thử lại sau ít phút.';
    try {
      const data = await res.json();
      if (data?.error) msg = data.error;
    } catch { /* thân phản hồi không phải JSON */ }
    throw new ApiError(msg, res.status);
  }
  return res.json();
}

export const api = {
  me: () => request('/api/auth/me'),
  logout: () => request('/api/auth/logout', { method: 'POST' }),

  summary: () => request('/api/home/summary'),
  devices: () => request('/api/home/devices'),
  timeline: (range) => request(`/api/home/timeline?range=${encodeURIComponent(range)}`),
  insights: () => request('/api/home/insights'),
  alerts: () => request('/api/home/alerts'),
  forecast: () => request('/api/home/forecast'),
  tariffs: () => request('/api/home/tariffs'),
  settings: () => request('/api/home/settings'),
  saveSettings: (patch) => request('/api/home/settings', { method: 'PUT', body: patch }),
  renameDevice: (deviceId, patch) =>
    request(`/api/home/devices/${encodeURIComponent(deviceId)}`, { method: 'PUT', body: patch }),

  assistantStatus: () => request('/api/home/assistant/status'),
  assistantAsk: (question) =>
    request('/api/home/assistant/ask', { method: 'POST', body: { question } }),
};
