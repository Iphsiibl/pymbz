<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

import { fetchStudentAnalytics } from '@/api/analytics'
import { useAuthStore } from '@/stores/auth'
import './analytics.css'
import AnIcon from './components/AnIcon.vue'
import KpiCards from './components/KpiCards.vue'
import TrendPanel from './components/TrendPanel.vue'
import WeakPanel from './components/WeakPanel.vue'
import ChapterTable from './components/ChapterTable.vue'
import ChapterDetailDrawer from './components/ChapterDetailDrawer.vue'
import CopilotPanel from './components/CopilotPanel.vue'
import {
  CHART_COLORS,
  TIME_RANGES,
  buildAnalyticsModel,
  formatDateTime,
  pickDefaultChapterIds,
  rangeLabel as resolveRangeLabel,
} from './model.js'

const auth = useAuthStore()
const router = useRouter()
const studentId = computed(
  () => auth.user?.studentId || auth.user?.student_id || auth.studentId || '',
)

const analytics = ref(null)
const loading = ref(false)
const errorMessage = ref('')
const refreshError = ref('')
const assistant = ref(null)
const range = ref('all')
const selectedIds = ref([])
const drawerOpen = ref(false)
const detailId = ref('')

let loadSeq = 0

const profile = computed(() => analytics.value?.profile || null)

const model = computed(() =>
  buildAnalyticsModel(analytics.value, {
    range: range.value,
  }),
)

const rangeLabel = computed(() => resolveRangeLabel(range.value))
const lastActiveText = computed(() => formatDateTime(profile.value?.lastActiveAt))

const detailChapter = computed(() => {
  const id = detailId.value
  if (!id) return null
  const inRange = model.value.chapters.find((chapter) => chapter.id === id)
  if (inRange) return inRange
  const weak = model.value.weakPoints.find((item) => item.chapterId === id)
  if (!weak) return null
  const catalogEntry = model.value.catalog.find((item) => item.id === id)
  return {
    id: weak.chapterId,
    name: weak.chapterTitle || catalogEntry?.name || '未命名章节',
    color: catalogEntry?.color || CHART_COLORS[0],
    observations: [],
    days: 0,
    first: null,
    latest: null,
    latestDate: '',
    latestAccuracy: null,
    delta: null,
    isWeak: true,
    weakAccuracy: weak.accuracy,
    weakAdvice: weak.advice || '',
    problemTags: weak.problemTags || [],
    practiceWeak: weak.practiceWeak,
    examWeak: weak.examWeak,
    status: { key: 'priority', label: '优先加强', tone: 'danger' },
  }
})

const detailWeak = computed(
  () => model.value.weakPoints.find((item) => item.chapterId === detailId.value) || null,
)

async function loadAnalytics() {
  if (loading.value) return
  if (!studentId.value) {
    errorMessage.value = '当前登录账号没有关联学员编号，请重新登录或联系管理员。'
    return
  }
  loading.value = true
  refreshError.value = ''
  if (!analytics.value) errorMessage.value = ''
  const seq = ++loadSeq
  try {
    const data = await fetchStudentAnalytics(studentId.value)
    if (seq !== loadSeq) return
    if (!data || typeof data !== 'object') {
      throw new Error('学情数据格式异常，请稍后重试。')
    }
    analytics.value = data
    errorMessage.value = ''
  } catch (error) {
    if (seq !== loadSeq) return
    const message = error?.message || '学情数据加载失败，请稍后重试。'
    if (analytics.value) {
      refreshError.value = message
    } else {
      errorMessage.value = message
    }
  } finally {
    if (seq === loadSeq) loading.value = false
  }
}

function onAnalyticsUpdated(data) {
  if (!data || typeof data !== 'object') return
  loadSeq += 1
  loading.value = false
  analytics.value = data
  refreshError.value = ''
  errorMessage.value = ''
}

function setRange(next) {
  if (!TIME_RANGES.some((item) => item.value === next)) return
  range.value = next
}

function openDetail(chapterId) {
  if (typeof chapterId !== 'string' || !chapterId) return
  detailId.value = chapterId
  drawerOpen.value = true
}

function closeDrawer() {
  drawerOpen.value = false
}

async function askAbout(chapter) {
  closeDrawer()
  await nextTick()
  assistant.value?.open(chapter)
}

function goLogin() {
  router.push({ path: '/login', query: { redirect: '/analytics' } })
}

watch(range, () => {
  selectedIds.value = []
})

watch(
  () => [range.value, model.value.chapters.map((chapter) => chapter.id).join('|')],
  () => {
    const visible = new Set(model.value.chapters.map((chapter) => chapter.id))
    const pruned = selectedIds.value.filter((id) => visible.has(id))
    if (!pruned.length) {
      selectedIds.value = pickDefaultChapterIds(model.value.chapters, 3)
    } else if (pruned.length !== selectedIds.value.length) {
      selectedIds.value = pruned
    }
  },
  { immediate: true },
)

watch(studentId, () => {
  loadSeq += 1
  loading.value = false
  analytics.value = null
  detailId.value = ''
  closeDrawer()
  if (studentId.value) loadAnalytics()
})

onMounted(() => {
  if (!auth.isLoggedIn) {
    router.replace({ path: '/login', query: { redirect: '/analytics' } })
    return
  }
  loadAnalytics()
})

onBeforeUnmount(() => {
  loadSeq += 1
})
</script>

<template>
  <div class="analytics-page">
    <header class="page-head">
      <div class="page-head__main">
        <h1>学情分析</h1>
        <span v-if="profile?.lastActiveAt" class="last-active">
          <AnIcon name="clock" :size="15" />最近学习 {{ lastActiveText }}
        </span>
      </div>
      <div class="page-controls">
        <button
          type="button"
          class="refresh-btn"
          :disabled="loading || !auth.isLoggedIn"
          aria-label="刷新学情数据"
          @click="loadAnalytics"
        >
          <AnIcon name="refresh" :size="15" :class="{ 'is-spinning': loading }" />
          <span>{{ loading ? '更新中…' : '刷新数据' }}</span>
        </button>
      </div>
    </header>

    <section v-if="!auth.isLoggedIn" class="an-state" aria-live="polite">
      <span class="an-state__icon"><AnIcon name="target" :size="22" /></span>
      <h2>登录后查看学情</h2>
      <p>登录后查看学习进度和复习建议。</p>
      <button type="button" class="an-btn an-btn--primary" @click="goLogin">前往登录</button>
    </section>

    <section
      v-else-if="loading && !analytics"
      class="an-state"
      aria-live="polite"
      aria-busy="true"
    >
      <span class="an-state__icon">
        <AnIcon name="refresh" :size="22" class="is-spinning" />
      </span>
      <h2>正在加载学情数据</h2>
    </section>

    <section v-else-if="errorMessage && !analytics" class="an-state an-state--error" role="alert">
      <span class="an-state__icon"><AnIcon name="alert" :size="22" /></span>
      <h2>暂时无法显示学情</h2>
      <p>{{ errorMessage }}</p>
      <button
        type="button"
        class="an-btn an-btn--primary"
        :disabled="loading"
        @click="loadAnalytics"
      >
        重试
      </button>
    </section>

    <template v-else-if="analytics">
      <div v-if="refreshError" class="refresh-banner" role="alert">
        <AnIcon name="alert" :size="14" />
        <span>刷新失败，当前显示的是上次成功加载的数据：{{ refreshError }}</span>
        <button type="button" :disabled="loading" @click="loadAnalytics">重试刷新</button>
      </div>

      <CopilotPanel
        ref="assistant"
        :student-id="studentId"
        :weakest="model.weakPoints[0]"
        :has-graded-data="model.hasGradedData"
        @analytics-updated="onAnalyticsUpdated"
      />
      <KpiCards
        :completed-videos="profile?.completedVideoCount ?? 0"
        :total-videos="profile?.totalVideoCount ?? 0"
        :accuracy="profile?.overallAccuracy ?? null"
        :practice-accuracy="profile?.practiceAccuracy ?? null"
        :exam-accuracy="profile?.examAccuracy ?? null"
        :subjective-avg-score="profile?.subjectiveAvgScore ?? null"
        :course-count="profile?.purchasedCourseCount ?? 0"
      />

      <section v-if="!model.hasGradedData" class="an-panel an-empty">
        <span class="an-empty__icon"><AnIcon name="trend" :size="22" /></span>
        <h2 class="an-empty__title">从第一次练习开始</h2>
        <p class="an-empty__desc">提交练习后，在这里查看正确率趋势和复习重点。</p>
        <RouterLink to="/practice" class="an-btn an-btn--primary">去练习 <AnIcon name="arrow" :size="15" /></RouterLink>
      </section>
      <div v-else class="analysis-grid">
        <TrendPanel
          v-model="selectedIds"
          class="grid-trend"
          :chapters="model.chapters"
          :catalog="model.catalog"
          :range="range"
          :range-label="rangeLabel"
          @reset-range="setRange('all')"
          @change-range="setRange"
        />
        <WeakPanel
          class="grid-weak"
          :weak-points="model.weakPoints"
          :has-graded-data="model.hasGradedData"
          @ask="askAbout"
          @open-detail="openDetail"
        />
        <ChapterTable
          class="grid-table"
          :chapters="model.chapters"
          :range="range"
          :range-label="rangeLabel"
          @open-detail="openDetail"
          @reset-range="setRange('all')"
        />
      </div>

      <ChapterDetailDrawer
        :open="drawerOpen"
        :chapter="detailChapter"
        :weak="detailWeak"
        :range-label="rangeLabel"
        @ask="askAbout"
        @close="closeDrawer"
      />
    </template>
  </div>
</template>
