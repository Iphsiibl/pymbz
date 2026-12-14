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

/**
 * 逐字流式对话（SSE）——与 sendSalesChat 业务逻辑一致，仅输出方式不同。
 *
 * 不用 axios：它要等完整响应，无法逐块读流。这里用原生 fetch + ReadableStream，
 * 解析标准 SSE 帧（event / data 双行），按事件类型回调：
 * - onDelta(text)：增量文本，前端逐字 append
 * - onReplace(text)：终审不通过，用合规文本覆盖已显示的 delta
 * - onDone(data)：完整契约 data（courses/intent/needLead）
 *
 * @returns {Promise<void>} 流正常结束时 resolve；HTTP 错误或流中断 reject。
 */
export async function streamSalesChat(payload, { onDelta, onReplace, onDone, signal } = {}) {
  const token = localStorage.getItem('mbz_token') || ''
  const headers = { 'Content-Type': 'application/json', Accept: 'text/event-stream' }
  if (token) headers.Authorization = `Bearer ${token}`

  const response = await fetch('/api/v1/sales/chat/stream', {
    method: 'POST',
    headers,
    body: JSON.stringify(payload),
    signal,
  })
  if (!response.ok) {
    let message = `流式请求失败（${response.status}）`
    try {
      const body = await response.json()
      if (body?.message) message = body.message
    } catch {
      /* 非 JSON 错误体，用默认提示 */
    }
    const error = new Error(message)
    error.status = response.status
    throw error
  }
  if (!response.body) throw new Error('浏览器不支持流式响应')

  const reader = response.body.getReader()
  const decoder = new TextDecoder('utf-8')
  let buffer = ''
  // 单帧事件：event 行 + data 行；按空行分帧
  let eventName = ''
  let dataLines = []

  const dispatch = () => {
    if (!eventName || !dataLines.length) return
    const raw = dataLines.join('\n')
    let data
    try {
      data = JSON.parse(raw)
    } catch {
      eventName = ''
      dataLines = []
      return
    }
    if (eventName === 'delta') onDelta?.(data.text)
    else if (eventName === 'replace') onReplace?.(data.text)
    else if (eventName === 'done') onDone?.(data)
    eventName = ''
    dataLines = []
  }

  while (true) {
    const { done, value } = await reader.read()
    if (done) break
    buffer += decoder.decode(value, { stream: true })
    // SSE 以空行分隔帧；兼容 \n\n 与 \r\n\r\n
    const frames = buffer.split(/\r?\n\r?\n/)
    buffer = frames.pop() ?? ''
    for (const frame of frames) {
      for (const line of frame.split(/\r?\n/)) {
        if (line.startsWith('event:')) eventName = line.slice(6).trim()
        else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
      }
      dispatch()
    }
  }
  // 处理末尾无空行的残留帧
  if (buffer.trim()) {
    for (const line of buffer.split(/\r?\n/)) {
      if (line.startsWith('event:')) eventName = line.slice(6).trim()
      else if (line.startsWith('data:')) dataLines.push(line.slice(5).trimStart())
    }
    dispatch()
  }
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
