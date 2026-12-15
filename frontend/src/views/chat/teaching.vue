<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import Icon from '@/components/Icon.vue'
import assistantAvatar from './ta-avatar.jpg'
import TeachingSourceSheet from '@/components/TeachingSourceSheet.vue'
import { askTeaching, fetchConversationMessages, fetchConversations } from '@/api/teaching'
import { useTeachingChat } from '@/composables/useTeachingChat'
import { useSessionStore } from '@/stores/session'
import {
  docIdOf,
  excerptSnippet,
  formatConversationTime,
  formatMessageTime,
  groupConversations,
  renderMarkdown,
  sourceLabel,
} from '@/utils/teaching'

/**
 * 智能助教 · 答疑窗口页面 —— 负责人：组员 3（TA-08 / TA-09）
 *
 * 独立页与课程学习页内嵌 AI 助教共享状态层（useTeachingChat）、
 * Markdown 渲染与来源抽屉组件。游客也可提问，但不保存历史会话。
 */
const session = useSessionStore()
const chat = useTeachingChat({
  session,
  ask: askTeaching,
  listConversations: fetchConversations,
  loadMessages: fetchConversationMessages,
})
const {
  conversationId,
  messages,
  loading,
  loadingHistory,
  loadingConversations,
  errorText,
  failedQuestion,
  conversationError,
  historyError,
  conversations,
  isGuest,
  loadConversations,
  openConversation,
  retryConversationLoad,
  send: sendQuestion,
  retry,
  reset: resetChat,
} = chat

const QUICK_PROMPTS = [
  { icon: 'book', text: 'RAG 是什么？' },
  { icon: 'search', text: '向量检索和关键词检索有什么区别？' },
  { icon: 'chart', text: '神经网络是怎么学习的？' },
  { icon: 'code', text: 'Git 分支有什么用？' },
]

const showWelcome = computed(
  () => !messages.value.length && !loading.value && !loadingHistory.value && !conversationError.value,
)

function materialName(source) {
  const filename = docIdOf(source)
  return filename.replace(/^\d+[_-]/, '') || sourceLabel(source)
}

function sourceSummary(sources) {
  return [...new Set(sources.map(materialName))].join('、')
}

const MAX_INPUT = 500
const input = ref('')
const textareaRef = ref(null)
const canSend = computed(
  () => input.value.trim().length > 0 && !loading.value && !loadingHistory.value,
)

const listRef = ref(null)
const stickToBottom = ref(true)
const showJump = ref(false)
const copiedId = ref('')
let copyTimer = null

const isMobile = ref(false)
let mediaQuery = null
const historyOpen = ref(false)
const historyPanel = ref(null)
const historyToggle = ref(null)
const historyCloseBtn = ref(null)
const historySearch = ref('')
const filteredConversations = computed(() => {
  const keyword = historySearch.value.trim().toLowerCase()
  if (!keyword) return conversations.value
  return conversations.value.filter((item) =>
    String(item.title || '').toLowerCase().includes(keyword),
  )
})
const groupedConversations = computed(() => groupConversations(filteredConversations.value))

const sourceSheetOpen = ref(false)
const activeSource = ref(null)

function syncMobile(event) {
  isMobile.value = event.matches
  if (!event.matches) historyOpen.value = false
}

async function openHistory() {
  historyOpen.value = true
  await nextTick()
  await new Promise((resolve) => requestAnimationFrame(resolve))
  historyCloseBtn.value?.focus()
}

function closeHistory(restoreFocus = false) {
  if (!historyOpen.value) return
  historyOpen.value = false
  if (restoreFocus) historyToggle.value?.focus()
}

function onHistoryKeydown(event) {
  if (!isMobile.value || !historyOpen.value) return
  if (event.key === 'Escape') {
    event.preventDefault()
    closeHistory(true)
    return
  }
  if (event.key !== 'Tab') return
  const focusables = Array.from(
    historyPanel.value?.querySelectorAll(
      'a[href], button:not([disabled]), input:not([disabled]), [tabindex]:not([tabindex="-1"])',
    ) || [],
  )
  if (!focusables.length) return
  const first = focusables[0]
  const last = focusables[focusables.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

function autoResize() {
  const el = textareaRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight || 24, 132)}px`
}

function updateScrollState() {
  const el = listRef.value
  if (!el) return
  const distance = el.scrollHeight - el.scrollTop - el.clientHeight
  stickToBottom.value = distance < 64
  showJump.value = distance > 140 && messages.value.length > 0
}

function scrollToBottom(behavior = 'auto') {
  const el = listRef.value
  if (!el) return
  el.scrollTo?.({ top: el.scrollHeight, behavior })
  stickToBottom.value = true
  showJump.value = false
}

function submit() {
  const text = input.value.trim()
  if (!text || loading.value || loadingHistory.value) return
  input.value = ''
  stickToBottom.value = true
  sendQuestion(text)
  nextTick(autoResize)
}

function onEnter(event) {
  if (event.isComposing || event.keyCode === 229) return
  if (event.shiftKey) return
  if (loading.value || loadingHistory.value) return
  event.preventDefault()
  submit()
}

function usePrompt(text) {
  if (loading.value || loadingHistory.value) return
  stickToBottom.value = true
  sendQuestion(text)
}

function startNew() {
  closeHistory(false)
  resetChat()
  input.value = ''
  stickToBottom.value = true
  showJump.value = false
  nextTick(() => {
    autoResize()
    if (listRef.value) listRef.value.scrollTop = 0
    textareaRef.value?.focus()
  })
}

async function selectConversation(item) {
  closeHistory(true)
  const ok = await openConversation(item.conversationId)
  if (ok) {
    stickToBottom.value = true
    showJump.value = false
    await nextTick()
    scrollToBottom()
  }
}

async function retryHistoryLoad() {
  const ok = await retryConversationLoad()
  if (ok) {
    stickToBottom.value = true
    await nextTick()
    scrollToBottom()
  }
}

async function copyMessage(message) {
  try {
    if (!navigator.clipboard?.writeText) return
    await navigator.clipboard.writeText(message.content || '')
    copiedId.value = message.id
    if (copyTimer) clearTimeout(copyTimer)
    copyTimer = setTimeout(() => {
      copiedId.value = ''
      copyTimer = null
    }, 1600)
  } catch {
    /* 剪贴板不可用时保持静默 */
  }
}

function openSource(source) {
  // 抽屉与引用卡使用相同的课件名，保留原始 docTitle 与 anchor 供文件定位。
  activeSource.value = docIdOf(source) ? { ...source, chapterTitle: materialName(source) } : source
  sourceSheetOpen.value = true
}

function continueFromAnswer() {
  if (loading.value || loadingHistory.value) return
  input.value = '请继续解释上面的内容，并举一个具体例子。'
  nextTick(() => {
    autoResize()
    textareaRef.value?.focus()
  })
}

function closeSourceSheet() {
  sourceSheetOpen.value = false
}

watch(input, () => nextTick(autoResize))
watch(
  () => messages.value.length,
  async () => {
    await nextTick()
    const last = messages.value[messages.value.length - 1]
    if (last?.role === 'user' || stickToBottom.value) scrollToBottom()
    else updateScrollState()
  },
)
watch(loading, (value) => {
  if (value && stickToBottom.value) nextTick(() => scrollToBottom())
})

onMounted(() => {
  loadConversations()
  if (typeof window !== 'undefined' && window.matchMedia) {
    mediaQuery = window.matchMedia('(max-width: 900px)')
    isMobile.value = mediaQuery.matches
    mediaQuery.addEventListener('change', syncMobile)
  }
  nextTick(autoResize)
})

onBeforeUnmount(() => {
  mediaQuery?.removeEventListener('change', syncMobile)
  if (copyTimer) clearTimeout(copyTimer)
  chat.dispose()
})
</script>

<template>
  <div class="ta-workspace">
    <div
      v-if="!isGuest && isMobile && historyOpen"
      class="ta-sidebar-backdrop"
      aria-hidden="true"
      @click="closeHistory(true)"
    ></div>

    <aside
      v-if="!isGuest"
      id="ta-history-panel"
      ref="historyPanel"
      class="ta-sidebar"
      :class="{ open: historyOpen }"
      :inert="isMobile && !historyOpen"
      aria-label="历史会话"
      @keydown="onHistoryKeydown"
    >
      <div class="ta-sidebar-head">
        <div class="ta-sidebar-title-row">
          <h2>历史会话</h2>
          <span v-if="conversations.length" class="ta-count-badge">
            {{ conversations.length }}
          </span>
          <button
            ref="historyCloseBtn"
            type="button"
            class="ta-icon-btn ta-history-close"
            aria-label="关闭历史会话"
            @click="closeHistory(true)"
          >
            <Icon name="close" :size="18" />
          </button>
        </div>
        <div class="ta-search">
          <Icon name="search" :size="15" />
          <input
            v-model="historySearch"
            type="search"
            placeholder="搜索历史会话"
            aria-label="搜索历史会话"
          />
        </div>
      </div>

      <div class="ta-sidebar-body">
        <div
          v-if="loadingConversations && !conversations.length"
          class="ta-history-skeleton"
          aria-label="正在加载历史会话"
        >
          <span v-for="n in 4" :key="n" class="ta-skeleton-row"></span>
        </div>
        <div v-else-if="historyError" class="ta-side-error" role="alert">
          <p>{{ historyError }}</p>
          <button type="button" class="ta-secondary-btn" @click="loadConversations()">
            重新加载
          </button>
        </div>
        <div v-else-if="!filteredConversations.length" class="ta-side-empty">
          <Icon name="chat" :size="22" />
          <p>{{ historySearch ? '没有匹配的会话' : '还没有历史会话' }}</p>
          <span>{{
            historySearch ? '换个关键词试试' : '开始提问后，会话会自动保存到这里'
          }}</span>
        </div>
        <template v-else>
          <section
            v-for="group in groupedConversations"
            :key="group.key"
            class="ta-history-group"
          >
            <p class="ta-group-label">{{ group.label }}</p>
            <button
              v-for="item in group.items"
              :key="item.conversationId"
              type="button"
              class="ta-history-item"
              :class="{ active: item.conversationId === conversationId }"
              :aria-current="item.conversationId === conversationId ? 'true' : undefined"
              @click="selectConversation(item)"
            >
              <span class="ta-hi-icon" aria-hidden="true">
                <Icon name="chat" :size="15" />
              </span>
              <span class="ta-hi-body">
                <span class="ta-hi-title">{{ item.title || '未命名会话' }}</span>
                <span class="ta-hi-meta">
                  {{ item.messageCount || 0 }} 条 · {{ formatConversationTime(item.lastTime) }}
                </span>
              </span>
            </button>
          </section>
        </template>
      </div>
    </aside>

    <section class="ta-main" :class="{ 'ta-main--empty': showWelcome }">
      <header class="ta-topbar">
        <button
          v-if="!isGuest"
          ref="historyToggle"
          type="button"
          class="ta-icon-btn ta-history-toggle"
          aria-controls="ta-history-panel"
          :aria-expanded="historyOpen"
          aria-label="打开历史会话"
          @click="openHistory"
        >
          <Icon name="menu" :size="20" />
        </button>
        <div class="ta-identity">
          <img :src="assistantAvatar" alt="" class="ta-avatar ta-avatar--sm" aria-hidden="true" />
          <h1 class="ta-title">AI 助教</h1>
        </div>
        <div class="ta-top-actions">
          <RouterLink v-if="isGuest" class="ta-login" :to="{ path: '/login', query: { redirect: '/teaching' } }">
            登录后可保存对话
          </RouterLink>
          <span v-else class="ta-save-state">
            <Icon name="check" :size="14" />会话自动保存
          </span>
          <button v-if="!showWelcome" type="button" class="ta-new-btn" @click="startNew">
            <svg viewBox="0 0 24 24" width="15" height="15" aria-hidden="true">
              <path
                d="M12 5v14M5 12h14"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
              />
            </svg>
            <span>新对话</span>
          </button>
        </div>
      </header>

      <div v-if="showWelcome" class="ta-welcome">
        <svg class="ta-book" viewBox="0 0 200 104" fill="none" aria-hidden="true">
          <ellipse cx="100" cy="93" rx="73" ry="6" fill="#f8e7d9" />
          <g stroke="#303442" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">
            <path d="M100 49Q79 32 40 35L31 81Q69 79 98 94Q133 80 169 81L160 35Q124 32 100 49Z" fill="#ff8849" />
            <path d="M100 45Q74 27 46 30L39 75Q73 74 100 88Q127 74 161 75L154 30Q126 27 100 45Z" fill="#fff1d6" />
            <path d="M100 43Q79 22 51 22L46 68Q77 69 100 87Q123 69 154 68L149 22Q121 22 100 43Z" fill="#fff" />
            <path d="M100 43V86M61 38Q76 40 88 50M60 48Q74 50 83 57M115 49Q128 40 141 38M115 59Q123 53 133 51" stroke="#707280" stroke-width="2" />
            <path d="M74 73L72 90L80 86L86 94L88 79" fill="#ff7342" />
            <path d="M104 3Q106 19 121 21Q106 23 104 38Q102 23 87 21Q102 19 104 3Z" fill="#ffb642" />
            <path d="M19 39L30 45M31 22L38 31M166 26L175 16M171 40L185 36" stroke="#f27133" stroke-width="3" />
            <path d="M181 57v12m-6-6h12M19 62v8m-4-4h8" />
          </g>
        </svg>
        <h2>今天想弄懂什么？</h2>
        <p>从课程里找答案，点开课件依据就能对照原文。</p>
      </div>
      <div v-else class="ta-thread-wrap">
        <div
          ref="listRef"
          class="ta-thread-scroll"
          role="log"
          aria-label="对话记录"
          @scroll.passive="updateScrollState"
        >
          <div class="ta-thread">
            <div v-if="loadingHistory" class="ta-thread-state" role="status">
              <span class="ta-spinner" aria-hidden="true"></span>
              <p>正在加载会话…</p>
            </div>

            <div
              v-else-if="conversationError"
              class="ta-thread-state ta-thread-state--error"
              role="alert"
            >
              <Icon name="close" :size="20" />
              <p>{{ conversationError }}</p>
              <button type="button" class="ta-secondary-btn" @click="retryHistoryLoad">
                重新加载
              </button>
            </div>

            <template v-else>
              <div
                v-for="message in messages"
                :key="message.id"
                class="ta-msg"
                :class="`ta-msg--${message.role}`"
              >
                <img
                  v-if="message.role === 'assistant'"
                  :src="assistantAvatar"
                  alt=""
                  class="ta-avatar ta-avatar--sm ta-msg-avatar"
                  aria-hidden="true"
                />
                <div class="ta-msg-main">
                  <div class="ta-msg-head">
                    <span class="ta-msg-name">
                      {{ message.role === 'assistant' ? 'AI 助教' : '我' }}
                    </span>
                    <time v-if="message.createdAt" class="ta-msg-time">
                      {{ formatMessageTime(message.createdAt) }}
                    </time>

                  </div>
                  <div
                    v-if="message.role === 'assistant'"
                    class="ta-bubble ta-bubble--assistant ta-md"
                    v-html="renderMarkdown(message.content)"
                  ></div>
                  <div v-else class="ta-bubble ta-bubble--user">{{ message.content }}</div>

                  <div v-if="message.role === 'assistant'" class="ta-message-actions">
                    <button
                      type="button"
                      class="ta-copy-btn"
                      :aria-label="copiedId === message.id ? '已复制回答' : '复制回答'"
                      @click="copyMessage(message)"
                    >
                      {{ copiedId === message.id ? '已复制' : '复制' }}
                    </button>
                    <button
                      type="button"
                      class="ta-copy-btn ta-follow-btn"
                      aria-label="继续追问这条回答"
                      @click="continueFromAnswer"
                    >
                      继续追问
                    </button>
                  </div>

                  <template v-if="message.role === 'assistant'">
                    <details
                      v-if="message.sources?.length"
                      class="ta-sources"
                      :open="message.sources.length <= 2"
                    >
                      <summary class="ta-sources-label">
                        <Icon name="book" :size="16" />
                        课件依据 · {{ message.sources.length }} 处
                        <span>{{ sourceSummary(message.sources) }}</span>
                        <Icon name="next" :size="15" class="ta-disclosure" />
                      </summary>
                      <div class="ta-source-list">
                        <button
                          v-for="(source, index) in message.sources"
                          :key="`${message.id}-${index}`"
                          type="button"
                          class="ta-source-card"
                          :title="source.excerpt || '查看课件来源'"
                          @click="openSource(source)"
                        >
                          <span class="ta-source-index">{{ index + 1 }}</span>
                          <span class="ta-source-body">
                            <strong>{{ materialName(source) }}</strong>
                            <small v-if="source.excerpt">
                              {{ excerptSnippet(source.excerpt, 90) }}
                            </small>
                          </span>
                          <Icon name="next" :size="14" class="ta-source-arrow" />
                        </button>
                      </div>
                    </details>
                    <p
                      v-else-if="message.hasEvidence === false"
                      class="ta-noevidence"
                    >
                      <Icon name="search" :size="14" />
                      试试补充课程名称或具体的知识点。
                    </p>
                  </template>
                </div>
              </div>

              <div
                v-if="loading"
                class="ta-msg ta-msg--assistant ta-msg--typing"
                role="status"
                aria-live="polite"
              >
                <img
                  :src="assistantAvatar"
                  alt=""
                  class="ta-avatar ta-avatar--sm ta-msg-avatar"
                  aria-hidden="true"
                />
                <div class="ta-msg-main">
                  <div class="ta-thinking">
                    <span class="ta-dots" aria-hidden="true"><i></i><i></i><i></i></span>
                    正在查阅课件并组织回答…
                  </div>
                </div>
              </div>
            </template>
          </div>
        </div>

        <button
          v-if="showJump"
          type="button"
          class="ta-jump"
          @click="scrollToBottom('smooth')"
        >
          <span>回到最新</span>
          <svg viewBox="0 0 24 24" width="14" height="14" aria-hidden="true">
            <path
              d="M12 5v14m-6-6 6 6 6-6"
              fill="none"
              stroke="currentColor"
              stroke-width="2"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>
      </div>

      <div class="ta-composer-area">
        <div class="ta-composer-inner">
          <div v-if="errorText" class="ta-error" role="alert">
            <Icon name="close" :size="15" />
            <span>{{ errorText }}</span>
            <button
              v-if="failedQuestion"
              type="button"
              class="ta-retry-btn"
              :disabled="loading"
              @click="retry"
            >
              重试
            </button>
          </div>

          <form class="ta-composer" @submit.prevent="submit">
            <label for="ta-input" class="ta-sr-only">向 AI 助教提问</label>
            <textarea
              id="ta-input"
              ref="textareaRef"
              v-model="input"
              class="ta-textarea"
              rows="1"
              :maxlength="MAX_INPUT"
              :disabled="loadingHistory"
              :placeholder="
                loading
                  ? '正在生成回答，可先输入下一个问题…'
                  : showWelcome ? '输入想了解的知识点或问题…' : '继续追问…'
              "
              aria-label="向 AI 助教提问"
              @keydown.enter.exact="onEnter"
            ></textarea>
            <div class="ta-composer-foot">
              <span class="ta-composer-hint">Enter 发送 · Shift + Enter 换行</span>
              <span class="ta-composer-right">
                <span v-if="input.length" class="ta-char-count" :class="{ near: input.length >= 450 }">
                  {{ input.length }} / {{ MAX_INPUT }}
                </span>
                <button
                  type="submit"
                  class="ta-send"
                  :disabled="!canSend"
                  :aria-label="loading ? '正在生成回答' : '发送问题'"
                >
                  <span v-if="loading" class="ta-send-spinner" aria-hidden="true"></span>
                  <svg v-else viewBox="0 0 24 24" width="17" height="17" aria-hidden="true">
                    <path
                      d="M12 19V5m-7 7 7-7 7 7"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="2.2"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    />
                  </svg>
                </button>
              </span>
            </div>
          </form>
        </div>
      </div>
      <div v-if="showWelcome" class="ta-suggestions">
        <h3>试试这样问</h3>
        <div class="ta-welcome-prompts">
          <button
            v-for="prompt in QUICK_PROMPTS"
            :key="prompt.text"
            type="button"
            class="ta-prompt-card"
            @click="usePrompt(prompt.text)"
          >
            <Icon :name="prompt.icon" :size="17" />
            <span>{{ prompt.text }}</span>
            <Icon name="arrow" :size="15" class="ta-prompt-arrow" />
          </button>
        </div>
      </div>
    </section>

    <TeachingSourceSheet
      v-if="activeSource"
      :open="sourceSheetOpen"
      :source="activeSource"
      @close="closeSourceSheet"
    />
  </div>
</template>

<style scoped>
.ta-workspace {
  display: flex;
  width: 100%;
  height: calc(100dvh - 124px);
  min-height: 340px;
  --ta-content: 780px;
  --ta-side: clamp(18px, 4vw, 48px);
  margin: 0 auto;
  overflow: hidden;
  background: var(--mbz-surface, #fff);
  border: 1px solid var(--mbz-line, #e7e9ef);
  border-radius: 20px;
  box-shadow: 0 14px 36px rgba(27, 34, 52, 0.06);
}

.ta-sr-only {
  position: absolute;
  width: 1px;
  height: 1px;
  padding: 0;
  margin: -1px;
  overflow: hidden;
  clip: rect(0, 0, 0, 0);
  white-space: nowrap;
  border: 0;
}

.ta-avatar {
  display: inline-block;
  flex: none;
  object-fit: cover;
  border-radius: 10px;
  border: 1px solid #ffd9bf;
  background: #fff;
  box-shadow: 0 3px 8px rgba(27, 34, 52, 0.12);
}
.ta-avatar--sm {
  width: 32px;
  height: 32px;
}

.ta-workspace :is(button, a, summary):focus-visible {
  outline: 3px solid #b5420a;
  outline-offset: 2px;
}

.ta-sidebar {
  display: flex;
  flex-direction: column;
  width: 272px;
  flex: none;
  min-height: 0;
  background: #fafbfc;
  border-right: 1px solid var(--mbz-line, #e7e9ef);
}
.ta-sidebar-head {
  flex: none;
  padding: 16px 12px 10px;
}
.ta-sidebar-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 0 4px;
}
.ta-sidebar-title-row h2 {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  color: var(--mbz-ink, #1c202c);
}
.ta-count-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 20px;
  height: 20px;
  padding: 0 6px;
  border-radius: 999px;
  background: #eef0f4;
  color: var(--mbz-muted, #606779);
  font-size: 11px;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}
.ta-icon-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 36px;
  height: 36px;
  flex: none;
  padding: 0;
  border: 1px solid transparent;
  border-radius: 10px;
  background: transparent;
  color: var(--mbz-muted, #606779);
  transition: background 0.18s, color 0.18s, border-color 0.18s;
}
.ta-icon-btn:hover {
  background: #f2f4f7;
  color: var(--mbz-ink, #1c202c);
}
.ta-history-close {
  display: none;
  margin-left: auto;
}
.ta-search {
  display: flex;
  align-items: center;
  gap: 7px;
  height: 34px;
  margin-top: 12px;
  padding: 0 10px;
  background: #fff;
  border: 1px solid var(--mbz-line, #e7e9ef);
  border-radius: 10px;
  color: #9aa0ad;
  transition: border-color 0.18s, box-shadow 0.18s;
}
.ta-search:focus-within {
  border-color: var(--mbz-brand, #fa611c);
  box-shadow: 0 0 0 3px rgba(250, 97, 28, 0.1);
}
.ta-search input {
  width: 100%;
  min-width: 0;
  border: 0;
  outline: 0;
  background: transparent;
  font-size: 13px;
  color: var(--mbz-ink, #1c202c);
}
.ta-search input::placeholder {
  color: #a4a9b5;
}
.ta-sidebar-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 0 10px 14px;
}
.ta-history-group {
  margin-top: 6px;
}
.ta-group-label {
  margin: 10px 8px 6px;
  color: #666e7e;
  font-size: 11px;
  font-weight: 600;
  letter-spacing: 0.02em;
}
.ta-history-item {
  display: flex;
  align-items: flex-start;
  gap: 9px;
  width: 100%;
  margin-bottom: 2px;
  padding: 9px 9px;
  text-align: left;
  border: 1px solid transparent;
  border-radius: 12px;
  background: transparent;
  transition: background 0.15s, border-color 0.15s;
}
.ta-history-item:hover {
  background: #f1f3f6;
}
.ta-history-item.active {
  background: var(--mbz-brand-soft, #fff0e6);
  border-color: #ffd6bf;
}
.ta-hi-icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 26px;
  height: 26px;
  flex: none;
  border: 1px solid #edeff3;
  border-radius: 8px;
  background: #fff;
  color: #666e7e;
}
.ta-history-item.active .ta-hi-icon {
  color: var(--mbz-brand-dark, #c34109);
  border-color: #ffd9c2;
}
.ta-hi-body {
  display: flex;
  flex-direction: column;
  gap: 3px;
  min-width: 0;
  flex: 1;
}
.ta-hi-title {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  color: #303543;
  font-size: 13px;
  font-weight: 500;
}
.ta-history-item.active .ta-hi-title {
  color: var(--mbz-brand-dark, #c34109);
  font-weight: 600;
}
.ta-hi-meta {
  color: #98a0ae;
  font-size: 11px;
  line-height: 1.4;
}
.ta-history-skeleton {
  display: grid;
  gap: 8px;
  padding: 8px 4px;
}
.ta-skeleton-row {
  display: block;
  height: 46px;
  border-radius: 12px;
  background: linear-gradient(90deg, #f0f2f5 25%, #f7f8fa 37%, #f0f2f5 63%);
  background-size: 400% 100%;
  animation: ta-skeleton 1.4s ease infinite;
}
@keyframes ta-skeleton {
  0% {
    background-position: 100% 0;
  }
  100% {
    background-position: 0 0;
  }
}
.ta-side-empty,
.ta-side-error {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 30px 12px;
  text-align: center;
  color: #9aa0ad;
  font-size: 12px;
  line-height: 1.6;
}
.ta-side-empty p,
.ta-side-error p {
  margin: 0;
  color: #5e6575;
  font-size: 13px;
  font-weight: 500;
}
.ta-side-empty span {
  color: #9aa0ad;
}
.ta-side-error {
  align-items: flex-start;
  text-align: left;
}
.ta-side-error p {
  color: #9f2d1b;
  font-weight: 400;
}
.ta-secondary-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-height: 34px;
  padding: 0 12px;
  border: 1px solid #dedfe4;
  border-radius: 10px;
  background: #fff;
  color: var(--mbz-ink, #1c202c);
  font-size: 12px;
  font-weight: 600;
  transition: background 0.18s, border-color 0.18s, color 0.18s;
}
.ta-secondary-btn:hover {
  background: #fff8f3;
  border-color: #ffc6a4;
  color: var(--mbz-brand-dark, #c34109);
}
.ta-main {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-width: 0;
  min-height: 0;
  background: white;
}
.ta-main--empty {
  overflow-y: auto;
  background: radial-gradient(ellipse 65% 56% at 50% 28%, #fff4e9, transparent 92%), white;
}
.ta-main--empty .ta-topbar {
  position: sticky;
  top: 0;
  z-index: 1;
  border-color: transparent;
  background: rgb(255 255 255 / 74%);
}
.ta-topbar {
  display: flex;
  align-items: center;
  gap: 12px;
  flex: none;
  height: 64px;
  padding: 0 20px;
  border-bottom: 1px solid var(--mbz-line, #e7e9ef);
  background: rgba(255, 255, 255, 0.86);
  backdrop-filter: blur(12px);
}
.ta-history-toggle {
  display: none;
}
.ta-identity {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.ta-title {
  margin: 0;
  color: var(--mbz-ink, #1c202c);
  font-size: 16px;
  font-weight: 700;
  line-height: 1.3;
  letter-spacing: -0.01em;
}
.ta-top-actions {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-left: auto;
  flex: none;
}
.ta-save-state {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  padding: 5px 9px;
  border-radius: 999px;
  background: #f4f6f8;
  color: #6b7280;
  font-size: 12px;
  white-space: nowrap;
}
.ta-save-state :deep(svg) {
  color: #3f9d6b;
}
.ta-login {
  display: inline-flex;
  align-items: center;
  min-height: 36px;
  font-size: 13px;
  color: #934019;
}
.ta-login:hover {
  text-decoration: underline;
}
.ta-new-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 5px;
  height: 34px;
  padding: 0 11px;
  border: 1px solid var(--mbz-line, #e7e9ef);
  border-radius: 10px;
  background: #fff;
  color: var(--mbz-ink, #1c202c);
  font-size: 12.5px;
  font-weight: 600;
  white-space: nowrap;
  transition: background 0.18s, border-color 0.18s, color 0.18s;
}
.ta-new-btn:hover {
  background: #fff9f5;
  border-color: #ffc6a4;
  color: var(--mbz-brand-dark, #c34109);
}

.ta-thread-wrap {
  position: relative;
  display: flex;
  flex: 1;
  min-height: 0;
}
.ta-thread-scroll {
  display: flex;
  flex-direction: column;
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 24px var(--ta-side);
  scrollbar-width: thin;
  scrollbar-color: #dfe2e8 transparent;
}
.ta-thread {
  display: flex;
  flex-direction: column;
  gap: 28px;
  flex: 1;
  width: 100%;
  max-width: var(--ta-content);
  margin: 0 auto;
}
.ta-thread-state {
  display: flex;
  flex-direction: column;
  align-items: center;
  justify-content: center;
  gap: 12px;
  flex: 1;
  min-height: 200px;
  color: var(--mbz-muted, #606779);
  font-size: 13px;
}
.ta-thread-state p {
  margin: 0;
}
.ta-thread-state--error {
  color: #9f2d1b;
}
.ta-spinner {
  display: inline-block;
  width: 22px;
  height: 22px;
  border: 2px solid #f3e4da;
  border-top-color: var(--mbz-brand, #fa611c);
  border-radius: 50%;
  animation: ta-spin 0.8s linear infinite;
}
@keyframes ta-spin {
  to {
    transform: rotate(360deg);
  }
}

.ta-welcome {
  flex: none;
  text-align: center;
  margin-top: auto;
  padding: 22px var(--ta-side) 26px;
}
.ta-book {
  display: block;
  width: clamp(120px, 19dvh, 180px);
  margin: 0 auto 16px;
}
.ta-welcome h2 {
  margin: 0;
  font-size: clamp(26px, 2.7vw, 36px);
  font-weight: 700;
  line-height: 1.3;
  letter-spacing: -0.025em;
}
.ta-welcome p {
  margin: 10px 0 0;
  color: #616573;
  font-size: 14px;
  line-height: 1.65;
}
.ta-suggestions {
  flex: none;
  width: calc(100% - 2 * var(--ta-side));
  max-width: var(--ta-content);
  margin: 24px auto auto;
  padding-bottom: clamp(30px, 8dvh, 90px);
}
.ta-suggestions h3 {
  font-size: 13px;
  font-weight: 500;
  color: #626979;
  margin: 0 0 10px 2px;
}
.ta-welcome-prompts {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}
.ta-prompt-card {
  display: flex;
  align-items: center;
  gap: 10px;
  min-height: 52px;
  padding: 10px 14px;
  border: 1px solid #e6e6eb;
  border-radius: 13px;
  background: #fff;
  text-align: left;
  color: #323845;
  font-size: 14px;
  line-height: 1.5;
  transition: border-color 0.16s, background 0.16s;
}
.ta-prompt-card > svg {
  flex: none;
  color: #bb4c17;
}
.ta-prompt-card .ta-prompt-arrow {
  color: #858996;
  margin-left: auto;
  transform: rotate(-45deg);
}
.ta-prompt-card:hover {
  background: #fff8f1;
  border-color: #ffbc95;
}

.ta-msg {
  display: flex;
  align-items: flex-start;
  gap: 11px;
  min-width: 0;
}
.ta-msg--user {
  justify-content: flex-end;
}
.ta-msg-avatar {
  margin-top: 1px;
}
.ta-msg-main {
  display: flex;
  flex-direction: column;
  min-width: 0;
  max-width: calc(100% - 44px);
}
.ta-msg--assistant .ta-msg-main {
  flex: 1;
}
.ta-msg--user .ta-msg-main {
  align-items: flex-end;
  max-width: 82%;
}
.ta-msg-head {
  display: flex;
  align-items: center;
  gap: 7px;
  min-height: 20px;
  margin-bottom: 5px;
  color: #8f96a5;
  font-size: 12px;
}
.ta-msg--user .ta-msg-head {
  justify-content: flex-end;
}
.ta-message-actions {
  display: flex;
  align-items: center;
  gap: 4px;
  margin-top: 5px;
  min-height: 24px;
}
.ta-msg-name {
  color: #596072;
  font-weight: 600;
}
.ta-msg-time {
  color: #666e7e;
  font-variant-numeric: tabular-nums;
}
.ta-copy-btn {
  margin-left: 2px;
  padding: 2px 6px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: #666e7e;
  font-size: 11px;
  line-height: 1.4;
  transition: background 0.15s, color 0.15s;
}
.ta-copy-btn:hover {
  background: #f2f4f7;
  color: var(--mbz-ink, #1c202c);
}
.ta-bubble {
  max-width: 100%;
  overflow-wrap: anywhere;
  font-size: 16px;
  line-height: 1.85;
}
.ta-bubble--user {
  padding: 10px 14px;
  border: 1px solid #ffddc8;
  border-radius: 16px 16px 4px 16px;
  background: var(--mbz-brand-soft, #fff0e6);
  color: var(--mbz-ink, #1c202c);
  white-space: pre-wrap;
}
.ta-bubble--assistant {
  color: #252936;
}
.ta-md :deep(p) {
  margin: 0 0 10px;
}
.ta-md :deep(p:last-child) {
  margin-bottom: 0;
}
.ta-md :deep(h4) {
  margin: 15px 0 8px;
  color: var(--mbz-ink, #1c202c);
  font-size: 15px;
  font-weight: 700;
  line-height: 1.45;
}
.ta-md :deep(h4:first-child) {
  margin-top: 0;
}
.ta-md :deep(ul),
.ta-md :deep(ol) {
  margin: 6px 0 10px;
  padding-left: 21px;
}
.ta-md :deep(li) {
  margin: 4px 0;
}
.ta-md :deep(strong) {
  color: #141821;
  font-weight: 700;
}
.ta-md :deep(code) {
  padding: 1px 5px;
  border-radius: 5px;
  background: #fff3ea;
  color: #ad3908;
  font-family: ui-monospace, SFMono-Regular, Consolas, 'Courier New', monospace;
  font-size: 0.9em;
}
.ta-md :deep(pre) {
  margin: 10px 0;
  padding: 12px 14px;
  border-radius: 10px;
  background: #1c202c;
  color: #f5f6fa;
  overflow-x: auto;
  font-size: 12.5px;
  line-height: 1.65;
}
.ta-md :deep(pre code) {
  padding: 0;
  background: transparent;
  color: inherit;
  font-size: inherit;
}

.ta-sources {
  min-width: 0;
  margin-top: 14px;
  border-top: 1px solid #ecedf1;
}
.ta-sources-label {
  display: flex;
  align-items: center;
  gap: 8px;
  min-height: 44px;
  color: #98401b;
  font-size: 13px;
  font-weight: 600;
  white-space: nowrap;
  list-style: none;
  cursor: pointer;
}
.ta-sources-label::-webkit-details-marker {
  display: none;
}
.ta-sources-label span {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  color: #636979;
  font-weight: 400;
}
.ta-sources[open] .ta-disclosure {
  transform: rotate(90deg);
}
.ta-source-list {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(min(100%, 240px), 1fr));
  gap: 8px;
}
.ta-source-card {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  width: 100%;
  min-width: 0;
  padding: 8px 9px;
  border: 1px solid var(--mbz-line, #e7e9ef);
  border-radius: 10px;
  background: #fbfcfd;
  color: var(--mbz-ink, #1c202c);
  text-align: left;
  transition: background 0.16s, border-color 0.16s;
}
.ta-source-card:hover {
  background: #fffaf6;
  border-color: #ffc9a8;
}
.ta-source-index {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 18px;
  height: 18px;
  flex: none;
  border-radius: 5px;
  background: var(--mbz-brand-soft, #fff0e6);
  color: var(--mbz-brand-dark, #c34109);
  font-size: 10.5px;
  font-weight: 700;
}
.ta-source-body {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 0;
}
.ta-source-body strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 12px;
  font-weight: 600;
}
.ta-source-body small {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  color: #656b78;
  font-size: 12px;
  line-height: 1.5;
}
.ta-source-arrow {
  flex: none;
  margin-top: 2px;
  color: #a5abb7;
}
.ta-noevidence {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 10px 0 0;
  padding: 8px 10px;
  border: 1px solid #f7e3b8;
  border-radius: 10px;
  background: #fff8e8;
  color: #855616;
  font-size: 12px;
  line-height: 1.55;
}

.ta-thinking {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  padding: 10px 14px;
  border: 1px solid var(--mbz-line, #e7e9ef);
  border-radius: 14px;
  background: #fff;
  color: var(--mbz-muted, #606779);
  font-size: 12.5px;
}
.ta-dots {
  display: inline-flex;
  gap: 3px;
}
.ta-dots i {
  display: block;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: var(--mbz-brand, #fa611c);
  animation: ta-bounce 1.2s infinite ease-in-out;
}
.ta-dots i:nth-child(2) {
  animation-delay: 0.15s;
}
.ta-dots i:nth-child(3) {
  animation-delay: 0.3s;
}
@keyframes ta-bounce {
  0%,
  60%,
  100% {
    transform: translateY(0);
    opacity: 0.35;
  }
  30% {
    transform: translateY(-4px);
    opacity: 1;
  }
}

.ta-jump {
  position: absolute;
  left: 50%;
  bottom: 14px;
  z-index: 3;
  display: inline-flex;
  align-items: center;
  gap: 5px;
  transform: translateX(-50%);
  padding: 6px 12px;
  border: 1px solid var(--mbz-line, #e7e9ef);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.96);
  color: #5f6677;
  font-size: 12px;
  font-weight: 500;
  box-shadow: 0 5px 16px rgba(27, 34, 52, 0.1);
}
.ta-jump:hover {
  color: var(--mbz-brand-dark, #c34109);
  border-color: #ffc6a4;
}

.ta-composer-area {
  flex: none;
  padding: 0 var(--ta-side) 12px;
  background: linear-gradient(180deg, transparent, #fff 32%);
}
.ta-composer-inner {
  width: 100%;
  max-width: var(--ta-content);
  margin: 0 auto;
}
.ta-main--empty .ta-composer-area {
  padding: 0 var(--ta-side);
  background: transparent;
}
.ta-main--empty .ta-composer {
  padding: 8px 10px 8px 14px;
  border-radius: 16px;
  box-shadow: 0 6px 18px rgb(88 55 28 / 6%);
}
.ta-main--empty .ta-textarea {
  min-height: 30px;
}
.ta-error {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 9px;
  padding: 8px 11px;
  border: 1px solid #ffd8d1;
  border-radius: 11px;
  background: #fff4f2;
  color: #9f2d1b;
  font-size: 12.5px;
  line-height: 1.5;
}
.ta-error span {
  flex: 1;
  min-width: 0;
  overflow-wrap: anywhere;
}
.ta-retry-btn {
  flex: none;
  padding: 4px 10px;
  border: 1px solid #f0b9ad;
  border-radius: 8px;
  background: #fff;
  color: #9f2d1b;
  font-size: 12px;
  font-weight: 600;
}
.ta-retry-btn:hover:enabled {
  background: #fff0ed;
}
.ta-composer {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 10px 8px 14px;
  border: 1px solid #dcdfe6;
  border-radius: 16px;
  background: #fff;
  box-shadow: 0 4px 16px rgba(25, 30, 45, 0.05);
  transition: border-color 0.18s, box-shadow 0.18s;
}
.ta-main .ta-composer:focus-within {
  border-color: var(--mbz-brand, #fa611c);
  box-shadow:
    0 0 0 3px rgba(250, 97, 28, 0.11),
    0 8px 24px rgba(25, 30, 45, 0.06);
}
.ta-textarea {
  display: block;
  flex: 1;
  width: auto;
  min-width: 0;
  min-height: 24px;
  max-height: 96px;
  padding: 0;
  border: 0;
  outline: 0;
  background: transparent;
  color: var(--mbz-ink, #1c202c);
  font: inherit;
  font-size: 16px;
  line-height: 1.65;
  resize: none;
  overflow-y: auto;
}
.ta-textarea::placeholder {
  color: #6b717d;
}
.ta-composer-foot {
  display: flex;
  align-items: center;
  flex: none;
  gap: 8px;
}
.ta-composer-mode {
  display: flex;
  align-items: center;
  gap: 6px;
  color: #98401b;
  font-size: 13px;
  font-weight: 500;
}
.ta-composer-hint {
  color: #696f7e;
  font-size: 12px;
  white-space: nowrap;
}
.ta-composer-right {
  display: flex;
  align-items: center;
  gap: 9px;
  flex: none;
}
.ta-char-count {
  color: #666e7e;
  font-size: 11px;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}
.ta-char-count.near {
  color: var(--mbz-brand-dark, #c34109);
  font-weight: 600;
}
.ta-send {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 40px;
  height: 40px;
  padding: 0;
  border: 0;
  border-radius: 10px;
  background: var(--mbz-brand, #fa611c);
  color: #fff;
  box-shadow: 0 4px 10px rgba(250, 97, 28, 0.2);
  transition: background 0.18s, transform 0.12s, box-shadow 0.18s;
}
.ta-send:hover:enabled {
  background: var(--mbz-brand-dark, #c34109);
}
.ta-send:active:enabled {
  transform: scale(0.96);
}
.ta-send:disabled:has(.ta-send-spinner) {
  background: #b5420a;
}
.ta-send:disabled {
  background: #f1f2f5;
  color: #858b9a;
  box-shadow: none;
  opacity: 1;
}
.ta-send-spinner {
  display: inline-block;
  width: 14px;
  height: 14px;
  border: 2px solid rgba(255, 255, 255, 0.45);
  border-top-color: #fff;
  border-radius: 50%;
  animation: ta-spin 0.8s linear infinite;
}

.ta-sidebar-backdrop {
  display: none;
}

@media (max-width: 900px) {
  .ta-workspace {
    height: calc(100dvh - 92px);
    --ta-side: 20px;
    border-radius: 16px;
  }
  .ta-sidebar {
    position: fixed;
    top: 0;
    bottom: 0;
    left: 0;
    z-index: 300;
    width: min(320px, 86vw);
    height: 100dvh;
    border-right: 1px solid var(--mbz-line, #e7e9ef);
    border-radius: 0 18px 18px 0;
    box-shadow: 18px 0 46px rgba(17, 22, 34, 0.16);
    transform: translateX(-104%);
    visibility: hidden;
    transition: transform 0.24s var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
      visibility 0s linear 0.24s;
  }
  .ta-sidebar.open {
    transform: translateX(0);
    visibility: visible;
    transition: transform 0.24s var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
      visibility 0s linear 0s;
  }
  .ta-sidebar-backdrop {
    display: block;
    position: fixed;
    inset: 0;
    z-index: 290;
    background: rgba(15, 18, 26, 0.42);
    backdrop-filter: blur(2px);
  }
  .ta-history-toggle,
  .ta-history-close {
    display: inline-flex;
  }
}

@media (max-width: 700px) {
  .ta-save-state,
  .ta-composer-hint {
    display: none;
  }
  .ta-welcome-prompts {
    grid-template-columns: 1fr;
    gap: 8px;
  }
}

@media (max-width: 640px) {
  .ta-workspace {
    --ta-side: 14px;
    border-radius: 14px;
  }
  .ta-topbar {
    height: 56px;
    gap: 6px;
    padding: 0 10px;
  }
  .ta-identity {
    gap: 8px;
  }
  .ta-title {
    font-size: 15px;
    white-space: nowrap;
  }
  .ta-top-actions {
    gap: 8px;
  }
  .ta-login {
    font-size: 12px;
  }
  .ta-new-btn {
    height: 36px;
    padding: 0 9px;
    font-size: 12px;
  }
  .ta-thread-scroll {
    padding: 16px var(--ta-side) 8px;
  }
  .ta-thread {
    gap: 18px;
  }
  .ta-welcome {
    padding: 14px var(--ta-side) 20px;
  }
  .ta-book {
    width: 114px;
    margin-bottom: 10px;
  }
  .ta-welcome p {
    font-size: 13px;
  }
  .ta-suggestions {
    margin-top: 20px;
    padding-bottom: 22px;
  }
  .ta-prompt-card {
    min-height: 46px;
    padding: 9px 12px;
    font-size: 13px;
  }
  .ta-msg {
    gap: 8px;
  }
  .ta-msg-avatar {
    width: 28px;
    height: 28px;
  }
  .ta-msg-main {
    max-width: calc(100% - 36px);
  }
  .ta-msg--user .ta-msg-main {
    max-width: 88%;
  }
  .ta-bubble {
    font-size: 15px;
  }
  .ta-source-list {
    grid-template-columns: 1fr;
  }
  .ta-composer-area {
    padding: 0 var(--ta-side) calc(10px + env(safe-area-inset-bottom));
  }
  .ta-composer-inner {
    width: 100%;
    max-width: none;
  }
  .ta-composer,
  .ta-main--empty .ta-composer {
    padding: 8px 8px 8px 12px;
    border-radius: 14px;
  }
  .ta-composer-hint {
    display: none;
  }
}

@media (max-width: 390px) {
  .ta-main:not(.ta-main--empty) .ta-login {
    display: none;
  }
}

@media (prefers-reduced-motion: reduce) {
  .ta-workspace *, .ta-workspace *::before, .ta-workspace *::after {
    animation: none;
    transition: none;
  }
}
</style>
