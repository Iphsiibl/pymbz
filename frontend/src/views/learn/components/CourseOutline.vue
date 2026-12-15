<script setup>
import { nextTick, reactive, ref, watch } from 'vue'
import { duration } from '@/utils/courses'
import LearnIcon from './LearnIcon.vue'

const props = defineProps({
  chapters: { type: Array, default: () => [] },
  selected: { type: String, default: '' },
  completedCount: { type: Number, default: 0 },
  totalCount: { type: Number, default: 0 },
  progressPercent: { type: Number, default: 0 },
  courseId: { type: String, default: '' },
  isNarrow: { type: Boolean, default: false },
  drawerOpen: { type: Boolean, default: false },
  hidden: { type: Boolean, default: false },
})
const emit = defineEmits(['select', 'close'])

const panelRef = ref(null)
const listRef = ref(null)
const closeBtn = ref(null)
const openMap = reactive({})

function chapterDone(chapter) {
  return chapter.items.filter((item) => item.status === 'done').length
}

function toggleChapter(chapter) {
  openMap[chapter.id] = !openMap[chapter.id]
}

function initOpenState() {
  const validIds = new Set(props.chapters.map((chapter) => chapter.id))
  for (const key of Object.keys(openMap)) {
    if (!validIds.has(key)) delete openMap[key]
  }
  if (!Object.keys(openMap).length) {
    const openAll = props.chapters.length <= 4
    props.chapters.forEach((chapter, index) => {
      openMap[chapter.id] =
        openAll || index === 0 || chapter.items.some((item) => item.videoId === props.selected)
    })
  }
}

function ensureSelectedChapterOpen() {
  if (!props.selected) return
  const chapter = props.chapters.find((group) =>
    group.items.some((item) => item.videoId === props.selected),
  )
  if (chapter) openMap[chapter.id] = true
}

function scrollToSelected() {
  nextTick(() => {
    if (!listRef.value) return
    if (props.isNarrow && !props.drawerOpen) return
    if (!props.isNarrow && props.hidden) return
    const element = listRef.value.querySelector(
      `[data-video-id="${String(props.selected).replace(/"/g, '\\"')}"]`,
    )
    element?.scrollIntoView({ block: 'nearest' })
  })
}

function onKeydown(event) {
  if (event.key === 'Escape' && props.isNarrow && props.drawerOpen) {
    event.stopPropagation()
    emit('close')
    return
  }
  if (event.key !== 'Tab' || !props.isNarrow || !props.drawerOpen) return
  const focusables = [...(panelRef.value?.querySelectorAll(
    'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])',
  ) || [])].filter((element) => element.offsetParent !== null)
  if (!focusables.length) return
  const first = focusables[0]
  const last = focusables[focusables.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

watch(
  () => props.chapters.map((chapter) => chapter.id).join('|'),
  () => {
    initOpenState()
    ensureSelectedChapterOpen()
    scrollToSelected()
  },
  { immediate: true },
)
watch(
  () => props.selected,
  () => {
    ensureSelectedChapterOpen()
    scrollToSelected()
  },
)
watch(
  () => props.drawerOpen,
  (open) => {
    if (!props.isNarrow || !open) return
    nextTick(() => {
      closeBtn.value?.focus({ preventScroll: true })
      scrollToSelected()
    })
  },
  { flush: 'post' },
)
</script>

<template>
  <aside
    id="learn-outline"
    ref="panelRef"
    class="learn-outline"
    :class="{ 'is-hidden': !isNarrow && hidden, 'is-open': isNarrow && drawerOpen }"
    :role="isNarrow ? 'dialog' : 'complementary'"
    :aria-modal="isNarrow && drawerOpen ? 'true' : undefined"
    :aria-hidden="isNarrow && !drawerOpen ? 'true' : undefined"
    aria-label="课程目录"
    @keydown="onKeydown"
  >
    <div class="outline-head">
      <div>
        <span class="outline-eyebrow">COURSE OUTLINE</span>
        <h2 class="outline-title">课程目录</h2>
      </div>
      <button
        ref="closeBtn"
        type="button"
        class="outline-close"
        aria-label="关闭课程目录"
        @click="emit('close')"
      >
        <LearnIcon name="close" :size="18" />
      </button>
    </div>

    <div class="outline-progress">
      <div class="outline-progress__row">
        <span>课程进度</span>
        <strong>{{ completedCount }} / {{ totalCount }} 节</strong>
      </div>
      <div
        class="outline-progress__bar"
        role="progressbar"
        :aria-valuenow="progressPercent"
        aria-valuemin="0"
        aria-valuemax="100"
        :aria-label="`课程完成进度 ${progressPercent}%`"
      >
        <span :style="{ width: progressPercent + '%' }"></span>
      </div>
      <span class="outline-progress__hint">
        已完成 {{ progressPercent }}%{{ completedCount === totalCount && totalCount ? ' · 全部完成' : '' }}
      </span>
    </div>

    <nav ref="listRef" class="outline-list" aria-label="章节与课时">
      <section v-for="(chapter, cIndex) in chapters" :key="chapter.id" class="outline-chapter">
        <button
          type="button"
          class="outline-chapter__head"
          :aria-expanded="Boolean(openMap[chapter.id])"
          @click="toggleChapter(chapter)"
        >
          <span class="outline-chapter__name">
            <span class="outline-chapter__num">{{ String(cIndex + 1).padStart(2, '0') }}</span>
            <span class="outline-chapter__title">{{ chapter.title }}</span>
          </span>
          <span class="outline-chapter__meta">
            {{ chapterDone(chapter) }}/{{ chapter.items.length }}
            <LearnIcon
              name="chevron"
              :size="15"
              class="outline-chevron"
              :class="{ 'is-open': openMap[chapter.id] }"
            />
          </span>
        </button>
        <ol v-show="openMap[chapter.id]" class="outline-items">
          <li v-for="item in chapter.items" :key="item.videoId">
            <button
              type="button"
              class="outline-item"
              :class="{ 'is-active': item.videoId === selected, 'is-done': item.status === 'done' }"
              :data-video-id="item.videoId"
              :aria-current="item.videoId === selected ? 'true' : undefined"
              @click="emit('select', item.videoId)"
            >
              <span class="outline-item__icon">
                <LearnIcon
                  :name="item.status === 'done' ? 'check' : item.videoId === selected ? 'play' : 'circle'"
                  :size="15"
                />
              </span>
              <span class="outline-item__body">
                <span class="outline-item__title">{{ item.title }}</span>
                <span class="outline-item__meta">
                  {{ duration(item.durationSeconds) || '—' }}
                  <template v-if="item.status === 'done'"> · 已学完</template>
                  <template v-else-if="item.status === 'learning'"> · 学习中</template>
                </span>
              </span>
            </button>
          </li>
        </ol>
      </section>
      <p v-if="!chapters.length" class="outline-empty">本课程暂未发布章节内容。</p>
    </nav>

    <div class="outline-foot">
      <RouterLink
        :to="{ name: 'course-detail', params: { courseId } }"
        class="outline-foot-link"
      >
        <LearnIcon name="book" :size="15" />课程详情
      </RouterLink>
      <RouterLink to="/analytics" class="outline-foot-link">
        <LearnIcon name="chart" :size="15" />学情分析
      </RouterLink>
    </div>
  </aside>
</template>
