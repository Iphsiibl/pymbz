<script setup>
/**
 * 观看门槛提醒卡（2026-12-14 组长决定：视频没看到 80% 不给出题和考试）。
 *
 * 用在自主练习页与章节考试页：
 * - 列出**还没看完**的视频（观看 < 80%），逐个给出观看进度；
 * - 每条都有「去观看」按钮，直达学习页并定位到那一课时（`?v=videoId`）；
 * - 多个视频没看完时给汇总提醒 + 「查看全部」展开，不用一长串列表糊住页面。
 *
 * 公共层组件（组长维护）：两个页面共用一套口径与视觉。
 */
import { computed, ref } from 'vue'

import Icon from './Icon.vue'
import { duration as formatDuration } from '@/utils/courses'

const props = defineProps({
  /** 未看完的视频：{ videoId, title, watchedPercent, durationSeconds, chapterTitle } */
  videos: { type: Array, default: () => [] },
  /** 课程 id（拼「去观看」跳转链接） */
  courseId: { type: String, default: '' },
  /** 观看门槛（百分比），与后端 `EXAM_WATCH_THRESHOLD` 一致 */
  threshold: { type: Number, default: 80 },
  /** 卡片标题；留空则按数量自动生成 */
  title: { type: String, default: '' },
  /** 副标题说明 */
  hint: { type: String, default: '' },
  /** 列表最多直接展示几条，其余折叠 */
  collapseAfter: { type: Number, default: 3 },
})

const expanded = ref(false)
const visible = computed(() =>
  expanded.value ? props.videos : props.videos.slice(0, props.collapseAfter),
)
const hiddenCount = computed(() => Math.max(0, props.videos.length - props.collapseAfter))
const heading = computed(() => {
  if (props.title) return props.title
  const n = props.videos.length
  if (n === 1) return '还有 1 个视频没看完'
  return `还有 ${n} 个视频没看完`
})
const subHint = computed(() => props.hint || `视频观看到 ${props.threshold}% 才能出题和考试`)
const firstVideo = computed(() => props.videos[0] || null)

function watchLink(videoId) {
  return { path: `/course/${props.courseId}/learn`, query: { v: videoId } }
}
function percentOf(video) {
  const value = Number(video?.watchedPercent || 0)
  return Math.max(0, Math.min(100, value))
}
</script>

<template>
  <section v-if="videos.length" class="gate">
    <header class="gate__head">
      <span class="gate__badge" aria-hidden="true"><Icon name="clock" :size="18" /></span>
      <div class="gate__headings">
        <h3 class="gate__title">{{ heading }}</h3>
        <p class="gate__hint">{{ subHint }}</p>
      </div>
    </header>

    <ul class="gate__list">
      <li v-for="video in visible" :key="video.videoId" class="gate__row">
        <div class="gate__info">
          <p class="gate__name" :title="video.title">{{ video.title }}</p>
          <p class="gate__meta">
            <span v-if="video.chapterTitle">{{ video.chapterTitle }} · </span>
            <span v-if="video.durationSeconds">{{ formatDuration(video.durationSeconds) }}</span>
            <span v-else>视频</span>
          </p>
          <div
            class="gate__bar"
            role="progressbar"
            :aria-valuenow="percentOf(video)"
            aria-valuemin="0"
            aria-valuemax="100"
          >
            <i :style="{ width: percentOf(video) + '%' }" />
          </div>
        </div>
        <div class="gate__side">
          <span class="gate__pct">{{ percentOf(video) }}%</span>
          <RouterLink class="gate__cta" :to="watchLink(video.videoId)">
            <Icon name="arrow" :size="15" />去观看
          </RouterLink>
        </div>
      </li>
    </ul>

    <footer class="gate__foot">
      <button v-if="hiddenCount > 0" class="gate__toggle" type="button" @click="expanded = !expanded">
        {{ expanded ? '收起' : `查看全部 ${videos.length} 个未看完视频` }}
      </button>
      <RouterLink v-if="firstVideo" class="gate__primary" :to="watchLink(firstVideo.videoId)">
        <Icon name="arrow" :size="16" />
        {{ videos.length > 1 ? '去补看第一个' : '去观看' }}
      </RouterLink>
    </footer>
  </section>
</template>

<style scoped>
.gate {
  border-radius: var(--mbz-radius-lg);
  padding: 18px 20px 16px;
  background: linear-gradient(140deg, #fff9ee 0%, #fff2e3 100%);
  border: 1px solid #f3ddbf;
  box-shadow: var(--mbz-shadow-sm);
}
.gate__head {
  display: flex;
  align-items: flex-start;
  gap: 12px;
}
.gate__badge {
  flex: none;
  display: grid;
  place-items: center;
  width: 34px;
  height: 34px;
  border-radius: 50%;
  color: #8a5a00;
  background: #ffe9c6;
}
.gate__headings {
  min-width: 0;
}
.gate__title {
  margin: 0;
  font-size: 16px;
  font-weight: 800;
  color: #7d5200;
  letter-spacing: 0.2px;
}
.gate__hint {
  margin: 4px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: #a4741c;
}
.gate__list {
  list-style: none;
  margin: 14px 0 0;
  padding: 0;
  display: grid;
  gap: 10px;
}
.gate__row {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  gap: 8px 16px;
  align-items: center;
  padding: 12px 14px;
  border-radius: var(--mbz-radius-md);
  background: #fff;
  border: 1px solid var(--mbz-line);
}
.gate__info {
  min-width: 0;
}
.gate__name {
  margin: 0;
  font-size: 14px;
  font-weight: 650;
  color: var(--mbz-ink);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.gate__meta {
  margin: 2px 0 8px;
  font-size: 12.5px;
  color: var(--mbz-muted);
}
.gate__bar {
  height: 6px;
  border-radius: 999px;
  background: #f3e6d3;
  overflow: hidden;
}
.gate__bar i {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: linear-gradient(90deg, var(--mbz-sand), var(--mbz-brand));
  transition: width 0.3s ease;
}
.gate__side {
  display: flex;
  align-items: center;
  gap: 12px;
}
.gate__pct {
  font-size: 13px;
  font-weight: 800;
  font-variant-numeric: tabular-nums;
  color: #8a5a00;
  min-width: 38px;
  text-align: right;
}
.gate__cta {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 7px 14px;
  border-radius: 999px;
  font-size: 13px;
  font-weight: 700;
  color: #fff;
  background: var(--mbz-brand);
  text-decoration: none;
  white-space: nowrap;
}
.gate__cta:hover {
  background: var(--mbz-brand-dark);
}
.gate__foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  margin-top: 12px;
}
.gate__toggle {
  border: 0;
  background: none;
  padding: 4px 0;
  font-size: 13px;
  font-weight: 600;
  color: #a4741c;
  cursor: pointer;
}
.gate__toggle:hover {
  color: var(--mbz-brand-dark);
}
.gate__primary {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  padding: 9px 18px;
  border-radius: 999px;
  font-size: 13.5px;
  font-weight: 700;
  color: #fff;
  background: var(--mbz-action);
  text-decoration: none;
  box-shadow: 0 6px 16px #ce430933;
}
.gate__primary:hover {
  filter: brightness(1.06);
}
@media (max-width: 640px) {
  .gate__row {
    grid-template-columns: minmax(0, 1fr);
  }
  .gate__side {
    justify-content: space-between;
  }
}
</style>
