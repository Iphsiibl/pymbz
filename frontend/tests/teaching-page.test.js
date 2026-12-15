import assert from 'node:assert/strict'
import { after, before, test } from 'node:test'
import { fileURLToPath } from 'node:url'
import { createPinia } from 'pinia'
import { createServer } from 'vite'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory, createRouter } from 'vue-router'

let server, Page
const storage = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
before(async () => {
  Object.defineProperty(globalThis, 'localStorage', { configurable: true, value: { getItem: () => null } })
  server = await createServer({
    root: fileURLToPath(new URL('../', import.meta.url)),
    server: { middlewareMode: true, hmr: false, watch: null },
    optimizeDeps: { noDiscovery: true, include: [] },
  })
  Page = (await server.ssrLoadModule('/src/views/chat/teaching.vue')).default
})
after(async () => {
  await server?.close()
  if (storage) Object.defineProperty(globalThis, 'localStorage', storage)
  else delete globalThis.localStorage
})

// 注入会话快照，渲染实际模板，不发请求也不写入学员历史。
function renderPage({ student = false, messages = [] } = {}) {
  const app = createSSRApp({
    ...Page,
    setup(props, context) {
      const state = Page.setup(props, context)
      state.messages.value = messages
      return state
    },
  })
  const pinia = createPinia()
  if (student) pinia.state.value.auth = { user: { studentId: 'test' }, token: 'test' }
  app.use(pinia)
  app.use(createRouter({ history: createMemoryHistory(), routes: [{ path: '/login', component: {} }] }))
  return renderToString(app)
}

test('助教首页：游客先看到输入框和四个问题，登录后显示历史', async () => {
  const html = await renderPage()
  assert.match(html, /登录后可保存对话/)
  assert.doesNotMatch(html, /历史会话/)
  assert.match(html, /<textarea[^>]+id="ta-input"[\s\S]*试试这样问/)
  assert.equal(html.match(/class="ta-prompt-card"/g)?.length, 4)
  const student = await renderPage({ student: true })
  assert.match(student, /搜索历史会话/)
  assert.doesNotMatch(student, /登录后可保存对话/)
})

test('助教问答：多处引用按课件名汇总，展开仍可逐条定位', async () => {
  const sources = ['12_RAG与向量检索', '12_RAG与向量检索', '14_Milvus向量数据库'].map(
    (docTitle, index) => ({ docTitle, chapterTitle: '{', excerpt: `片段 ${index}` }),
  )
  const render = (items) => renderPage({
    messages: [{ id: 'a1', role: 'assistant', content: '回答', sources: items }],
  })
  const html = await render(sources)
  assert.doesNotMatch(html, /试试这样问|<details[^>]*\bopen\b/)
  assert.match(html, /RAG与向量检索、Milvus向量数据库/)
  assert.equal(html.match(/class="ta-source-card"/g)?.length, 3)
  assert.match(await render(sources.slice(0, 2)), /<details[^>]*\bopen\b/)
  assert.doesNotMatch(await render([]), /<details/)
})
