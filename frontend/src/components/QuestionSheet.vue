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
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'

import { gradePractice } from '@/api/practice'

const props = defineProps({
  /** 面板标题：练习答题 / 章节考试 */
  title: { type: String, default: '练习答题' },
  /** 副标题：课程名 */
  subtitle: { type: String, default: '' },
  practiceId: { type: String, required: true },
  questions: { type: Array, default: () => [] },
  submitLabel: { type: String, default: '提交' },
})

const emit = defineEmits(['submitted', 'back'])

/** 题型分节：顺序与上游一致；没有题的节不渲染。 */
const SECTIONS = [
  { type: 'indefinite', title: '一、不定项选择题', hint: '多选', kind: 'choice' },
  { type: 'essay', title: '二、论述题', hint: '简答 / 论述', kind: 'text' },
  { type: 'code', title: '三、代码填空题', hint: '补全代码', kind: 'code' },
  { type: 'scenario', title: '四、场景分析题', hint: '根据场景设计方案', kind: 'text' },
]

/** questionId → 作答内容 */
const answers = ref({})
const result = ref(null)
const submitting = ref(false)

const sections = computed(() =>
  SECTIONS.map((section) => ({
    ...section,
    items: props.questions.filter((item) => item.type === section.type),
  })).filter((section) => section.items.length > 0),
)

const answeredCount = computed(() => {
  let count = 0
  for (const question of props.questions) {
    const value = answers.value[question.questionId]
    if (value === undefined || value === null) continue
    if (Array.isArray(value)) {
      if (value.length > 0) count += 1
    } else if (String(value).trim()) {
      count += 1
    }
  }
  return count
})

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

async function submit() {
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
      <p class="sheet__hint">
        共 {{ questions.length }} 题，已作答 {{ answeredCount }} 题
      </p>

      <section v-for="section in sections" :key="section.type" class="section">
        <header class="section__head">
          <h3 class="section__title">{{ section.title }}</h3>
          <span class="section__meta">
            共 {{ section.items.length }} 题 · {{ section.hint }}
          </span>
        </header>

        <article
          v-for="(question, index) in section.items"
          :key="question.questionId"
          class="question"
        >
          <p class="question__stem">
            <span class="question__index">{{ index + 1 }}.</span>
            {{ question.stem }}
          </p>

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
            placeholder="写下你的答案"
            @input="setText(question, $event.target.value)"
          />
        </article>
      </section>

      <div class="sheet__actions">
        <button
          class="sheet__submit"
          type="button"
          :disabled="submitting || !questions.length"
          @click="submit"
        >
          {{ submitting ? '判分中…' : submitLabel }}
        </button>
        <p v-if="answeredCount < questions.length" class="sheet__tip">
          还有 {{ questions.length - answeredCount }} 题未作答，未作答的题按错误计分
        </p>
      </div>
    </template>
  </div>
</template>

<style scoped>
.sheet {
  max-width: 900px;
  margin: 0 auto;
  padding: 28px 24px 72px;
}

.sheet__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  margin-bottom: 18px;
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
  border: 1px solid var(--mbz-brand);
  background: var(--mbz-surface);
  color: var(--mbz-brand);
  height: 40px;
  padding: 0 22px;
  border-radius: 999px;
  font-size: 14px;
  cursor: pointer;
  white-space: nowrap;
}

.sheet__back:hover {
  background: var(--mbz-brand-soft);
}

.sheet__hint {
  margin: 0 0 18px;
  font-size: 14px;
  color: var(--mbz-muted);
}

.section {
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  margin-bottom: 22px;
  overflow: hidden;
}

.section__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 16px;
  padding: 18px 24px;
  border-bottom: 1px solid var(--mbz-line);
}

.section__title {
  margin: 0;
  font-size: 19px;
  font-weight: 700;
  color: var(--mbz-brand);
}

.section__meta {
  font-size: 13px;
  color: var(--mbz-muted);
  white-space: nowrap;
}

.question {
  padding: 18px 24px;
  border-bottom: 1px dashed var(--mbz-line);
}

.question:last-child {
  border-bottom: none;
}

.question__stem {
  margin: 0 0 12px;
  font-size: 15px;
  line-height: 1.7;
  color: var(--mbz-ink);
}

.question__index {
  color: var(--mbz-brand);
  font-weight: 700;
  margin-right: 4px;
}

.question__scenario {
  margin: 0 0 12px;
  padding: 12px 16px;
  border-radius: var(--mbz-radius-sm);
  background: var(--mbz-brand-soft);
  font-size: 14px;
  line-height: 1.7;
  color: var(--mbz-ink);
}

.question__options {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.option {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  font-size: 14px;
  line-height: 1.6;
  color: var(--mbz-ink);
  cursor: pointer;
}

.option__label {
  font-weight: 700;
  color: var(--mbz-brand);
}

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

.question__blanks {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}

.blank {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 200px;
  flex: 1;
}

.blank__label {
  font-size: 13px;
  color: var(--mbz-muted);
}

.blank__input {
  height: 40px;
  padding: 0 14px;
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-sm);
  font-size: 14px;
  color: var(--mbz-ink);
  background: var(--mbz-surface);
}

.blank__input:focus {
  outline: none;
  border-color: var(--mbz-brand);
}

.question__textarea {
  width: 100%;
  padding: 12px 14px;
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-sm);
  font-size: 14px;
  line-height: 1.7;
  color: var(--mbz-ink);
  resize: vertical;
  font-family: inherit;
}

.question__textarea:focus {
  outline: none;
  border-color: var(--mbz-brand);
}

.sheet__actions {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
}

.sheet__submit {
  min-width: 220px;
  height: 52px;
  border: none;
  border-radius: 999px;
  background: var(--mbz-brand);
  color: #fff;
  font-size: 17px;
  font-weight: 700;
  cursor: pointer;
}

.sheet__submit:disabled {
  background: var(--mbz-brand-soft);
  color: var(--mbz-muted);
  cursor: not-allowed;
}

.sheet__tip {
  margin: 0;
  font-size: 13px;
  color: var(--mbz-muted);
}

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

@media (max-width: 640px) {
  .sheet {
    padding: 20px 14px 56px;
  }

  .sheet__title {
    font-size: 24px;
  }

  .section__head,
  .question {
    padding-left: 16px;
    padding-right: 16px;
  }

  .section__head {
    flex-direction: column;
    gap: 4px;
  }
}
</style>
