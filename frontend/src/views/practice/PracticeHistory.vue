<script setup>
import { computed, nextTick, onBeforeUnmount, ref, watch } from 'vue'
import { fetchHistory } from '@/api/practice'
import Icon from '@/components/Icon.vue'
import RequestState from '@/components/RequestState.vue'
import { useRequest } from '@/composables/useRequest'
import { recordState } from '@/utils/practiceSession'
import PaperReview from './PaperReview.vue'
import { submittedTime } from './review.js'

const props = defineProps({
  studentId: { type: String, required: true },
  sessionType: { type: String, required: true },
})
const visible = defineModel({ type: Boolean, required: true })
const emit = defineEmits(['resume', 'retry'])
const label = computed(() => props.sessionType === 'chapter_exam' ? '考试' : '练习')
const selected = ref(null)
const backButton = ref(null)
let previousCard = null

const query = computed(() => visible.value && props.studentId
  ? { studentId: props.studentId, sessionType: props.sessionType }
  : null)
const { data: records, loading, error, retry } = useRequest(query, async (params) => {
  selected.value = null
  previousCard = null
  if (!params) return []
  const data = await fetchHistory(params.studentId, params.sessionType)
  return data.sessions
})

const RECORD_BADGES = {
  draft: '草稿',
  generating: '出题中',
  ready: '待作答',
  failed: '出题失败',
}

function badgeText(record) {
  return RECORD_BADGES[recordState(record)] || ''
}

/** 列表里存在出题中记录时静默轮询刷新，直到出题完成或失败（决策 D-26）。 */
let refreshTimer = null
let refreshing = false
const hasGenerating = computed(
  () => (records.value || []).some((record) => recordState(record) === 'generating'),
)
function stopRefresh() {
  if (refreshTimer) {
    clearInterval(refreshTimer)
    refreshTimer = null
  }
}
function startRefresh() {
  stopRefresh()
  refreshTimer = setInterval(async () => {
    if (refreshing || !visible.value || !props.studentId) return
    refreshing = true
    try {
      const data = await fetchHistory(props.studentId, props.sessionType)
      if (visible.value && data?.sessions) records.value = data.sessions
    } catch {
      // 静默刷新失败保留当前列表，下次继续尝试。
    } finally {
      refreshing = false
    }
  }, 2500)
}
watch(
  () => [visible.value, hasGenerating.value],
  ([open, generating]) => {
    if (open && generating) startRefresh()
    else stopRefresh()
  },
)
onBeforeUnmount(stopRefresh)

async function openRecord(record, event) {
  previousCard = event.currentTarget
  selected.value = record
  await nextTick()
  backButton.value?.focus()
}

async function backToList() {
  selected.value = null
  await nextTick()
  previousCard?.focus({ preventScroll: true })
}

function openRecordOrResume(record, event) {
  // 出题中 / 待作答 / 草稿 / 出题失败：交给页面接回等待、进入答题或提示失败原因。
  if (recordState(record) !== 'submitted') {
    emit('resume', record)
    return
  }
  openRecord(record, event)
}
</script>

<template>
  <el-drawer
    v-model="visible"
    header-class="practice-history-head"
    :title="label + (selected ? '回顾' : '记录')"
    :size="selected ? 'min(720px, 100%)' : 'min(420px, 100%)'"
    destroy-on-close
  >
    <template #header="{ titleId }">
      <div class="line">
        <button v-if="selected" ref="backButton" type="button" class="text-link" @click="backToList">
          <Icon name="back" :size="16" />返回记录
        </button>
        <h2 :id="titleId">{{ label }}{{ selected ? '回顾' : '记录' }}</h2>
      </div>
    </template>

    <div v-show="!selected" class="record-list">
      <RequestState v-if="loading || error" :loading="loading" :error="error" @retry="retry" />
      <el-empty
        v-else-if="!records?.length"
        :description="`还没有${label}记录，去开始一次${label}吧`"
      />
      <template v-else>
        <p class="intro">已提交记录可查看原题、作答与解析；未完成的可以继续作答</p>
        <button
          v-for="record in records"
          :key="record.practiceId"
          type="button"
          class="record"
          @click="openRecordOrResume(record, $event)"
        >
          <strong>
            {{ record.courseTitle || '未命名课程' }}
            <small v-if="record.practiceId.startsWith('demo_an_')">演示</small>
            <small v-if="badgeText(record)" :class="`record__${recordState(record)}`">{{ badgeText(record) }}</small>
          </strong>
          <template v-if="recordState(record) === 'generating'">
            <span>{{ sessionType === 'chapter_exam' ? '章节考试' : '自主练习' }} · 题目生成中</span>
            <span>可以离开页面，完成后会出现在这里 · 点击回到等待</span>
          </template>
          <template v-else-if="recordState(record) === 'failed'">
            <span>{{ sessionType === 'chapter_exam' ? '章节考试' : '自主练习' }} · 出题失败</span>
            <span>{{ record.generationError || '请稍后重新出题' }} · 不占用次数</span>
          </template>
          <template v-else-if="recordState(record) === 'ready'">
            <span>{{ sessionType === 'chapter_exam' ? '章节考试' : '自主练习' }} · 题目已生成</span>
            <span>共 {{ record.questionCount ?? 0 }} 题 · 点击开始作答</span>
          </template>
          <template v-else-if="recordState(record) === 'draft'">
            <span>自主练习 · 已暂存于 {{ submittedTime(record.draftSavedAt) }}</span>
            <span>共 {{ record.questionCount ?? 0 }} 题 · 点击继续答题</span>
          </template>
          <template v-else>
            <span>{{ sessionType === 'chapter_exam' ? '章节考试' : '自主练习' }} · {{ submittedTime(record.submittedAt) }}</span>
            <span>{{ record.totalScore ?? '—' }} / {{ record.fullScore ?? '—' }} 分 · 答对 {{ record.correctCount ?? '—' }} 题</span>
          </template>
          <Icon name="next" />
        </button>
      </template>
    </div>
    <PaperReview
      v-if="selected"
      :key="selected.practiceId"
      :record="selected"
      @retry="emit('retry', selected)"
    />
  </el-drawer>
</template>

<style scoped>
:global(.practice-history-head) {
  margin-bottom: 0;
}
h2 {
  margin: 0;
  font-size: 18px;
  color: var(--mbz-ink);
}
.record-list {
  height: 100%;
  overflow-y: auto;
  padding: 5px;
  color: var(--mbz-muted);
  font-size: 13px;
}
.intro { margin: 0 0 18px; }
.record {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  column-gap: 8px;
  align-items: center;
  width: 100%;
  text-align: left;
  padding: 14px 16px;
  margin-bottom: 12px;
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-md);
  transition: background-color .16s, border-color .16s;
}
.record strong {
  margin-bottom: 6px;
  color: var(--mbz-ink);
  font-size: 15px;
  overflow-wrap: anywhere;
}
.record small {
  display: inline-block;
  padding: 1px 6px;
  color: var(--mbz-brand-dark);
  background: var(--mbz-brand-soft);
  border-radius: 5px;
  font-size: 12px;
}
.record small.record__draft {
  margin-left: 6px;
  color: #8a5a00;
  background: #fff7e8;
}
.record small.record__generating {
  margin-left: 6px;
  color: #0b5cad;
  background: #eef5ff;
}
.record small.record__ready {
  margin-left: 6px;
  color: #166534;
  background: #ebf9ef;
}
.record small.record__failed {
  margin-left: 6px;
  color: #b42318;
  background: #fef0ef;
}
.record span {
  overflow-wrap: anywhere;
}
.record svg {
  grid-column: 2;
  grid-row: 1 / 4;
  color: var(--mbz-brand-dark);
}
.record:hover, .record:focus-visible {
  background: var(--mbz-brand-soft);
  border-color: var(--mbz-brand);
}
</style>
