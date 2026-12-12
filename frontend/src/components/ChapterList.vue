<script setup>
import { computed } from 'vue'
import { chapters, duration } from '@/utils/courses'
import Icon from './Icon.vue'
const props = defineProps({ items: Array, interactive: Boolean, active: String })
const groups = computed(() => chapters(props.items))
defineEmits(['select'])
</script>
<template>
  <div class="outline">
    <details v-for="group in groups" :key="group.id" open>
      <summary>{{ group.title }}</summary>
      <component
        :is="interactive ? 'button' : 'div'"
        class="lesson"
        v-for="lesson in group.items"
        :key="lesson.videoId"
        :aria-current="lesson.videoId === active ? 'step' : undefined"
        @click="interactive && $emit('select', lesson.videoId)"
      >
        <Icon name="book" :size="16" /><span>{{ lesson.title }}</span
        ><small>{{ duration(lesson.durationSeconds) }}</small>
      </component>
    </details>
    <p v-if="!items.length" class="muted">章节和课时目录暂未发布。</p>
  </div>
</template>
<style scoped>
summary {
  cursor: pointer;
  padding: 12px 0;
  font-weight: bold;
}
.lesson {
  display: flex;
  gap: 10px;
  align-items: center;
  width: 100%;
  background: none;
  border: none;
  text-align: left;
  font-size: 14px;
  border-radius: 10px;
  padding: 12px;
}
.lesson svg,
small {
  flex: none;
}
.lesson span {
  overflow-wrap: anywhere;
}
small {
  margin-left: auto;
  color: var(--mbz-muted);
}
button:hover,
button[aria-current] {
  background: var(--mbz-brand-soft);
  color: var(--mbz-brand-dark);
}
</style>
