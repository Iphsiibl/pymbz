import { test } from 'node:test'
import assert from 'node:assert/strict'

import {
  DEFAULT_QUICK_QUESTIONS,
  buildAnalyticsModel,
  buildProblemTags,
  buildSparkline,
  chapterQuestion,
  escapeHtml,
  filterTrendByRange,
  formatDateKey,
  formatDateKeyFull,
  formatPercent,
  formatPointDelta,
  formatScore,
  getTodayKey,
  mergeQuickQuestions,
  percentValue,
  pickDefaultChapterIds,
  progressWidth,
  shiftDateKey,
} from '../src/views/analytics/model.js'

const TODAY = '2026-12-14'

const sampleTrend = [
  { chapterId: 'a', chapterTitle: 'A 算法', date: '2026-11-10', accuracy: 0.2 },
  { chapterId: 'a', chapterTitle: 'A 算法', date: '2026-12-01', accuracy: 0.4 },
  { chapterId: 'a', chapterTitle: 'A 算法', date: '2026-12-05', accuracy: 0.7 },
  { chapterId: 'b', chapterTitle: 'B 数据', date: '2026-12-10', accuracy: 0.8 },
  { chapterId: 'c', chapterTitle: 'C 网络', date: '2026-12-02', accuracy: 0.7 },
  { chapterId: 'c', chapterTitle: 'C 网络', date: '2026-12-09', accuracy: 0.55 },
]

const sampleAnalytics = {
  profile: { overallAccuracy: 0.5 },
  trend: sampleTrend,
  weakPoints: [{ chapterId: 'a', chapterTitle: 'A 算法', accuracy: 0.5, advice: '复习 A' }],
  breakdown: {
    practice: { weakPoints: [{ chapterId: 'a' }] },
    exam: { weakPoints: [{ chapterId: 'a' }] },
    overall: { answeredCount: 12 },
  },
}

test('百分比、百分点与缺失值格式', () => {
  assert.equal(formatPercent(0.5153), '52%')
  assert.equal(formatPercent(0.5153, 1), '51.5%')
  assert.equal(formatPercent(null), '—')
  assert.equal(formatPercent(undefined), '—')
  assert.equal(formatPercent(Number.NaN), '—')
  assert.equal(percentValue(0.456, 1), 45.6)
  assert.equal(percentValue(null), null)
  assert.equal(progressWidth(1.4), '100%')
  assert.equal(progressWidth(-1), '0%')
  assert.equal(progressWidth(null), '0%')
  assert.equal(formatPointDelta(0.123), '+12 pt')
  assert.equal(formatPointDelta(-0.02), '−2 pt')
  assert.equal(formatPointDelta(-0.02, '个百分点'), '−2 个百分点')
  assert.equal(formatPointDelta(0), '0 pt')
  assert.equal(formatPointDelta(null), '—')
  assert.equal(formatScore(70.08), '70.1')
  assert.equal(formatScore(null), '—')
})

test('日期键格式化与公历加减', () => {
  assert.equal(formatDateKey('2026-12-14'), '12月14日')
  assert.equal(formatDateKeyFull('2026-12-14'), '2026年12月14日')
  assert.equal(formatDateKey('bad'), '—')
  assert.equal(shiftDateKey('2026-12-14', -29), '2026-11-15')
  assert.equal(shiftDateKey('2026-12-14', 1), '2026-12-15')
  assert.equal(shiftDateKey('2024-03-01', -1), '2024-02-29')
  assert.equal(shiftDateKey('2026-02-30', 1), '')
  assert.equal(getTodayKey(new Date(2026, 11, 14, 8, 30)), '2026-12-14')
})

test('时间范围按自然日含边界过滤，不补未来与范围外数据', () => {
  const trend = [
    { chapterId: 'x', chapterTitle: 'X', date: '2026-11-14', accuracy: 0.5 },
    { chapterId: 'x', chapterTitle: 'X', date: '2026-11-15', accuracy: 0.5 },
    { chapterId: 'x', chapterTitle: 'X', date: '2026-12-14', accuracy: 0.5 },
    { chapterId: 'x', chapterTitle: 'X', date: '2026-12-15', accuracy: 0.5 },
    { chapterId: 'x', chapterTitle: 'X', date: 'not-a-date', accuracy: 0.5 },
  ]
  assert.deepEqual(
    filterTrendByRange(trend, '30d', TODAY).map((point) => point.date),
    ['2026-11-15', '2026-12-14'],
  )
  assert.equal(filterTrendByRange(trend, 'all', TODAY).length, 4)
  // 90d 不排除未来日期，但排除无效日期和 90 天之前的日期
  assert.equal(filterTrendByRange(trend, '90d', TODAY).length, 3)
  assert.equal(filterTrendByRange(null, 'all', TODAY).length, 0)
})

test('章节模型：趋势、变化、样本状态与稳定配色', () => {
  const model = buildAnalyticsModel(sampleAnalytics, { range: '30d', today: TODAY })
  assert.deepEqual(
    model.chapters.map((chapter) => chapter.id),
    ['b', 'c', 'a'],
  )
  const byId = new Map(model.chapters.map((chapter) => [chapter.id, chapter]))
  const a = byId.get('a')
  const b = byId.get('b')
  const c = byId.get('c')

  assert.equal(a.days, 2)
  assert.equal(a.latestAccuracy, 0.7)
  assert.equal(a.delta, 0.3)
  assert.equal(a.status.key, 'priority')
  assert.equal(a.isWeak, true)
  assert.equal(a.weakAdvice, '复习 A')
  assert.deepEqual(a.problemTags, [{ label: '练习与考试均薄弱', tone: 'danger' }])

  assert.equal(b.days, 1)
  assert.equal(b.delta, null)
  assert.equal(b.status.key, 'sparse')
  assert.equal(b.status.label, '样本较少')

  assert.equal(c.days, 2)
  assert.equal(c.delta, -0.15)
  assert.equal(c.status.key, 'watch')
  assert.equal(c.latestDate, '2026-12-09')

  const full = buildAnalyticsModel(sampleAnalytics, { range: 'all', today: TODAY })
  assert.equal(full.chapters.find((chapter) => chapter.id === 'a').days, 3)
  // 时间范围变化不改变章节配色
  const fullColor = new Map(full.catalog.map((item) => [item.id, item.color]))
  assert.equal(a.color, fullColor.get('a'))
  assert.equal(c.color, fullColor.get('c'))
})

test('薄弱章节按正确率升序，维度标签来自真实 breakdown', () => {
  const analytics = {
    trend: sampleTrend,
    weakPoints: [
      { chapterId: 'c', chapterTitle: 'C 网络', accuracy: 0.52, advice: 'C 建议' },
      { chapterId: 'a', chapterTitle: 'A 算法', accuracy: 0.31, advice: 'A 建议' },
    ],
    breakdown: {
      practice: { weakPoints: [{ chapterId: 'a' }] },
      exam: { weakPoints: [{ chapterId: 'c' }] },
      overall: { answeredCount: 5 },
    },
  }
  const model = buildAnalyticsModel(analytics, { range: 'all', today: TODAY })
  assert.deepEqual(
    model.weakPoints.map((item) => item.chapterId),
    ['a', 'c'],
  )
  assert.deepEqual(model.weakPoints[0].problemTags, [{ label: '练习薄弱', tone: 'warn' }])
  assert.deepEqual(model.weakPoints[1].problemTags, [{ label: '考试薄弱', tone: 'info' }])
  assert.equal(model.answeredCount, 5)
  assert.equal(model.hasGradedData, true)
})

test('缺失维度时给出不编造的问题标签，并处理空数据', () => {
  assert.deepEqual(buildProblemTags(false, false), [
    { label: '累计低于 60%', tone: 'danger' },
  ])
  const empty = buildAnalyticsModel(null, { range: 'all', today: TODAY })
  assert.deepEqual(empty.chapters, [])
  assert.deepEqual(empty.weakPoints, [])
  assert.equal(empty.hasTrendData, false)
  assert.equal(empty.hasGradedData, false)
  assert.equal(empty.answeredCount, null)
})

test('默认展示最近有观测的至多 3 个章节', () => {
  const chapters = [
    { id: 'old', name: '旧章节', latestDate: '2026-11-01', latestAccuracy: 0.4, observations: [{}] },
    { id: 'new1', name: '新章节一', latestDate: '2026-12-10', latestAccuracy: 0.5, observations: [{}] },
    { id: 'new2', name: '新章节二', latestDate: '2026-12-09', latestAccuracy: 0.7, observations: [{}] },
    { id: 'new3', name: '新章节三', latestDate: '2026-12-08', latestAccuracy: 0.6, observations: [{}] },
    { id: 'empty', name: '无观测', latestDate: '', latestAccuracy: null, observations: [] },
  ]
  assert.deepEqual(pickDefaultChapterIds(chapters), ['new1', 'new2', 'new3'])
  assert.deepEqual(pickDefaultChapterIds(chapters, 1), ['new1'])
  assert.deepEqual(pickDefaultChapterIds(null), [])
})

test('快捷问题回退与去重不修改默认列表', () => {
  assert.deepEqual(mergeQuickQuestions([]), DEFAULT_QUICK_QUESTIONS)
  assert.deepEqual(mergeQuickQuestions(null), DEFAULT_QUICK_QUESTIONS)
  assert.deepEqual(mergeQuickQuestions([' 问一 ', '', '问一', '问二']), ['问一', '问二'])
  const copy = mergeQuickQuestions([])
  copy.push('额外问题')
  assert.equal(DEFAULT_QUICK_QUESTIONS.includes('额外问题'), false)
})

test('HTML 转义与迷你走势只用真实观测点', () => {
  assert.equal(escapeHtml('<img src=x onerror="a">'), '&lt;img src=x onerror=&quot;a&quot;&gt;')
  const single = buildSparkline([{ date: '2026-12-01', accuracy: 1 }])
  assert.equal(single.hasLine, false)
  assert.equal(single.hasPoints, true)
  assert.equal(single.lastX, 44)
  assert.equal(single.lastY, 4)
  const line = buildSparkline([
    { date: '2026-12-01', accuracy: 0 },
    { date: '2026-12-03', accuracy: 1 },
  ])
  assert.equal(line.hasLine, true)
  assert.equal(line.polyline, '4,24 84,4')
  const empty = buildSparkline([])
  assert.deepEqual(empty, { polyline: '', lastX: 0, lastY: 0, hasPoints: false, hasLine: false })
})

test('章节追问只在有章节和提问时带上章节名称', () => {
  assert.equal(chapterQuestion(' Vue 入门 ', ' 怎么复习？ '), '关于「Vue 入门」，怎么复习？')
  assert.equal(chapterQuestion(null, ' 生成计划 '), '生成计划')
  assert.equal(chapterQuestion('Vue 入门', '  '), '')
})
