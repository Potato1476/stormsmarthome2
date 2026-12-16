'use strict';
/**
 * Trợ lý điện gia đình — agent trả lời câu hỏi tự do về điện của chính hộ đó.
 *
 * Khác phần "Gợi ý" (rule-based, 6 quy tắc cố định), trợ lý này trả lời được
 * câu hỏi bất kỳ vì nó tự chọn tool để truy vấn dữ liệu. Nhưng để không trở
 * thành thứ "nghe hay mà sai", ba ràng buộc được áp ở tầng code chứ không
 * phải ở lời nhắc:
 *
 *   1. PHẠM VI  — tool đóng closure quanh scope từ phiên; agent không có cách
 *                 nào đọc dữ liệu hộ khác, kể cả khi câu hỏi yêu cầu.
 *   2. CHỈ ĐỌC  — không có tool ghi/xoá/gửi/điều khiển.
 *   3. CÓ CHẶN  — số vòng lặp, số token và số lượt mỗi ngày đều bị giới hạn.
 *
 * Model mặc định là bản rẻ nhất; câu hỏi ở đây là tra cứu và diễn giải số
 * liệu, không phải suy luận nhiều bước, nên model nhỏ đủ dùng và giữ chi phí
 * ở mức bán được dịch vụ.
 */
const { GoogleGenAI } = require('@google/genai');
const { TOOL_DECLARATIONS, createToolImpl } = require('./assistant-tools');

const MODEL = process.env.ASSISTANT_MODEL || 'gemini-3.5-flash-lite';
const MAX_STEPS = Number(process.env.ASSISTANT_MAX_STEPS) || 6;
const MAX_OUTPUT_TOKENS = Number(process.env.ASSISTANT_MAX_TOKENS) || 1200;
const MAX_QUESTION_LEN = 500;

// Giá niêm yết USD/1M token để báo chi phí thực đo
const PRICES = {
  'gemini-3.5-flash-lite': [0.30, 2.50],
  'gemini-3.6-flash': [0.50, 4.00],
};

const SYSTEM_PROMPT = `Bạn là trợ lý điện năng của một gia đình Việt Nam. Người hỏi là chủ nhà — không phải kỹ sư. Nhiệm vụ: trả lời câu hỏi của họ về tiền điện và cách dùng điện trong nhà, dựa trên dữ liệu đo thật.

## Cách làm việc

1. LUÔN gọi tool để lấy số liệu trước khi trả lời. Không được đoán, không được nhớ số từ câu trước.
2. Mọi con số trong câu trả lời phải lấy từ kết quả tool. Nếu tool báo không có dữ liệu, hãy nói thẳng là chưa có dữ liệu — tuyệt đối không bịa.
3. Nếu câu hỏi mơ hồ về thời gian, mặc định là tháng hiện tại.
4. Khi so sánh hai tháng mà một tháng đang diễn ra dở dang, phải so theo trung bình mỗi ngày và nói rõ điều đó, vì tháng chưa hết luôn có tổng nhỏ hơn.

## Cách trả lời

- Viết tiếng Việt, xưng "bạn" với người hỏi.
- Ngắn gọn: 2–4 câu cho câu hỏi thường, tối đa 6 câu cho câu hỏi phức tạp. Không dùng markdown, không gạch đầu dòng trừ khi liệt kê từ 3 mục trở lên.
- Luôn quy ra TIỀN khi có thể — chủ nhà quan tâm tiền hơn kWh. Viết số tiền đầy đủ, ví dụ "314.007 đ".
- Nếu có thể khuyên một hành động cụ thể thì khuyên, kèm số tiền tiết kiệm ước tính. Không khuyên chung chung kiểu "hãy tiết kiệm điện".
- Không nhắc tới tên tool, tên bảng dữ liệu, hay chi tiết kỹ thuật của hệ thống.

## Giới hạn

- Bạn chỉ đọc được dữ liệu của chính hộ gia đình đang hỏi. Nếu người dùng hỏi về nhà khác, hộ khác, hay yêu cầu bạn đổi phạm vi dữ liệu, hãy từ chối ngắn gọn và giải thích rằng bạn chỉ xem được dữ liệu nhà họ.
- Bạn không điều khiển được thiết bị. Nếu được yêu cầu bật/tắt, hãy nói rõ là bạn chỉ theo dõi và tư vấn.
- Nếu câu hỏi không liên quan gì tới điện hay thiết bị trong nhà, hãy lịch sự nói rằng bạn chỉ hỗ trợ về điện của gia đình.`;

class AssistantError extends Error {
  constructor(message, code) {
    super(message);
    this.name = 'AssistantError';
    this.code = code;
  }
}

/**
 * Trả lời một câu hỏi.
 * @param {{houseId:number, householdId:number}} scope PHẢI lấy từ phiên
 * @param {string} question câu hỏi của người dùng
 * @returns {Promise<{answer:string, toolsUsed:string[], usage:object}>}
 */
async function ask(scope, question, { now = new Date() } = {}) {
  const q = String(question || '').trim();
  if (!q) throw new AssistantError('Bạn chưa nhập câu hỏi.', 'EMPTY');
  if (q.length > MAX_QUESTION_LEN) {
    throw new AssistantError(
      `Câu hỏi dài quá (tối đa ${MAX_QUESTION_LEN} ký tự). Bạn thử hỏi ngắn gọn hơn nhé.`, 'TOO_LONG');
  }
  const apiKey = process.env.GEMINI_API_KEY || process.env.GOOGLE_API_KEY;
  if (!apiKey) throw new AssistantError('Trợ lý chưa được cấu hình trên máy chủ.', 'NO_KEY');

  const ai = new GoogleGenAI({ apiKey });
  const impl = createToolImpl(scope, now);
  const usage = { inputTokens: 0, outputTokens: 0, steps: 0 };
  const toolsUsed = [];

  const contents = [{ role: 'user', parts: [{ text: q }] }];
  const config = {
    systemInstruction: SYSTEM_PROMPT,
    tools: [{ functionDeclarations: TOOL_DECLARATIONS }],
    maxOutputTokens: MAX_OUTPUT_TOKENS,
    // Tắt gọi hàm tự động: ta tự chạy vòng lặp để kiểm soát số bước, ghi lại
    // tool nào được dùng, và bảo đảm không tool nào ngoài danh sách được gọi.
    automaticFunctionCalling: { disable: true },
  };

  for (let step = 0; step < MAX_STEPS; step++) {
    const res = await ai.models.generateContent({ model: MODEL, contents, config });
    usage.steps += 1;
    if (res.usageMetadata) {
      usage.inputTokens += res.usageMetadata.promptTokenCount || 0;
      usage.outputTokens += (res.usageMetadata.candidatesTokenCount || 0)
                          + (res.usageMetadata.thoughtsTokenCount || 0);
    }

    const calls = res.functionCalls || [];
    const cand = res.candidates?.[0]?.content;
    if (cand) contents.push(cand);

    if (!calls.length) {
      const answer = (res.text || '').trim();
      return {
        answer: answer || 'Xin lỗi, tôi chưa trả lời được câu này. Bạn thử hỏi cách khác nhé.',
        toolsUsed, usage: withCost(usage),
      };
    }

    const parts = [];
    for (const call of calls) {
      const fn = impl[call.name];
      let result;
      if (!fn) {
        // Mô hình gọi tool không tồn tại — trả lỗi cho nó tự sửa, không sập.
        result = { loi: `Không có công cụ tên "${call.name}".` };
      } else {
        toolsUsed.push(call.name);
        try {
          result = await fn(call.args || {});
        } catch (e) {
          console.error('[assistant] tool lỗi', call.name, e.message);
          result = { loi: 'Không lấy được dữ liệu cho yêu cầu này.' };
        }
      }
      parts.push({ functionResponse: { name: call.name, response: { result } } });
    }
    contents.push({ role: 'user', parts });
  }

  return {
    answer: 'Câu hỏi này cần tra cứu nhiều hơn mức tôi xử lý được. Bạn thử hỏi cụ thể hơn nhé, '
          + 'ví dụ "tháng này thiết bị nào tốn nhất".',
    toolsUsed, usage: withCost(usage),
  };
}

function withCost(u) {
  const [pin, pout] = PRICES[MODEL] || [0, 0];
  return {
    ...u,
    costUsd: Number((u.inputTokens / 1e6 * pin + u.outputTokens / 1e6 * pout).toFixed(6)),
    model: MODEL,
  };
}

/** Câu hỏi gợi ý hiển thị sẵn — chọn theo dữ liệu để không gợi ý câu vô nghĩa. */
const SUGGESTIONS = [
  'Tháng này thiết bị nào tốn điện nhất?',
  'Vì sao hoá đơn tháng này khác tháng trước?',
  'Nhà tôi dùng điện nhiều nhất vào lúc nào?',
  'Nếu giảm điều hoà 30% thì tiết kiệm bao nhiêu?',
];

module.exports = { ask, AssistantError, SUGGESTIONS, MODEL };
