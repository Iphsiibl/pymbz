<script setup>
import { computed } from 'vue'
import { clamp01, formatPercent, formatScore, isFiniteNumber } from '../model.js'
import AnIcon from './AnIcon.vue'

const props = defineProps({
  completedVideos: Number,
  totalVideos: Number,
  accuracy: Number,
  practiceAccuracy: Number,
  examAccuracy: Number,
  subjectiveAvgScore: Number,
  courseCount: Number,
})

const cards = computed(() => [
  {
    label: '视频完成率', icon: 'video', tone: 'orange',
    value: props.totalVideos ? formatPercent(clamp01(props.completedVideos / props.totalVideos), 1) : '—',
    note: props.totalVideos ? `已完成 ${props.completedVideos} / ${props.totalVideos} 个视频` : '暂无视频记录',
  },
  {
    label: '综合正确率', icon: 'target', tone: 'blue',
    value: formatPercent(props.accuracy, 1),
    note: [
      isFiniteNumber(props.practiceAccuracy) && '练习 ' + formatPercent(props.practiceAccuracy, 1),
      isFiniteNumber(props.examAccuracy) && '考试 ' + formatPercent(props.examAccuracy, 1),
    ].filter(Boolean).join(' · ') || (isFiniteNumber(props.accuracy) ? '' : '暂无答题记录'),
  },
  {
    label: '主观题均分', icon: 'score', tone: 'purple',
    value: formatScore(props.subjectiveAvgScore, 1),
    unit: isFiniteNumber(props.subjectiveAvgScore) ? '分' : '',
    note: isFiniteNumber(props.subjectiveAvgScore) ? '满分 100 分' : '暂无评分',
  },
  {
    label: '学习课程', icon: 'book', tone: 'green',
    value: props.courseCount, unit: '门', link: '/my-courses', note: '我的课程',
  },
])
</script>

<template>
  <section aria-label="累计学习概览" class="kpi-grid">
    <article v-for="card in cards" :key="card.icon" class="metric">
      <span class="metric-icon" :class="card.tone"><AnIcon :name="card.icon" :size="21" /></span>
      <h2>{{ card.label }}</h2>
      <strong>{{ card.value }}<small v-if="card.unit">{{ card.unit }}</small></strong>
      <RouterLink v-if="card.link" :to="card.link">{{ card.note }} <AnIcon name="arrow" :size="14" /></RouterLink>
      <span v-else class="caption">{{ card.note }}</span>
    </article>
  </section>
</template>

<style scoped>
.kpi-grid { display: grid; grid-template-columns: repeat(4, minmax(0,1fr)); gap: 18px; }
.metric {
  position: relative;
  padding: 19px 22px;
  background: white;
  border: 1px solid var(--an-line);
  border-radius: var(--an-radius-card);
  box-shadow: var(--an-shadow);
  color: var(--an-muted);
}
.metric-icon {
  position: absolute;
  right: 19px;
  top: 18px;
  width: 38px;
  height: 38px;
  border-radius: 13px;
  display: grid;
  place-items: center;
}
.orange { background: #ffefe4; color: #d34b06; }
.blue { background: #edf4ff; color: #3269d9; }
.purple { background: #f4efff; color: #7c50ce; }
.green { background: #e3f8f4; color: #07826d; }
.metric h2 { font-size: 15px; font-weight: 550; }
strong { display: block; margin: 7px 0 4px; color: var(--an-ink); font-size: 31px; letter-spacing: -.03em; line-height: 1.25; }
small { margin-left: 5px; font-size: 15px; font-weight: 500; }
.caption, a { font-size: 13px; }
a { display: inline-flex; align-items: center; gap: 6px; color: var(--an-brand-deep); }
a:hover { text-decoration: underline; }
@media (max-width: 960px) { .kpi-grid { grid-template-columns: repeat(2,minmax(0,1fr)); gap: 12px; } }
@media (max-width: 1080px) {
  .metric { padding: 16px; }
  .metric-icon { width: 30px; height: 30px; right: 12px; top: 12px; border-radius: 10px; }
}
@media (max-width: 560px) {
  .kpi-grid { gap: 10px; }
  .metric { padding: 13px 11px; }
  .metric h2 { font-size: 14px; }
  strong { font-size: 25px; }
  .caption, a { font-size: 12px; }
  .metric-icon { width: 24px; height: 24px; right: 10px; }
  .metric-icon svg { width: 16px; }
}
</style>
