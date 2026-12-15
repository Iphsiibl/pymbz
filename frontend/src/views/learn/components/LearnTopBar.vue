<script setup>
import { computed, ref } from 'vue'
import BrandMark from '@/components/BrandMark.vue'
import LearnIcon from './LearnIcon.vue'

const props = defineProps({
  courseTitle: { type: String, default: '课程学习' },
  position: { type: String, default: '' },
  completed: { type: Number, default: 0 },
  total: { type: Number, default: 0 },
  mode: { type: String, default: 'standard' },
  readingAvailable: { type: Boolean, default: false },
  outlineOpen: { type: Boolean, default: true },
})
const emit = defineEmits(['update:mode', 'toggle-outline'])

const outlineBtn = ref(null)
const percent = computed(() =>
  props.total ? Math.round((props.completed / props.total) * 100) : 0,
)
const ringDash = computed(() => `${(percent.value / 100) * 50.265} 50.265`)

const modes = [
  { key: 'standard', label: '标准', icon: 'layout', hint: '标准学习模式' },
  { key: 'theater', label: '影院', icon: 'theater', hint: '影院模式：收起目录与次要内容，放大视频' },
  { key: 'reading', label: '阅读', icon: 'book', hint: '阅读模式：收起播放器，专注文字内容' },
]

function choose(key) {
  if (key === 'reading' && !props.readingAvailable) return
  emit('update:mode', key)
}

function focusOutline() {
  outlineBtn.value?.focus()
}

defineExpose({ focusOutline })
</script>

<template>
  <header class="learn-topbar">
    <div class="learn-topbar__inner">
      <RouterLink to="/" class="learn-topbar__brand" aria-label="码帮智首页">
        <BrandMark />
      </RouterLink>

      <RouterLink to="/my-courses" class="learn-topbar__back">
        <LearnIcon name="back" :size="17" />
        <span>我的课程</span>
      </RouterLink>

      <span class="learn-topbar__sep" aria-hidden="true"></span>

      <div class="learn-topbar__course">
        <strong class="learn-topbar__title" :title="courseTitle">{{ courseTitle }}</strong>
        <span v-if="position" class="learn-topbar__pos">{{ position }}</span>
      </div>

      <div class="learn-topbar__spacer"></div>

      <div
        class="learn-topbar__progress"
        :title="`课程完成进度：${completed} / ${total} 节`"
        :aria-label="`课程完成进度 ${percent}%`"
      >
        <svg class="learn-ring" viewBox="0 0 20 20" aria-hidden="true">
          <circle class="learn-ring__track" cx="10" cy="10" r="8" />
          <circle
            class="learn-ring__fill"
            cx="10"
            cy="10"
            r="8"
            :stroke-dasharray="ringDash"
            transform="rotate(-90 10 10)"
          />
        </svg>
        <span class="learn-topbar__percent">{{ percent }}%</span>
      </div>

      <div class="learn-modes" role="group" aria-label="学习模式">
        <button
          v-for="item in modes"
          :key="item.key"
          type="button"
          class="learn-mode-btn"
          :class="{ 'is-active': mode === item.key }"
          :aria-pressed="mode === item.key"
          :title="item.key === 'reading' && !readingAvailable ? '本课时暂无文字简介，无法进入阅读模式' : item.hint"
          :disabled="item.key === 'reading' && !readingAvailable"
          @click="choose(item.key)"
        >
          <LearnIcon :name="item.icon" :size="16" />
          <span class="learn-mode-btn__label">{{ item.label }}</span>
        </button>
      </div>

      <button
        v-if="mode === 'theater'"
        type="button"
        class="learn-theater-exit"
        @click="emit('update:mode', 'standard')"
      >
        <LearnIcon name="close" :size="16" />
        <span>退出影院</span>
      </button>

      <button
        ref="outlineBtn"
        type="button"
        class="learn-topbar__outline-btn"
        :aria-expanded="outlineOpen"
        aria-controls="learn-outline"
        :title="outlineOpen ? '收起课程目录' : '展开课程目录'"
        @click="emit('toggle-outline')"
      >
        <LearnIcon name="menu" :size="18" />
        <span class="learn-topbar__outline-label">目录</span>
      </button>
    </div>
  </header>
</template>
