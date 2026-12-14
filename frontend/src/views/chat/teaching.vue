<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import ChatPanel from '@/components/ChatPanel.vue'
import Icon from '@/components/Icon.vue'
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
 *
 * 游客体验（助教是公开接口，契约 §2.4）：未登录也可提问，但
 *  - 不向 /teaching/ask 传 studentId（null 会被后端判 422「请求参数不合法」）；
 *  - 不请求历史会话列表（无可找回历史），侧栏改为注册 / 登录引导；
 *  - 页面内展示游客引导卡片，说明能力边界并引导注册登录。
 */
const router = useRouter()
const session = useSessionStore()
const isGuest = computed(() => !session.studentId)
const guideVisible = ref(true)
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
  if (isGuest.value) return // 游客没有可找回的历史，不发请求
  try {
    const data = await fetchConversations(session.studentId)
    conversations.value = data?.conversations || []
  } catch (e) {
    // 列表加载失败不阻断答疑，仅静默；错误由 http 拦截器统一提示
  }
}

/** 游客引导：去登录 / 注册，完成后回到本页继续体验。 */
function goAuth(path) {
  router.push({ path, query: { redirect: '/teaching' } })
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
    // 游客（未登录）不带 studentId 字段：助教是公开接口，后端按空学员处理
    const data = await askTeaching({
      conversationId: conversationId.value,
      ...(session.studentId ? { studentId: session.studentId } : {}),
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
        <span>学员：<code>{{ session.studentId || '游客' }}</code></span>
        <el-button size="small" @click="reset">新会话</el-button>
      </div>
    </header>

    <div class="ta-body">
      <aside class="ta-history">
        <template v-if="!isGuest">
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
        </template>
        <template v-else>
          <div class="ta-history-title">历史会话</div>
          <div class="ta-guest-side">
            <p class="ta-guest-side-tip">游客模式下的会话不会被保存，离开页面即丢失。</p>
            <el-button size="small" type="primary" class="ta-guest-btn" @click="goAuth('/register')">
              免费注册，保存会话
            </el-button>
            <el-button size="small" plain class="ta-guest-btn" @click="goAuth('/login')">
              已有账号，去登录
            </el-button>
          </div>
        </template>
      </aside>

      <section class="ta-main">
        <section v-if="isGuest && guideVisible" class="ta-guide">
          <div class="ta-guide-body">
            <strong class="ta-guide-title">
              <Icon name="sparkle" :size="15" /> 游客体验 · AI 助教
            </strong>
            <p class="ta-guide-text">
              这里的回答全部来自课程课件，有据可依；课件里没有的内容会如实告知，不会编造。
              点击下方快捷问题即可立刻体验。
            </p>
            <div class="ta-guide-actions">
              <el-button size="small" type="primary" @click="goAuth('/register')">免费注册</el-button>
              <el-button size="small" plain @click="goAuth('/login')">登录</el-button>
              <span class="ta-guide-note">登录后可保存历史会话，解锁自主练习 / 章节考试 / 学情报告</span>
            </div>
          </div>
          <button class="ta-guide-close" aria-label="关闭引导" @click="guideVisible = false">×</button>
        </section>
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

/* 侧栏游客引导：说明会话不保存，引导注册 / 登录 */
.ta-guest-side {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 4px;
}
.ta-guest-side-tip {
  margin: 0;
  font-size: 12px;
  line-height: 1.7;
  color: #6b7280;
}
.ta-guest-btn {
  width: 100%;
  margin-left: 0 !important; /* 覆盖 el-button 相邻按钮的左间距，改用纵向排列 */
}

/* 主区游客体验引导卡片 */
.ta-guide {
  position: relative;
  flex: none;
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 12px 34px 12px 14px;
  border: 1px solid #f0d9bd;
  border-radius: 10px;
  background: linear-gradient(120deg, #fff7ec, #ffefd9);
}
.ta-guide-title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 14px;
  color: #8a4b12;
}
.ta-guide-title svg {
  color: var(--mbz-brand, #e68f3b);
}
.ta-guide-text {
  margin: 6px 0;
  font-size: 13px;
  line-height: 1.7;
  color: #6d5a44;
}
.ta-guide-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.ta-guide-actions .el-button + .el-button {
  margin-left: 0;
}
.ta-guide-note {
  font-size: 12px;
  color: #9a8061;
}
.ta-guide-close {
  position: absolute;
  top: 8px;
  right: 10px;
  width: 22px;
  height: 22px;
  border: none;
  border-radius: 50%;
  background: transparent;
  color: #a1846a;
  font-size: 15px;
  line-height: 1;
  cursor: pointer;
}
.ta-guide-close:hover {
  background: #f3e3cd;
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
