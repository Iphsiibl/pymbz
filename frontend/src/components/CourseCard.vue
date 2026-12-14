<script setup>
import { RouterLink } from 'vue-router'
import { cover } from '@/utils/courses'
import CourseMeta from './CourseMeta.vue'
import Icon from './Icon.vue'

defineProps({
  course: { type: Object, required: true },
  owned: Boolean,
  selectable: Boolean,
  selected: Boolean,
})
</script>
<template>
  <component
    :is="course.access === 'locked' ? 'article' : selectable ? 'button' : RouterLink"
    class="course"
    :class="{ locked: course.access === 'locked' }"
    v-bind="
      course.access === 'locked' ? {} : selectable
        ? { type: 'button', 'aria-pressed': selected }
        : { to: { name: owned ? 'learn' : 'course-detail', params: { courseId: course.courseId } } }
    "
  >
    <div class="art">
      <img width="640" height="360" decoding="async" loading="lazy" :src="cover(course)" alt="" />
      <span v-if="course.subjectLevel1">{{ course.subjectLevel1 }}</span>
      <span v-if="course.access" class="access" :class="course.access">
        {{ { purchase: '永久购买', vip: 'VIP 畅学', locked: '权益已失效' }[course.access] }}
      </span>
      <div v-if="selectable && selected" class="check"><Icon name="check" /></div>
    </div>
    <div class="body">
      <h3>{{ course.title }}<Icon v-if="!selectable && !owned" class="arrow" name="arrow" /></h3>
      <CourseMeta :course="course" />
      <span v-if="selectable && course.hasMaterial === false" class="unavailable">暂无出题资料</span>
      <slot />
    </div>
  </component>
</template>
<style scoped>
.course {
  display: flex;
  flex-direction: column;
  border-radius: var(--mbz-radius-md);
  background: white;
  overflow: hidden;
  box-shadow:
    var(--mbz-shadow-sm),
    0 0 0 1px #1b1b2310;
  transition:
    transform 0.32s var(--ease-out),
    box-shadow 0.22s;
}
.course:is(:hover, :focus-visible) .art img {
  transform: scale(1.045);
}
.course:is(:hover, :focus-visible) h3 {
  color: var(--mbz-brand-dark);
}
.arrow {
  position: absolute;
  right: 14px;
  bottom: 18px;
  color: var(--mbz-brand-dark);
  opacity: 0;
  transform: translateX(-5px);
  transition: 0.2s var(--ease-out);
}
@media (min-width: 1200px) and (hover: hover) {
  .course:is(:hover, :focus-visible) .arrow {
    opacity: 1;
    transform: none;
  }
  .body:has(.arrow) :deep(.meta) {
    padding-right: 15px;
  }
}
.course:hover {
  transform: translateY(-4px);
  box-shadow: var(--mbz-shadow-md);
}
button.course {
  border: 0;
  padding: 0;
  text-align: left;
}
.course[aria-pressed='true'] {
  box-shadow:
    0 0 0 2px var(--mbz-brand),
    var(--mbz-shadow-sm);
}
.check {
  position: absolute;
  top: 10px;
  right: 10px;
  display: grid;
  place-items: center;
  width: 28px;
  height: 28px;
  color: white;
  background: var(--mbz-brand);
  border: 2px solid white;
  border-radius: 50%;
}
.art {
  aspect-ratio: 16/9;
  position: relative;
  background: #fff1e4;
  overflow: hidden;
}
.art img {
  width: 100%;
  height: 100%;
  transition: transform 0.48s var(--ease-out);
  object-fit: cover;
  display: block;
}
.art span {
  position: absolute;
  top: 12px;
  left: 12px;
  background: #ffffffe8;
  border-radius: 6px;
  padding: 3px 9px;
  font-size: 12px;
  font-weight: 600;
  color: #35363c;
}
.art .access {
  inset: auto auto 10px 10px;
  background: #173f3a;
  color: #e2fff5;
  box-shadow: 0 2px 8px #12121220;
}
.art .access.vip { color: #ffdfac; background: #292329; }
.art .access.locked { color: white; background: #404455; }
.locked .art img { filter: grayscale(.8); }
.unavailable { color:var(--mbz-muted); font-size:13px }
.course:disabled {opacity:.75; transform:none}
.body {
  position: relative;
  padding: 17px 16px 19px;
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 12px;
}
.body h3 {
  transition: color 0.2s;
  font-size: clamp(16px, 1.32vw, 18px);
  text-wrap: pretty;
  line-height: 1.45;
  letter-spacing: -0.25px;
  margin: 0 0 auto;
  overflow-wrap: anywhere;
}
@media (max-width: 600px) {
  .body {
    padding: 12px;
    gap: 9px;
  }
  .body h3 {
    font-size: 15px;
  }
  .art span {
    font-size: 10px;
    top: 5px;
    left: 5px;
    padding: 2px 5px;
  }
}
</style>
