/**
 * 学情分析页的数据口径与格式化工具（纯函数，便于单测）。
 *
 * 口径提醒：
 * - 趋势与章节明细来自 `trend`：按章节 × 自然日聚合的已判分作答正确率；
 * - 核心指标与薄弱章节为全部时间累计，不随页面的时间范围筛选变化；
 * - 没有观测的日期不补 0，也不为没有观测数据的章节编造数值。
 */

export const WEAK_THRESHOLD = 0.6
export const WEAK_THRESHOLD_PERCENT = 60
export const DEFAULT_VISIBLE_CHAPTERS = 3
export const MAX_WEAK_POINTS = 3

export const CHART_COLORS = [
  '#e8590c',
  '#2563eb',
  '#0f766e',
  '#7c3aed',
  '#b45309',
  '#be185d',
  '#0369a1',
  '#4d7c0f',
]

export const TIME_RANGES = [
  { value: 'all', label: '全部时间' },
  { value: '30d', label: '近 30 天' },
  { value: '90d', label: '近 90 天' },
]

export const DEFAULT_QUICK_QUESTIONS = [
  '我应该优先复习哪个章节？',
  '帮我分析当前的薄弱知识点。',
  '帮我制定一周复习计划。',
  '根据当前学情制定复习计划。',
]

const DAY_MS = 86400000

export function isFiniteNumber(value) {
  return typeof value === 'number' && Number.isFinite(value)
}

export function clamp01(value) {
  if (!isFiniteNumber(value)) return 0
  return Math.min(1, Math.max(0, value))
}

export function rangeLabel(range) {
  return TIME_RANGES.find((item) => item.value === range)?.label || '全部时间'
}

function pad2(value) {
  return String(value).padStart(2, '0')
}

function parseDateKey(dateKey) {
  if (typeof dateKey !== 'string') return null
  const match = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dateKey)
  if (!match) return null
  const year = Number(match[1])
  const month = Number(match[2])
  const day = Number(match[3])
  const utcMs = Date.UTC(year, month - 1, day)
  const check = new Date(utcMs)
  if (
    check.getUTCFullYear() !== year ||
    check.getUTCMonth() !== month - 1 ||
    check.getUTCDate() !== day
  ) {
    return null
  }
  return { year, month, day, utcMs }
}

/** 本地时区下的今天，YYYY-MM-DD */
export function getTodayKey(now = new Date()) {
  const date = now instanceof Date ? now : new Date(now)
  if (Number.isNaN(date.getTime())) return ''
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`
}

/** 纯公历日加减，不经过本地时区，避免 DST 造成偏移。 */
export function shiftDateKey(dateKey, days) {
  const parsed = parseDateKey(dateKey)
  if (!parsed || !Number.isFinite(days)) return ''
  const shifted = new Date(parsed.utcMs + Math.trunc(days) * DAY_MS)
  return `${shifted.getUTCFullYear()}-${pad2(shifted.getUTCMonth() + 1)}-${pad2(shifted.getUTCDate())}`
}

export function dateKeyToTimestamp(dateKey) {
  const parsed = parseDateKey(dateKey)
  if (!parsed) return Number.NaN
  return new Date(parsed.year, parsed.month - 1, parsed.day).getTime()
}

export function timestampToDateKey(timestamp) {
  const date = new Date(timestamp)
  if (Number.isNaN(date.getTime())) return ''
  return `${date.getFullYear()}-${pad2(date.getMonth() + 1)}-${pad2(date.getDate())}`
}

export function formatDateKey(dateKey) {
  const parsed = parseDateKey(dateKey)
  if (!parsed) return '—'
  return `${parsed.month}月${parsed.day}日`
}

export function formatDateKeyFull(dateKey) {
  const parsed = parseDateKey(dateKey)
  if (!parsed) return '—'
  return `${parsed.year}年${parsed.month}月${parsed.day}日`
}

export function formatAxisDate(timestamp) {
  const date = new Date(timestamp)
  if (Number.isNaN(date.getTime())) return ''
  return `${date.getMonth() + 1}/${date.getDate()}`
}

/** 最近学习时间：有值时显示「12月14日 20:00」，无值时明确显示暂无记录。 */
export function formatDateTime(isoString) {
  if (!isoString) return '暂无记录'
  const date = new Date(isoString)
  if (Number.isNaN(date.getTime())) return '暂无记录'
  return `${date.getMonth() + 1}月${date.getDate()}日 ${pad2(date.getHours())}:${pad2(date.getMinutes())}`
}

/** 客户端获取数据的时间（HH:mm）。 */
export function formatTime(date) {
  if (!(date instanceof Date) || Number.isNaN(date.getTime())) return '—'
  return `${pad2(date.getHours())}:${pad2(date.getMinutes())}`
}

export function percentValue(ratio, digits = 0) {
  if (!isFiniteNumber(ratio)) return null
  const value = ratio * 100
  return digits > 0 ? Number(value.toFixed(digits)) : Math.round(value)
}

export function formatPercent(ratio, digits = 0) {
  const value = percentValue(ratio, digits)
  if (value === null) return '—'
  return `${value.toFixed(digits)}%`
}

export function progressWidth(ratio) {
  if (!isFiniteNumber(ratio)) return '0%'
  return `${Math.round(clamp01(ratio) * 100)}%`
}

/** 两个正确率的差用百分点（pt）表达，避免与相对增幅混淆。 */
export function formatPointDelta(delta, unit = 'pt') {
  if (!isFiniteNumber(delta)) return '—'
  const points = Math.round(delta * 100)
  if (points === 0) return `0 ${unit}`
  return `${points > 0 ? '+' : '−'}${Math.abs(points)} ${unit}`
}

export function escapeHtml(value) {
  return String(value ?? '').replace(/[&<>"']/g, (character) => {
    const entities = {
      '&': '&amp;',
      '<': '&lt;',
      '>': '&gt;',
      '"': '&quot;',
      "'": '&#39;',
    }
    return entities[character]
  })
}

/**
 * 按所选时间范围过滤趋势点。`30d` 表示含今天在内的最近 30 个自然日。
 */
export function filterTrendByRange(trend, range, today = getTodayKey()) {
  if (!Array.isArray(trend)) return []
  const valid = trend.filter(
    (point) =>
      point &&
      typeof point.chapterId === 'string' &&
      typeof point.date === 'string' &&
      parseDateKey(point.date) &&
      isFiniteNumber(point.accuracy),
  )
  if (range !== '30d' && range !== '90d') return valid
  const days = range === '30d' ? 30 : 90
  const start = shiftDateKey(today, -(days - 1))
  if (!start) return valid
  return valid.filter((point) => point.date >= start && point.date <= today)
}

function groupTrendByChapter(trend) {
  const groups = new Map()
  for (const point of trend) {
    if (!groups.has(point.chapterId)) {
      groups.set(point.chapterId, {
        id: point.chapterId,
        name: point.chapterTitle || '未命名章节',
        byDate: new Map(),
      })
    }
    const group = groups.get(point.chapterId)
    if (!group.name && point.chapterTitle) group.name = point.chapterTitle
    // 同一章节同一天若有重复点，以最后一条为准（后端契约已按日聚合，这里只是防御）。
    group.byDate.set(point.date, clamp01(point.accuracy))
  }
  return [...groups.values()].map((group) => ({
    id: group.id,
    name: group.name,
    observations: [...group.byDate.entries()]
      .sort(([left], [right]) => left.localeCompare(right))
      .map(([date, accuracy]) => ({ date, accuracy })),
  }))
}

function latestDateOf(observations) {
  return observations.length ? observations[observations.length - 1].date : ''
}

function compareLatestDesc(a, b) {
  const byDate = latestDateOf(b.observations).localeCompare(latestDateOf(a.observations))
  if (byDate !== 0) return byDate
  return a.name.localeCompare(b.name, 'zh-CN')
}

function deriveStatus({ isWeak, days, latestAccuracy }) {
  if (isWeak) {
    return { key: 'priority', label: '优先加强', tone: 'danger' }
  }
  if (days <= 1) {
    return { key: 'sparse', label: '样本较少', tone: 'neutral' }
  }
  if (isFiniteNumber(latestAccuracy) && latestAccuracy < WEAK_THRESHOLD) {
    return { key: 'watch', label: '近期偏低', tone: 'warn' }
  }
  return { key: 'steady', label: '近期达标', tone: 'ok' }
}

export function buildProblemTags(practiceWeak, examWeak) {
  if (practiceWeak && examWeak) {
    return [{ label: '练习与考试均薄弱', tone: 'danger' }]
  }
  const tags = []
  if (practiceWeak) tags.push({ label: '练习薄弱', tone: 'warn' })
  if (examWeak) tags.push({ label: '考试薄弱', tone: 'info' })
  if (!tags.length) tags.push({ label: '累计低于 60%', tone: 'danger' })
  return tags
}

function buildChapterStat(group, { color, weak, practiceWeak, examWeak }) {
  const observations = group.observations
  const first = observations[0] || null
  const latest = observations[observations.length - 1] || null
  const latestAccuracy = latest ? latest.accuracy : null
  const delta =
    observations.length > 1
      ? Math.round((latest.accuracy - first.accuracy) * 10000) / 10000
      : null
  const isWeak = Boolean(weak)
  return {
    id: group.id,
    name: group.name,
    color,
    observations,
    days: observations.length,
    first,
    latest,
    latestDate: latest?.date || '',
    latestAccuracy,
    delta,
    isWeak,
    weakAccuracy: weak ? weak.accuracy : null,
    weakAdvice: typeof weak?.advice === 'string' ? weak.advice : '',
    problemTags: isWeak ? buildProblemTags(practiceWeak, examWeak) : [],
    practiceWeak,
    examWeak,
    status: deriveStatus({ isWeak, days: observations.length, latestAccuracy }),
  }
}

/**
 * 将接口返回整理成页面模型：
 * - chapters：所选时间范围内、有观测的章节（用于图表与明细表）；
 * - catalog：全部章节的稳定配色目录（切换时间范围时颜色不漂移）；
 * - weakPoints：按累计正确率升序的薄弱章节（不受时间范围影响）。
 */
export function buildAnalyticsModel(analytics, { range = 'all', today = getTodayKey() } = {}) {
  const data = analytics && typeof analytics === 'object' ? analytics : null
  const trend = Array.isArray(data?.trend) ? data.trend : []
  const weakRaw = Array.isArray(data?.weakPoints) ? data.weakPoints : []
  const breakdown = data?.breakdown && typeof data.breakdown === 'object' ? data.breakdown : null

  const fullGroups = groupTrendByChapter(trend)
  const catalogGroups = [...fullGroups].sort(compareLatestDesc)
  const catalog = catalogGroups.map((group, index) => ({
    id: group.id,
    name: group.name,
    color: CHART_COLORS[index % CHART_COLORS.length],
    latestDate: latestDateOf(group.observations),
  }))
  const colorById = new Map(catalog.map((item) => [item.id, item.color]))

  const weakList = weakRaw
    .filter((item) => item && typeof item.chapterId === 'string' && isFiniteNumber(item.accuracy))
    .map((item) => ({
      chapterId: item.chapterId,
      chapterTitle: item.chapterTitle || '未命名章节',
      accuracy: clamp01(item.accuracy),
      advice: typeof item.advice === 'string' ? item.advice : '',
    }))
  const weakById = new Map(weakList.map((item) => [item.chapterId, item]))

  const practiceWeakIds = new Set(
    (Array.isArray(breakdown?.practice?.weakPoints) ? breakdown.practice.weakPoints : [])
      .map((item) => item?.chapterId)
      .filter((id) => typeof id === 'string'),
  )
  const examWeakIds = new Set(
    (Array.isArray(breakdown?.exam?.weakPoints) ? breakdown.exam.weakPoints : [])
      .map((item) => item?.chapterId)
      .filter((id) => typeof id === 'string'),
  )

  const rangeGroups = groupTrendByChapter(filterTrendByRange(trend, range, today))
  const chapters = rangeGroups
    .map((group) =>
      buildChapterStat(group, {
        color: colorById.get(group.id) || CHART_COLORS[0],
        weak: weakById.get(group.id),
        practiceWeak: practiceWeakIds.has(group.id),
        examWeak: examWeakIds.has(group.id),
      }),
    )
    .filter((chapter) => chapter.observations.length > 0)
    .sort(
      (a, b) =>
        b.latestDate.localeCompare(a.latestDate) ||
        (b.latestAccuracy ?? 0) - (a.latestAccuracy ?? 0) ||
        a.name.localeCompare(b.name, 'zh-CN'),
    )

  const weakPoints = [...weakList]
    .sort(
      (a, b) =>
        a.accuracy - b.accuracy ||
        a.chapterTitle.localeCompare(b.chapterTitle, 'zh-CN'),
    )
    .map((item) => {
      const practiceWeak = practiceWeakIds.has(item.chapterId)
      const examWeak = examWeakIds.has(item.chapterId)
      return {
        ...item,
        practiceWeak,
        examWeak,
        problemTags: buildProblemTags(practiceWeak, examWeak),
      }
    })

  const answeredCount = isFiniteNumber(breakdown?.overall?.answeredCount)
    ? breakdown.overall.answeredCount
    : null
  const hasTrendData = trend.length > 0
  const hasGradedData =
    (answeredCount !== null && answeredCount > 0) || weakPoints.length > 0 || hasTrendData

  return {
    profile: data?.profile || null,
    breakdown,
    chapters,
    catalog,
    weakPoints,
    answeredCount,
    hasTrendData,
    hasGradedData,
  }
}

/** 默认只展示最近有观测的少量章节，避免曲线过多互相遮挡。按最近观测日期排序。 */
export function pickDefaultChapterIds(chapters, max = DEFAULT_VISIBLE_CHAPTERS) {
  if (!Array.isArray(chapters)) return []
  return [...chapters]
    .filter((chapter) => chapter && chapter.id && chapter.observations?.length)
    .sort(
      (a, b) =>
        String(b.latestDate || '').localeCompare(String(a.latestDate || '')) ||
        (b.latestAccuracy ?? 0) - (a.latestAccuracy ?? 0) ||
        String(a.name || '').localeCompare(String(b.name || ''), 'zh-CN'),
    )
    .slice(0, max)
    .map((chapter) => chapter.id)
}

export function chapterQuestion(chapter, question) {
  const text = question.trim()
  const title = chapter?.trim()
  return title && text ? `关于「${title}」，${text}` : text
}

export function mergeQuickQuestions(questions) {
  if (!Array.isArray(questions)) return [...DEFAULT_QUICK_QUESTIONS]
  const cleaned = []
  for (const question of questions) {
    if (typeof question !== 'string') continue
    const text = question.trim()
    if (text && !cleaned.includes(text)) cleaned.push(text)
  }
  return cleaned.length ? cleaned : [...DEFAULT_QUICK_QUESTIONS]
}

/**
 * 生成章节明细行用的迷你走势坐标（viewBox 像素）。
 * 观测稀疏时只连接真实观测点；单点只画圆点，不虚构线段。
 */
export function buildSparkline(observations, width = 88, height = 28, padding = 4) {
  const points = (Array.isArray(observations) ? observations : []).filter(
    (point) => point && typeof point.date === 'string' && isFiniteNumber(point.accuracy),
  )
  if (!points.length) {
    return { polyline: '', lastX: 0, lastY: 0, hasPoints: false, hasLine: false }
  }
  const innerWidth = Math.max(0, width - padding * 2)
  const innerHeight = Math.max(0, height - padding * 2)
  const times = points.map((point) => dateKeyToTimestamp(point.date))
  const hasTimeScale = times.every((value) => Number.isFinite(value))
  const minTime = hasTimeScale ? Math.min(...times) : 0
  const maxTime = hasTimeScale ? Math.max(...times) : 0
  const coords = points.map((point, index) => {
    let x
    if (points.length === 1) {
      x = width / 2
    } else if (hasTimeScale && maxTime !== minTime) {
      x = padding + ((times[index] - minTime) / (maxTime - minTime)) * innerWidth
    } else {
      x = padding + (index / (points.length - 1)) * innerWidth
    }
    const y = padding + (1 - clamp01(point.accuracy)) * innerHeight
    return [Number(x.toFixed(2)), Number(y.toFixed(2))]
  })
  const last = coords[coords.length - 1]
  return {
    polyline: coords.map(([x, y]) => `${x},${y}`).join(' '),
    lastX: last[0],
    lastY: last[1],
    hasPoints: true,
    hasLine: coords.length > 1,
  }
}

export function formatScore(value, digits = 1) {
  if (!isFiniteNumber(value)) return '—'
  return value.toFixed(digits)
}
