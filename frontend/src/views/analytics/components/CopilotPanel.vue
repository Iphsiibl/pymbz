<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { chatWithAnalyticsAgent } from '@/api/analytics.js'
import AnIcon from './AnIcon.vue'
import {
  DEFAULT_QUICK_QUESTIONS,
  chapterQuestion,
  mergeQuickQuestions,
} from '../model.js'

const props = defineProps({
  studentId: { type: String, default: '' },
  weakest: { type: Object, default: null },
  hasGradedData: Boolean,
})

const emit = defineEmits(['analytics-updated'])

const input = ref('')
const messages = ref([])
const conversationId = ref('')
const quickQuestions = ref([...DEFAULT_QUICK_QUESTIONS])
const loading = ref(false)
const error = ref('')
const failedRequest = ref(null)
const threadEl = ref(null)

let messageSeq = 0
let requestSeq = 0

const hasStudent = computed(() => Boolean(props.studentId))

const banner = ref(null)
const dialog = ref(null)
const editor = ref(null)
const chapter = ref('')
const showShortcut = ref(false)
const unread = ref(false)
let observer

// 收起面板不卸载会话，回复和未发送的草稿继续保留。
function open(topic) {
  if (topic) chapter.value = topic
  if (!dialog.value?.open) dialog.value?.showModal()
  const scrollToReply = unread.value || error.value
  unread.value = false
  if (window.matchMedia('(pointer:fine)').matches) editor.value?.focus({ preventScroll: true })
  if (scrollToReply) showLatest()
}
defineExpose({ open })

function showLatest() {
  nextTick(() => {
    const thread = threadEl.value
    if (thread?.lastElementChild && dialog.value?.open) {
      const last = thread.lastElementChild
      thread.scrollTop = Math.min(thread.scrollHeight, last.offsetTop - 12)
    }
  })
}

onMounted(() => {
  if (typeof IntersectionObserver === 'undefined') return
  observer = new IntersectionObserver(([entry]) => {
    showShortcut.value = entry.boundingClientRect.bottom < 76
  }, { rootMargin: '-76px 0px 0px' })
  observer.observe(banner.value)
})
const quickList = computed(() => chapter.value
  ? ['这章应该怎么复习？', '哪些知识点容易出错？', '帮我安排一次 20 分钟的复习。']
  : quickQuestions.value.slice(0, 3))
const canSend = computed(
  () => hasStudent.value && !loading.value && input.value.trim().length > 0,
)

function nextMessageId() {
  messageSeq += 1
  return `msg-${messageSeq}`
}

function makeConversationId() {
  if (globalThis.crypto?.randomUUID) return `analytics-${globalThis.crypto.randomUUID()}`
  return `analytics-${Date.now()}-${Math.random().toString(36).slice(2)}`
}

function friendlyError(err) {
  const message = typeof err?.message === 'string' ? err.message.trim() : ''
  if (message) return message
  return 'AI 学习诊断暂时不可用，请稍后重试。'
}

async function runRequest(text, { appendUser = true, displayText = '', isDiagnosis = false } = {}) {
  const content = String(text || '').trim()
  const isDiagnosisRequest = Boolean(isDiagnosis)
  if ((!content && !isDiagnosisRequest) || loading.value || !hasStudent.value) return
  error.value = ''
  failedRequest.value = null
  const display = displayText || content || '生成整体诊断'
  if (appendUser) {
    messages.value.push({ id: nextMessageId(), role: 'user', content: display })
  }
  if (!conversationId.value) conversationId.value = makeConversationId()
  loading.value = true
  const seq = ++requestSeq
  showLatest()

  try {
    const payload = {
      studentId: props.studentId,
      conversationId: conversationId.value,
      includeAnalytics: true,
    }
    // 整体诊断沿用既有接口语义：不传 message，由后端生成综合诊断。
    if (!isDiagnosisRequest) payload.message = content

    const response = await chatWithAnalyticsAgent(payload)
    if (seq !== requestSeq) return

    const reply = typeof response?.reply === 'string' ? response.reply.trim() : ''
    if (!reply) throw new Error('AI 暂未返回内容，请稍后重试。')

    if (typeof response.conversationId === 'string' && response.conversationId) {
      conversationId.value = response.conversationId
    }
    if (Array.isArray(response.quickQuestions) && response.quickQuestions.length) {
      quickQuestions.value = mergeQuickQuestions(response.quickQuestions).slice(0, 4)
    }
    if (response.analytics && typeof response.analytics === 'object') {
      emit('analytics-updated', response.analytics)
    }
    messages.value.push({
      id: nextMessageId(),
      role: 'assistant',
      content: reply,
      generatedBy: typeof response.generatedBy === 'string' ? response.generatedBy : '',
    })
    unread.value = !dialog.value?.open
    showLatest()
  } catch (err) {
    if (seq !== requestSeq) return
    error.value = friendlyError(err)
    failedRequest.value = { message: content, isDiagnosis: isDiagnosisRequest }
    showLatest()
  } finally {
    if (seq === requestSeq) {
      loading.value = false
    }
  }
}

function sendMessage(text) {
  const question = chapterQuestion(chapter.value, text)
  runRequest(question)
}

function submit() {
  if (!canSend.value) return
  const text = input.value
  input.value = ''
  sendMessage(text)
}

function generateDiagnosis() {
  open()
  chapter.value = ''
  runRequest('', { displayText: '帮我做一次整体学习诊断', isDiagnosis: true })
}

function retry() {
  if (loading.value || !failedRequest.value) return
  const request = failedRequest.value
  failedRequest.value = null
  error.value = ''
  runRequest(request.message, { appendUser: false, isDiagnosis: request.isDiagnosis })
}

function resetConversation() {
  chapter.value = ''
  unread.value = false
  requestSeq += 1
  messages.value = []
  conversationId.value = ''
  quickQuestions.value = [...DEFAULT_QUICK_QUESTIONS]
  error.value = ''
  failedRequest.value = null
  loading.value = false
  input.value = ''
}

function onTextareaKeydown(event) {
  if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) {
    event.preventDefault()
    submit()
  }
}

watch(
  () => props.studentId,
  () => {
    resetConversation()
  },
)

onBeforeUnmount(() => {
  observer?.disconnect()
  dialog.value?.close()
  requestSeq += 1
})
</script>

<template>
  <section ref="banner" class="guide-banner" aria-label="AI 学习诊断助手">
    <img src="./study-guide.svg" alt="" class="robot" />
    <div class="intro">
      <h2>AI 学习诊断助手</h2>
      <p v-if="weakest">今天建议先复习<strong>「{{ weakest.chapterTitle }}」</strong></p>
      <p v-else>{{ hasGradedData ? '根据你的作答表现，找出下一步的复习重点。' : '先完成一次练习，或问问助手如何开始学习。' }}</p>
    </div>
    <div class="guide-actions">
      <button class="diagnose" @click="messages.length ? open() : generateDiagnosis()">
        <AnIcon name="sparkle" :size="19" />
        {{ loading ? '正在诊断…' : unread ? '查看新回复' : messages.length ? '继续对话' : '生成学习诊断' }}
      </button>
      <button v-if="!messages.length" class="talk" @click="open()"><AnIcon name="chat" :size="18" />问问助手</button>
      <button v-else class="talk" :disabled="loading" @click="generateDiagnosis">重新诊断</button>
    </div>
  </section>

  <button v-if="showShortcut" type="button" class="floating-ai" aria-haspopup="dialog" @click="open()">
    <AnIcon name="sparkle" :size="20" />{{ unread ? '查看新回复' : 'AI 诊断' }}
  </button>

  <dialog ref="dialog" class="assistant" aria-labelledby="guide-title" @click.self="dialog.close()">
    <div class="chat-layout">
      <header class="chat-head">
        <img src="./study-guide.svg" alt="" />
        <h2 id="guide-title">AI 学习诊断助手</h2>
        <button v-if="messages.length" :disabled="loading" class="new" @click="resetConversation">新对话</button>
        <button class="minimize" aria-label="收起助手" autofocus @click="dialog.close()"><AnIcon name="close" :size="21" /></button>
      </header>
      <div ref="threadEl" class="thread" role="log" aria-live="polite" :aria-busy="loading">
        <div v-if="!messages.length" class="welcome">
          <h3>{{ chapter ? '想从这章的哪里开始？' : '今天想解决什么问题？' }}</h3>
          <button v-if="!chapter" class="start" @click="generateDiagnosis">
            <AnIcon name="sparkle" />生成整体诊断<AnIcon name="arrow" />
          </button>
          <button v-for="question in quickList" :key="question" @click="sendMessage(question)">
            {{ question }}<AnIcon name="arrow" :size="16" />
          </button>
        </div>
        <article v-for="item in messages" :key="item.id" class="message" :class="item.role">
          <div v-if="item.role === 'assistant'" class="sender">
            <AnIcon name="sparkle" :size="17" />
            {{ item.generatedBy === 'fallback' ? '系统复习建议' : 'AI 学习助手' }}
          </div>
          <p>{{ item.content }}</p>
        </article>
        <div v-if="loading" class="busy" role="status">
          <AnIcon name="refresh" class="is-spinning" :size="16" /> 正在分析你的学习记录…
        </div>
        <div v-if="error" class="failure" role="alert">
          <p>{{ error }}</p>
          <button @click="retry">重新发送</button>
        </div>
      </div>
      <div class="composer">
        <div v-if="chapter" class="topic">
          <AnIcon name="book" :size="15" /><span>{{ chapter }}</span>
          <button aria-label="取消关联章节" @click="chapter = ''"><AnIcon name="close" :size="16" /></button>
        </div>
        <div v-if="messages.length && !error && !loading" class="followups">
          <button v-for="q in quickList" :key="q" @click="sendMessage(q)">{{ q }}</button>
        </div>
        <form @submit.prevent="submit">
          <textarea ref="editor" v-model="input" rows="2" aria-label="输入学习问题"
            :placeholder="chapter ? '想问这章的哪个知识点？' : '输入你的学习问题…'"
            @keydown="onTextareaKeydown"></textarea>
          <button type="submit" :disabled="!canSend" aria-label="发送问题"><AnIcon name="send" :size="20" /></button>
        </form>
        <small>AI 建议仅供参考</small>
      </div>
    </div>
  </dialog>
</template>

<style scoped>
.guide-banner {
  position: relative;
  isolation: isolate;
  display: flex;
  align-items: center;
  gap: 18px;
  padding: 8px clamp(20px, 3vw, 40px) 8px 20px;
  background: linear-gradient(107deg,#ffe1bf 0%,#fff2e3 19%,#fffaf3 52%,#ffebdb);
  overflow: hidden;
  border: 1px solid #ffd6b4;
  border-radius: 20px;
}
.guide-banner::before, .guide-banner::after {
  content: '';
  position: absolute;
  pointer-events: none;
  z-index: -1;
}
.guide-banner::before {
  inset: 0;
  background-image: radial-gradient(#f69c4d55 1px, transparent 1px);
  background-size: 12px 12px;
  mask-image: linear-gradient(100deg,black,transparent 23%, transparent 65%,black);
}
.guide-banner::after {
  right: 0;
  width: 460px;
  height: 195px;
  transform: translateX(52px) rotate(-22deg);
  border-radius: 50%;
  border: 1px solid #ffbb8644;
  box-shadow: 0 0 0 18px #ffffff42, 0 0 0 36px #ffffff42, 0 0 0 54px #ffffff42;
}
.robot { width: 130px; flex: none; }
.intro { flex: 1; min-width: 0; }
.intro h2 { font-size: 22px; letter-spacing: -.02em; color: #3c261c; }
.intro p { color: #78503b; font-size: 14px; margin-top: 5px; overflow-wrap: anywhere; }
.intro strong { color: #a83e0a; font-weight: 600; }
.guide-actions { display: flex; gap: 10px; flex: none; }
.guide-actions button, .floating-ai, .assistant button, .sender, .topic, .busy {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 7px;
}
.guide-actions button, .floating-ai {
  border: 1px solid transparent;
  padding: 0 18px;
  min-height: 44px;
  border-radius: 12px;
  font-size: 14px;
  font-weight: 650;
  white-space: nowrap;
  transition: transform .2s, box-shadow .2s;
}
.diagnose, .floating-ai, form button {
  background: linear-gradient(110deg,#f46923,#d34709);
  color: white;
  box-shadow: 0 5px 12px #db570723;
}
.guide-actions .talk { background: #fffdf9; border-color: #ffc798; color: #a53b08; }
.guide-actions button:hover:enabled, .floating-ai:hover { transform: translateY(-2px); box-shadow: 0 6px 16px #db57072e; }
.floating-ai {
  position: fixed;
  z-index: 85;
  right: 22px;
  bottom: calc(22px + env(safe-area-inset-bottom));
  border-radius: 32px;
  box-shadow: 0 5px 18px #89310635;
}
:global(body:has(.assistant[open])) { overflow: hidden; }
dialog.assistant {
  color: var(--an-ink);
  border: 0;
  border-radius: 22px;
  padding: 0;
  margin: auto 18px auto auto;
  height: min(880px, 100dvh - 36px);
  width: min(476px, 100% - 36px);
  max-height: none;
  max-width: none;
  box-shadow: 0 18px 64px #2c1d1833;
  overflow: hidden;
}
dialog.assistant[open] { animation: slide-in .24s var(--ease-out); }
@keyframes slide-in { from { opacity: 0; transform: translateX(20px); } }
.assistant::backdrop { background: #141d343d; }
.chat-layout { height: 100%; display: grid; grid-template-rows: auto minmax(0,1fr) auto; grid-template-columns: minmax(0,1fr); }
.chat-head { display: flex; gap: 8px; padding: 17px 18px; align-items: center; background: linear-gradient(100deg,#ffedd8,#fffaf6); border-bottom: 1px solid #ffdfc3; }
.chat-head img { width: 50px; }
.chat-head h2 { font-size: 18px; margin-right: auto; }
.assistant button { background: none; border: 0; padding: 0; }
.assistant button svg { flex: none; }
.assistant .new { font-size: 13px; color: var(--an-brand-deep); min-height: 36px; white-space: nowrap; }
.assistant .minimize { width: 36px; height: 36px; border-radius: 50%; flex: none; }
.minimize:hover { background: white; }
.thread { padding: 22px; position: relative; overflow: auto; overscroll-behavior: contain; }
.welcome { display: grid; gap: 12px; margin-top: 15px; }
.welcome h3 { margin-bottom: 6px; font-size: 20px; }
.welcome button { border-radius: 14px; border: 1px solid var(--an-line); padding: 13px 16px; justify-content: space-between; font-size: 14px; text-align: left; }
.welcome .start, .welcome button:hover { background: #fff6ef; color: var(--an-brand-deep); border-color: #ffd0ae; }
.start svg:last-child { margin-left: auto; }
.message { margin-bottom: 22px; }
.message p { line-height: 1.85; white-space: pre-wrap; overflow-wrap: anywhere; font-size: 15px; }
.user { margin-left: auto; max-width: 88%; width: fit-content; padding: 10px 15px; border-radius: 16px 16px 3px; background: var(--an-brand-soft); }
.sender, .busy { margin-bottom: 9px; color: var(--an-brand-deep); font-size: 14px; font-weight: 600; }
.failure { padding: 14px; background: #fff4ef; border-radius: 12px; overflow-wrap: anywhere; }
.failure button { margin-top: 6px; color: var(--an-brand-deep); }
.composer { padding: 12px 20px max(12px,env(safe-area-inset-bottom)); border-top: 1px solid var(--an-line-soft); }
.topic { padding: 4px 8px; max-width: 100%; margin-bottom: 10px; font-size: 13px; border-radius: 8px; color: var(--an-brand-deep); background: var(--an-brand-soft); }
.topic span { overflow: hidden; white-space: nowrap; text-overflow: ellipsis; }
.topic button { width: 28px; height: 28px; }
.followups { display: flex; gap: 7px; overflow-x: auto; padding: 1px 1px 10px; }
.followups button { flex: none; font-size: 13px; border: 1px solid var(--an-line); border-radius: 18px; padding: 7px 11px; color: var(--an-ink-soft); }
.followups button:hover { border-color: #ffab79; }
.composer form { display: flex; gap: 8px; align-items: flex-end; border: 1px solid #d6dae4; padding: 10px; border-radius: 16px; }
.composer form:focus-within { border-color: #f48547; box-shadow: 0 0 0 3px #fff0e3; }
.composer textarea { flex: 1; min-width: 0; border: none; outline: none; resize: none; background: transparent; padding: 3px; line-height: 1.55; }
.composer form button { width: 40px; height: 40px; border-radius: 12px; background: var(--mbz-action); color: white; }
.composer small { display: block; color: var(--an-muted); font-size: 12px; text-align: center; margin-top: 7px; }
@media (max-width: 960px) {
  .guide-banner { padding: 18px; display: grid; grid-template-columns: auto 1fr; gap: 12px; }
  .robot { width: 104px; grid-row: span 2; }
  .guide-actions { grid-column: 2; }
}
@media (max-width: 570px) {
  .guide-banner { padding: 15px 14px; gap: 12px 6px; }
  .robot { width: 74px; grid-row: auto; }
  .intro h2 { font-size: 18px; }
  .intro p { font-size: 13px; }
  .guide-actions { grid-column: 1 / -1; gap: 8px; }
  .guide-actions button { padding: 0 9px; flex: 1; }
  .floating-ai { right: 14px; bottom: calc(12px + env(safe-area-inset-bottom)); padding-inline: 14px; }
  dialog.assistant { width: 100%; margin: 0; height: 100dvh; border-radius: 0; }
  .chat-head { padding: 12px; gap: 6px; }
  .chat-head h2 { font-size: 16px; }
  .chat-head img { width: 38px; }
  .composer { padding-inline: 13px; }
  .composer textarea { font-size: 16px; }
  .thread { padding: 16px; }
  .guide-actions button { font-size: 13px; }
}
@media (max-height: 530px) {
  .chat-head { padding: 5px 12px; }
  .composer { padding-block: 6px; }
  .composer small, .followups { display: none; }
  .composer textarea { height: 42px; }
}
@media (prefers-reduced-motion: reduce) {
  dialog.assistant[open] { animation: none; }
  .guide-actions button, .floating-ai { transition: none; }
}
</style>
