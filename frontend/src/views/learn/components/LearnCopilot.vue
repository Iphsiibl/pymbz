<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'

import TeachingSourceSheet from '@/components/TeachingSourceSheet.vue'
import { askTeaching } from '@/api/teaching'
import { useTeachingChat } from '@/composables/useTeachingChat'
import { useSessionStore } from '@/stores/session'
import assistantAvatar from '@/views/chat/ta-avatar.jpg'
import {
  buildLessonContext,
  buildLessonQuestion,
  excerptSnippet,
  renderMarkdown,
  sourceLabel,
} from '@/utils/teaching'
import LearnIcon from './LearnIcon.vue'

const props = defineProps({
  lessonId: { type: String, default: '' },
  courseTitle: { type: String, default: '' },
  chapterTitle: { type: String, default: '' },
  lessonTitle: { type: String, default: '' },
  lessonSummary: { type: String, default: '' },
})

const QUICK_PROMPTS = [
  '帮我总结本节课的重点',
  '解释当前课程中的核心概念',
  '给我一个更容易理解的示例',
  '根据本节内容生成练习题',
]

const session = useSessionStore()
const contextText = computed(() =>
  buildLessonContext({
    courseTitle: props.courseTitle,
    chapterTitle: props.chapterTitle,
    lessonTitle: props.lessonTitle,
    lessonSummary: props.lessonSummary,
  }),
)
const chat = useTeachingChat({
  session,
  ask: askTeaching,
  withHistory: false,
  buildQuestion: (question) => buildLessonQuestion(question, contextText.value),
})
const { messages, loading, errorText, failedQuestion, send, retry, reset, dispose } = chat

const input = ref('')
const textareaRef = ref(null)
const listRef = ref(null)
const stickToBottom = ref(true)
const showJump = ref(false)
const copiedId = ref('')
let copyTimer = null
const sourceSheetOpen = ref(false)
const activeSource = ref(null)

function updateScrollState() {
  const el = listRef.value
  if (!el) return
  const distance = el.scrollHeight - el.scrollTop - el.clientHeight
  stickToBottom.value = distance < 64
  showJump.value = distance > 120 && messages.value.length > 0
}

function scrollToBottom(behavior = 'auto') {
  const el = listRef.value
  if (!el) return
  el.scrollTo?.({ top: el.scrollHeight, behavior })
  stickToBottom.value = true
  showJump.value = false
}

function autoResize() {
  const el = textareaRef.value
  if (!el) return
  el.style.height = 'auto'
  el.style.height = `${Math.min(el.scrollHeight || 44, 120)}px`
}

function sendText(text) {
  const question = String(text ?? '').trim()
  if (!question || loading.value) return
  stickToBottom.value = true
  return send(question)
}

function submit() {
  const question = input.value.trim()
  if (!question || loading.value) return
  input.value = ''
  nextTick(autoResize)
  sendText(question)
}

function onEnter(event) {
  if (event.isComposing || event.keyCode === 229) return
  if (event.shiftKey) return
  if (loading.value) return
  event.preventDefault()
  submit()
}

function startNew() {
  reset()
  input.value = ''
  stickToBottom.value = true
  showJump.value = false
  sourceSheetOpen.value = false
  activeSource.value = null
  nextTick(() => {
    autoResize()
    if (listRef.value) listRef.value.scrollTop = 0
  })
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
  activeSource.value = source
  sourceSheetOpen.value = true
}

function closeSourceSheet() {
  sourceSheetOpen.value = false
}

watch(input, () => nextTick(autoResize))
watch(
  () => props.lessonId,
  () => {
    startNew()
    nextTick(autoResize)
  },
)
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

onBeforeUnmount(() => {
  if (copyTimer) clearTimeout(copyTimer)
  dispose()
})
</script>

<template>
  <div class="copilot">
    <div class="copilot-head">
      <div class="copilot-identity">
        <img :src="assistantAvatar" alt="" class="copilot-avatar" aria-hidden="true" />
        <div>
          <h3 class="aux-title">AI 助教</h3>
          <p class="aux-sub">
            基于课程课件知识库回答，不读取播放画面与字幕，也无法判断你看到的具体时间点。
          </p>
        </div>
      </div>
      <button
        v-if="messages.length"
        type="button"
        class="lp-btn lp-btn--ghost lp-btn--sm"
        @click="startNew"
      >
        <LearnIcon name="refresh" :size="14" />新对话
      </button>
    </div>

    <div v-if="!messages.length && !loading" class="copilot-empty">
      <p>
        正在学习<strong>{{ lessonTitle ? `《${lessonTitle}》` : '本课时' }}</strong>？可以让我帮你梳理概念、总结重点或生成练习。
      </p>
      <div class="copilot-prompts">
        <button
          v-for="question in QUICK_PROMPTS"
          :key="question"
          type="button"
          class="copilot-prompt"
          @click="sendText(question)"
        >
          <LearnIcon name="sparkle" :size="14" />{{ question }}
        </button>
      </div>
    </div>

    <div v-if="messages.length || loading" class="copilot-thread">
      <div
        ref="listRef"
        class="copilot-messages"
        role="log"
        aria-label="AI 助教对话记录"
        @scroll.passive="updateScrollState"
      >
        <div
          v-for="message in messages"
          :key="message.id"
          class="copilot-msg"
          :class="message.role"
        >
          <div class="copilot-msg-head">
            <span>{{ message.role === 'assistant' ? 'AI 助教' : '我' }}</span>
            <button
              v-if="message.role === 'assistant'"
              type="button"
              class="copilot-copy"
              :aria-label="copiedId === message.id ? '已复制回答' : '复制回答'"
              @click="copyMessage(message)"
            >
              {{ copiedId === message.id ? '已复制' : '复制' }}
            </button>
          </div>
          <div
            v-if="message.role === 'assistant'"
            class="copilot-bubble is-md"
            v-html="renderMarkdown(message.content)"
          ></div>
          <div v-else class="copilot-bubble">{{ message.content }}</div>

          <div
            v-if="message.role === 'assistant' && message.sources?.length"
            class="copilot-sources"
          >
            <p class="copilot-sources__label">
              <LearnIcon name="book" :size="14" />
              课件依据
              <span>{{ message.sources.length }}</span>
            </p>
            <button
              v-for="(source, sourceIndex) in message.sources"
              :key="`${message.id}-${sourceIndex}`"
              type="button"
              class="copilot-source"
              :title="source.excerpt || '查看课件来源'"
              @click="openSource(source)"
            >
              <span class="copilot-source-index">{{ sourceIndex + 1 }}</span>
              <span class="copilot-source-body">
                <strong>{{ sourceLabel(source) }}</strong>
                <small v-if="source.excerpt">{{ excerptSnippet(source.excerpt, 80) }}</small>
              </span>
              <LearnIcon name="next" :size="13" />
            </button>
          </div>
          <p
            v-else-if="message.role === 'assistant' && message.hasEvidence === false"
            class="copilot-nosource"
          >
            课件中未找到直接依据，回答仅供参考，请以课程内容为准。
          </p>
        </div>

        <div v-if="loading" class="copilot-thinking" role="status" aria-live="polite">
          <span class="copilot-dots" aria-hidden="true"><i></i><i></i><i></i></span>
          正在查阅课件并组织回答…
        </div>
      </div>
      <button
        v-if="showJump"
        type="button"
        class="copilot-jump"
        @click="scrollToBottom('smooth')"
      >
        回到最新
      </button>
    </div>

    <div v-if="messages.length" class="copilot-quickbar" aria-label="快捷提问">
      <button
        v-for="question in QUICK_PROMPTS"
        :key="question"
        type="button"
        class="copilot-quick"
        :disabled="loading"
        @click="sendText(question)"
      >
        {{ question }}
      </button>
    </div>

    <div v-if="errorText" class="copilot-error" role="alert">
      <span>{{ errorText }}</span>
      <button
        v-if="failedQuestion"
        type="button"
        class="lp-btn lp-btn--ghost lp-btn--sm"
        :disabled="loading"
        @click="retry"
      >
        重试
      </button>
    </div>

    <form class="copilot-input" @submit.prevent="submit">
      <label for="learn-copilot-input" class="copilot-sr-only">向 AI 助教提问</label>
      <textarea
        id="learn-copilot-input"
        ref="textareaRef"
        v-model="input"
        rows="2"
        maxlength="500"
        :placeholder="
          loading
            ? '正在生成回答，可先输入下一个问题…'
            : lessonTitle
              ? `就《${lessonTitle}》提问…`
              : '输入你的问题…'
        "
        aria-label="向 AI 助教提问"
        @keydown.enter.exact="onEnter"
      ></textarea>
      <button
        type="submit"
        class="copilot-send"
        :disabled="loading || !input.trim()"
        aria-label="发送问题"
      >
        <LearnIcon name="send" :size="18" />
      </button>
    </form>
    <p class="copilot-foot">
      回答由 AI 基于课程课件与本节学习上下文生成，仅供学习参考；请以课件原文为准。
    </p>

    <TeachingSourceSheet
      :open="sourceSheetOpen"
      :source="activeSource"
      @close="closeSourceSheet"
    />
  </div>
</template>

<style scoped>
.copilot-sr-only {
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

.copilot-thread {
  position: relative;
}
.copilot-msg-head {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 11px;
  color: var(--lp-muted, #606779);
}
.copilot-msg.user .copilot-msg-head {
  justify-content: flex-end;
}
.copilot-copy {
  padding: 1px 6px;
  border: 0;
  border-radius: 6px;
  background: transparent;
  color: var(--lp-muted, #606779);
  font-size: 11px;
  line-height: 1.5;
  transition: background 0.16s, color 0.16s;
}
.copilot-copy:hover {
  background: #f1f2f5;
  color: var(--lp-ink, #1c202c);
}
.copilot-bubble.is-md :deep(h4),
.copilot-bubble.is-md :deep(.md-heading) {
  margin: 10px 0 4px;
  font-size: 13.5px;
  font-weight: 750;
  line-height: 1.5;
  color: var(--lp-ink, #1c202c);
}
.copilot-bubble.is-md :deep(h4:first-child) {
  margin-top: 0;
}
.copilot-bubble.is-md :deep(p) {
  margin: 0 0 8px;
}
.copilot-bubble.is-md :deep(p:last-child) {
  margin-bottom: 0;
}
.copilot-bubble.is-md :deep(ul),
.copilot-bubble.is-md :deep(ol) {
  margin: 4px 0 8px;
  padding-left: 18px;
}
.copilot-bubble.is-md :deep(li) {
  margin: 2px 0;
}
.copilot-bubble.is-md :deep(strong) {
  font-weight: 700;
  color: var(--lp-ink, #1c202c);
}
.copilot-bubble.is-md :deep(code) {
  padding: 1px 4px;
  border-radius: 4px;
  background: #eef0f4;
  font-family: ui-monospace, SFMono-Regular, Consolas, monospace;
  font-size: 12px;
}
.copilot-bubble.is-md :deep(pre) {
  margin: 6px 0 8px;
  padding: 8px 10px;
  border-radius: 8px;
  background: #0f172a;
  color: #e2e8f0;
  overflow-x: auto;
  white-space: pre;
}
.copilot-bubble.is-md :deep(pre code) {
  padding: 0;
  background: none;
  color: inherit;
  font-size: 12px;
}

.copilot-sources {
  display: flex;
  flex-direction: column;
  align-items: stretch;
  gap: 5px;
  width: 100%;
}
.copilot-sources__label {
  display: flex;
  align-items: center;
  gap: 4px;
  margin: 0;
  font-size: 11px;
  color: var(--lp-muted, #606779);
}
.copilot-sources__label span {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 16px;
  height: 16px;
  padding: 0 4px;
  border-radius: 999px;
  background: #f0f2f5;
  color: #6f7686;
  font-size: 10px;
  font-weight: 600;
}
.copilot-source {
  display: flex;
  align-items: flex-start;
  gap: 7px;
  width: 100%;
  padding: 7px 8px;
  border: 1px solid var(--lp-border, #e7e9ef);
  border-radius: 9px;
  background: #fbfcfd;
  color: var(--lp-text, #303543);
  text-align: left;
  transition: background 0.16s, border-color 0.16s;
}
.copilot-source:hover {
  border-color: #ffc6a3;
  background: #fffaf6;
}
.copilot-source-index {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 17px;
  height: 17px;
  flex: none;
  border-radius: 5px;
  background: var(--lp-brand-soft, #fff0e6);
  color: var(--lp-brand-hover, #c34109);
  font-size: 10px;
  font-weight: 700;
}
.copilot-source-body {
  display: flex;
  flex-direction: column;
  gap: 2px;
  flex: 1;
  min-width: 0;
}
.copilot-source-body strong {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: 11.5px;
  font-weight: 600;
}
.copilot-source-body small {
  display: -webkit-box;
  -webkit-box-orient: vertical;
  -webkit-line-clamp: 2;
  overflow: hidden;
  color: var(--lp-muted, #606779);
  font-size: 10.5px;
  line-height: 1.5;
}
.copilot-source > :deep(svg) {
  flex: none;
  margin-top: 2px;
  color: #a5abb7;
}
.copilot-jump {
  position: absolute;
  right: 8px;
  bottom: 8px;
  padding: 4px 10px;
  border: 1px solid var(--lp-border, #e7e9ef);
  border-radius: 999px;
  background: rgba(255, 255, 255, 0.96);
  color: #5f6677;
  font-size: 11px;
  font-weight: 500;
  box-shadow: 0 4px 12px rgba(27, 34, 52, 0.1);
}
.copilot-jump:hover {
  color: var(--lp-brand-hover, #c34109);
  border-color: #ffc6a3;
}
</style>
