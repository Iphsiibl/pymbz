/**
 * 智能营销接口 —— 负责人：组员 2
 *
 * 契约见 docs/契约/API契约.md §2.2 / §2.3；**不要改函数签名和返回结构**。
 * 全部走真实后端（组长已聚合 sales router）：
 * - `POST /api/v1/sales/chat`、`POST /api/v1/sales/leads`
 * - 管理端 5 个契约外接口（FR-028）
 * http.js 已统一解包 {code, message, data}，这里拿到的就是 data。
 */
import http from './http'

export async function sendSalesChat(payload) {
  return http.post('/sales/chat', payload)
}

export async function submitSalesLead(payload) {
  return http.post('/sales/leads', payload)
}

/* ---------------------------------------------------------------- 管理端（FR-028）

 * 后端契约外接口，返回完整联系方式（对 §12.3 的显式豁免，仅内网演示、无鉴权）。
 * 列表/详情都带 Cache-Control: no-cache，否则改完跟进状态刷新会命中浏览器缓存。
 * 注意 axios 的 params 里不能带 undefined，否则会序列化成 "undefined"。
 */

const NO_CACHE = { headers: { 'Cache-Control': 'no-cache' } }

function cleanParams(params = {}) {
  return Object.fromEntries(
    Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ''),
  )
}

export function fetchLeads(params = {}) {
  return http.get('/sales/leads', { ...NO_CACHE, params: cleanParams(params) })
}

export function fetchLead(leadId) {
  return http.get(`/sales/leads/${encodeURIComponent(leadId)}`, NO_CACHE)
}

export function updateLead(leadId, payload) {
  return http.patch(`/sales/leads/${encodeURIComponent(leadId)}`, payload)
}

export function fetchConversations(params = {}) {
  return http.get('/sales/conversations', {
    ...NO_CACHE,
    params: cleanParams({ limit: 50, source: 'sales', ...params }),
  })
}

export function fetchConversation(conversationId) {
  return http.get(`/sales/conversations/${encodeURIComponent(conversationId)}`, NO_CACHE)
}
