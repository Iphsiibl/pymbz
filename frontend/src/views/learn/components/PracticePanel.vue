<script setup>
import { computed } from 'vue'
import LearnIcon from './LearnIcon.vue'

const props = defineProps({
  courseId: { type: [String, Number], default: '' },
  chapterTitle: { type: String, default: '' },
  chapterVideos: { type: Array, default: () => [] },
  courseReadyCount: { type: Number, default: 0 },
  courseTotalCount: { type: Number, default: 0 },
})

const chapterReadyCount = computed(
  () => props.chapterVideos.filter((video) => video.examReady).length,
)
const practiceTarget = computed(() => ({
  path: '/practice',
  query: {
    courseId: String(props.courseId || ''),
    videoIds: props.chapterVideos.map((video) => video.videoId).filter(Boolean).join(','),
  },
}))
const examTarget = computed(() => ({ path: '/exam', query: { courseId: String(props.courseId || '') } }))

const chapterPercent = computed(() =>
  props.chapterVideos.length
    ? Math.round((chapterReadyCount.value / props.chapterVideos.length) * 100)
    : 0,
)
</script>

<template>
  <div class="practice">
    <div class="practice-grid">
      <section class="practice-card">
        <div class="practice-card__head">
          <span class="practice-icon" aria-hidden="true"><LearnIcon name="code" :size="18" /></span>
          <h3>自主练习</h3>
        </div>
        <p>按章节选择范围生成练习，提交后获得判分与解析，巩固刚学的内容。</p>
        <RouterLink :to="practiceTarget" class="lp-btn lp-btn--secondary">
          去自主练习<LearnIcon name="arrow" :size="16" />
        </RouterLink>
      </section>

      <section class="practice-card">
        <div class="practice-card__head">
          <span class="practice-icon practice-icon--warm" aria-hidden="true"><LearnIcon name="exam" :size="18" /></span>
          <h3>章节考试</h3>
        </div>
        <p>只有观看进度达到 80% 的视频才会进入章节考试的出题范围。</p>

        <div class="practice-ready">
          <div class="practice-ready__row">
            <span>当前章节达标</span>
            <strong>{{ chapterReadyCount }} / {{ chapterVideos.length }} 节</strong>
          </div>
          <div
            class="practice-ready__bar"
            role="progressbar"
            :aria-valuenow="chapterPercent"
            aria-valuemin="0"
            aria-valuemax="100"
            :aria-label="`当前章节考试观看达标 ${chapterPercent}%`"
          >
            <span :style="{ width: chapterPercent + '%' }"></span>
          </div>
        </div>

        <ul v-if="chapterVideos.length" class="practice-videos">
          <li v-for="video in chapterVideos" :key="video.videoId">
            <span class="practice-video-title">{{ video.title }}</span>
            <span class="practice-video-state" :class="{ 'is-ready': video.examReady }">
              {{ video.examReady ? '已达标' : `${video.watchedPercent || 0}%` }}
            </span>
          </li>
        </ul>

        <RouterLink :to="examTarget" class="lp-btn lp-btn--primary">
          去章节考试<LearnIcon name="arrow" :size="16" />
        </RouterLink>
      </section>
    </div>

    <p class="practice-note">
      <LearnIcon name="info" :size="14" />
      <span>
        全课程已有 {{ courseReadyCount }} / {{ courseTotalCount }} 节课时达到考试观看要求（≥ 80%）；考试与统计规则以考试页为准。
      </span>
    </p>
  </div>
</template>
