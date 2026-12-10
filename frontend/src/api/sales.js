/**
 * 智能营销接口 —— 负责人：组员 2
 *
 * 现在是 mock（契约见 docs/契约/API契约.md §2.2 / §2.3）。
 * Day 6 起把函数体换成真实调用，**不要改函数签名和返回结构**：
 *   return http.post('/sales/chat', payload)
 *   return http.post('/sales/leads', payload)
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
  return payload.message.includes('人工智能') ? { ...MOCK_CHAT_CLARIFIED } : { ...MOCK_CHAT }
}

export async function submitSalesLead(payload) {
  if (!USE_MOCK) return http.post('/sales/leads', payload)
  return { leadId: 'lead_demo', createdAt: new Date().toISOString() }
}
