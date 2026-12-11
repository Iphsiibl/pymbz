/**
 * 智能营销接口 —— 负责人：组员 2
 *
 * 契约见 docs/契约/API契约.md §2.2 / §2.3；**不要改函数签名和返回结构**。
 *
 * USE_MOCK 说明：
 * - `true`  → 走下面的 mock，本地/演示不依赖后端（组长尚未把 sales router 聚合进
 *   api/main.py 时，真实接口会 404）；
 * - `false` → 走真实后端 `POST /api/v1/sales/chat`、`POST /api/v1/sales/leads`
 *   （http.js 已统一解包 {code, message, data}，这里拿到的就是 data）。
 * 组长聚合路由后把本开关改成 false 即可联调。
 */
import http from './http'

const USE_MOCK = true

const MOCK_CHAT = {
  conversationId: 'conv_demo',
  reply: '好的，先帮你定位方向。目前有人工智能、前端开发、后端开发、数据库开发四个方向，你更倾向哪个？',
  intent: { level1: null, level2: null, clarified: false },
  courses: [],
  needLead: false,
  recorded: true,
}

const MOCK_CHAT_CLARIFIED = {
  conversationId: 'conv_demo',
  reply: '人工智能方向下有机器学习入门等课程，核心内容是监督学习、模型评估与常见算法。',
  intent: { level1: '人工智能', level2: '机器学习', clarified: true },
  courses: [
    {
      courseId: 'course_001',
      title: '机器学习入门',
      durationSeconds: 5400,
      cover: 'https://example.com/cover.png',
      description: '从零入门机器学习……',
    },
  ],
  needLead: true,
  recorded: true,
}

export async function sendSalesChat(payload) {
  if (!USE_MOCK) return http.post('/sales/chat', payload)
  const mock = payload.message.includes('人工智能') ? MOCK_CHAT_CLARIFIED : MOCK_CHAT
  // 会话 id 由前端维护，mock 也回显请求里的 id，避免页面状态被 mock 覆盖
  return { ...mock, conversationId: payload.conversationId || mock.conversationId }
}

export async function submitSalesLead(payload) {
  if (!USE_MOCK) return http.post('/sales/leads', payload)
  return { leadId: 'lead_demo', createdAt: new Date().toISOString() }
}
