/**
 * 智能助教接口 —— 负责人：组员 3
 * 契约见 docs/契约/API契约.md §2.4；响应经 http 拦截器解包后直接是 data。
 */
import http from './http'

/** 课后答疑：调真实后端（向量检索 + 讲解 + 溯源）。 */
export async function askTeaching(payload) {
  return http.post('/teaching/ask', payload)
}

/** 历史会话列表：从 conversation_message 按会话归组返回。 */
export async function fetchConversations(studentId) {
  return http.get('/teaching/conversations', { params: { studentId } })
}

/** 会话详情：按时间正序返回该会话的全部消息（含 assistant 的 sources）。 */
export async function fetchConversationMessages(conversationId) {
  return http.get(`/teaching/conversations/${encodeURIComponent(conversationId)}/messages`)
}

/** 打开原始课件 PDF；带 anchor 时后端会重定向到证据所在页（#page=N）。 */
export function sourcePdfUrl(docId, anchor = '') {
  const query = anchor ? `?anchor=${encodeURIComponent(anchor)}` : ''
  return `/api/v1/teaching/sources/${encodeURIComponent(docId || '')}/pdf${query}`
}

/** 查看 sources 对应的课件 Markdown 文本。 */
export function sourceMarkdownUrl(docId) {
  return `/api/v1/teaching/sources/${encodeURIComponent(docId || '')}/markdown`
}
