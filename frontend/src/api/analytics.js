/**
 * 学情分析接口（契约见 docs/契约/API契约.md §2.5）。
 */
import http from './http'

/** @param {string} studentId */
export async function fetchStudentAnalytics(studentId) {
  return http.get(`/analytics/student/${encodeURIComponent(studentId)}`)
}

/**
 * 学情诊断 Agent。
 * @param {{studentId: string, message?: string, conversationId?: string, includeAnalytics?: boolean}} payload
 */
export async function chatWithAnalyticsAgent(payload) {
  return http.post('/analytics/agent', payload)
}
