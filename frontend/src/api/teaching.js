/**
 * 智能助教接口 —— 负责人：组员 3
 *
 * 现在是 mock（契约见 docs/契约/API契约.md §2.4）。
 * Day 6 起换成：return http.post('/teaching/ask', payload)
 */
import http from './http'

const USE_MOCK = true

const MOCK_ASK = {
  conversationId: 'conv_demo',
  answer: '过拟合指模型在训练集上表现好、测试集上表现差，通常因为模型容量过大或训练数据不足。',
  sources: [
    {
      chapterId: 'chap_001',
      chapterTitle: '第 1 章 机器学习基础',
      videoId: 'vid_02',
      anchor: '# 过拟合与正则化',
      excerpt: '过拟合指模型在训练集上表现很好、在测试集上表现很差……',
    },
  ],
}

export async function askTeaching(payload) {
  if (!USE_MOCK) return http.post('/teaching/ask', payload)
  return { ...MOCK_ASK, conversationId: payload.conversationId }
}
