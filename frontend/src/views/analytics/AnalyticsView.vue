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

const profile = computed(() => analytics.value?.profile || null)
const trend = computed(() => analytics.value?.trend || [])
const weakPoints = computed(() => analytics.value?.weakPoints || [])
const accuracyText = computed(() => {
  const value = profile.value?.overallAccuracy
  return value === null || value === undefined ? '暂无数据' : `${Math.round(value * 100)}%`
})
const subjectiveScoreText = computed(() => {
  const value = profile.value?.subjectiveAvgScore
  return value === null || value === undefined ? '暂无数据' : `${value}`
})
const lastActivity = computed(() => {
  const value = profile.value?.lastActiveAt
  if (!value) return null
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return null
  return {
    time: date.toLocaleTimeString('zh-CN', { timeStyle: 'short' }),
    date: date.toLocaleDateString('zh-CN', { dateStyle: 'medium' }),
  }
})

function initChart() {
  if (!chartElement.value) return
  chart ||= echarts.init(chartElement.value)
  const groups = new Map()
  for (const point of trend.value) {
    if (!groups.has(point.chapterId)) groups.set(point.chapterId, { name: point.chapterTitle, data: [] })
    groups.get(point.chapterId).data.push([point.date, Math.round(point.accuracy * 100)])
  }
  chart.setOption({
    tooltip: { trigger: 'axis', valueFormatter: (value) => `${value}%` },
    legend: { type: 'scroll', bottom: 0 },
    grid: { left: 48, right: 20, top: 24, bottom: 56 },
    xAxis: { type: 'time', axisLabel: { hideOverlap: true } },
    yAxis: { type: 'value', min: 0, max: 100, axisLabel: { formatter: '{value}%' } },
    series: [...groups.values()].map((group) => ({
      name: group.name,
      type: 'line',
      smooth: true,
      symbolSize: 8,
      data: group.data,
    })),
  }, true)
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
    await nextTick()
    if (trend.value.length) initChart()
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
    if (result.analytics) {
      analytics.value = result.analytics
      await nextTick()
      if (trend.value.length) initChart()
    }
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

watch(trend, async () => {
  if (analytics.value && trend.value.length) {
    await nextTick()
    initChart()
  }
})

onMounted(() => {
  if (!auth.isLoggedIn) router.replace({ path: '/login', query: { redirect: '/analytics' } })
  else loadAnalytics()
  window.addEventListener('resize', resizeChart)
})
onBeforeUnmount(() => {
  window.removeEventListener('resize', resizeChart)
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
        <article class="metric"><span>学习课程数</span><strong>{{ profile?.purchasedCourseCount ?? '暂无数据' }}</strong><small>门</small></article>
        <article class="metric"><span>已完成视频</span><strong>{{ profile?.completedVideoCount ?? '暂无数据' }}</strong><small v-if="profile?.totalVideoCount != null">/ {{ profile.totalVideoCount }} 个视频</small></article>
        <article class="metric"><span>综合正确率</span><strong>{{ accuracyText }}</strong><small>已判分作答</small></article>
        <article class="metric"><span>主观题均分</span><strong>{{ subjectiveScoreText }}</strong><small>论述 / 场景</small></article>
        <article class="metric metric--activity">
          <span>最近活跃时间</span>
          <strong>{{ lastActivity?.time ?? '暂无数据' }}</strong>
          <small v-if="lastActivity">{{ lastActivity.date }}</small>
        </article>
      </section>

      <section class="content-grid">
        <article class="panel trend-panel">
          <header class="panel-head"><div><h2>掌握度趋势</h2><p>按有章节归属且已判分的作答统计</p></div></header>
          <div v-if="trend.length" ref="chartElement" class="chart" role="img" aria-label="各章节每日正确率趋势图" />
          <div v-else class="empty">暂无趋势数据，完成并提交练习后会在这里展示。</div>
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
.content-grid{display:grid;grid-template-columns:minmax(0,1.55fr) minmax(300px,1fr);gap:18px}.panel{padding:22px;margin-bottom:18px;min-width:0}.panel-head{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:14px}.panel-head h2{margin:0;font-size:19px}.panel-head p{margin:6px 0 0;color:var(--mbz-muted);font-size:13px}.chart{width:100%;height:310px}.empty{display:grid;min-height:180px;place-items:center;text-align:center;color:var(--mbz-muted);font-size:14px;padding:20px}.weak-list{display:grid;gap:12px}.weak-item{border:1px solid var(--mbz-line);border-radius:12px;padding:14px}.weak-item__top{display:flex;justify-content:space-between;gap:12px}.weak-item__top span{color:#a74f3d;font-weight:700}.weak-item p{margin:9px 0 0;color:var(--mbz-muted);font-size:14px;line-height:1.65}.agent-panel{margin-top:0}.agent-head{align-items:center}.messages{display:grid;gap:10px;max-height:360px;overflow:auto;margin:16px 0}.message{max-width:88%;padding:12px 15px;border-radius:14px;background:#f2f5f3}.message--user{justify-self:end;background:#e3f0ed}.message strong{font-size:12px;color:var(--mbz-brand)}.message p{margin:5px 0 0;white-space:pre-wrap;line-height:1.65}.quick-questions{display:flex;flex-wrap:wrap;gap:8px;margin:14px 0}.quick-questions button{border:1px solid var(--mbz-line);border-radius:999px;padding:7px 12px;background:white;color:var(--mbz-muted);font-size:13px}.ask-form{display:flex;gap:10px}.ask-form input{flex:1;min-width:0;border:1px solid var(--mbz-line);border-radius:10px;padding:12px 14px;font:inherit}.primary{border:0;border-radius:10px;background:var(--mbz-brand);color:white;padding:10px 18px}.primary:disabled{opacity:.5;cursor:not-allowed}.state-card{padding:32px;text-align:center;color:var(--mbz-muted)}.state-card h2{margin-top:0;color:var(--mbz-ink)}.state-card--error{border-color:#e6b8ab}
@media (max-width: 1000px) {
  .metrics { grid-template-columns: repeat(2, minmax(0, 1fr)); }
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
@media(max-width:850px){.content-grid{grid-template-columns:1fr}}@media(max-width:560px){.analytics-page{padding:24px 14px 48px}.page-head{align-items:flex-start;flex-direction:column}.page-head h1{font-size:26px}.metrics{gap:10px}.metric{padding:15px;min-height:112px}.metric strong{font-size:24px}.panel{padding:16px}.chart{height:260px}.ask-form{align-items:stretch;flex-direction:column}.ask-form button{min-height:42px}}
</style>
