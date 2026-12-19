<script setup>
/**
 * 答题 + 判分结果面板（自主练习页与章节考试页共用）—— 组长维护。
 *
 * 结构仿上游的答题页（/practice/exam）：按题型分节渲染，
 * 一、不定项选择题（多选）/ 二、论述题 / 三、代码填空题 / 四、场景分析题，
 * 底部一个「提交」按钮，提交后展示总分与逐题反馈（含参考答案与解析）。
 *
 * 作答格式按契约 §2.8 与端口契约：
 * - indefinite → list[int]（选中选项的下标）
 * - code       → list[str]（按挖空顺序）
 * - essay / scenario → str
 */
import { computed, nextTick, ref, watch } from 'vue'
import { ElMessage } from 'element-plus'

import { gradePractice, savePracticeDraft } from '@/api/practice'
import {
  DRAFT_SAVED_MESSAGE,
  hasAnswer,
  initialAnswers,
  retryLabel,
  submissionCheck,
  submitDialogCopy,
} from '@/utils/practiceSession'
import ConfirmDialog from '@/components/ConfirmDialog.vue'

const props = defineProps({
  /** 面板标题：练习答题 / 章节考试 */
  title: { type: String, default: '练习答题' },
  /** 副标题：课程名 */
  subtitle: { type: String, default: '' },
  practiceId: { type: String, required: true },
  questions: { type: Array, default: () => [] },
  submitLabel: { type: String, default: '提交' },
  /** practice 支持暂存；chapter_exam 不允许暂存（后端同样拒绝）。 */
  sessionType: { type: String, default: 'practice' },
})

const emit = defineEmits(['submitted', 'back', 'retry'])

/** 题型分节：顺序与上游一致；没有题的节不渲染。 */
const SECTIONS = [
  { type: 'indefinite', title: '一、不定项选择题', hint: '多选', kind: 'choice' },
  { type: 'essay', title: '二、论述题', hint: '简答 / 论述', kind: 'text' },
  { type: 'code', title: '三、代码填空题', hint: '补全代码', kind: 'code' },
  { type: 'scenario', title: '四、场景分析题', hint: '根据场景设计方案', kind: 'text' },
]

/** questionId → 作答内容（继续草稿时从题目 myAnswer 恢复） */
const answers = ref(initialAnswers(props.questions))
const result = ref(null)
const submitting = ref(false)
const savingDraft = ref(false)
const confirmVisible = ref(false)

watch(
  () => [props.practiceId, props.questions],
  () => {
    answers.value = initialAnswers(props.questions)
    result.value = null
  },
)

const sections = computed(() =>
  SECTIONS.map((section) => ({
    ...section,
    items: props.questions.filter((item) => item.type === section.type),
  })).filter((section) => section.items.length > 0),
)

const questionNumbers = computed(
  () => new Map(props.questions.map((question, index) => [question.questionId, index + 1])),
)
const questionNavigation = computed(() =>
  props.questions.map((question, index) => ({
    id: question.questionId,
    number: index + 1,
    answered: hasAnswer(answers.value[question.questionId]),
  })),
)
const answeredCount = computed(
  () => questionNavigation.value.filter((item) => item.answered).length,
)
const progressPercent = computed(() =>
  props.questions.length ? Math.round((answeredCount.value / props.questions.length) * 100) : 0,
)
const submission = computed(() =>
  submissionCheck({
    sessionType: props.sessionType,
    questions: props.questions,
    answers: answers.value,
  }),
)
const submitDialog = computed(() => submitDialogCopy(props.sessionType))

function jumpToQuestion(questionId) {
  document.getElementById(`question-${questionId}`)?.scrollIntoView({
    behavior: window.matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth',
    block: 'center',
  })
}

/** 选项题：多选下标。 */
function toggleChoice(question, index, checked) {
  const current = Array.isArray(answers.value[question.questionId])
    ? [...answers.value[question.questionId]]
    : []
  const position = current.indexOf(index)
  if (checked && position === -1) current.push(index)
  if (!checked && position !== -1) current.splice(position, 1)
  answers.value[question.questionId] = current.sort((a, b) => a - b)
}

/** 代码填空：按挖空顺序的字符串数组。 */
function codeBlanks(question) {
  const count = Number(question.blanks || 0)
  const current = Array.isArray(answers.value[question.questionId])
    ? answers.value[question.questionId]
    : []
  const blanks = []
  for (let index = 0; index < count; index += 1) {
    blanks.push(current[index] ?? '')
  }
  return blanks
}

function setBlank(question, index, value) {
  const current = Array.isArray(answers.value[question.questionId])
    ? [...answers.value[question.questionId]]
    : []
  current[index] = value
  answers.value[question.questionId] = current
}

/** 主观题：整段文本。 */
function setText(question, value) {
  answers.value[question.questionId] = value
}

/** 组装判分请求：没作答的题按题型给空值（后端会判错，不报错）。 */
function buildAnswers() {
  return props.questions.map((question) => {
    const value = answers.value[question.questionId]
    let answer = value
    if (question.type === 'indefinite') answer = Array.isArray(value) ? value : []
    else if (question.type === 'code') answer = Array.isArray(value) ? value : []
    else answer = typeof value === 'string' ? value : ''
    return { questionId: question.questionId, answer }
  })
}

/** 手动暂存草稿：不判分、不扣次数；章节考试不渲染本按钮，后端也会拒绝。 */
async function saveDraft() {
  if (savingDraft.value || !props.questions.length) return
  savingDraft.value = true
  try {
    await savePracticeDraft(props.practiceId, buildAnswers())
    ElMessage.success(DRAFT_SAVED_MESSAGE)
  } catch (error) {
    // http 拦截器已展示接口错误，只在没有业务码时兜底提示。
    if (error?.code == null) ElMessage.error('暂存失败，请稍后重试')
  } finally {
    savingDraft.value = false
  }
}

function goToQuestion(questionId) {
  confirmVisible.value = false
  nextTick(() => jumpToQuestion(questionId))
}

async function submit() {
  if (submitting.value) return
  const check = submission.value
  if (!check.allowed) {
    ElMessage.warning(check.message)
    const first = check.unansweredQuestions[0]
    if (first) jumpToQuestion(first.questionId)
    return
  }
  if (check.needConfirm) {
    confirmVisible.value = true
    return
  }
  await doSubmit()
}

async function confirmSubmit() {
  confirmVisible.value = false
  await doSubmit()
}

async function doSubmit() {
  if (submitting.value) return
  submitting.value = true
  try {
    const data = await gradePractice({
      practiceId: props.practiceId,
      answers: buildAnswers(),
    })
    result.value = data
    emit('submitted', data)
  } catch (error) {
    ElMessage.error(error?.message || '提交失败，请稍后重试')
  } finally {
    submitting.value = false
  }
}

/** 逐题结果：按题目顺序对齐。 */
const resultRows = computed(() => {
  if (!result.value) return []
  const map = new Map((result.value.results || []).map((item) => [item.questionId, item]))
  return props.questions.map((question, index) => ({
    index: index + 1,
    question,
    detail: map.get(question.questionId) || null,
  }))
})

/** 参考答案：不定项给选项字母，代码给填空内容，主观题给要点。 */
function referenceText(question, detail) {
  const reference = detail?.referenceAnswer
  if (!reference) return ''
  if (Array.isArray(reference.answer)) {
    if (question.type === 'indefinite') {
      return reference.answer
        .map((index) => question.options?.[index]?.label || String(index))
        .join('、')
    }
    return reference.answer.join('；')
  }
  if (Array.isArray(reference.points)) return reference.points.join('；')
  return ''
}
</script>

<template>
  <div class="sheet">
    <header class="sheet__head">
      <div>
        <h2 class="sheet__title">{{ title }}</h2>
        <p v-if="subtitle" class="sheet__sub">{{ subtitle }}</p>
      </div>
      <button class="sheet__back" type="button" @click="emit('back')">← 返回</button>
    </header>

    <div v-if="result" class="result">
      <div class="result__score">
        <div class="result__number">
          {{ result.totalScore ?? 0 }}<span>/{{ result.fullScore ?? 0 }}</span>
        </div>
        <p class="result__meta">
          答对 {{ result.correctCount ?? 0 }} 题 · 共 {{ result.questionCount ?? 0 }} 题
        </p>
        <button class="result__retry" type="button" @click="emit('retry')">
          {{ retryLabel(sessionType) }}
        </button>
      </div>

      <section
        v-for="row in resultRows"
        :key="row.question.questionId"
        class="result__item"
      >
        <div class="result__item-head">
          <span class="result__index">{{ row.index }}</span>
          <span
            class="result__state"
            :class="{
              'result__state--right': row.detail?.isCorrect === true,
              'result__state--wrong': row.detail?.isCorrect === false,
              'result__state--manual': row.detail?.isCorrect === null || row.detail?.isCorrect === undefined,
            }"
          >
            {{ row.detail?.isCorrect === true ? '正确' : row.detail?.isCorrect === false ? '错误' : '待人工批改' }}
          </span>
          <span class="result__score-line">得分 {{ row.detail?.score ?? 0 }}</span>
        </div>
        <p class="result__stem">{{ row.question.stem || row.question.scenario }}</p>
        <p v-if="row.detail?.feedback" class="result__feedback">{{ row.detail.feedback }}</p>
        <p v-if="referenceText(row.question, row.detail)" class="result__reference">
          参考答案：{{ referenceText(row.question, row.detail) }}
        </p>
        <p v-if="row.detail?.explanation" class="result__explanation">
          解析：{{ row.detail.explanation }}
        </p>
      </section>
    </div>

    <template v-else>
      <div class="sheet__layout">
        <main class="sheet__main">
          <div class="sheet__progress" aria-live="polite">
            <div class="sheet__progress-copy">
              <strong>答题进度</strong>
              <span>已完成 {{ answeredCount }} / {{ questions.length }} 题</span>
            </div>
            <div
              class="sheet__progress-track"
              role="progressbar"
              :aria-valuenow="answeredCount"
              :aria-valuemin="0"
              :aria-valuemax="questions.length"
              :aria-label="`已作答 ${answeredCount} 题，共 ${questions.length} 题`"
            >
              <span :style="{ width: `${progressPercent}%` }"></span>
            </div>
          </div>

          <section v-for="section in sections" :key="section.type" class="section">
            <header class="section__head">
              <div>
                <h3 class="section__title">{{ section.title }}</h3>
                <p class="section__hint">{{ section.hint }}</p>
              </div>
              <span class="section__meta">{{ section.items.length }} 题</span>
            </header>

            <article
              v-for="question in section.items"
              :id="`question-${question.questionId}`"
              :key="question.questionId"
              class="question"
            >
              <div class="question__topline">
                <span class="question__index">第 {{ questionNumbers.get(question.questionId) }} 题</span>
                <span class="question__kind">{{ section.hint }}</span>
                <span
                  class="question__status"
                  :class="{ 'is-answered': questionNavigation[questionNumbers.get(question.questionId) - 1]?.answered }"
                >
                  {{ questionNavigation[questionNumbers.get(question.questionId) - 1]?.answered ? '已作答' : '未作答' }}
                </span>
              </div>
              <p class="question__stem">{{ question.stem }}</p>

              <p v-if="question.scenario" class="question__scenario">{{ question.scenario }}</p>

              <div v-if="section.kind === 'choice'" class="question__options">
                <label v-for="(option, optionIndex) in question.options || []" :key="option.label" class="option">
                  <input
                    type="checkbox"
                    :checked="(answers[question.questionId] || []).includes(optionIndex)"
                    @change="toggleChoice(question, optionIndex, $event.target.checked)"
                  />
                  <span class="option__label">{{ option.label }}</span>
                  <span class="option__text">{{ option.text }}</span>
                </label>
              </div>

              <div v-else-if="section.kind === 'code'" class="question__code">
                <pre class="question__code-block">{{ question.code }}</pre>
                <div class="question__blanks">
                  <label
                    v-for="(blank, blankIndex) in codeBlanks(question)"
                    :key="blankIndex"
                    class="blank"
                  >
                    <span class="blank__label">第 {{ blankIndex + 1 }} 空</span>
                    <input
                      class="blank__input"
                      type="text"
                      :value="blank"
                      placeholder="填入这一空的答案"
                      @input="setBlank(question, blankIndex, $event.target.value)"
                    />
                  </label>
                </div>
              </div>

              <textarea
                v-else
                class="question__textarea"
                rows="6"
                :value="answers[question.questionId] || ''"
                placeholder="在这里写下你的答案…"
                @input="setText(question, $event.target.value)"
              />
            </article>
          </section>

          <div class="sheet__actions">
            <div class="sheet__tip">
              <strong>{{ answeredCount === questions.length ? '所有题目都已完成' : `还有 ${questions.length - answeredCount} 题未作答` }}</strong>
              <span>提交后将开始批改，未作答题目按错误计分</span>
            </div>
            <div class="sheet__action-buttons">
              <button
                v-if="sessionType === 'practice'"
                class="sheet__draft"
                type="button"
                :disabled="savingDraft || submitting || !questions.length"
                @click="saveDraft"
              >
                {{ savingDraft ? '暂存中…' : '暂存' }}
              </button>
              <button
                class="sheet__submit"
                type="button"
                :disabled="submitting || !questions.length"
                @click="submit"
              >
                {{ submitting ? '正在批改…' : submitLabel }}
              </button>
            </div>
          </div>
        </main>

        <aside class="sheet__navigator" aria-label="答题卡">
          <section class="navigator-card">
            <div class="navigator-card__head">
              <div>
                <h3>答题卡</h3>
                <p>点击题号快速跳转</p>
              </div>
              <strong>{{ answeredCount }}<small>/{{ questions.length }}</small></strong>
            </div>
            <div class="navigator-card__progress" :aria-label="`完成 ${progressPercent}%`">
              <span :style="{ width: `${progressPercent}%` }"></span>
            </div>
            <div class="navigator-card__grid">
              <button
                v-for="item in questionNavigation"
                :key="item.id"
                type="button"
                :class="{ 'is-answered': item.answered }"
                :aria-label="`第 ${item.number} 题，${item.answered ? '已作答' : '未作答'}`"
                :aria-pressed="item.answered"
                @click="jumpToQuestion(item.id)"
              >
                {{ item.number }}
              </button>
            </div>
            <div class="navigator-card__legend">
              <span><i class="legend-dot is-done"></i>已作答</span>
              <span><i class="legend-dot"></i>未作答</span>
            </div>
          </section>
        </aside>
      </div>
    </template>

    <ConfirmDialog
      v-model="confirmVisible"
      :title="submitDialog.title"
      eyebrow="提交前确认"
      tone="warning"
      :confirm-text="submitDialog.confirmText"
      :cancel-text="submitDialog.cancelText"
      @confirm="confirmSubmit"
    >
      <div class="submit-confirm">
        <div class="submit-confirm__stats">
          <div class="submit-confirm__stat">
            <span>已作答</span>
            <strong>{{ submission.answered }}<small>/{{ submission.total }}</small></strong>
          </div>
          <div class="submit-confirm__stat submit-confirm__stat--pending">
            <span>未作答</span>
            <strong>{{ submission.unanswered }}<small> 题</small></strong>
          </div>
        </div>
        <div class="submit-confirm__bar" aria-hidden="true">
          <span :style="{ width: `${progressPercent}%` }"></span>
        </div>
        <p class="submit-confirm__note">未作答的题目将按错误计分，提交后不可修改。</p>
        <div v-if="submission.unansweredQuestions.length" class="submit-confirm__pending">
          <span class="submit-confirm__pending-label">点击题号快速定位未作答题目</span>
          <div class="submit-confirm__chips">
            <button
              v-for="question in submission.unansweredQuestions"
              :key="question.questionId"
              type="button"
              @click="goToQuestion(question.questionId)"
            >
              第 {{ questionNumbers.get(question.questionId) }} 题
            </button>
          </div>
        </div>
      </div>
    </ConfirmDialog>
  </div>
</template>

<style scoped>
.sheet {
  max-width: 1240px;
  margin: 0 auto;
  padding: 28px 24px 72px;
}

.sheet__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 22px;
}

.sheet__title {
  margin: 0;
  font-size: 30px;
  font-weight: 800;
  color: var(--mbz-ink);
}

.sheet__sub {
  margin: 8px 0 0;
  font-size: 15px;
  color: var(--mbz-muted);
}

.sheet__back {
  border: 1px solid var(--mbz-line);
  background: var(--mbz-surface);
  color: var(--mbz-ink);
  height: 40px;
  padding: 0 18px;
  border-radius: 12px;
  font-size: 14px;
  cursor: pointer;
  white-space: nowrap;
}

.sheet__back:hover {
  border-color: var(--mbz-brand);
  color: var(--mbz-brand);
}

.sheet__layout {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 270px;
  align-items: start;
  gap: 22px;
}

.sheet__main { min-width: 0; }

.sheet__progress,
.navigator-card {
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  box-shadow: var(--mbz-shadow-sm);
}

.sheet__progress {
  padding: 16px 20px;
  margin-bottom: 18px;
}

.sheet__progress-copy {
  display: flex;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 10px;
  color: var(--mbz-muted);
  font-size: 13px;
}

.sheet__progress-copy strong { color: var(--mbz-ink); font-size: 14px; }

.sheet__progress-track,
.navigator-card__progress {
  height: 8px;
  border-radius: 999px;
  overflow: hidden;
  background: var(--mbz-brand-soft);
}

.sheet__progress-track span,
.navigator-card__progress span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--mbz-brand);
  transition: width .2s ease;
}

.section {
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  margin-bottom: 18px;
  overflow: hidden;
}

.section__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 16px;
  padding: 16px 22px;
  border-bottom: 1px solid var(--mbz-line);
  background: color-mix(in srgb, var(--mbz-surface) 85%, var(--mbz-brand-soft));
}

.section__title {
  margin: 0;
  font-size: 17px;
  font-weight: 750;
  color: var(--mbz-ink);
}

.section__hint { margin: 4px 0 0; font-size: 12px; color: var(--mbz-muted); }
.section__meta { font-size: 12px; color: var(--mbz-muted); white-space: nowrap; }

.question {
  padding: 22px;
  border-bottom: 1px solid var(--mbz-line);
  scroll-margin-top: 28px;
}
.question:last-child { border-bottom: none; }

.question__topline {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-bottom: 12px;
}

.question__index {
  color: var(--mbz-ink);
  font-weight: 750;
  font-size: 14px;
}

.question__kind,
.question__status {
  padding: 3px 9px;
  border-radius: 999px;
  background: var(--mbz-brand-soft);
  color: var(--mbz-brand);
  font-size: 11px;
  font-weight: 650;
}

.question__status { margin-left: auto; background: #f1f3f5; color: var(--mbz-muted); }
.question__status.is-answered { background: var(--mbz-brand-soft); color: var(--mbz-brand); }

.question__stem {
  margin: 0 0 14px;
  font-size: 15px;
  font-weight: 600;
  line-height: 1.75;
  color: var(--mbz-ink);
  white-space: pre-wrap;
}

.question__scenario {
  margin: 0 0 14px;
  padding: 14px 16px;
  border-left: 3px solid var(--mbz-brand);
  border-radius: 0 var(--mbz-radius-sm) var(--mbz-radius-sm) 0;
  background: var(--mbz-brand-soft);
  font-size: 14px;
  line-height: 1.75;
  color: var(--mbz-ink);
  white-space: pre-wrap;
}

.question__options { display: flex; flex-direction: column; gap: 9px; }

.option {
  display: grid;
  grid-template-columns: 18px 28px minmax(0, 1fr);
  align-items: start;
  gap: 10px;
  padding: 12px 14px;
  border: 1px solid var(--mbz-line);
  border-radius: 12px;
  background: #fff;
  font-size: 14px;
  line-height: 1.6;
  color: var(--mbz-ink);
  cursor: pointer;
  transition: border-color .15s ease, background .15s ease;
}

.option:has(input:checked) { border-color: var(--mbz-brand); background: var(--mbz-brand-soft); }
.option input { margin: 3px 0 0; accent-color: var(--mbz-brand); }
.option__label { font-weight: 700; color: var(--mbz-brand); }
.option__text { min-width: 0; }

.question__code-block {
  margin: 0 0 14px;
  padding: 14px 16px;
  border-radius: var(--mbz-radius-sm);
  background: #10201f;
  color: #e7f0ee;
  font-size: 13px;
  line-height: 1.7;
  overflow-x: auto;
  white-space: pre;
}

.question__blanks { display: flex; flex-wrap: wrap; gap: 12px; }
.blank { display: flex; flex-direction: column; gap: 6px; min-width: 200px; flex: 1; }
.blank__label { font-size: 13px; color: var(--mbz-muted); }

.blank__input,
.question__textarea {
  border: 1px solid var(--mbz-line);
  border-radius: 10px;
  font-size: 14px;
  color: var(--mbz-ink);
  background: #fff;
  transition: border-color .15s ease, box-shadow .15s ease;
}

.blank__input { height: 42px; padding: 0 13px; }
.question__textarea { width: 100%; min-height: 150px; padding: 14px 15px; line-height: 1.75; resize: vertical; font-family: inherit; }
.blank__input:focus,
.question__textarea:focus { outline: none; border-color: var(--mbz-brand); box-shadow: 0 0 0 3px color-mix(in srgb, var(--mbz-brand) 15%, transparent); }

.sheet__navigator { position: sticky; top: 20px; }
.navigator-card { padding: 18px; }
.navigator-card__head { display: flex; align-items: center; justify-content: space-between; gap: 12px; margin-bottom: 14px; }
.navigator-card__head h3 { margin: 0; color: var(--mbz-ink); font-size: 16px; }
.navigator-card__head p { margin: 5px 0 0; color: var(--mbz-muted); font-size: 12px; }
.navigator-card__head > strong { color: var(--mbz-brand); font-size: 22px; }
.navigator-card__head small { color: var(--mbz-muted); font-size: 12px; font-weight: 500; }
.navigator-card__progress { height: 6px; margin-bottom: 16px; }
.navigator-card__grid { display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px; }
.navigator-card__grid button {
  min-width: 0;
  aspect-ratio: 1;
  padding: 0;
  border: 1px solid var(--mbz-line);
  border-radius: 10px;
  background: #fff;
  color: var(--mbz-muted);
  font-size: 13px;
  font-weight: 650;
  cursor: pointer;
  transition: transform .15s ease, border-color .15s ease, background .15s ease;
}
.navigator-card__grid button:hover { transform: translateY(-1px); border-color: var(--mbz-brand); color: var(--mbz-brand); }
.navigator-card__grid button.is-answered { border-color: var(--mbz-brand); background: var(--mbz-brand); color: white; }
.navigator-card__grid button:focus-visible,
.sheet__submit:focus-visible,
.sheet__back:focus-visible { outline: 3px solid color-mix(in srgb, var(--mbz-brand) 38%, transparent); outline-offset: 2px; }

.navigator-card__legend { display: flex; flex-wrap: wrap; gap: 14px; margin-top: 16px; color: var(--mbz-muted); font-size: 11px; }
.navigator-card__legend span { display: inline-flex; align-items: center; gap: 6px; }
.legend-dot { width: 9px; height: 9px; border: 1px solid var(--mbz-line); border-radius: 50%; background: white; }
.legend-dot.is-done { border-color: var(--mbz-brand); background: var(--mbz-brand); }

.sheet__actions {
  position: sticky;
  bottom: 12px;
  z-index: 2;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 18px;
  padding: 14px 18px;
  border: 1px solid var(--mbz-line);
  border-radius: 16px;
  background: color-mix(in srgb, var(--mbz-surface) 92%, transparent);
  box-shadow: 0 8px 28px rgb(22 38 34 / 12%);
  backdrop-filter: blur(12px);
}

.sheet__tip { display: flex; flex-direction: column; gap: 4px; margin: 0; color: var(--mbz-muted); font-size: 12px; }
.sheet__tip strong { color: var(--mbz-ink); font-size: 13px; }

.sheet__action-buttons {
  display: flex;
  align-items: center;
  gap: 10px;
  flex: 0 0 auto;
}

.sheet__draft {
  min-width: 104px;
  height: 46px;
  padding: 0 20px;
  border: 1px solid var(--mbz-brand);
  border-radius: 12px;
  background: var(--mbz-surface);
  color: var(--mbz-brand);
  font-size: 15px;
  font-weight: 650;
  cursor: pointer;
  transition: background .15s ease;
}
.sheet__draft:hover:not(:disabled) { background: var(--mbz-brand-soft); }
.sheet__draft:disabled { border-color: var(--mbz-line); color: var(--mbz-muted); cursor: not-allowed; }

.sheet__submit {
  flex: 0 0 auto;
  min-width: 160px;
  height: 46px;
  padding: 0 24px;
  border: none;
  border-radius: 12px;
  background: var(--mbz-brand);
  color: #fff;
  font-size: 15px;
  font-weight: 700;
  cursor: pointer;
  transition: filter .15s ease, transform .15s ease;
}
.sheet__submit:hover:not(:disabled) { filter: brightness(1.06); transform: translateY(-1px); }
.sheet__submit:disabled { background: var(--mbz-brand-soft); color: var(--mbz-muted); cursor: not-allowed; }
.sheet__draft:focus-visible { outline: 3px solid color-mix(in srgb, var(--mbz-brand) 38%, transparent); outline-offset: 2px; }

/* ---------------- 判分结果 ---------------- */

.result__score {
  display: flex;
  align-items: baseline;
  gap: 18px;
  padding: 22px 26px;
  margin-bottom: 20px;
  border-radius: var(--mbz-radius-lg);
  background: var(--mbz-brand);
  color: #fff;
}

.result__number {
  font-size: 40px;
  font-weight: 800;
}

.result__number span {
  font-size: 18px;
  opacity: 0.8;
}

.result__meta {
  margin: 0;
  font-size: 14px;
  opacity: 0.9;
}

.result__retry {
  margin-left: auto;
  height: 38px;
  padding: 0 18px;
  border: 1px solid rgb(255 255 255 / 70%);
  border-radius: 10px;
  background: transparent;
  color: #fff;
  font-size: 14px;
  font-weight: 650;
  cursor: pointer;
  white-space: nowrap;
  transition: background .15s ease;
}
.result__retry:hover { background: rgb(255 255 255 / 16%); }
.result__retry:focus-visible { outline: 3px solid rgb(255 255 255 / 46%); outline-offset: 2px; }

.result__item {
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-md);
  padding: 16px 20px;
  margin-bottom: 14px;
}

.result__item-head {
  display: flex;
  align-items: center;
  gap: 12px;
  margin-bottom: 8px;
}

.result__index {
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: var(--mbz-brand-soft);
  color: var(--mbz-brand);
  font-size: 13px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.result__state {
  font-size: 13px;
  font-weight: 700;
  padding: 3px 12px;
  border-radius: 999px;
}

.result__state--right {
  background: var(--mbz-brand-soft);
  color: var(--mbz-brand);
}

.result__state--wrong {
  background: #fdecec;
  color: #b34a4a;
}

.result__state--manual {
  background: var(--mbz-sand-soft);
  color: #8a6f36;
}

.result__score-line {
  font-size: 13px;
  color: var(--mbz-muted);
}

.result__stem {
  margin: 0 0 6px;
  font-size: 15px;
  line-height: 1.7;
  color: var(--mbz-ink);
}

.result__feedback,
.result__reference,
.result__explanation {
  margin: 4px 0 0;
  font-size: 13px;
  line-height: 1.7;
  color: var(--mbz-muted);
}

/* ---------------- 提交前二次确认弹窗内容 ---------------- */

.submit-confirm__stats {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
}

.submit-confirm__stat {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 12px 14px;
  border: 1px solid var(--mbz-line);
  border-radius: 14px;
  background: #fafbfd;
}

.submit-confirm__stat span {
  color: var(--mbz-muted);
  font-size: 12px;
}

.submit-confirm__stat strong {
  color: var(--mbz-ink);
  font-size: 24px;
  font-weight: 800;
  line-height: 1.2;
}

.submit-confirm__stat small {
  color: var(--mbz-muted);
  font-size: 13px;
  font-weight: 600;
}

.submit-confirm__stat--pending {
  border-color: #ffd9bf;
  background: #fff7f0;
}

.submit-confirm__stat--pending strong {
  color: var(--mbz-brand);
}

.submit-confirm__bar {
  height: 7px;
  margin-top: 12px;
  border-radius: 999px;
  background: var(--mbz-brand-soft);
  overflow: hidden;
}

.submit-confirm__bar span {
  display: block;
  height: 100%;
  border-radius: inherit;
  background: var(--mbz-brand);
  transition: width 0.2s ease;
}

.submit-confirm__note {
  margin: 12px 0 0;
  color: var(--mbz-ink);
  font-size: 13.5px;
  line-height: 1.7;
}

.submit-confirm__pending {
  margin-top: 14px;
  padding-top: 12px;
  border-top: 1px dashed var(--mbz-line);
}

.submit-confirm__pending-label {
  display: block;
  margin-bottom: 8px;
  color: var(--mbz-muted);
  font-size: 12px;
}

.submit-confirm__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 7px;
  max-height: 104px;
  overflow-y: auto;
}

.submit-confirm__chips button {
  height: 30px;
  padding: 0 11px;
  border: 1px solid #ffd2b8;
  border-radius: 999px;
  background: var(--mbz-brand-soft);
  color: var(--mbz-brand-dark);
  font-size: 12px;
  font-weight: 650;
  cursor: pointer;
  transition:
    background 0.15s ease,
    transform 0.15s ease;
}

.submit-confirm__chips button:hover {
  background: #ffe2d0;
  transform: translateY(-1px);
}

.submit-confirm__chips button:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--mbz-brand) 38%, transparent);
  outline-offset: 2px;
}

@media (max-width: 480px) {
  .submit-confirm__stats {
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 900px) {
  .sheet__layout { grid-template-columns: minmax(0, 1fr) 235px; gap: 14px; }
  .navigator-card { padding: 14px; }
  .navigator-card__grid { grid-template-columns: repeat(4, minmax(0, 1fr)); }
}

@media (max-width: 680px) {
  .sheet { padding: 20px 14px 48px; }
  .sheet__head { align-items: center; }
  .sheet__title { font-size: 24px; }
  .sheet__sub { font-size: 13px; }
  .sheet__layout { display: flex; flex-direction: column; gap: 14px; }
  .sheet__main { width: 100%; }
  .sheet__navigator { position: static; order: -1; width: 100%; }
  .navigator-card { padding: 14px; }
  .navigator-card__grid { grid-template-columns: repeat(7, minmax(0, 1fr)); }
  .section__head, .question { padding-left: 16px; padding-right: 16px; }
  .section__head { padding-top: 14px; padding-bottom: 14px; }
  .sheet__actions { bottom: 8px; align-items: stretch; flex-direction: column; gap: 10px; padding: 12px; }
  .sheet__action-buttons { width: 100%; }
  .sheet__submit, .sheet__draft { flex: 1; width: 100%; min-width: 0; }
  .sheet__tip { text-align: center; }
  .result__score { flex-wrap: wrap; }
  .question__textarea { min-height: 130px; }
  .option { grid-template-columns: 18px 24px minmax(0, 1fr); padding: 11px; }
}

@media (prefers-reduced-motion: reduce) {
  *, *::before, *::after { scroll-behavior: auto !important; transition-duration: .01ms !important; }
}
</style>
