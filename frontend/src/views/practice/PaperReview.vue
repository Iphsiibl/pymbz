<script setup>
import { computed } from 'vue'
import { fetchPracticeDetail } from '@/api/practice'
import RequestState from '@/components/RequestState.vue'
import { useRequest } from '@/composables/useRequest'
import { retryLabel } from '@/utils/practiceSession'
import {
  answerText,
  exportPaperMarkdown,
  exportQuestionsMarkdown,
  isSubmittedPaper,
  submittedTime,
  typeNames,
} from './review.js'

const props = defineProps({ record: { type: Object, required: true } })
const emit = defineEmits(['retry'])
const { data: paper, loading, error, retry } = useRequest(
  () => props.record.practiceId,
  fetchPracticeDetail,
)
const canReview = computed(() => isSubmittedPaper(paper.value, props.record))
const rows = computed(() => {
  if (!canReview.value) return []
  return (paper.value.questions || []).map((question) => ({
    question,
    mine: answerText(question, question.myAnswer),
    reference: answerText(question, question.referenceAnswer),
  }))
})
</script>

<template>
  <RequestState v-if="loading || error" :loading="loading" :error="error" @retry="retry" />
  <RequestState v-else-if="!canReview" empty="这份试卷暂时无法回顾，请返回记录列表。" />
  <section v-else class="review" aria-label="试卷详情">
    <header class="summary">
      <div class="line spread">
        <h3>{{ paper.courseTitle || record.courseTitle || '未命名课程' }}</h3>
        <div class="export-actions" aria-label="历史试卷操作">
          <button
            type="button"
            class="action secondary"
            @click="emit('retry')"
          >
            {{ retryLabel(paper.sessionType || record.sessionType) }}
          </button>
          <button
            type="button"
            class="action secondary"
            aria-label="导出不含答案的试题 Markdown"
            @click="exportQuestionsMarkdown(paper, record)"
          >
            导出试题
          </button>
          <button
            type="button"
            class="action secondary"
            aria-label="导出包含作答与解析的完整试卷 Markdown"
            @click="exportPaperMarkdown(paper, record)"
          >
            导出完整试卷
          </button>
        </div>
      </div>
      <div>
        <span v-if="paper.practiceId.startsWith('demo_an_')">演示记录 · </span>
        提交于 {{ submittedTime(paper.submittedAt) }}
      </div>
      <div class="line">
        <strong>{{ paper.totalScore ?? '—' }} / {{ paper.fullScore ?? '—' }} 分</strong>
        <span>共 {{ rows.length }} 题 · 答对 {{ paper.correctCount ?? '—' }} 题</span>
      </div>
    </header>
    <RequestState v-if="!rows.length" empty="这份记录暂无可查看的题目。" />
    <article v-for="({ question, mine, reference }, index) in rows" :key="question.questionId" class="question">
      <header class="line">
        <strong>第 {{ index + 1 }} 题 · {{ typeNames[question.type] }}</strong>
        <span v-if="question.isCorrect == null" class="pending">{{ mine ? '待批改' : '未作答' }}</span>
        <span v-else :class="question.isCorrect ? 'correct' : 'incorrect'">
          {{ question.isCorrect ? '正确' : '错误' }}
        </span>
        <span v-if="question.score != null && question.isCorrect != null">{{ question.score }} 分</span>
      </header>
      <p v-if="question.scenario" class="scenario">{{ question.scenario }}</p>
      <p class="stem">{{ question.stem }}</p>
      <pre v-if="question.code"><code>{{ question.code }}</code></pre>
      <ul v-if="question.options?.length">
        <li v-for="option in question.options" :key="option.label">
          <strong>{{ option.label }}</strong><span>{{ option.text }}</span>
        </li>
      </ul>
      <dl>
        <dt>我的作答</dt>
        <dd>{{ mine || '未作答' }}</dd>
        <template v-if="reference">
          <dt>参考答案</dt>
          <dd>{{ reference }}</dd>
        </template>
        <template v-if="question.feedback && question.feedback !== question.explanation">
          <dt>批改反馈</dt>
          <dd>{{ question.feedback }}</dd>
        </template>
        <template v-if="question.explanation">
          <dt>解析</dt>
          <dd>{{ question.explanation }}</dd>
        </template>
      </dl>
    </article>
  </section>
</template>

<style scoped>
.review {
  color: var(--mbz-ink);
  font-size: 14px;
  line-height: 1.7;
  overflow-wrap: anywhere;
}
.summary, .question {
  border-radius: var(--mbz-radius-md);
  padding: clamp(14px, 3vw, 20px);
  margin-bottom: 16px;
}
.summary { background: var(--mbz-brand-soft); color: var(--mbz-muted); }
.summary h3 { margin: 0; color: var(--mbz-ink); font-size: 18px; }
.export-actions {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}
.export-actions .action { white-space: nowrap; }

.summary .line { margin-top: 10px; }
.summary .spread { align-items: center; margin-top: 0; }
.summary strong { color: var(--mbz-brand-dark); font-size: 18px; }
.question { border: 1px solid var(--mbz-line); }
.question header { font-size: 13px; gap: 8px; }
.question header strong { margin-right: auto; }
.correct { color: #087453; }
.incorrect { color: #b12b10; }
.pending, dt, .scenario { color: var(--mbz-muted); }
.stem { font-size: 15px; font-weight: 600; }
p, dd, li span { white-space: pre-wrap; }
pre {
  overflow-x: auto;
  padding: 14px;
  background: #182238;
  color: #f8fafc;
  border-radius: var(--mbz-radius-sm);
  font-size: 13px;
}
ul { padding: 0; list-style: none; }
li { display: flex; gap: 12px; margin-block: 6px; }
dl {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr);
  gap: 8px 14px;
  border-top: 1px solid var(--mbz-line);
  padding-top: 14px;
  margin: 0;
}
dd { margin: 0; }
</style>
