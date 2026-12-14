<script setup>
import { onMounted, ref } from 'vue'

import ChatPanel from '@/components/ChatPanel.vue'
import {
  askTeaching, fetchConversationMessages, fetchConversations,
  sourceMarkdownUrl, sourcePdfUrl,
} from '@/api/teaching'
import { useSessionStore } from '@/stores/session'
import assistantAvatar from './ta-avatar.jpg'

/**
 * 智能助教 · 答疑窗口页面 —— 负责人：组员 3（TA-08 / TA-09）
 * 复用公共 ChatPanel 展示对话；在自身页面内为 sources 增加点击展开
 * excerpt 与课件位置的能力，不改 ChatPanel 等公共组件。
 */
const session = useSessionStore()
const conversationId = ref(session.newConversationId('teaching'))
const loading = ref(false)
const errorText = ref('')
const messages = ref([])
const conversations = ref([])
const loadingHistory = ref(false)
const sourceDialog = ref(false)
const activeSource = ref(null)

/** 把落库消息（role/message/sources）转成 ChatPanel 的 messages 结构。 */
function messagesToRecords(items = []) {
  const out = []
  for (const m of items) {
    out.push({
      role: m.role,
      content: m.message,
      sources: m.sources || [],
    })
  }
  return out
}

async function loadConversations() {
  try {
    const data = await fetchConversations(session.studentId)
    conversations.value = data?.conversations || []
  } catch (e) {
    // 列表加载失败不阻断答疑，仅静默；错误由 http 拦截器统一提示
  }
}

async function openConversation(cid) {
  if (loadingHistory.value) return
  conversationId.value = cid
  loadingHistory.value = true
  errorText.value = ''
  try {
    const data = await fetchConversationMessages(cid)
    messages.value = messagesToRecords(data?.messages || [])
  } catch (e) {
    errorText.value = e?.message || '历史会话加载失败'
  } finally {
    loadingHistory.value = false
  }
}

// 预置问题：覆盖「有依据」与「无依据」两种分支，点一下即可测
// 注意：天气这类实时查询已被后端判为超范围（不在答疑范围），不再作为快捷测试项挂在这里。
const presets = [
  'RAG 是什么？',
  '向量检索和关键词检索有什么区别？',
  '如何购买服务器和备案域名？',
]

async function send(text) {
  const q = String(text ?? '').trim()
  if (!q || loading.value || loadingHistory.value) return
  loading.value = true
  errorText.value = ''
  messages.value.push({ role: 'user', content: q, sources: [] })
  try {
    // 响应经 http 拦截器解包，data 即 { conversationId, answer, sources, hasEvidence }
    const data = await askTeaching({
      conversationId: conversationId.value,
      studentId: session.studentId,
      question: q,
    })
    messages.value.push({
      role: 'assistant',
      content: data?.answer || '（无回答）',
      sources: data?.sources || [],
    })
    loadConversations() // 新会话首轮落库后刷新左侧列表
  } catch (e) {
    errorText.value = e?.message || '答疑服务暂时不可用，请稍后重试'
  } finally {
    loading.value = false
  }
}

function reset() {
  messages.value = []
  conversationId.value = session.newConversationId('teaching')
  errorText.value = ''
}

/**
 * ChatPanel 的 sources 列表由公共组件渲染，不能在组件内部改它。
 * 这里在父容器做事件委托：点击某条来源时，按它在 ChatPanel 里的
 * 消息序号 + 来源序号，映射回 messages 中的完整 source（含 excerpt / anchor）。
 */
function sourceFromEvent(event) {
  const target = event.target
  if (!(target instanceof Element)) return null
  const li = target.closest('.sources li')
  if (!li) return null
  const item = target.closest('.chat-item')
  const list = item?.parentElement
  if (!item || !list) return null
  // 加载中的“正在思考…”也是一个 chat-item，按气泡内容排除，避免索引错位
  const items = Array.from(list.querySelectorAll('.chat-item')).filter(
    (el) => !el.querySelector('.bubble.muted'),
  )
  const messageIndex = items.indexOf(item)
  if (messageIndex < 0) return null
  const sourceIndex = Array.from(item.querySelectorAll('.sources li')).indexOf(li)
  if (sourceIndex < 0) return null
  return messages.value[messageIndex]?.sources?.[sourceIndex] || null
}

function onPanelClick(event) {
  const source = sourceFromEvent(event)
  if (!source) return
  activeSource.value = source
  sourceDialog.value = true
}

function onPanelDblClick(event) {
  const source = sourceFromEvent(event)
  if (source) openSourcePdf(source)
}

/** sources 的 docTitle 即课件文件名（不含扩展名），缺失时回退 chapterId。 */
function docIdOf(source) {
  return source?.docTitle || source?.chapterId || ''
}

function openInNewTab(url) {
  if (!url) return
  window.open(url, '_blank', 'noopener,noreferrer')
}

function openSourcePdf(source = activeSource.value) {
  openInNewTab(sourcePdfUrl(docIdOf(source), source?.anchor || ''))
}

function openSourceMarkdown(source = activeSource.value) {
  openInNewTab(sourceMarkdownUrl(docIdOf(source)))
}

function closeSourceDialog() {
  sourceDialog.value = false
}

/** 后端返回 ISO 时间串（如 2026-12-14T20:50:26+08:00），列表里显示成可读格式。 */
function formatLastTime(value) {
  if (!value) return ''
  const m = String(value).match(/^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})/)
  return m ? `${m[1]}-${m[2]}-${m[3]} ${m[4]}:${m[5]}` : String(value)
}

onMounted(loadConversations)
</script>

<template>
  <div class="ta-chat">
    <header class="ta-head">
      <img :src="assistantAvatar" alt="AI 小助手" class="ta-avatar" />
      <div class="ta-head-text">
        <h2>智能助教</h2>
        <span>课件答疑 · 有据可依</span>
      </div>
      <div class="ta-meta">
        <span>会话：<code>{{ conversationId }}</code></span>
        <span>学员：<code>{{ session.studentId }}</code></span>
        <el-button size="small" @click="reset">新会话</el-button>
      </div>
    </header>

    <div class="ta-body">
      <aside class="ta-history">
        <div class="ta-history-title">历史会话（{{ conversations.length }}）</div>
        <p v-if="!conversations.length" class="ta-history-empty">暂无历史会话</p>
        <button
          v-for="c in conversations"
          :key="c.conversationId"
          class="ta-history-item"
          :class="{ active: c.conversationId === conversationId }"
          :title="c.conversationId"
          @click="openConversation(c.conversationId)"
        >
          <span class="ta-hi-title">{{ c.title }}</span>
          <span class="ta-hi-meta">{{ c.messageCount }} 条 · {{ formatLastTime(c.lastTime) }}</span>
        </button>
      </aside>

      <section class="ta-main">
        <div class="ta-tip">单击来源看摘录与课件位置，双击直接跳到 PDF 中的证据页</div>
        <div class="ta-chatpanel-wrap" @click="onPanelClick" @dblclick="onPanelDblClick">
          <ChatPanel
            :messages="messages"
            :loading="loading"
            placeholder="输入问题，回车发送"
            @send="send"
          />
        </div>
        <p v-if="errorText" class="ta-error">{{ errorText }}</p>
        <div class="ta-presets">
          <el-button
            v-for="q in presets"
            :key="q"
            size="small"
            plain
            :disabled="loading || loadingHistory"
            @click="send(q)"
          >{{ q }}</el-button>
        </div>
      </section>
    </div>

    <el-dialog v-model="sourceDialog" :title="activeSource?.chapterTitle || '课件来源'" width="520px" append-to-body>
      <div class="src-detail">
        <div class="src-row">
          <span class="src-label">课件位置</span>
          <span class="src-value">{{ activeSource?.anchor || '—' }}</span>
        </div>
        <div class="src-row">
          <span class="src-label">课件文件</span>
          <span class="src-value">{{ activeSource?.docTitle || '—' }}</span>
        </div>
        <div class="src-row">
          <span class="src-label">章节 / 视频</span>
          <span class="src-value">
            {{ activeSource?.chapterId || '—' }} / {{ activeSource?.videoId || '—' }}
          </span>
        </div>
        <div class="src-excerpt">
          <div class="src-label">片段摘录</div>
          <p class="src-value">{{ activeSource?.excerpt || '（暂无摘录）' }}</p>
        </div>
      </div>
      <template #footer>
        <el-button @click="closeSourceDialog">关闭</el-button>
        <el-button @click="openSourceMarkdown()">查看 Markdown 文本</el-button>
        <el-button type="primary" @click="openSourcePdf()">跳到 PDF 证据页</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.ta-chat {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-width: 1100px;
  height: calc(100vh - 140px);
  min-height: 560px;
  margin: 0 auto;
}

/* 顶部助手信息 */
.ta-head {
  display: flex;
  align-items: center;
  gap: 12px;
  flex: none;
  padding: 12px 16px;
  background: linear-gradient(135deg, #409eff, #337ecc);
  border-radius: 10px;
  color: #fff;
}
.ta-avatar {
  width: 40px;
  height: 40px;
  flex: none;
  border-radius: 50%;
  object-fit: cover;
  border: 2px solid rgba(255, 255, 255, 0.85);
}
.ta-head-text {
  display: flex;
  flex-direction: column;
  line-height: 1.35;
  flex: 1;
}
.ta-head-text h2 {
  margin: 0;
  font-size: 16px;
  font-weight: 600;
}
.ta-head-text span {
  font-size: 11px;
  opacity: 0.85;
}
.ta-meta {
  display: flex;
  align-items: center;
  gap: 12px;
  font-size: 12px;
}
.ta-meta code {
  color: #fff;
  opacity: 0.9;
}

/* 主体：左历史 + 右 ChatPanel */
.ta-body {
  flex: 1;
  display: flex;
  gap: 12px;
  min-height: 0;
}
.ta-history {
  width: 220px;
  flex: none;
  overflow-y: auto;
  padding: 10px;
  border: 1px solid #e5e7eb;
  border-radius: 10px;
  background: #fcfcfd;
}
.ta-history-title {
  font-size: 12px;
  font-weight: 500;
  color: #6b7280;
  margin-bottom: 8px;
}
.ta-history-empty {
  font-size: 12px;
  color: #9ca3af;
  text-align: center;
  padding: 16px 0;
}
.ta-history-item {
  display: flex;
  flex-direction: column;
  gap: 2px;
  width: 100%;
  text-align: left;
  padding: 8px;
  margin-bottom: 6px;
  border: 1px solid transparent;
  border-radius: 6px;
  background: #fff;
  cursor: pointer;
}
.ta-history-item:hover {
  background: #f3f6fb;
}
.ta-history-item.active {
  border-color: #409eff;
  background: #ecf5ff;
}
.ta-hi-title {
  font-size: 13px;
  color: #303133;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.ta-hi-meta {
  font-size: 11px;
  color: #909399;
}

.ta-main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.ta-tip {
  flex: none;
  font-size: 12px;
  color: #6b7280;
}
.ta-chatpanel-wrap {
  flex: 1;
  min-height: 0;
  display: flex;
}
.ta-chatpanel-wrap :deep(.chat-panel) {
  width: 100%;
  height: 100%;
  min-height: 0;
}
/* 公共 ChatPanel 的 sources 是普通 li：只在本页用样式标记为可点，
   点击行为由 onPanelClick 事件委托实现，不改公共组件源码 */
.ta-chatpanel-wrap :deep(.sources li) {
  cursor: pointer;
  color: #409eff;
  padding: 2px 0;
}
.ta-chatpanel-wrap :deep(.sources li:hover) {
  text-decoration: underline;
}
.ta-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  flex: none;
}
.ta-error {
  flex: none;
  color: #f56c6c;
  font-size: 12px;
  margin: 0;
}

/* 来源详情弹窗 */
.src-detail {
  display: flex;
  flex-direction: column;
  gap: 10px;
}
.src-row {
  display: flex;
  gap: 12px;
  font-size: 13px;
  line-height: 1.6;
}
.src-label {
  flex: none;
  width: 72px;
  color: #6b7280;
}
.src-value {
  flex: 1;
  color: #303133;
  word-break: break-word;
}
.src-excerpt {
  padding: 10px;
  border-radius: 6px;
  background: #f9fafb;
}
.src-excerpt p {
  margin: 6px 0 0;
  white-space: pre-wrap;
  font-size: 13px;
  line-height: 1.7;
}
</style>
