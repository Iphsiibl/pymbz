<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { sendSalesChat, submitSalesLead } from '@/api/sales'
import { useSessionStore } from '@/stores/session'

/**
 * 选课页面右下角咨询助手（营销窗口）—— 负责人：组员 2
 *
 * 需求：FR-001~FR-006；契约：docs/契约/API契约.md §2.2 / §2.3
 * - 固定定位，由公共布局在首页、课程中心和详情页挂载，滚动页面位置不变
 * - 一次打开一个 conversationId；「重新开始」= 关窗重开新会话（FR-006），
 *   单纯收起不换会话，再点开历史还在
 * - 课程卡片来自后端课程目录（courseId / title / durationSeconds / description）
 * - needLead=true 或接口不可用时出留资入口，手机号与微信至少填一个
 * - 消息区是本组件自己写的紧凑版：components/ChatPanel.vue 有 min-height 420px、
 *   灰蓝配色，是按整页对话设计的，塞进 360px 浮层会撑破且与品牌色不符（已知偏离 P-02 共用约定）
 */
const router = useRouter()
const session = useSessionStore()

const open = ref(false)
const launcher = ref(null)
const panel = ref(null)
const conversationId = ref(session.newConversationId('sales'))
const messages = ref([])
const draft = ref('')
const loading = ref(false)
const needLead = ref(false)
const submitted = ref(false)
const intent = ref({ level1: null, level2: null, clarified: false })
const leadForm = ref({ phone: '', wechat: '', remark: '' })
const leadError = ref('')
const submitting = ref(false)
const listRef = ref(null)

const WELCOME = '你好，我是码帮智的选课助手。想学什么方向，或者想了解学费、试听，直接问我就行。'

const QUICK_ASKS = ['有什么课程推荐？', '人工智能', '前端开发', '学费怎么算？', '可以试听吗？']

const quickVisible = computed(() => messages.value.length <= 1 && !loading.value)

/** 内地手机号：11 位、1 开头、第二位 3-9（与后端 domain/lead.py 同一口径） */
const PHONE_RE = /^1[3-9]\d{9}$/

const intentText = computed(() => {
  if (!intent.value.level1) return ''
  return intent.value.level2
    ? `${intent.value.level1} · ${intent.value.level2}`
    : intent.value.level1
})

function scrollToBottom() {
  nextTick(() => {
    const el = listRef.value
    if (el) el.scrollTop = el.scrollHeight
  })
}

function openPanel() {
  open.value = true
  nextTick(() => panel.value?.focus({ preventScroll: true }))
  if (!messages.value.length) {
    messages.value.push({ role: 'assistant', content: WELCOME, courses: [] })
  }
  scrollToBottom()
}

function closePanel() {
  open.value = false
  nextTick(() => launcher.value?.focus({ preventScroll: true }))
}

function formatDuration(seconds) {
  if (!seconds) return ''
  const minutes = Math.round(seconds / 60)
  if (minutes >= 60) return `约 ${Number((minutes / 60).toFixed(1))} 小时`
  return `约 ${minutes} 分钟`
}

function pushAssistant(content, courses = []) {
  messages.value.push({ role: 'assistant', content, courses })
  scrollToBottom()
}

async function send(text) {
  const content = (text ?? draft.value).trim()
  if (!content || loading.value) return
  draft.value = ''
  messages.value.push({ role: 'user', content, courses: [] })
  loading.value = true
  scrollToBottom()
  try {
    const data = await sendSalesChat({ conversationId: conversationId.value, message: content })
    if (data.intent) intent.value = data.intent
    if (data.conversationId) conversationId.value = data.conversationId
    pushAssistant(data.reply, data.courses || [])
    needLead.value = Boolean(data.needLead)
  } catch {
    // http.js 已弹过一次提示；这里用气泡承接，留资入口照常给出，避免用户卡死
    pushAssistant('老师这会儿可能不在线，你可以先留个联系方式，稍后让老师直接回复你。')
    needLead.value = true
  } finally {
    loading.value = false
    scrollToBottom()
  }
}

function openCourse(course) {
  if (!course?.courseId) return
  open.value = false
  router.push({ name: 'course-detail', params: { courseId: course.courseId } })
}

/** 手机号只允许数字：粘贴进来带字母/空格时直接过滤掉，避免"111111111dfa"这种假号码 */
function onPhoneInput(event) {
  const digits = (leadForm.value.phone || '').replace(/\D/g, '').slice(0, 11)
  leadForm.value.phone = digits
  // v-model 的赋值是异步回写，直接把 DOM 值也改掉，输入框里不会残留字母
  if (event?.target && event.target.value !== digits) event.target.value = digits
  if (leadError.value) leadError.value = ''
}

async function submitLead() {
  const phone = leadForm.value.phone.trim()
  const wechat = leadForm.value.wechat.trim()
  leadError.value = ''
  if (!phone && !wechat) {
    leadError.value = '手机号和微信号至少填一个'
    return
  }
  if (phone && !PHONE_RE.test(phone)) {
    leadError.value = '手机号格式不对，请填 11 位手机号'
    return
  }
  submitting.value = true
  try {
    await submitSalesLead({
      phone: phone || null,
      wechat: wechat || null,
      intentDirection: intent.value.level1 || null,
      remark: leadForm.value.remark.trim() || null,
      conversationId: conversationId.value,
    })
    submitted.value = true
    needLead.value = false
    leadForm.value = { phone: '', wechat: '', remark: '' }
    pushAssistant('已经收到啦，老师会尽快联系你。想继续了解什么，接着问我就行。')
  } catch {
    leadError.value = '提交失败，请稍后再试'
  } finally {
    submitting.value = false
  }
}

function restart() {
  conversationId.value = session.newConversationId('sales')
  messages.value = []
  intent.value = { level1: null, level2: null, clarified: false }
  needLead.value = false
  submitted.value = false
  leadError.value = ''
  leadForm.value = { phone: '', wechat: '', remark: '' }
  pushAssistant(WELCOME)
}

function onKeydown(event) {
  if (event.key === 'Escape' && open.value) closePanel()
}

onMounted(() => document.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <div class="sa">
    <button
      ref="launcher"
      v-show="!open"
      class="sa-launcher"
      type="button"
      title="AI 选课助手"
      aria-label="打开 AI 选课助手"
      aria-haspopup="dialog"
      @click="openPanel"
    >
      <img src="/course-bot.svg" alt="" width="42" height="42" />
      <span>AI 选课助手</span>
    </button>

    <transition name="sa-pop">
      <section
        v-if="open"
        ref="panel"
        class="sa-panel"
        role="dialog"
        aria-label="AI 选课助手"
        tabindex="-1"
      >
        <header class="sa-head">
          <div class="sa-head__title">
            <img src="/course-bot.svg" alt="" width="32" height="32" />
            AI 选课助手
            <em v-if="intentText">{{ intentText }}</em>
          </div>
          <div class="sa-head__actions">
            <button type="button" title="重新开始" aria-label="重新开始咨询" @click="restart">
              <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                <path
                  d="M20 12a8 8 0 1 1-2.6-5.9M20 4v5h-5"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linecap="round"
                />
              </svg>
            </button>
            <button type="button" title="收起" aria-label="收起助手" @click="closePanel">
              <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
                <path d="M6 10l6 6 6-6" fill="none" stroke="currentColor" stroke-width="1.8" />
              </svg>
            </button>
          </div>
        </header>

        <div ref="listRef" class="sa-msgs">
          <div v-for="(m, i) in messages" :key="i" class="sa-row" :class="m.role">
            <p class="sa-bubble">{{ m.content }}</p>

            <div v-if="m.courses?.length" class="sa-courses">
              <button
                v-for="course in m.courses"
                :key="course.courseId"
                class="sa-course"
                type="button"
                @click="openCourse(course)"
              >
                <span class="sa-course__top">
                  <strong>{{ course.title }}</strong>
                  <em v-if="course.durationSeconds">{{
                    formatDuration(course.durationSeconds)
                  }}</em>
                </span>
                <span v-if="course.description" class="sa-course__desc">{{
                  course.description
                }}</span>
              </button>
            </div>
          </div>

          <p v-if="loading" class="sa-typing">正在为你查找课程…</p>

          <div v-if="quickVisible" class="sa-quick">
            <button
              v-for="ask in QUICK_ASKS"
              :key="ask"
              type="button"
              class="sa-chip"
              @click="send(ask)"
            >
              {{ ask }}
            </button>
          </div>

          <form v-if="needLead" class="sa-lead" @submit.prevent="submitLead">
            <p class="sa-lead__title">留下联系方式，老师帮你详细规划</p>
            <input
              v-model="leadForm.phone"
              placeholder="手机号"
              inputmode="numeric"
              maxlength="11"
              @input="onPhoneInput"
            />
            <input v-model="leadForm.wechat" placeholder="微信号" maxlength="60" />
            <input v-model="leadForm.remark" placeholder="想了解的内容（选填）" maxlength="200" />
            <div class="sa-lead__foot">
              <span :class="{ 'is-error': leadError }">
                {{ leadError || '手机号与微信号至少填一个' }}
              </span>
              <button type="submit" class="sa-primary" :disabled="submitting">
                {{ submitting ? '提交中…' : '提交' }}
              </button>
            </div>
          </form>

          <p v-if="submitted" class="sa-ok">留资已提交，老师会尽快联系你</p>
        </div>

        <form class="sa-input" @submit.prevent="send()">
          <input
            v-model="draft"
            aria-label="咨询内容"
            placeholder="想了解什么课程？比如「我想学编程」"
            maxlength="200"
            :disabled="loading"
          />
          <button type="submit" class="sa-primary" :disabled="loading || !draft.trim()">
            发送
          </button>
        </form>
      </section>
    </transition>
  </div>
</template>

<style scoped>
.sa {
  --edge: clamp(16px, 2vw, 28px);
}
.sa-launcher,
.sa-panel {
  position: fixed;
  z-index: 1200;
  right: max(var(--edge), env(safe-area-inset-right));
  bottom: calc(var(--edge) + env(safe-area-inset-bottom));
  display: flex;
}
.sa-launcher {
  align-items: center;
  justify-content: center;
  gap: 0;
  height: 56px;
  padding: 0 8px;
  border: 2px solid white;
  border-radius: 32px;
  background: linear-gradient(130deg, var(--mbz-brand), var(--mbz-brand-dark));
  color: white;
  box-shadow:
    0 5px 18px #992f0633,
    0 2px 4px #48200b14;
  font-size: 15px;
  font-weight: 700;
  cursor: pointer;
  transition: transform 0.18s ease;
}
.sa-launcher span {
  white-space: nowrap;
  max-width: 130px;
  overflow: hidden;
  padding-inline: 7px 10px;
  transition:
    max-width 0.26s var(--ease-out),
    padding 0.26s var(--ease-out);
}
/* 浏览卡片时收拢到页边，为标题、课时和操作让位。 */
@media (min-width: 801px) and (max-width: 1560px) {
  .sa-launcher {
    right: 8px;
    padding: 0 5px;
  }
  :global(
    body:has(.card-grid:hover, .card-grid:focus-within)
      .sa-launcher:not(:hover, :focus-visible)
      span
  ) {
    max-width: 0;
    padding-inline: 0;
  }
}
.sa-launcher:hover {
  transform: translateY(-2px);
}
.sa-launcher:focus-visible {
  outline: 3px solid var(--mbz-brand-dark);
  outline-offset: 3px;
}
.sa-panel {
  flex-direction: column;
  width: min(380px, 100vw - 2 * var(--edge));
  height: 560px;
  max-height: calc(
    100dvh - 2 * var(--edge) - env(safe-area-inset-bottom) - env(safe-area-inset-top)
  );
  outline: none;
  overflow: hidden;
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  box-shadow: var(--mbz-shadow-md);
}
.sa-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 12px 14px;
  background: var(--mbz-brand);
  color: #fff;
}
.sa-head__title {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 15px;
  font-weight: 700;
  min-width: 0;
  white-space: nowrap;
}
.sa-head__title em {
  font-style: normal;
  font-size: 12px;
  overflow: hidden;
  text-overflow: ellipsis;
  font-weight: 400;
}
.sa-head__actions {
  display: flex;
  gap: 2px;
}
.sa-head__actions button {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: #fff;
  cursor: pointer;
  opacity: 0.85;
}
.sa-head__actions button:hover {
  background: rgba(255, 255, 255, 0.14);
  opacity: 1;
}
.sa-msgs {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 14px;
  overflow-y: auto;
  background: var(--mbz-bg);
}
.sa-row {
  display: flex;
  flex-direction: column;
  gap: 6px;
}
.sa-row.user {
  align-items: flex-end;
}
.sa-bubble {
  max-width: 86%;
  margin: 0;
  padding: 9px 12px;
  font-size: 13px;
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
  color: var(--mbz-ink);
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-md);
}
.sa-row.user .sa-bubble {
  color: #fff;
  background: var(--mbz-brand);
  border-color: var(--mbz-brand);
}
.sa-courses {
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: 100%;
}
.sa-course {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 10px;
  text-align: left;
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-sm);
  cursor: pointer;
}
.sa-course:hover {
  border-color: var(--mbz-brand);
}
.sa-course__top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
  font-size: 13px;
  color: var(--mbz-ink);
}
.sa-course__top em {
  flex: none;
  font-style: normal;
  font-size: 12px;
  color: var(--mbz-muted);
}
.sa-course__desc {
  font-size: 12px;
  line-height: 1.5;
  color: var(--mbz-muted);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}
.sa-typing {
  margin: 0;
  font-size: 12px;
  color: var(--mbz-muted);
}
.sa-quick {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.sa-chip {
  padding: 6px 10px;
  font-size: 12px;
  color: var(--mbz-brand);
  background: var(--mbz-brand-soft);
  border: 1px solid transparent;
  border-radius: 999px;
  cursor: pointer;
}
.sa-chip:hover {
  border-color: var(--mbz-brand);
}
.sa-lead {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  background: var(--mbz-brand-soft);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-md);
}
.sa-lead__title {
  margin: 0;
  font-size: 13px;
  font-weight: 500;
  color: var(--mbz-ink);
}
.sa-lead input {
  padding: 8px 10px;
  font-size: 13px;
  color: var(--mbz-ink);
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-sm);
  outline: none;
}
.sa-lead input:focus {
  border-color: var(--mbz-brand);
}
.sa-lead__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.sa-lead__foot span {
  font-size: 12px;
  color: var(--mbz-muted);
}
.sa-lead__foot span.is-error {
  color: #b42318;
}
.sa-ok {
  margin: 0;
  font-size: 12px;
  color: var(--mbz-brand);
}
.sa-input {
  display: flex;
  gap: 8px;
  padding: 10px;
  background: var(--mbz-surface);
  border-top: 1px solid var(--mbz-line);
}
.sa-input input {
  flex: 1;
  min-width: 0;
  padding: 9px 12px;
  font-size: 13px;
  color: var(--mbz-ink);
  background: var(--mbz-bg);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-sm);
  outline: none;
}
.sa-input input:focus {
  border-color: var(--mbz-brand);
}
.sa-primary {
  flex: none;
  padding: 9px 16px;
  font-size: 13px;
  color: #fff;
  background: var(--mbz-brand);
  border: 0;
  border-radius: var(--mbz-radius-sm);
  cursor: pointer;
}
.sa-primary:hover:not(:disabled) {
  background: var(--mbz-brand-dark);
}
.sa-primary:disabled {
  opacity: 0.55;
  cursor: not-allowed;
}
.sa-pop-enter-active,
.sa-pop-leave-active {
  transition:
    opacity 0.16s ease,
    transform 0.16s ease;
}
.sa-pop-enter-from,
.sa-pop-leave-to {
  opacity: 0;
  transform: translateY(8px);
}
@media (max-width: 800px) {
  .sa {
    --edge: 12px;
  }
  .sa-launcher {
    width: 50px;
    height: 50px;
    padding: 0;
  }
  .sa-launcher img {
    width: 38px;
    height: 38px;
  }
  .sa-launcher span {
    display: none;
  }
  .sa-input input,
  .sa-lead input {
    font-size: 16px;
  }
}
@media (prefers-reduced-motion: reduce) {
  .sa-launcher,
  .sa-pop-enter-active,
  .sa-pop-leave-active {
    transition: none;
  }
}
</style>
