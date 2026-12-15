<script setup>
import { duration } from '@/utils/courses'
import LearnIcon from './LearnIcon.vue'

defineProps({
  lesson: { type: Object, default: null },
})
</script>

<template>
  <div class="overview">
    <div class="overview-head">
      <h3 class="aux-title"><LearnIcon name="book" :size="18" />本节概览</h3>
      <span v-if="lesson" class="overview-chip">
        <LearnIcon name="clock" :size="14" />{{ duration(lesson.durationSeconds) || '时长未标' }}
      </span>
    </div>

    <template v-if="lesson">
      <p v-if="lesson.summary" class="overview-text">{{ lesson.summary }}</p>
      <div v-else class="learn-empty learn-empty--compact">
        本课时暂无文字简介，可以直接观看视频，或在 AI 助教中向课件知识库提问。
      </div>
    </template>

    <div v-else class="learn-empty learn-empty--compact">当前课程暂无可用课时。</div>
  </div>
</template>
