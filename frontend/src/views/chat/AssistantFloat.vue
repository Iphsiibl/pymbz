<script setup>
/**
 * AI 小助手悬浮球 —— 负责人：组员 3（智能助教）
 * 全局悬浮在页面右下角，点开展开助教对话面板，直接复用助教 API（askTeaching）。
 * 自包含：只依赖自己的 api/teaching.js + stores/session，不碰组长维护的路由与公共组件。
 */
import { nextTick, ref, watch } from 'vue'

import { askTeaching, fetchConversationMessages, fetchConversations } from '@/api/teaching'
import { useSessionStore } from '@/stores/session'
import assistantAvatar from './ta-avatar.jpg'

const session = useSessionStore()
const open = ref(false)
const conversationId = ref(session.newConversationId('teaching-float'))
const question = ref('')
const loading = ref(false)
const errorText = ref('')
const records = ref([])
const listRef = ref(null)
const showHistory = ref(false)
const conversations = ref([])
const loadingHistory = ref(false)

/** 落库消息 -> 悬浮球气泡记录（user 一条 + assistant 一条）。 */
function messagesToRecords(messages = []) {
  const out = []
  for (const m of messages) {
    if (m.role === 'user') {
      out.push({ role: 'user', content: m.message })
    } else {
      out.push({
        role: 'assistant',
        answer: m.message,
        hasEvidence: (m.sources || []).length > 0,
        sources: m.sources || [],
      })
    }
  }
  return out
}

async function loadConversations() {
  try {
    const data = await fetchConversations(session.studentId)
    conversations.value = data?.conversations || []
  } catch (e) {
    // 静默，http 拦截器已提示
  }
}

async function openConversation(cid) {
  if (loadingHistory.value) return
  conversationId.value = cid
  loadingHistory.value = true
  errorText.value = ''
  try {
    const data = await fetchConversationMessages(cid)
    records.value = messagesToRecords(data?.messages || [])
    showHistory.value = false
  } catch (e) {
    errorText.value = e?.message || '历史会话加载失败'
  } finally {
    loadingHistory.value = false
  }
}

function toggleHistory() {
  showHistory.value = !showHistory.value
  if (showHistory.value) loadConversations()
}

const presets = [
  'RAG 是什么？',
  '向量检索和关键词检索有什么区别？',
  '如何购买服务器和备案域名？',
]

function toggle() {
  open.value = !open.value
}

async function send(text) {
  const q = String(text ?? question.value).trim()
  if (!q || loading.value) return
  loading.value = true
  errorText.value = ''
  question.value = ''
  records.value.push({ role: 'user', content: q })
  try {
    const data = await askTeaching({
      conversationId: conversationId.value,
      studentId: session.studentId,
      question: q,
    })
    records.value.push({
      role: 'assistant',
      answer: data?.answer || '（无回答）',
      hasEvidence: data?.hasEvidence !== false,
      sources: data?.sources || [],
    })
    if (showHistory.value) loadConversations()
  } catch (e) {
    errorText.value = e?.message || '答疑服务暂时不可用，请稍后重试'
  } finally {
    loading.value = false
  }
}

function reset() {
  records.value = []
  conversationId.value = session.newConversationId('teaching-float')
  errorText.value = ''
  question.value = ''
  showHistory.value = false
}

watch(
  () => records.value.length,
  async () => {
    await nextTick()
    if (listRef.value) listRef.value.scrollTop = listRef.value.scrollHeight
  },
)
</script>

<template>
  <div class="af-root">
    <transition name="af-panel">
      <section v-if="open" class="af-panel" aria-label="AI 小助手">
        <header class="af-head">
          <img :src="assistantAvatar" alt="AI 小助手" class="af-avatar" />
          <div class="af-head-text">
            <strong>AI 小助手</strong>
            <span>课件答疑 · 有据可依</span>
          </div>
          <button class="af-history-btn" :class="{ active: showHistory }" title="历史会话" @click="toggleHistory">☰</button>
          <button class="af-reset" title="新会话" @click="reset">↻</button>
          <button class="af-close" title="收起" @click="open = false">×</button>
        </header>

        <div v-if="showHistory" class="af-history">
          <div class="af-history-head">历史会话（{{ conversations.length }}）</div>
          <p v-if="!conversations.length" class="af-history-empty">暂无历史会话</p>
          <button
            v-for="c in conversations"
            :key="c.conversationId"
            class="af-history-item"
            :class="{ active: c.conversationId === conversationId }"
            @click="openConversation(c.conversationId)"
          >
            <span class="af-hi-title">{{ c.title }}</span>
            <span class="af-hi-meta">{{ c.messageCount }} 条</span>
          </button>
        </div>

        <div ref="listRef" class="af-list">
          <div class="af-welcome">
            <img :src="assistantAvatar" alt="" class="af-avatar af-avatar-sm" />
            <p>你好，我是 AI 小助手。关于课件内容尽管问我，我会依据课件作答并附上参考课件。</p>
          </div>

          <div v-for="(m, i) in records" :key="i" class="af-msg" :class="m.role">
            <div class="af-bubble">
              <template v-if="m.role === 'user'">{{ m.content }}</template>
              <template v-else>
                <span class="af-badge" :class="m.hasEvidence ? 'ok' : 'no'">
                  {{ m.hasEvidence ? '有依据' : '无依据' }}
                </span>
                <div class="af-answer">{{ m.answer }}</div>
                <div v-if="m.sources.length" class="af-src">
                  参考课件：{{ m.sources.map((s) => s.docTitle || s.chapterId || s.videoId).join('、') }}
                </div>
              </template>
            </div>
          </div>

          <div v-if="loading" class="af-loading">检索中…</div>
        </div>

        <p v-if="errorText" class="af-error">{{ errorText }}</p>

        <div class="af-presets">
          <el-button
            v-for="q in presets"
            :key="q"
            size="small"
            plain
            :disabled="loading"
            @click="send(q)"
          >{{ q }}</el-button>
        </div>

        <div class="af-input">
          <el-input
            v-model="question"
            placeholder="输入问题，回车发送"
            :disabled="loading"
            @keyup.enter="send()"
          />
          <el-button type="primary" :loading="loading" @click="send()">发送</el-button>
        </div>
      </section>
    </transition>

    <button class="af-ball" :class="{ open: open }" :title="open ? '收起 AI 小助手' : '打开 AI 小助手'" @click="toggle">
      <img :src="assistantAvatar" alt="AI 小助手" />
      <span v-if="!open" class="af-dot"></span>
    </button>
  </div>
</template>

<style scoped>
.af-root {
  position: fixed;
  right: 24px;
  bottom: 24px;
  z-index: 2000;
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 12px;
  font-family: inherit;
}

/* 悬浮球 */
.af-ball {
  position: relative;
  width: 56px;
  height: 56px;
  padding: 0;
  border: 2px solid #fff;
  border-radius: 50%;
  background: #409eff;
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.22);
  cursor: pointer;
  overflow: hidden;
  transition: transform 0.18s ease, box-shadow 0.18s ease;
}
.af-ball:hover {
  transform: scale(1.06);
  box-shadow: 0 6px 22px rgba(0, 0, 0, 0.28);
}
.af-ball img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}
.af-dot {
  position: absolute;
  top: 2px;
  right: 2px;
  width: 12px;
  height: 12px;
  border-radius: 50%;
  background: #67c23a;
  border: 2px solid #fff;
}

/* 对话面板 */
.af-panel {
  width: 360px;
  max-width: calc(100vw - 32px);
  height: 520px;
  max-height: calc(100vh - 120px);
  display: flex;
  flex-direction: column;
  background: #fff;
  border: 1px solid #e5e7eb;
  border-radius: 12px;
  box-shadow: 0 10px 36px rgba(0, 0, 0, 0.18);
  overflow: hidden;
}
.af-head {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px;
  background: linear-gradient(135deg, #409eff, #337ecc);
  color: #fff;
}
.af-avatar {
  width: 40px;
  height: 40px;
  border-radius: 50%;
  object-fit: cover;
  border: 2px solid rgba(255, 255, 255, 0.85);
  flex: none;
}
.af-avatar-sm {
  width: 30px;
  height: 30px;
}
.af-head-text {
  display: flex;
  flex-direction: column;
  line-height: 1.35;
  flex: 1;
}
.af-head-text strong {
  font-size: 15px;
  font-weight: 600;
}
.af-head-text span {
  font-size: 11px;
  opacity: 0.85;
}
.af-history-btn,
.af-reset,
.af-close {
  border: none;
  background: rgba(255, 255, 255, 0.18);
  color: #fff;
  width: 26px;
  height: 26px;
  border-radius: 6px;
  font-size: 16px;
  line-height: 1;
  cursor: pointer;
}
.af-reset:hover,
.af-close:hover,
.af-history-btn:hover {
  background: rgba(255, 255, 255, 0.32);
}
.af-history-btn.active {
  background: rgba(255, 255, 255, 0.4);
}

/* 历史会话列表 */
.af-history {
  flex: none;
  max-height: 180px;
  overflow-y: auto;
  padding: 8px 10px;
  background: #eef3f9;
  border-bottom: 1px solid #e5e7eb;
}
.af-history-head {
  font-size: 11px;
  color: #6b7280;
  margin-bottom: 6px;
}
.af-history-empty {
  font-size: 11px;
  color: #9ca3af;
  text-align: center;
  margin: 8px 0;
}
.af-history-item {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 8px;
  width: 100%;
  text-align: left;
  padding: 6px 8px;
  margin-bottom: 4px;
  border: 1px solid transparent;
  border-radius: 5px;
  background: #fff;
  cursor: pointer;
}
.af-history-item:hover {
  background: #f3f6fb;
}
.af-history-item.active {
  border-color: #409eff;
  background: #ecf5ff;
}
.af-hi-title {
  font-size: 12px;
  color: #303133;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.af-hi-meta {
  flex: none;
  font-size: 10px;
  color: #909399;
}

.af-list {
  flex: 1;
  overflow-y: auto;
  padding: 12px;
  background: #f7f9fb;
}
.af-welcome {
  display: flex;
  gap: 8px;
  align-items: flex-start;
  margin-bottom: 14px;
}
.af-welcome p {
  margin: 0;
  padding: 8px 10px;
  background: #fff;
  border-radius: 8px;
  font-size: 12px;
  line-height: 1.6;
  color: #4b5563;
}
.af-msg {
  display: flex;
  margin-bottom: 12px;
}
.af-msg.user {
  justify-content: flex-end;
}
.af-bubble {
  max-width: 86%;
  padding: 8px 10px;
  border-radius: 8px;
  font-size: 13px;
  line-height: 1.6;
  word-break: break-word;
}
.af-msg.user .af-bubble {
  background: #409eff;
  color: #fff;
  border-bottom-right-radius: 2px;
}
.af-msg.assistant .af-bubble {
  background: #fff;
  color: #303133;
  border: 1px solid #eef0f2;
  border-bottom-left-radius: 2px;
}
.af-badge {
  display: inline-block;
  font-size: 10px;
  padding: 1px 5px;
  border-radius: 3px;
  margin-right: 6px;
}
.af-badge.ok {
  background: #ecfdf5;
  color: #059669;
}
.af-badge.no {
  background: #fef2f2;
  color: #dc2626;
}
.af-answer {
  white-space: pre-wrap;
  margin-top: 4px;
}
.af-src {
  margin-top: 6px;
  font-size: 11px;
  color: #909399;
  line-height: 1.5;
}
.af-loading {
  color: #9ca3af;
  font-size: 12px;
  text-align: center;
  padding: 6px 0;
}
.af-error {
  color: #f56c6c;
  font-size: 12px;
  margin: 0;
  padding: 0 12px;
}
.af-presets {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  padding: 8px 12px 0;
}
.af-input {
  display: flex;
  gap: 8px;
  padding: 10px 12px;
}

/* 面板展开动画 */
.af-panel-enter-active,
.af-panel-leave-active {
  transition: opacity 0.16s ease, transform 0.16s ease;
}
.af-panel-enter-from,
.af-panel-leave-to {
  opacity: 0;
  transform: translateY(10px);
}
</style>
