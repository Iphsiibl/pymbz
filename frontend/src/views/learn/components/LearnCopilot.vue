<script setup>
import { nextTick, ref, watch } from 'vue'
import { askTeaching, sourcePdfUrl } from '@/api/teaching'
import { useSessionStore } from '@/stores/session'
import { dedupeSources, renderMarkdown } from '../markdown'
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
const conversationId = ref(session.newConversationId('teaching'))
const messages = ref([])
const loading = ref(false)
const errorText = ref('')
const failedQuestion = ref('')
const input = ref('')
const listRef = ref(null)
let requestSeq = 0

function scrollToBottom() {
  nextTick(() => {
    if (listRef.value) listRef.value.scrollTop = listRef.value.scrollHeight
  })
}

function contextText() {
  const parts = []
  if (props.courseTitle) parts.push(`课程《${props.courseTitle}》`)
  if (props.chapterTitle) parts.push(`章节《${props.chapterTitle}》`)
  if (props.lessonTitle) parts.push(`课时《${props.lessonTitle}》`)
  const where = parts.length ? `我正在学习${parts.join('、')}。` : ''
  const summary = props.lessonSummary ? `本课时简介：${props.lessonSummary} ` : ''
  return `${where}${summary}`
}

async function send(text, clearInput = false) {
  const question = String(text ?? '').trim()
  if (!question || loading.value) return
  if (clearInput) input.value = ''
  errorText.value = ''
  failedQuestion.value = ''
  const seq = ++requestSeq
  messages.value.push({ role: 'user', content: question, sources: [] })
  loading.value = true
  scrollToBottom()
  try {
    const data = await askTeaching({
      conversationId: conversationId.value,
      ...(session.studentId ? { studentId: session.studentId } : {}),
      question: `${contextText()}我的问题是：${question}`,
    })
    if (seq !== requestSeq) return
    if (data?.conversationId) conversationId.value = data.conversationId
    messages.value.push({
      role: 'assistant',
      content: data?.answer || '（无回答）',
      sources: dedupeSources(data?.sources || []),
      hasEvidence: data?.hasEvidence,
    })
  } catch (error) {
    if (seq !== requestSeq) return
    errorText.value = error?.message || '答疑服务暂时不可用，请稍后重试'
    failedQuestion.value = question
  } finally {
    if (seq === requestSeq) {
      loading.value = false
      scrollToBottom()
    }
  }
}

function submit() {
  send(input.value, true)
}

function onEnter(event) {
  if (event.isComposing) return
  event.preventDefault()
  submit()
}

function retry() {
  const question = failedQuestion.value
  if (!question || loading.value) return
  const last = messages.value[messages.value.length - 1]
  if (last?.role === 'user' && last.content === question) messages.value.pop()
  errorText.value = ''
  failedQuestion.value = ''
  send(question)
}

function reset() {
  requestSeq += 1
  messages.value = []
  loading.value = false
  errorText.value = ''
  failedQuestion.value = ''
  input.value = ''
  conversationId.value = session.newConversationId('teaching')
}

function openSource(source) {
  const docId = source?.docTitle || source?.chapterId || ''
  if (!docId) return
  window.open(sourcePdfUrl(docId, source?.anchor || ''), '_blank', 'noopener,noreferrer')
}

function sourceLabel(source) {
  const name = source?.docTitle || source?.chapterTitle || '课件'
  return source?.anchor ? `${name} · ${source.anchor}` : name
}

watch(
  () => props.lessonId,
  () => reset(),
)
watch(
  () => [messages.value.length, loading.value],
  () => scrollToBottom(),
)
</script>

<template>
  <div class="copilot">
    <div class="copilot-head">
      <div class="copilot-identity">
        <span class="copilot-avatar" aria-hidden="true"><LearnIcon name="sparkle" :size="18" /></span>
        <div>
          <h3 class="aux-title">AI 助教</h3>
          <p class="aux-sub">基于课程课件知识库回答，不读取播放画面与字幕，也无法判断你看到的具体时间点。</p>
        </div>
      </div>
      <button v-if="messages.length" type="button" class="lp-btn lp-btn--ghost lp-btn--sm" @click="reset">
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
          @click="send(question)"
        >
          <LearnIcon name="sparkle" :size="14" />{{ question }}
        </button>
      </div>
    </div>

    <div
      v-if="messages.length || loading"
      ref="listRef"
      class="copilot-messages"
      aria-live="polite"
      aria-label="AI 助教对话记录"
    >
      <div v-for="(message, index) in messages" :key="index" class="copilot-msg" :class="message.role">
        <div
          v-if="message.role === 'assistant'"
          class="copilot-bubble is-md"
          v-html="renderMarkdown(message.content)"
        ></div>
        <div v-else class="copilot-bubble">{{ message.content }}</div>
        <div v-if="message.role === 'assistant' && message.sources?.length" class="copilot-sources">
          <span class="copilot-sources__label">课件依据</span>
          <button
            v-for="(source, sourceIndex) in message.sources"
            :key="sourceIndex"
            type="button"
            class="copilot-source"
            :title="source.excerpt || '打开课件原文'"
            @click="openSource(source)"
          >
            <LearnIcon name="link" :size="13" />{{ sourceLabel(source) }}
          </button>
        </div>
        <p
          v-else-if="message.role === 'assistant' && message.hasEvidence === false"
          class="copilot-nosource"
        >
          课件中未找到直接依据，回答仅供参考，请以课程内容为准。
        </p>
      </div>

      <div v-if="loading" class="copilot-thinking" role="status">
        <span class="copilot-dots" aria-hidden="true"><i></i><i></i><i></i></span>
        正在查阅课件并组织回答…
      </div>
    </div>

    <div v-if="messages.length" class="copilot-quickbar" aria-label="快捷提问">
      <button
        v-for="question in QUICK_PROMPTS"
        :key="question"
        type="button"
        class="copilot-quick"
        :disabled="loading"
        @click="send(question)"
      >
        {{ question }}
      </button>
    </div>

    <div v-if="errorText" class="copilot-error" role="alert">
      <span>{{ errorText }}</span>
      <button type="button" class="lp-btn lp-btn--ghost lp-btn--sm" @click="retry">重试</button>
    </div>

    <form class="copilot-input" @submit.prevent="submit">
      <textarea
        v-model="input"
        rows="2"
        maxlength="500"
        :disabled="loading"
        :placeholder="lessonTitle ? `就《${lessonTitle}》提问…` : '输入你的问题…'"
        aria-label="向 AI 助教提问"
        @keydown.enter.exact="onEnter"
      />
      <button
        type="submit"
        class="copilot-send"
        :disabled="loading || !input.trim()"
        aria-label="发送问题"
      >
        <LearnIcon name="send" :size="18" />
      </button>
    </form>
    <p class="copilot-foot">回答由 AI 基于课程课件与本节学习上下文生成，仅供学习参考；请以课件原文为准。</p>
  </div>
</template>
