<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { loadCatalog } from '@/api/catalog'
import { fetchCourseVideos, reportVideoProgress } from '@/api/me'
import { fetchStudy } from '@/api/vip'
import { useEntitlementExpiry } from '@/composables/useEntitlementExpiry'
import { useAuthStore } from '@/stores/auth'
import { useRequest } from '@/composables/useRequest'
import { duration } from '@/utils/courses'
import RequestState from '@/components/RequestState.vue'
import LessonNotes from './LessonNotes.vue'
import LearnTopBar from './components/LearnTopBar.vue'
import LearnPlayer from './components/LearnPlayer.vue'
import CourseOutline from './components/CourseOutline.vue'
import LessonOverview from './components/LessonOverview.vue'
import PracticePanel from './components/PracticePanel.vue'
import LearnCopilot from './components/LearnCopilot.vue'
import LearnIcon from './components/LearnIcon.vue'
import {
  buildProgressMap,
  formatClock,
  groupLessons,
  lessonDuration,
  lessonState,
  summarizeProgress,
  withLocalProgress,
} from './model'
import './learn.css'

const route = useRoute()
const auth = useAuthStore()
const id = computed(() => route.params.courseId)
const studentId = computed(
  () => auth.user?.studentId || auth.user?.student_id || auth.studentId || '',
)
const studyKey = computed(() => `mbz:study:${studentId.value}:${id.value}`)
const watchStoreKey = computed(() => `mbz:video-watch:${studentId.value}`)

const { data, loading, error, retry } = useRequest(id, async (courseId) => {
  const { source, lessons, vip } = await fetchStudy(courseId)
  if (!source) return null
  const [course, outline] = await Promise.all([
    loadCatalog(courseId),
    fetchCourseVideos(courseId).catch(() => null),
  ])
  if (!course) throw new Error('课程不存在')
  return { course, items: lessons?.items || [], source, vip, outline }
})

const selected = ref('')
const activeTab = ref('overview')
const mode = ref('standard')
const readingFocus = ref(false)
const readingFontIndex = ref(1)
const readingFontSizes = [16, 18, 20, 22, 24]
const readingFontSize = computed(() => readingFontSizes[readingFontIndex.value])
const progressMap = ref({})
const resumeNote = ref('')
const syncState = ref('idle')
const syncErrorVideoId = ref('')
const syncQueue = []
let syncRunning = false
let lastPosT = 0
let narrowQuery = null
let theaterPrevOverflow = null
const playerRef = ref(null)
const topbarRef = ref(null)
const outlineOpen = ref(true)
const outlineDrawerOpen = ref(false)
const isNarrow = ref(
  typeof window !== 'undefined' && window.matchMedia('(max-width: 960px)').matches,
)

const TABS = [
  { key: 'overview', label: '概览', icon: 'book' },
  { key: 'notes', label: '学习笔记', icon: 'note' },
  { key: 'ai', label: 'AI 助教', icon: 'sparkle' },
  { key: 'practice', label: '练习与考试', icon: 'code' },
]

const items = computed(() => data.value?.items || [])
const totalCount = computed(() => items.value.length)
const index = computed(() => items.value.findIndex((item) => item.videoId === selected.value))
const current = computed(() => items.value[index.value] || null)
const currentProgress = computed(() =>
  current.value ? progressMap.value[current.value.videoId] || null : null,
)
const isCompleted = computed(() => Boolean(currentProgress.value?.completed))
const summaryProgress = computed(() => summarizeProgress(items.value, progressMap.value))
const completedCount = computed(() => summaryProgress.value.completedCount)
const progressPercent = computed(() => summaryProgress.value.percent)

const chapters = computed(() =>
  groupLessons(items.value).map((chapter) => ({
    ...chapter,
    items: chapter.items.map((lesson) => {
      const progress = progressMap.value[lesson.videoId]
      return {
        ...lesson,
        status: lessonState(progress),
        watchedPercent: progress?.watchedPercent || 0,
        examReady: Boolean(progress?.examReady),
      }
    }),
  })),
)
const chapterIndex = computed(() => {
  const byId = chapters.value.findIndex((chapter) => chapter.id === current.value?.chapterId)
  if (byId >= 0) return byId
  const byLesson = chapters.value.findIndex((chapter) =>
    chapter.items.some((item) => item.videoId === current.value?.videoId),
  )
  return Math.max(0, byLesson)
})
const currentChapter = computed(() => chapters.value[chapterIndex.value] || null)
const positionLabel = computed(() => {
  if (!data.value || !current.value) return ''
  return `第 ${chapterIndex.value + 1} 章 · 第 ${index.value + 1} / ${totalCount.value} 节`
})
const readingAvailable = computed(() => Boolean(current.value?.summary?.trim()))
const courseReadyCount = computed(
  () => items.value.filter((item) => progressMap.value[item.videoId]?.examReady).length,
)
const resumePosition = computed(() => {
  const lesson = current.value
  const progress = currentProgress.value
  if (!lesson || !progress || progress.completed) return 0
  const total = Number(lesson.durationSeconds) || 0
  const position = Number(progress.positionSeconds) || 0
  return position > 15 && position < total * 0.95 ? position : 0
})
const outlineExpanded = computed(() => {
  if (isNarrow.value) return outlineDrawerOpen.value
  if (mode.value === 'reading' && readingFocus.value) return false
  return outlineOpen.value
})

function readLocalStore() {
  try {
    return JSON.parse(localStorage.getItem(watchStoreKey.value) || '{}') || {}
  } catch {
    return {}
  }
}

function writeLocalStore(map) {
  try {
    localStorage.setItem(watchStoreKey.value, JSON.stringify(map))
  } catch {
    /* 隐私模式或存储已满时放弃本机镜像，继续使用页面内存状态 */
  }
}

function persistSelected(lessonId) {
  try {
    if (lessonId) localStorage.setItem(studyKey.value, lessonId)
  } catch {
    /* 当前选择只保留在页面内 */
  }
}

function mergePayloads(first, second) {
  return {
    positionSeconds: second.positionSeconds ?? first.positionSeconds ?? 0,
    watchedDeltaSeconds:
      Math.max(0, Math.round(Number(first.watchedDeltaSeconds) || 0)) +
      Math.max(0, Math.round(Number(second.watchedDeltaSeconds) || 0)),
    completed: Boolean(first.completed || second.completed),
  }
}

async function drainSync() {
  if (syncRunning) return
  syncRunning = true
  try {
    while (syncQueue.length) {
      const item = syncQueue.shift()
      syncState.value = 'saving'
      try {
        await reportVideoProgress(item.videoId, item.payload)
        if (syncErrorVideoId.value === item.videoId) syncErrorVideoId.value = ''
        if (!syncQueue.length) syncState.value = 'saved'
      } catch (syncError) {
        const pending = syncQueue.find((queued) => queued.videoId === item.videoId)
        if (pending) {
          pending.payload = mergePayloads(item.payload, pending.payload)
          pending.lesson = pending.lesson || item.lesson
        } else {
          syncQueue.unshift(item)
        }
        syncState.value = 'error'
        syncErrorVideoId.value = item.videoId
        if (syncError?.code === 70007) retry()
        break
      }
    }
  } finally {
    syncRunning = false
  }
}

function enqueueProgress(lesson, payload) {
  if (!lesson) return
  const existing = syncQueue.find((item) => item.videoId === lesson.videoId)
  if (existing) {
    existing.payload = mergePayloads(existing.payload, payload)
    existing.lesson = lesson
  } else {
    syncQueue.push({ lesson, videoId: lesson.videoId, payload })
  }
  drainSync()
}

function retrySync() {
  if (syncRunning || !syncQueue.length) return
  syncErrorVideoId.value = ''
  syncState.value = 'saving'
  drainSync()
}

function recordProgress(
  lesson,
  { positionSeconds = 0, watchedDeltaSeconds = 0, completedAt = null, completed = false, send = true } = {},
) {
  if (!lesson || !data.value) return
  const now = new Date().toISOString()
  const position = Math.max(0, Math.round(Number(positionSeconds) || 0))
  const delta = Math.max(0, Math.round(Number(watchedDeltaSeconds) || 0))
  const store = readLocalStore()
  const previous = store[lesson.videoId] || {}
  const nextCompletedAt = completedAt || previous.completedAt || null
  store[lesson.videoId] = {
    courseId: id.value,
    courseTitle: data.value.course.title,
    chapterTitle: lesson.chapterTitle || '课程内容',
    videoTitle: lesson.title,
    pos: position,
    watched: Math.round((Number(previous.watched) || 0) + delta),
    lastAt: now,
    completedAt: nextCompletedAt,
  }
  writeLocalStore(store)

  const previousMap = progressMap.value[lesson.videoId]
  const nextMap = withLocalProgress(
    previousMap,
    lesson,
    {
      positionSeconds: position,
      watchedDeltaSeconds: delta,
      completedAt: nextCompletedAt,
      lastWatchedAt: now,
    },
    now,
  )
  progressMap.value = { ...progressMap.value, [lesson.videoId]: nextMap }

  if (send) {
    enqueueProgress(lesson, {
      positionSeconds: position,
      watchedDeltaSeconds: delta,
      completed: Boolean(completed || nextMap.completed),
    })
  }
}

function prepareLesson(lessonId) {
  const lesson = items.value.find((item) => item.videoId === lessonId)
  if (!lesson) {
    lastPosT = 0
    resumeNote.value = ''
    return
  }
  const progress = progressMap.value[lessonId]
  if (progress?.completed) {
    lastPosT = 0
    resumeNote.value = '本节已看完'
    return
  }
  const total = Number(lesson.durationSeconds) || 0
  const position = Number(progress?.positionSeconds) || 0
  if (position > 15 && position < total * 0.95) {
    lastPosT = position
    resumeNote.value = `已从上次位置 ${formatClock(position)} 继续播放`
  } else {
    lastPosT = 0
    resumeNote.value = position > 0 ? `上次看到 ${formatClock(position)}` : ''
  }
}

watch(selected, (lessonId) => prepareLesson(lessonId), { flush: 'sync' })

function onProgress(value) {
  const lesson = current.value
  if (!lesson) return
  const total = lessonDuration(lesson)
  const position = Math.min(total, Math.max(0, Number(value) || 0))
  const delta = Math.max(0, position - lastPosT)
  lastPosT = position
  if (resumeNote.value.startsWith('已从上次位置')) resumeNote.value = ''
  recordProgress(lesson, { positionSeconds: position, watchedDeltaSeconds: delta })
}

function onEnded() {
  const lesson = current.value
  if (!lesson) return
  const total = lessonDuration(lesson)
  lastPosT = total
  recordProgress(lesson, {
    positionSeconds: total,
    watchedDeltaSeconds: 0,
    completedAt: new Date().toISOString(),
    completed: true,
  })
  resumeNote.value = '本节视频已完成'
}

function markCompleted() {
  const lesson = current.value
  if (!lesson || isCompleted.value) return
  const total = lessonDuration(lesson)
  playerRef.value?.completeVisual()
  lastPosT = total
  recordProgress(lesson, {
    positionSeconds: total,
    watchedDeltaSeconds: 0,
    completedAt: new Date().toISOString(),
    completed: true,
  })
  resumeNote.value = '已标记完成'
}

function select(lessonId) {
  const target = items.value.find((item) => item.videoId === lessonId)
  if (!target) return
  if (lessonId !== selected.value) {
    playerRef.value?.pause()
    selected.value = lessonId
    persistSelected(lessonId)
    window.scrollTo({ top: 0, behavior: 'auto' })
  }
  if (isNarrow.value && outlineDrawerOpen.value) closeOutlineDrawer()
}

function goRelative(delta) {
  const next = items.value[index.value + delta]
  if (next) select(next.videoId)
}

function changeFontSize(delta) {
  readingFontIndex.value = Math.min(
    readingFontSizes.length - 1,
    Math.max(0, readingFontIndex.value + delta),
  )
}

function setMode(next) {
  if (next === mode.value) return
  if (next === 'reading' && !readingAvailable.value) return
  mode.value = next
}

function onGlobalKeydown(event) {
  if (event.key === 'Escape' && mode.value === 'theater' && !document.fullscreenElement) {
    setMode('standard')
  }
}

watch(mode, (next, previous) => {
  if (next === 'theater') {
    if (theaterPrevOverflow === null) theaterPrevOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    window.addEventListener('keydown', onGlobalKeydown)
    if (isNarrow.value) outlineDrawerOpen.value = false
  } else if (previous === 'theater') {
    if (theaterPrevOverflow !== null) {
      document.body.style.overflow = theaterPrevOverflow
      theaterPrevOverflow = null
    }
    window.removeEventListener('keydown', onGlobalKeydown)
  }
  if (next === 'reading') {
    readingFocus.value = false
    playerRef.value?.pause()
  }
})

watch(readingAvailable, (available) => {
  if (!available && mode.value === 'reading') setMode('standard')
})

function onNarrowChange(event) {
  isNarrow.value = event.matches
  if (!event.matches) outlineDrawerOpen.value = false
}

function openOutlineDrawer() {
  outlineDrawerOpen.value = true
}

function closeOutlineDrawer({ focusBack = true } = {}) {
  if (!outlineDrawerOpen.value) return
  outlineDrawerOpen.value = false
  if (focusBack) nextTick(() => topbarRef.value?.focusOutline())
}

function toggleOutline() {
  if (mode.value === 'reading' && readingFocus.value) {
    readingFocus.value = false
    return
  }
  if (isNarrow.value) {
    if (outlineDrawerOpen.value) closeOutlineDrawer()
    else openOutlineDrawer()
  } else {
    outlineOpen.value = !outlineOpen.value
  }
}

function closeOutline() {
  if (isNarrow.value) closeOutlineDrawer()
  else outlineOpen.value = false
}

function onTabKeydown(event, currentIndex) {
  if (!['ArrowLeft', 'ArrowRight', 'Home', 'End'].includes(event.key)) return
  event.preventDefault()
  let nextIndex = currentIndex
  if (event.key === 'ArrowRight') nextIndex = (currentIndex + 1) % TABS.length
  else if (event.key === 'ArrowLeft') nextIndex = (currentIndex - 1 + TABS.length) % TABS.length
  else if (event.key === 'Home') nextIndex = 0
  else nextIndex = TABS.length - 1
  activeTab.value = TABS[nextIndex].key
  nextTick(() => document.getElementById(`learn-tab-${TABS[nextIndex].key}`)?.focus())
}

function flushPlayback() {
  playerRef.value?.flush?.()
}

function handleVisibility() {
  if (document.visibilityState === 'hidden') flushPlayback()
}

watch(
  data,
  (value) => {
    if (!value) {
      selected.value = ''
      progressMap.value = {}
      resumeNote.value = ''
      lastPosT = 0
      outlineDrawerOpen.value = false
      readingFocus.value = false
      return
    }
    progressMap.value = buildProgressMap(
      value.items,
      value.outline?.chapters || [],
      readLocalStore(),
    )
    let remembered = ''
    try {
      remembered = localStorage.getItem(studyKey.value) || ''
    } catch {
      /* 忽略本机存储不可用 */
    }
    const wanted = String(route.query.v || '')
    const target =
      value.items.find((item) => item.videoId === wanted) ||
      value.items.find((item) => item.videoId === remembered) ||
      value.items[0] ||
      null
    selected.value = target?.videoId || ''
    prepareLesson(selected.value)
    activeTab.value = 'overview'
    readingFocus.value = false
    mode.value = 'standard'
    if (isNarrow.value) outlineDrawerOpen.value = false
  },
  { immediate: true },
)

watch(
  () => route.query.v,
  (wanted) => {
    if (!wanted || !data.value) return
    const target = data.value.items.find((item) => item.videoId === wanted)
    if (target) select(target.videoId)
  },
)

useEntitlementExpiry(() => data.value?.vip, retry)

onMounted(() => {
  narrowQuery = window.matchMedia('(max-width: 960px)')
  isNarrow.value = narrowQuery.matches
  narrowQuery.addEventListener('change', onNarrowChange)
  document.addEventListener('visibilitychange', handleVisibility)
  window.addEventListener('pagehide', flushPlayback)
})

onBeforeUnmount(() => {
  narrowQuery?.removeEventListener('change', onNarrowChange)
  document.removeEventListener('visibilitychange', handleVisibility)
  window.removeEventListener('pagehide', flushPlayback)
  window.removeEventListener('keydown', onGlobalKeydown)
  if (theaterPrevOverflow !== null) {
    document.body.style.overflow = theaterPrevOverflow
    theaterPrevOverflow = null
  }
  flushPlayback()
})
</script>

<template>
  <div
    class="learn-page"
    :class="{
      'is-theater': mode === 'theater',
      'is-reading': mode === 'reading',
      'is-focus-reading': mode === 'reading' && readingFocus,
    }"
  >
    <LearnTopBar
      v-if="data"
      ref="topbarRef"
      :course-title="data.course.title"
      :position="positionLabel"
      :completed="completedCount"
      :total="totalCount"
      :mode="mode"
      :reading-available="readingAvailable"
      :outline-open="outlineExpanded"
      @update:mode="setMode"
      @toggle-outline="toggleOutline"
    />
    <header v-else class="learn-topbar learn-topbar--plain">
      <div class="learn-topbar__inner">
        <RouterLink to="/my-courses" class="learn-topbar__back">
          <LearnIcon name="back" :size="17" /><span>我的课程</span>
        </RouterLink>
        <strong class="learn-topbar__title">课程学习</strong>
      </div>
    </header>

    <template v-if="data">
      <div
        class="learn-workspace"
        :class="{
          'is-outline-hidden':
            !isNarrow && (!outlineOpen || (mode === 'reading' && readingFocus)),
        }"
      >
        <div class="learn-main-column">
          <div class="study-main">
            <div v-show="mode !== 'reading'" class="study-primary">
              <template v-if="current">
                <div class="player-section">
                  <LearnPlayer
                    ref="playerRef"
                    :lesson="current"
                    :chapter-index="chapterIndex"
                    :course-title="data.course.title"
                    :resume-position="resumePosition"
                    @progress="onProgress"
                    @ended="onEnded"
                  />
                </div>

                <div class="lesson-bar">
                  <div class="lesson-head">
                    <div class="lesson-head__text">
                      <span class="lesson-kicker">
                        {{ current.chapterTitle || '课程内容' }} · 第 {{ index + 1 }} / {{ totalCount }} 节
                      </span>
                      <h1 class="lesson-title">{{ current.title }}</h1>
                    </div>
                    <div class="lesson-meta">
                      <span class="lesson-duration">
                        <LearnIcon name="clock" :size="15" />{{ duration(current.durationSeconds) || '时长未标' }}
                      </span>
                      <span v-if="isCompleted" class="lesson-done">
                        <LearnIcon name="check" :size="14" />已看完
                      </span>
                      <span v-if="resumeNote" class="lesson-resume">{{ resumeNote }}</span>
                    </div>
                  </div>

                  <div class="lesson-actions">
                    <div class="lesson-actions__left">
                      <button
                        type="button"
                        class="lp-btn lp-btn--secondary"
                        :disabled="index === 0"
                        @click="goRelative(-1)"
                      >
                        <LearnIcon name="back" :size="16" />上一节
                      </button>
                      <button
                        v-if="!isCompleted"
                        type="button"
                        class="lp-btn lp-btn--ghost"
                        @click="markCompleted"
                      >
                        <LearnIcon name="check" :size="16" />标记完成
                      </button>
                    </div>
                    <div class="lesson-actions__right">
                      <span v-if="syncState === 'saving'" class="lesson-sync" role="status">保存中…</span>
                      <button
                        v-else-if="syncState === 'error'"
                        type="button"
                        class="lesson-sync lesson-sync--error"
                        title="进度已保存在本机，云端同步失败，点击重试"
                        @click="retrySync"
                      >
                        同步失败 · 重试
                      </button>
                      <button
                        v-if="index + 1 < totalCount"
                        type="button"
                        class="lp-btn lp-btn--primary"
                        @click="goRelative(1)"
                      >
                        下一节<LearnIcon name="next" :size="16" />
                      </button>
                      <RouterLink v-else to="/practice" class="lp-btn lp-btn--primary">
                        去自主练习<LearnIcon name="arrow" :size="16" />
                      </RouterLink>
                    </div>
                  </div>
                </div>

                <div class="aux-tabs" role="tablist" aria-label="学习辅助">
                  <button
                    v-for="(tab, tabIndex) in TABS"
                    :id="`learn-tab-${tab.key}`"
                    :key="tab.key"
                    type="button"
                    class="aux-tab"
                    role="tab"
                    :aria-selected="activeTab === tab.key"
                    :aria-controls="`learn-panel-${tab.key}`"
                    :tabindex="activeTab === tab.key ? 0 : -1"
                    @click="activeTab = tab.key"
                    @keydown="onTabKeydown($event, tabIndex)"
                  >
                    <LearnIcon :name="tab.icon" :size="17" />{{ tab.label }}
                  </button>
                </div>

                <div
                  v-for="tab in TABS"
                  v-show="activeTab === tab.key"
                  :id="`learn-panel-${tab.key}`"
                  :key="tab.key"
                  class="aux-panel"
                  role="tabpanel"
                  :aria-labelledby="`learn-tab-${tab.key}`"
                >
                  <LessonOverview
                    v-if="tab.key === 'overview'"
                    :lesson="current"
                    :course="data.course"
                    :has-content="Boolean(current.hasContent)"
                  />
                  <LessonNotes
                    v-if="tab.key === 'notes'"
                    :key="`${studyKey}:note:${selected || 'overview'}`"
                    :storage-key="`${studyKey}:note:${selected || 'overview'}`"
                    :lesson-title="current.title"
                    :chapter-title="current.chapterTitle || ''"
                  />
                  <LearnCopilot
                    v-if="tab.key === 'ai'"
                    :lesson-id="selected"
                    :course-title="data.course.title"
                    :chapter-title="current.chapterTitle || ''"
                    :lesson-title="current.title"
                    :lesson-summary="current.summary || ''"
                  />
                  <PracticePanel
                    v-if="tab.key === 'practice'"
                    :chapter-title="current.chapterTitle || ''"
                    :chapter-videos="currentChapter?.items || []"
                    :course-ready-count="courseReadyCount"
                    :course-total-count="totalCount"
                  />
                </div>
              </template>
              <div v-else class="learn-empty learn-empty--page">
                本课程暂未发布章节和视频，可以阅读课程概览或前往课程详情查看介绍。
              </div>
            </div>

            <div v-show="mode === 'reading'" class="reading-view">
              <template v-if="current">
                <div class="reading-head">
                  <div class="reading-head__text">
                    <span class="reading-kicker">READING MODE</span>
                    <h1 class="reading-title">{{ current.title }}</h1>
                    <p class="reading-meta">
                      {{ current.chapterTitle || '课程内容' }} · 第 {{ index + 1 }} / {{ totalCount }} 节 · {{ duration(current.durationSeconds) || '时长未标' }}
                    </p>
                  </div>
                  <div class="reading-tools">
                    <div class="reading-font" role="group" aria-label="阅读字号">
                      <button
                        type="button"
                        class="reading-tool-btn"
                        :disabled="readingFontIndex === 0"
                        aria-label="减小字号"
                        @click="changeFontSize(-1)"
                      >
                        A−
                      </button>
                      <button
                        type="button"
                        class="reading-tool-btn"
                        :disabled="readingFontIndex === readingFontSizes.length - 1"
                        aria-label="增大字号"
                        @click="changeFontSize(1)"
                      >
                        A+
                      </button>
                    </div>
                    <button
                      type="button"
                      class="lp-btn lp-btn--secondary lp-btn--sm"
                      :aria-pressed="readingFocus"
                      @click="readingFocus = !readingFocus"
                    >
                      <LearnIcon name="focus" :size="15" />{{ readingFocus ? '显示目录' : '专注阅读' }}
                    </button>
                  </div>
                </div>
                <div class="reading-body" :style="{ fontSize: readingFontSize + 'px' }">
                  <p v-if="current.summary" class="reading-text">{{ current.summary }}</p>
                  <div v-else class="learn-empty learn-empty--compact">
                    本课时暂无文字内容，可返回标准模式观看视频。
                  </div>
                  <p class="reading-note">
                    <LearnIcon name="info" :size="14" />
                    <span>阅读模式仅展示本课时的文字简介；完整课件可在「AI 助教」的课件依据中查看。</span>
                  </p>
                </div>
                <div class="reading-nav">
                  <button
                    type="button"
                    class="lp-btn lp-btn--secondary"
                    :disabled="index === 0"
                    @click="goRelative(-1)"
                  >
                    <LearnIcon name="back" :size="16" />上一节
                  </button>
                  <button
                    v-if="index + 1 < totalCount"
                    type="button"
                    class="lp-btn lp-btn--primary"
                    @click="goRelative(1)"
                  >
                    下一节<LearnIcon name="next" :size="16" />
                  </button>
                  <RouterLink v-else to="/practice" class="lp-btn lp-btn--primary">
                    去自主练习<LearnIcon name="arrow" :size="16" />
                  </RouterLink>
                </div>
              </template>
            </div>
          </div>
        </div>

        <CourseOutline
          v-if="chapters.length"
          :chapters="chapters"
          :selected="selected"
          :completed-count="completedCount"
          :total-count="totalCount"
          :progress-percent="progressPercent"
          :course-id="id"
          :is-narrow="isNarrow"
          :drawer-open="outlineDrawerOpen"
          :hidden="!outlineOpen || (mode === 'reading' && readingFocus)"
          @select="select"
          @close="closeOutline"
        />
      </div>

      <div
        v-if="isNarrow && outlineDrawerOpen"
        class="learn-outline-backdrop"
        aria-hidden="true"
        @click="closeOutlineDrawer()"
      ></div>
    </template>

    <div v-else class="learn-state-wrap">
      <RequestState
        :loading="loading"
        :error="error"
        @retry="retry"
        empty="当前课程暂无有效权益，已保存的进度会保留。"
      >
        <div class="learn-state-actions">
          <RouterLink class="lp-btn lp-btn--primary" to="/vip">开通或续订 VIP</RouterLink>
          <RouterLink
            class="lp-btn lp-btn--secondary"
            :to="{ name: 'course-detail', params: { courseId: id } }"
          >
            查看课程详情
          </RouterLink>
        </div>
      </RequestState>
    </div>
  </div>
</template>
