<script setup>
import { duration } from '@/utils/courses'
import Icon from './Icon.vue'
defineProps({ course: { type: Object, required: true } })
</script>
<template>
  <div class="meta muted">
    <span v-if="course.lessonNum || course.videoCount"
      ><Icon name="lesson" :size="16" />{{ course.lessonNum || course.videoCount }} 课时</span
    >
    <span v-if="course.durationSeconds"
      ><Icon name="clock" :size="16" />{{ duration(course.durationSeconds) }}</span
    >
    <span v-if="!course.lessonNum && !course.videoCount && !course.durationSeconds"
      >课时待公布</span
    >
  </div>
</template>
<style scoped>
.meta,
.meta span {
  display: flex;
  align-items: center;
  gap: 6px;
}
.meta {
  font-size: 13px;
  gap: 16px;
  flex-wrap: wrap;
}
.meta svg {
  color: #80838b;
}
@media (max-width: 600px) {
  .meta {
    gap: 4px 10px;
    font-size: 12px;
  }
}
</style>
