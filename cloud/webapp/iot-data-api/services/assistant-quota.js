'use strict';
/**
 * Hạn mức và bộ nhớ đệm cho trợ lý.
 *
 * Mỗi lượt hỏi là một lần gọi API mất tiền, nên hai cơ chế này quyết định
 * dịch vụ có bán được hay không:
 *
 *   HẠN MỨC — chặn cứng số lượt mỗi hộ mỗi ngày. Không có nó, một vòng lặp
 *   trong trình duyệt hoặc một người dùng nghịch ngợm có thể đốt hết ngân sách.
 *
 *   ĐỆM — cùng một câu hỏi trong cùng một ngày trả lại câu trả lời cũ. Dữ liệu
 *   điện chỉ đổi từng nửa tiếng, nên hỏi lại "tháng này tốn bao nhiêu" sau 5
 *   phút không đáng gọi API lần nữa. Trong thực tế đây là phần tiết kiệm lớn
 *   nhất, vì người dùng hay bấm lại chính các câu gợi ý sẵn.
 */
const crypto = require('crypto');
const { pool } = require('../db/pool');
const tz = require('./timezone');

const DAILY_LIMIT = Number(process.env.ASSISTANT_DAILY_LIMIT) || 20;

/** Chuẩn hoá câu hỏi để đệm bắt được các biến thể chỉ khác hoa thường/dấu câu. */
function hashQuestion(q) {
  const norm = String(q)
    .toLowerCase()
    .normalize('NFC')
    .replace(/[?!.,;:]+/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return crypto.createHash('sha1').update(norm).digest('hex');
}

/**
 * "Hôm nay" theo giờ của NGƯỜI DÙNG. Theo ngày máy chủ (container chạy UTC)
 * thì hạn mức lẫn bộ đệm câu hỏi đều làm mới lúc 7h sáng giờ Việt Nam thay vì
 * nửa đêm.
 */
function today() {
  return tz.localDateOf(new Date());
}

/** Số lượt đã dùng hôm nay (chỉ đếm lượt gọi API thật, không đếm lượt lấy từ đệm). */
async function usedToday(scope) {
  const [rows] = await pool.query(
    `SELECT COUNT(*) AS n FROM assistant_log
      WHERE house_id = ? AND household_id = ? AND ask_date = ? AND from_cache = 0`,
    [scope.houseId, scope.householdId, today()]);
  return Number(rows[0]?.n || 0);
}

async function quotaStatus(scope) {
  const used = await usedToday(scope);
  return { used, limit: DAILY_LIMIT, remaining: Math.max(0, DAILY_LIMIT - used) };
}

/** Câu trả lời đã có trong ngày cho đúng câu hỏi này. */
async function findCached(scope, question) {
  const [rows] = await pool.query(
    `SELECT answer, tools_used FROM assistant_log
      WHERE house_id = ? AND household_id = ? AND ask_date = ?
        AND question_hash = ? AND answer IS NOT NULL AND from_cache = 0
      ORDER BY id DESC LIMIT 1`,
    [scope.houseId, scope.householdId, today(), hashQuestion(question)]);
  return rows[0] || null;
}

async function record(scope, question, answer, meta = {}) {
  await pool.query(
    `INSERT INTO assistant_log
       (house_id, household_id, ask_date, question_hash, question, answer,
        tools_used, input_tokens, output_tokens, cost_usd, from_cache, created_at)
     VALUES (?,?,?,?,?,?,?,?,?,?,?,?)`,
    [scope.houseId, scope.householdId, today(), hashQuestion(question),
     String(question).slice(0, 500), answer,
     (meta.toolsUsed || []).join(',').slice(0, 255) || null,
     meta.usage?.inputTokens || 0, meta.usage?.outputTokens || 0,
     meta.usage?.costUsd || 0, meta.fromCache ? 1 : 0, Date.now()]);
}

/** Tổng chi phí đã dùng của một hộ trong tháng — để hiển thị và theo dõi. */
async function monthlyCost(scope) {
  const [rows] = await pool.query(
    `SELECT COALESCE(SUM(cost_usd), 0) AS usd, COUNT(*) AS n
       FROM assistant_log
      WHERE house_id = ? AND household_id = ?
        AND ask_date >= DATE_FORMAT(CURDATE(), '%Y-%m-01')`,
    [scope.houseId, scope.householdId]);
  return { usd: Number(rows[0]?.usd || 0), asks: Number(rows[0]?.n || 0) };
}

module.exports = { DAILY_LIMIT, hashQuestion, quotaStatus, findCached, record, monthlyCost };
