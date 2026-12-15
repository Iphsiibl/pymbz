<script setup>
import { duration } from '@/utils/courses'
import LearnIcon from './LearnIcon.vue'

defineProps({
  lesson: { type: Object, default: null },
  course: { type: Object, default: null },
  hasContent: { type: Boolean, default: false },
})
</script>

<template>
  <div class="overview">
    <div class="overview-head">
      <div>
        <h3 class="aux-title"><LearnIcon name="book" :size="18" />本节概览</h3>
        <p class="aux-sub">本页只展示课程与课时的真实公开内容。</p>
      </div>
      <span v-if="lesson" class="overview-chip">
        <LearnIcon name="clock" :size="14" />{{ duration(lesson.durationSeconds) || '时长未标' }}
      </span>
    </div>

    <template v-if="lesson">
      <p v-if="lesson.summary" class="overview-text">{{ lesson.summary }}</p>
      <div v-else class="learn-empty learn-empty--compact">
        本课时暂无文字简介，可以直接观看视频，或在 AI 助教中向课件知识库提问。
      </div>

      <ul class="overview-notes">
        <li><span class="overview-dot" aria-hidden="true"></span>观看进度会自动保存；换设备登录后也能从上次位置继续。</li>
        <li><span class="overview-dot" aria-hidden="true"></span>视频观看达到 80% 的课时，才会进入章节考试的出题范围。</li>
        <li v-if="hasContent"><span class="overview-dot" aria-hidden="true"></span>本课时配套课件内容，可在「AI 助教」中结合课件提问并查看依据。</li>
      </ul>

      <div v-if="course?.description" class="overview-course">
        <h4>课程简介</h4>
        <p>{{ course.description }}</p>
      </div>
    </template>

    <div v-else class="learn-empty learn-empty--compact">当前课程暂无可用课时。</div>
  </div>
</template>
