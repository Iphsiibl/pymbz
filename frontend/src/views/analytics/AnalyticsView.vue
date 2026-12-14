<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import * as echarts from 'echarts'

import { chatWithAnalyticsAgent, fetchStudentAnalytics } from '@/api/analytics'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()
const studentId = computed(() => auth.user?.studentId || auth.user?.student_id || auth.studentId || '')

const analytics = ref(null)
const loading = ref(false)
const errorMessage = ref('')
const chartElement = ref(null)
const agentLoading = ref(false)
const question = ref('')
const conversationId = ref('')
const quickQuestions = ref([])
const messages = ref([])
let chart = null

// —— 掌握度趋势：章节折叠选择器 ——
// 同屏折线超过 4~5 条会互相遮挡（业界共识），默认只显示最近学习的章节，
// 其余章节折叠进「章节」选择器按需打开；颜色按章节固定，筛选时不漂移。
const SERIES_COLORS = ['#4E79A7', '#F28E2B', '#59A14F', '#E15759', '#76B7B2', '#EDC949', '#B07AA1', '#8CD17D']
const DEFAULT_VISIBLE_COUNT = 3
const RING_CIRCUMFERENCE = 2 * Math.PI * 30 // 学习进度环：viewBox 72、r=30 的周长

const chapters = ref([]) // 全部章节：{ id, name, data, latestAt, latestAccuracy, color }
const selectedIds = ref([]) // 当前展示的章节 id
const pickerOpen = ref(false) // 折叠选择器展开状态
const pickerRoot = ref(null)
const ringOffset = ref(RING_CIRCUMFERENCE) // 进度环当前偏移，初始为空环，数据到位后过渡到目标值

const profile = computed(() => analytics.value?.profile || null)
const trend = computed(() => analytics.value?.trend || [])
const weakPoints = computed(() => analytics.value?.weakPoints || [])
const visibleChapters = computed(() => chapters.value.filter((chapter) => selectedIds.value.includes(chapter.id)))
const accuracyText = computed(() => {
  const value = profile.value?.overallAccuracy
  return value === null || value === undefined ? '暂无数据' : `${Math.round(value * 100)}%`
})
const subjectiveScoreText = computed(() => {
  const value = profile.value?.subjectiveAvgScore
  return value === null || value === undefined ? '暂无数据' : `${value}`
})
// 日期作主视觉（12月14日），年份与时间降级为辅助信息
const lastActivity = computed(() => {
  const value = profile.value?.lastActiveAt
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return {
    dateText: `${date.getMonth() + 1}月${date.getDate()}日`,
    metaText: `${date.getFullYear()}年 · ${date.toLocaleTimeString('zh-CN', { timeStyle: 'short' })}`,
  }
})
// 视频完成度：跨全部已购课程聚合，课程再多也只是一个环
const videoProgress = computed(() => {
  const done = profile.value?.completedVideoCount
  const total = profile.value?.totalVideoCount
  if (total == null || total <= 0 || done == null) return { pct: null, done: null, total: null }
  return { pct: Math.min(100, Math.round((done / total) * 100)), done, total }
})

function defaultSelection(list) {
  // ≤4 个章节全显；更多则只显示最近学习的 3 个，保证初始视图清爽
  if (list.length <= DEFAULT_VISIBLE_COUNT + 1) return list.map((chapter) => chapter.id)
  return list.slice(0, DEFAULT_VISIBLE_COUNT).map((chapter) => chapter.id)
}

function buildChapters() {
  const groups = new Map()
  for (const point of trend.value) {
    if (!groups.has(point.chapterId)) {
      groups.set(point.chapterId, { id: point.chapterId, name: point.chapterTitle, data: [] })
    }
    groups.get(point.chapterId).data.push([point.date, Math.round(point.accuracy * 100)])
  }
  const list = [...groups.values()]
  for (const group of list) {
    group.data.sort((a, b) => new Date(a[0]).getTime() - new Date(b[0]).getTime())
    const last = group.data[group.data.length - 1]
    group.latestAt = last?.[0] ?? 0
    group.latestAccuracy = last?.[1] ?? 0
  }
  // 最近在学的章节排前面，默认展示的就是它们
  list.sort(
    (a, b) =>
      new Date(b.latestAt).getTime() - new Date(a.latestAt).getTime() || a.name.localeCompare(b.name),
  )
  list.forEach((group, index) => {
    group.color = SERIES_COLORS[index % SERIES_COLORS.length]
  })
  chapters.value = list
  selectedIds.value = defaultSelection(list)
}

function isSelected(id) {
  return selectedIds.value.includes(id)
}

function toggleChapter(id) {
  selectedIds.value = isSelected(id)
    ? selectedIds.value.filter((item) => item !== id)
    : [...selectedIds.value, id]
}

function selectAllChapters() {
  selectedIds.value = chapters.value.map((chapter) => chapter.id)
}

function resetSelection() {
  selectedIds.value = defaultSelection(chapters.value)
}

// 悬停 chip / 选择器行：高亮对应折线、其余置灰（ECharts 内置 focus，不重渲染图表）
function focusChapter(id) {
  if (!chart || !isSelected(id)) return
  chart.dispatchAction({ type: 'highlight', seriesId: id })
}

function blurChapter(id) {
  if (!chart) return
  chart.dispatchAction({ type: 'downplay', seriesId: id })
}

function closePickerOnOutside(event) {
  if (pickerOpen.value && !pickerRoot.value?.contains(event.target)) pickerOpen.value = false
}

function closePickerOnEsc(event) {
  if (event.key === 'Escape') pickerOpen.value = false
}

function initChart() {
  if (!chartElement.value) return
  chart ||= echarts.init(chartElement.value)
  chart.setOption(
    {
      tooltip: { trigger: 'axis', valueFormatter: (value) => `${value}%` },
      grid: { left: 48, right: 20, top: 24, bottom: 24 },
      xAxis: { type: 'time', axisLabel: { hideOverlap: true } },
      yAxis: { type: 'value', min: 0, max: 100, axisLabel: { formatter: '{value}%' } },
      animationDurationUpdate: 200,
      series: visibleChapters.value.map((chapter) => ({
        id: chapter.id,
        name: chapter.name,
        type: 'line',
        smooth: true,
        symbolSize: 8,
        data: chapter.data,
        lineStyle: { color: chapter.color, width: 2.5 },
        itemStyle: { color: chapter.color },
        emphasis: { focus: 'series', blurScope: 'coordinateSystem' },
        blur: { lineStyle: { opacity: 0.12 }, itemStyle: { opacity: 0.15 } },
      })),
    },
    true,
  )
}

async function rebuildChart() {
  buildChapters()
  await nextTick()
  if (trend.value.length) initChart()
}

async function loadAnalytics() {
  if (!studentId.value) {
    errorMessage.value = '当前登录账号没有关联学员编号，请重新登录或联系管理员。'
    return
  }
  loading.value = true
  errorMessage.value = ''
  try {
    analytics.value = await fetchStudentAnalytics(studentId.value)
  } catch (error) {
    errorMessage.value = error?.message || '学情数据加载失败，请稍后重试。'
  } finally {
    loading.value = false
  }
}

function makeConversationId() {
  if (globalThis.crypto?.randomUUID) return `analytics-${globalThis.crypto.randomUUID()}`
  return `analytics-${Date.now()}-${Math.random().toString(36).slice(2)}`
}

async function askAgent(message = question.value.trim(), includeAnalytics = false) {
  if (!studentId.value || agentLoading.value) return
  if (message) messages.value.push({ role: 'user', text: message })
  agentLoading.value = true
  const payload = {
    studentId: studentId.value,
    conversationId: conversationId.value || (conversationId.value = makeConversationId()),
    includeAnalytics,
  }
  if (message) payload.message = message
  question.value = ''
  try {
    const result = await chatWithAnalyticsAgent(payload)
    conversationId.value = result.conversationId || conversationId.value
    messages.value.push({ role: 'assistant', text: result.reply || '暂时没有生成诊断建议。' })
    quickQuestions.value = result.quickQuestions || []
    if (result.analytics) analytics.value = result.analytics
  } catch (error) {
    ElMessage.error(error?.message || '学情 Agent 暂时不可用，请稍后重试。')
    if (message) messages.value.pop()
  } finally {
    agentLoading.value = false
  }
}

function submitQuestion() {
  const text = question.value.trim()
  if (text) askAgent(text)
}

function useQuickQuestion(text) {
  askAgent(text)
}

function resizeChart() {
  chart?.resize()
}

watch(trend, rebuildChart)

watch(selectedIds, async () => {
  if (!trend.value.length) return
  await nextTick()
  chart?.resize()
  initChart()
})

// 进度环从空环过渡到目标值，刷新数据时重新播放
watch(
  videoProgress,
  async (progress) => {
    await nextTick()
    ringOffset.value = RING_CIRCUMFERENCE * (1 - (progress.pct ?? 0) / 100)
  },
  { immediate: true },
)

onMounted(() => {
  if (!auth.isLoggedIn) router.replace({ path: '/login', query: { redirect: '/analytics' } })
  else loadAnalytics()
  window.addEventListener('resize', resizeChart)
  document.addEventListener('pointerdown', closePickerOnOutside)
  document.addEventListener('keydown', closePickerOnEsc)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeChart)
  document.removeEventListener('pointerdown', closePickerOnOutside)
  document.removeEventListener('keydown', closePickerOnEsc)
  chart?.dispose()
  chart = null
})
</script>

<template>
  <main class="analytics-page">
    <header class="page-head">
      <div>
        <p class="eyebrow">LEARNING INSIGHTS</p>
        <h1>学情分析</h1>
        <p class="subtitle">基于已完成课程与已判分练习，查看学习进展和需要加强的章节。</p>
      </div>
      <button class="refresh" type="button" :disabled="loading" @click="loadAnalytics">
        {{ loading ? '更新中…' : '刷新数据' }}
      </button>
    </header>

    <section v-if="!auth.isLoggedIn" class="state-card">
      <h2>登录后查看学情</h2><p>请先登录学员账号。</p>
      <button class="primary" type="button" @click="router.push('/login')">前往登录</button>
    </section>
    <section v-else-if="loading && !analytics" class="state-card" aria-live="polite">正在加载学情数据…</section>
    <section v-else-if="errorMessage && !analytics" class="state-card state-card--error" role="alert">
      <h2>暂时无法显示学情</h2><p>{{ errorMessage }}</p>
      <button class="primary" type="button" @click="loadAnalytics">重试</button>
    </section>

    <template v-else-if="analytics">
      <section class="metrics" aria-label="学习画像">
        <article class="metric metric--hero" aria-label="学习进度">
          <div
            class="hero-ring"
            role="img"
            :aria-label="videoProgress.pct == null ? '视频完成度暂无数据' : `视频完成度 ${videoProgress.pct}%`"
          >
            <svg viewBox="0 0 72 72" aria-hidden="true">
              <circle class="ring-track" cx="36" cy="36" r="30" />
              <circle
                class="ring-fill"
                cx="36"
                cy="36"
                r="30"
                :style="{ strokeDasharray: RING_CIRCUMFERENCE, strokeDashoffset: ringOffset }"
              />
            </svg>
            <div class="ring-center">
              <strong>{{ videoProgress.pct == null ? '—' : `${videoProgress.pct}%` }}</strong>
              <span>视频完成</span>
            </div>
          </div>
          <div class="hero-stats">
            <div class="hero-stat">
              <span>已完成视频</span>
              <strong>
                {{ videoProgress.done ?? '—' }}<em v-if="videoProgress.total != null"> / {{ videoProgress.total }}</em>
              </strong>
            </div>
            <div class="hero-stat">
              <span>学习课程</span>
              <strong>{{ profile?.purchasedCourseCount ?? '—' }}<em> 门</em></strong>
            </div>
          </div>
        </article>
        <article class="metric"><span>综合正确率</span><strong>{{ accuracyText }}</strong><small>已判分作答</small></article>
        <article class="metric"><span>主观题均分</span><strong>{{ subjectiveScoreText }}</strong><small>论述 / 场景</small></article>
        <article class="metric metric--activity">
          <span>最近活跃时间</span>
          <strong>{{ lastActivity?.dateText ?? '暂无数据' }}</strong>
          <small v-if="lastActivity">{{ lastActivity.metaText }}</small>
        </article>
      </section>

      <section class="content-grid">
        <article ref="pickerRoot" class="panel trend-panel">
          <header class="panel-head trend-head">
            <div><h2>掌握度趋势</h2><p>按有章节归属且已判分的作答统计</p></div>
            <div v-if="chapters.length" class="picker">
              <button
                class="picker-trigger"
                type="button"
                :aria-expanded="pickerOpen"
                aria-label="选择展示的章节"
                @click="pickerOpen = !pickerOpen"
              >
                <span>章节 {{ selectedIds.length }}/{{ chapters.length }}</span>
                <span class="chev" :class="{ open: pickerOpen }" aria-hidden="true">▾</span>
              </button>
              <div v-if="pickerOpen" class="picker-menu" role="group" aria-label="选择展示的章节">
                <div class="picker-menu-head">
                  <span>选择要对比的章节</span>
                  <span class="picker-actions">
                    <button type="button" @click="selectAllChapters">全选</button>
                    <button type="button" @click="resetSelection">默认</button>
                  </span>
                </div>
                <div class="picker-list">
                  <button
                    v-for="chapter in chapters"
                    :key="chapter.id"
                    type="button"
                    class="picker-row"
                    :class="{ on: isSelected(chapter.id) }"
                    :aria-pressed="isSelected(chapter.id)"
                    @click="toggleChapter(chapter.id)"
                    @mouseenter="focusChapter(chapter.id)"
                    @mouseleave="blurChapter(chapter.id)"
                  >
                    <span class="box" aria-hidden="true">{{ isSelected(chapter.id) ? '✓' : '' }}</span>
                    <span class="dot" :style="{ background: chapter.color }" aria-hidden="true"></span>
                    <span class="name" :title="chapter.name">{{ chapter.name }}</span>
                    <span class="acc">最近 {{ chapter.latestAccuracy }}%</span>
                  </button>
                </div>
              </div>
            </div>
          </header>
          <div v-if="visibleChapters.length" class="chapter-chips" role="group" aria-label="当前展示的章节">
            <button
              v-for="chapter in visibleChapters"
              :key="chapter.id"
              type="button"
              class="chip"
              :aria-pressed="true"
              :title="`${chapter.name} · 点击隐藏该章节`"
              @click="toggleChapter(chapter.id)"
              @mouseenter="focusChapter(chapter.id)"
              @mouseleave="blurChapter(chapter.id)"
            >
              <span class="dot" :style="{ background: chapter.color }" aria-hidden="true"></span>
              <span class="chip-name">{{ chapter.name }}</span>
              <span class="chip-x" aria-hidden="true">×</span>
            </button>
          </div>
          <div
            v-show="trend.length && visibleChapters.length"
            ref="chartElement"
            class="chart"
            role="img"
            aria-label="各章节每日正确率趋势图"
          />
          <div v-if="!trend.length" class="empty">暂无趋势数据，完成并提交练习后会在这里展示。</div>
          <div v-else-if="!visibleChapters.length" class="empty">
            未选择任何章节，点右上角「章节」挑选要查看的科目。
          </div>
        </article>
        <article class="panel weak-panel">
          <header class="panel-head"><div><h2>需要加强</h2><p>低于 60% 的章节，最多展示 3 项</p></div></header>
          <div v-if="weakPoints.length" class="weak-list">
            <article v-for="item in weakPoints" :key="item.chapterId" class="weak-item">
              <div class="weak-item__top"><strong>{{ item.chapterTitle }}</strong><span>{{ Math.round(item.accuracy * 100) }}%</span></div>
              <p>{{ item.advice }}</p>
            </article>
          </div>
          <div v-else class="empty">暂无薄弱点数据。</div>
        </article>
      </section>

      <section class="panel agent-panel">
        <header class="panel-head agent-head">
          <div><h2>学习诊断助手</h2><p>针对当前学情进行分析或继续追问</p></div>
          <button class="outline" type="button" :disabled="agentLoading" @click="askAgent('', true)">
            {{ agentLoading ? '分析中…' : '生成整体诊断' }}
          </button>
        </header>
        <div v-if="messages.length" class="messages" aria-live="polite">
          <article v-for="(item, index) in messages" :key="index" class="message" :class="`message--${item.role}`">
            <strong>{{ item.role === 'user' ? '我' : '诊断助手' }}</strong><p>{{ item.text }}</p>
          </article>
        </div>
        <div v-if="quickQuestions.length" class="quick-questions" aria-label="建议追问">
          <button v-for="text in quickQuestions" :key="text" type="button" :disabled="agentLoading" @click="useQuickQuestion(text)">{{ text }}</button>
        </div>
        <form class="ask-form" @submit.prevent="submitQuestion">
          <input v-model="question" type="text" maxlength="500" placeholder="例如：我应该先复习哪个章节？" :disabled="agentLoading" />
          <button class="primary" type="submit" :disabled="agentLoading || !question.trim()">{{ agentLoading ? '发送中…' : '发送' }}</button>
        </form>
      </section>
    </template>
  </main>
</template>

<style scoped>
.analytics-page{max-width:1180px;margin:0 auto;padding:38px 24px 72px;color:var(--mbz-ink)}
.page-head{display:flex;align-items:flex-end;justify-content:space-between;gap:24px;margin-bottom:26px}.eyebrow{margin:0 0 8px;color:var(--mbz-brand);font-size:11px;font-weight:800;letter-spacing:2px}.page-head h1{margin:0;font-size:32px}.subtitle{margin:9px 0 0;color:var(--mbz-muted)}
button{font:inherit;cursor:pointer}.refresh,.outline{border:1px solid var(--mbz-brand);border-radius:999px;background:transparent;color:var(--mbz-brand);padding:10px 18px}.refresh:disabled,.outline:disabled{opacity:.55;cursor:wait}
.metrics {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 16px;
  margin-bottom: 18px;
}
.metric,.panel,.state-card{background:var(--mbz-surface);border:1px solid var(--mbz-line);border-radius:18px;box-shadow:var(--mbz-shadow-sm)}.metric{padding:20px;min-height:126px}.metric span,.metric small{display:block;color:var(--mbz-muted);font-size:13px}
.metric strong {
  display: block;
  margin: 15px 0 3px;
  color: var(--mbz-brand);
  font-size: clamp(24px, 2.6vw, 30px);
}
/* —— 学习进度大卡：进度环 + 聚合统计，课程数量再多也只是计数与一个总环 —— */
.metric--hero{grid-column:span 2;display:flex;align-items:center;gap:20px}
.hero-ring{position:relative;width:88px;height:88px;flex:none}
.hero-ring svg{display:block;width:100%;height:100%;transform:rotate(-90deg)}
.ring-track,.ring-fill{fill:none;stroke-width:7}
.ring-track{stroke:var(--mbz-line)}
.ring-fill{stroke:var(--mbz-brand);stroke-linecap:round;transition:stroke-dashoffset .9s ease}
.ring-center{position:absolute;inset:0;display:grid;align-content:center;justify-items:center;text-align:center}
.ring-center strong{margin:0;color:var(--mbz-brand);font-size:22px;line-height:1}
.ring-center span{margin-top:4px;color:var(--mbz-muted);font-size:11px}
.hero-stats{display:grid;gap:14px;min-width:0}
.hero-stat span{display:block;color:var(--mbz-muted);font-size:12px}
.hero-stat strong{margin:5px 0 0;color:var(--mbz-ink);font-size:clamp(22px,2.2vw,26px);line-height:1.1;white-space:nowrap}
.hero-stat em{color:var(--mbz-muted);font-size:14px;font-style:normal;font-weight:600}
.metric--activity strong{font-size:clamp(22px,2.2vw,26px);white-space:nowrap}
.content-grid{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(300px,1fr);gap:18px}.panel{padding:22px;margin-bottom:18px;min-width:0}.panel-head{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:14px}.panel-head h2{margin:0;font-size:19px}.panel-head p{margin:6px 0 0;color:var(--mbz-muted);font-size:13px}.chart{width:100%;height:310px}.empty{display:grid;min-height:180px;place-items:center;text-align:center;color:var(--mbz-muted);font-size:14px;padding:20px}.weak-list{display:grid;gap:12px}.weak-item{border:1px solid var(--mbz-line);border-radius:12px;padding:14px}.weak-item__top{display:flex;justify-content:space-between;gap:12px}.weak-item__top span{color:#a74f3d;font-weight:700}.weak-item p{margin:9px 0 0;color:var(--mbz-muted);font-size:14px;line-height:1.65}.agent-panel{margin-top:0}.agent-head{align-items:center}.messages{display:grid;gap:10px;max-height:360px;overflow:auto;margin:16px 0}.message{max-width:88%;padding:12px 15px;border-radius:14px;background:#f2f5f3}.message--user{justify-self:end;background:#e3f0ed}.message strong{font-size:12px;color:var(--mbz-brand)}.message p{margin:5px 0 0;white-space:pre-wrap;line-height:1.65}.quick-questions{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}.quick-questions button{border:1px solid var(--mbz-line);border-radius:999px;padding:7px 12px;background:white;color:var(--mbz-muted);font-size:13px}.ask-form{display:flex;gap:10px}.ask-form input{flex:1;min-width:0;border:1px solid var(--mbz-line);border-radius:10px;padding:12px 14px;font:inherit}.primary{border:0;border-radius:10px;background:var(--mbz-brand);color:white;padding:10px 18px}.primary:disabled{opacity:.5;cursor:not-allowed}.state-card{padding:32px;text-align:center;color:var(--mbz-muted)}.state-card h2{margin-top:0;color:var(--mbz-ink)}.state-card--error{border-color:#e6b8ab}

/* —— 章节折叠选择器 —— */
.trend-head{flex-wrap:wrap}
.picker{position:relative}
.picker-trigger{display:inline-flex;align-items:center;gap:7px;border:1px solid var(--mbz-line);border-radius:999px;background:#fff;color:var(--mbz-ink);padding:8px 14px;font-size:13px;font-weight:700}
.picker-trigger:hover{border-color:var(--mbz-brand);color:var(--mbz-brand)}
.picker-trigger:focus-visible,.picker-row:focus-visible,.chip:focus-visible,.picker-actions button:focus-visible{outline:2px solid var(--mbz-brand);outline-offset:2px}
.chev{color:var(--mbz-muted);font-size:11px;transition:transform .18s ease}
.chev.open{transform:rotate(180deg)}
.picker-menu{position:absolute;right:0;top:calc(100% + 8px);z-index:30;width:min(340px,calc(100vw - 48px));background:var(--mbz-surface);border:1px solid var(--mbz-line);border-radius:14px;box-shadow:0 12px 32px rgba(15,42,29,.14);padding:10px}
.picker-menu-head{display:flex;justify-content:space-between;align-items:center;gap:12px;padding:2px 6px 10px;color:var(--mbz-muted);font-size:13px}
.picker-actions{display:flex;gap:6px}
.picker-actions button{border:1px solid var(--mbz-line);border-radius:999px;background:#fff;color:var(--mbz-ink);padding:3px 11px;font-size:12px}
.picker-actions button:hover{border-color:var(--mbz-brand);color:var(--mbz-brand)}
.picker-list{display:grid;gap:2px;max-height:260px;overflow:auto}
.picker-row{display:flex;align-items:center;gap:9px;width:100%;min-width:0;border:0;border-radius:9px;background:transparent;color:var(--mbz-ink);padding:9px 8px;font:inherit;text-align:left}
.picker-row:hover{background:#f2f6f3}
.picker-row .box{display:grid;place-items:center;width:17px;height:17px;flex:none;border:1.5px solid #c7d2cb;border-radius:5px;color:#fff;font-size:12px;line-height:1}
.picker-row.on .box{background:var(--mbz-brand);border-color:var(--mbz-brand)}
.picker-row .dot{width:9px;height:9px;border-radius:50%;flex:none}
.picker-row .name{flex:1;min-width:0;overflow:hidden;text-overflow:ellipsis;white-space:nowrap;font-size:13px}
.picker-row .acc{flex:none;color:var(--mbz-muted);font-size:12px;white-space:nowrap}
.chapter-chips{display:flex;flex-wrap:wrap;gap:8px;margin:-2px 0 14px}
.chip{display:inline-flex;align-items:center;gap:7px;max-width:100%;border:1px solid var(--mbz-line);border-radius:999px;background:#fff;color:var(--mbz-ink);padding:5px 11px 5px 10px;font-size:12.5px}
.chip:hover{border-color:var(--mbz-brand);color:var(--mbz-brand)}
.chip .dot{width:8px;height:8px;border-radius:50%;flex:none}
.chip-name{max-width:180px;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
.chip-x{color:var(--mbz-muted);font-size:13px;line-height:1}
@media (max-width: 1000px) {
  .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
  .metric--hero { grid-column: 1 / -1; }
  .metrics .metric--activity {
    grid-column: 1 / -1;
    display: grid;
    grid-template-columns: 1fr auto;
    align-items: center;
    min-height: 0;
    gap: 4px 12px;
  }
  .metric--activity strong {
    grid-column: 2;
    grid-row: 1 / 3;
    margin: 0;
  }
}
@media(max-width:850px){.content-grid{grid-template-columns:1fr}}@media(max-width:560px){.analytics-page{padding:24px 14px 48px}.page-head{align-items:flex-start;flex-direction:column}.page-head h1{font-size:26px}.metrics{gap:10px}.metric{padding:15px;min-height:112px}.metric strong{font-size:24px}.panel{padding:16px}.chart{height:260px}.ask-form{align-items:stretch;flex-direction:column}.ask-form button{min-height:42px}.picker-menu{width:min(320px,calc(100vw - 56px))}}
</style>
