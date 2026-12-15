import { test } from 'node:test'
import assert from 'node:assert/strict'

import { useTeachingChat } from '../src/composables/useTeachingChat.js'
import {
  anchorLabel,
  buildLessonContext,
  buildLessonQuestion,
  dedupeSources,
  docIdOf,
  excerptSnippet,
  formatConversationTime,
  groupConversations,
  isFileSource,
  renderMarkdown,
  sourceDocId,
  sourceLabel,
} from '../src/utils/teaching.js'

function createSession(overrides = {}) {
  let count = 0
  return {
    studentId: 'stu_1001',
    newConversationId: () => `conv_${++count}`,
    ...overrides,
  }
}

test('AI 助教：Markdown 渲染先转义再生成安全标签', () => {
  const html = renderMarkdown(
    '## 要点\n\n**RAG** 与 `<img src=x onerror=1>`\n\n- 第一步\n1. 第二步\n\n```js\nconst a = "<b>"\n```\n<script>alert(1)</script>',
  )
  assert.match(html, /<h4 class="md-heading">要点<\/h4>/)
  assert.match(html, /<strong>RAG<\/strong>/)
  assert.match(html, /&lt;img src=x onerror=1&gt;/)
  assert.match(html, /<ul>[\s\S]*<li>第一步<\/li>/)
  assert.match(html, /<ol>[\s\S]*<li>第二步<\/li>/)
  assert.match(html, /<pre><code>const a = &quot;&lt;b&gt;&quot;<\/code><\/pre>/)
  assert.ok(!html.includes('<script>'))
  assert.ok(!html.includes('<img'))
})

test('AI 助教：来源按课件/章节/锚点去重并生成可读标签', () => {
  const sources = [
    { docTitle: 'vid_01', chapterTitle: '第 1 章', anchor: '# 机器学习概述', excerpt: '第一段' },
    { docTitle: 'vid_01', chapterTitle: '第 1 章', anchor: '# 机器学习概述', excerpt: '重复' },
    { docTitle: 'vid_02', chapterTitle: '第 2 章', anchor: '# 过拟合', excerpt: '  第二段   内容  ' },
  ]
  const deduped = dedupeSources(sources)
  assert.equal(deduped.length, 2)
  assert.equal(anchorLabel('# 机器学习概述'), '机器学习概述')
  assert.equal(anchorLabel('#'), '')
  assert.equal(sourceLabel(deduped[0]), '第 1 章 · 机器学习概述')
  assert.equal(sourceLabel({ docTitle: 'videodoc', anchor: '' }), 'videodoc')
  assert.equal(docIdOf({ docTitle: 'videodoc' }), 'videodoc')
  assert.equal(docIdOf({ docTitle: 'chap_001', chapterId: 'chap_001' }), '')
  assert.equal(docIdOf({ chapterId: 'chap_001' }), '')
  assert.equal(sourceDocId({ docTitle: 'chap_001', chapterId: 'chap_001' }), 'chap_001')
  assert.equal(sourceDocId({ docTitle: '', docId: 'vid_01' }), 'vid_01')
  assert.equal(isFileSource({ docTitle: 'chap_001' }), false)
  assert.equal(isFileSource({ docTitle: '01_大模型通识' }), true)
  assert.equal(
    sourceLabel({ chapterTitle: '第 1 章 机器学习基础', anchor: '# 第 1 章' }),
    '第 1 章 机器学习基础',
  )
  assert.equal(excerptSnippet('  很多   空格  ', 4), '很多 空…')
})

test('AI 助教：学习上下文字符串与问题拼接保持原格式', () => {
  const context = buildLessonContext({
    courseTitle: '机器学习入门',
    chapterTitle: '第 1 章',
    lessonTitle: '1.2 过拟合',
    lessonSummary: '本节介绍过拟合。',
  })
  assert.equal(
    context,
    '我正在学习课程《机器学习入门》、章节《第 1 章》、课时《1.2 过拟合》。本课时简介：本节介绍过拟合。 ',
  )
  assert.equal(
    buildLessonQuestion('为什么模型会过拟合？', context),
    `${context}我的问题是：为什么模型会过拟合？`,
  )
  assert.equal(buildLessonQuestion('  hi  ', ''), 'hi')
})

test('AI 助教：历史会话按今天/昨天/近 7 天/日期倒序分组', () => {
  const now = new Date(2026, 11, 15, 12, 0, 0)
  const groups = groupConversations(
    [
      { conversationId: 'old', title: '更早', lastTime: new Date(2026, 10, 20, 9, 0, 0) },
      { conversationId: 'today', title: '今天', lastTime: new Date(2026, 11, 15, 9, 0, 0) },
      { conversationId: 'week', title: '近7天', lastTime: new Date(2026, 11, 11, 9, 0, 0) },
      { conversationId: 'yesterday', title: '昨天', lastTime: new Date(2026, 11, 14, 9, 0, 0) },
      { conversationId: 'invalid', title: '无效', lastTime: 'bad' },
    ],
    now,
  )
  assert.deepEqual(
    groups.map((group) => group.label),
    ['今天', '昨天', '近 7 天', '2026-11-20', '更早'],
  )
  assert.deepEqual(
    groups.map((group) => group.items.map((item) => item.conversationId)),
    [['today'], ['yesterday'], ['week'], ['old'], ['invalid']],
  )
  assert.equal(
    formatConversationTime(new Date(2026, 11, 15, 9, 5, 0), now),
    '12-15 09:05',
  )
})

test('AI 助教：登录用户发送问题时携带 studentId 并刷新会话列表', async () => {
  let askPayload = null
  let listCalls = 0
  const chat = useTeachingChat({
    session: createSession(),
    ask: async (payload) => {
      askPayload = payload
      return {
        conversationId: 'conv_server',
        answer: '回答',
        sources: [
          { docTitle: 'vid_01', anchor: '# A', chapterTitle: '第 1 章' },
          { docTitle: 'vid_01', anchor: '# A', chapterTitle: '第 1 章' },
        ],
        hasEvidence: true,
      }
    },
    listConversations: async (studentId) => {
      listCalls += 1
      assert.equal(studentId, 'stu_1001')
      return { conversations: [] }
    },
    loadMessages: async () => ({ messages: [] }),
  })
  const ok = await chat.send('  什么是 RAG？ ')
  assert.equal(ok, true)
  assert.equal(askPayload.studentId, 'stu_1001')
  assert.equal(askPayload.question, '什么是 RAG？')
  assert.equal(askPayload.conversationId, 'conv_1')
  assert.equal(chat.conversationId.value, 'conv_server')
  assert.equal(chat.messages.value.length, 2)
  assert.equal(chat.messages.value[0].role, 'user')
  assert.equal(chat.messages.value[1].role, 'assistant')
  assert.equal(chat.messages.value[1].sources.length, 1)
  assert.equal(chat.messages.value[1].hasEvidence, true)
  assert.equal(chat.loading.value, false)
  await new Promise((resolve) => setTimeout(resolve, 0))
  assert.equal(listCalls, 1)
})

test('AI 助教：游客提问不携带 studentId 且不拉取历史会话', async () => {
  let askPayload = null
  let listCalls = 0
  const chat = useTeachingChat({
    session: createSession({ studentId: null }),
    ask: async (payload) => {
      askPayload = payload
      return { answer: '游客回答' }
    },
    listConversations: async () => {
      listCalls += 1
      return { conversations: [] }
    },
    loadMessages: async () => ({ messages: [] }),
  })
  assert.equal(chat.isGuest.value, true)
  const ok = await chat.send('游客问题')
  assert.equal(ok, true)
  assert.equal(askPayload.studentId, undefined)
  assert.equal(askPayload.question, '游客问题')
  assert.equal(chat.isGuest.value, true)
  assert.equal(listCalls, 0)
  assert.equal(await chat.loadConversations(), false)
})

test('AI 助教：请求失败后重试会回退重复用户消息并重新请求', async () => {
  let calls = 0
  const chat = useTeachingChat({
    session: createSession(),
    ask: async (payload) => {
      calls += 1
      if (calls === 1) throw new Error('网络开小差')
      assert.equal(payload.question, '请解释过拟合')
      return { answer: '重试成功' }
    },
    loadMessages: async () => ({ messages: [] }),
    withHistory: false,
  })
  const ok = await chat.send('请解释过拟合')
  assert.equal(ok, false)
  assert.equal(chat.errorText.value, '网络开小差')
  assert.equal(chat.failedQuestion.value, '请解释过拟合')
  assert.equal(chat.messages.value.length, 1)
  assert.equal(chat.messages.value[0].role, 'user')

  const retried = await chat.retry()
  assert.equal(retried, true)
  assert.equal(calls, 2)
  assert.equal(chat.errorText.value, '')
  assert.equal(chat.messages.value.length, 2)
  assert.equal(chat.messages.value[0].role, 'user')
  assert.equal(chat.messages.value[1].role, 'assistant')
  assert.equal(chat.messages.value[1].content, '重试成功')
})

test('AI 助教：重置会中止在途请求并忽略迟到响应', async () => {
  let resolveAsk = null
  let signalSeen = null
  const chat = useTeachingChat({
    session: createSession(),
    ask: (payload, config) => {
      signalSeen = config?.signal
      return new Promise((resolve) => {
        resolveAsk = resolve
      })
    },
    loadMessages: async () => ({ messages: [] }),
  })
  const pending = chat.send('在途问题')
  assert.equal(chat.loading.value, true)
  assert.equal(chat.messages.value.length, 1)
  assert.ok(signalSeen)
  assert.equal(signalSeen.aborted, false)

  chat.reset()
  assert.equal(signalSeen.aborted, true)
  assert.equal(chat.loading.value, false)
  assert.equal(chat.messages.value.length, 0)
  resolveAsk && resolveAsk({ answer: '迟到回答' })
  await pending
  assert.equal(chat.messages.value.length, 0)
  assert.equal(chat.loading.value, false)
})

test('AI 助教：切换历史会话会中止旧加载并忽略过期响应', async () => {
  const resolvers = {}
  const chat = useTeachingChat({
    session: createSession(),
    ask: async () => ({ answer: '' }),
    loadMessages: (conversationId) =>
      new Promise((resolve) => {
        resolvers[conversationId] = resolve
      }),
  })
  const first = chat.openConversation('conv_old')
  assert.equal(chat.loadingHistory.value, true)
  const second = chat.openConversation('conv_new')
  assert.equal(chat.conversationId.value, 'conv_new')
  assert.equal(chat.loadingHistory.value, true)

  resolvers.conv_old && resolvers.conv_old({ messages: [{ role: 'assistant', message: '旧会话' }] })
  resolvers.conv_new && resolvers.conv_new({ messages: [{ role: 'assistant', message: '新会话' }] })
  await Promise.all([first, second])
  assert.equal(chat.loadingHistory.value, false)
  assert.equal(chat.messages.value.length, 1)
  assert.equal(chat.messages.value[0].content, '新会话')
})

test('AI 助教：buildQuestion 可注入课程学习页上下文且 withHistory=false 不拉历史', async () => {
  let payload = null
  const chat = useTeachingChat({
    session: createSession(),
    ask: async (input) => {
      payload = input
      return { answer: 'ok' }
    },
    loadConversations: async () => {
      throw new Error('不应调用 listConversations')
    },
    loadMessages: async () => ({ messages: [] }),
    buildQuestion: (question) => `我在学习《机器学习入门》。我的问题是：${question}`,
    withHistory: false,
  })
  await chat.send('什么是监督学习？')
  assert.equal(payload.question, '我在学习《机器学习入门》。我的问题是：什么是监督学习？')
})
