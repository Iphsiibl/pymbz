<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AnIcon from './AnIcon.vue'
import {
  WEAK_THRESHOLD_PERCENT,
  clamp01,
  dateKeyToTimestamp,
  formatDateKey,
  formatPercent,
  formatPointDelta,
} from '../model.js'

const props = defineProps({
  open: { type: Boolean, default: false },
  chapter: { type: Object, default: null },
  weak: { type: Object, default: null },
  rangeLabel: { type: String, default: '全部时间' },
})

const emit = defineEmits(['close', 'ask'])

const panelEl = ref(null)
const closeBtn = ref(null)
let savedOverflow = ''
let lastActive = null

const name = computed(
  () => props.chapter?.name || props.weak?.chapterTitle || '章节诊断',
)

const observations = computed(() => {
  const list = props.chapter?.observations
  if (!Array.isArray(list)) return []
  return list.filter(
    (point) =>
      point &&
      typeof point.date === 'string' &&
      typeof point.accuracy === 'number' &&
      Number.isFinite(point.accuracy),
  )
})

const practiceWeak = computed(
  () => Boolean(props.weak?.practiceWeak ?? props.chapter?.practiceWeak),
)
const examWeak = computed(() => Boolean(props.weak?.examWeak ?? props.chapter?.examWeak))

const weakAccuracy = computed(() => {
  if (typeof props.weak?.accuracy === 'number') return props.weak.accuracy
  if (typeof props.chapter?.weakAccuracy === 'number') return props.chapter.weakAccuracy
  return null
})

const isWeak = computed(
  () =>
    Boolean(props.weak) ||
    Boolean(props.chapter?.isWeak) ||
    weakAccuracy.value !== null,
)

const tags = computed(() => {
  const source = props.weak?.problemTags || props.chapter?.problemTags || []
  if (Array.isArray(source) && source.length) return source
  if (isWeak.value) return [{ label: '累计正确率低于薄弱线', tone: 'danger' }]
  return []
})

const status = computed(() => {
  if (props.chapter?.status) return props.chapter.status
  if (isWeak.value) return { key: 'priority', label: '优先加强', tone: 'danger' }
  return { key: 'none', label: '暂无判定', tone: 'neutral' }
})

const latestHasValue = computed(
  () =>
    typeof props.chapter?.latestAccuracy === 'number' &&
    Number.isFinite(props.chapter.latestAccuracy),
)
const latestValue = computed(() =>
  latestHasValue.value ? formatPercent(props.chapter.latestAccuracy, 1) : '—',
)

const latestNote = computed(() => {
  if (!observations.value.length) return '这段时间暂无作答'
  return `${formatDateKey(props.chapter.latestDate)} 最近练习`
})

const cumulativeValue = computed(() =>
  weakAccuracy.value === null ? '—' : formatPercent(weakAccuracy.value, 1),
)

const deltaValue = computed(() => {
  if (typeof props.chapter?.delta !== 'number' || !Number.isFinite(props.chapter.delta)) return '—'
  return formatPointDelta(props.chapter.delta, '个百分点')
})

const daysValue = computed(() => observations.value.length)

const advice = computed(() => {
  const text = props.weak?.advice || props.chapter?.weakAdvice
  if (typeof text === 'string' && text.trim()) return text.trim()
  if (isWeak.value) return '暂无针对性建议，请先回顾对应章节内容并完成练习。'
  return '继续练习，巩固这一章的知识点。'
})

const dimensionText = computed(() => {
  if (practiceWeak.value && examWeak.value) return '练习和考试都需要加强。'
  if (practiceWeak.value) return '建议先回顾练习中的错题。'
  if (examWeak.value) return '建议先回顾考试中的错题。'
  return ''
})

const cumulativeText = computed(() => {
  if (!isWeak.value) return '这章暂未列入优先复习。'
  return `累计正确率 ${formatPercent(weakAccuracy.value, 1)}，低于 ${WEAK_THRESHOLD_PERCENT}%。`
})

const chart = computed(() => {
  const points = observations.value
  if (!points.length) return null

  const width = 420
  const height = 132
  const left = 34
  const right = 14
  const top = 12
  const bottom = 24
  const innerWidth = width - left - right
  const innerHeight = height - top - bottom

  const times = points.map((point) => dateKeyToTimestamp(point.date))
  const hasTime = times.every((value) => Number.isFinite(value))
  const minTime = hasTime ? Math.min(...times) : 0
  const maxTime = hasTime ? Math.max(...times) : 0
  const span = maxTime - minTime

  const plotted = points.map((point, index) => {
    let x
    if (points.length === 1) {
      x = left + innerWidth / 2
    } else if (hasTime && span > 0) {
      x = left + ((times[index] - minTime) / span) * innerWidth
    } else {
      x = left + (index / (points.length - 1)) * innerWidth
    }
    const y = top + (1 - clamp01(point.accuracy)) * innerHeight
    return {
      x: Number(x.toFixed(2)),
      y: Number(y.toFixed(2)),
      date: point.date,
      accuracy: point.accuracy,
    }
  })

  const thresholdY = top + (1 - clamp01(WEAK_THRESHOLD_PERCENT / 100)) * innerHeight

  return {
    width,
    height,
    left,
    right,
    top,
    bottom,
    innerWidth,
    innerHeight,
    points: plotted,
    polyline: plotted.map((point) => `${point.x},${point.y}`).join(' '),
    firstLabel: formatDateKey(points[0].date),
    lastLabel: formatDateKey(points[points.length - 1].date),
    thresholdY,
  }
})

const chartAriaLabel = computed(() => {
  if (!chart.value) return '章节趋势图，这段时间暂无作答'
  const first = formatPercent(observations.value[0].accuracy, 1)
  const last = formatPercent(observations.value[observations.value.length - 1].accuracy, 1)
  return `${name.value} 在${props.rangeLabel}内的正确率趋势，从 ${first} 到 ${last}，虚线为 ${WEAK_THRESHOLD_PERCENT}% 薄弱线`
})

function lockScroll() {
  savedOverflow = document.body.style.overflow
  document.body.style.overflow = 'hidden'
}

function unlockScroll() {
  document.body.style.overflow = savedOverflow || ''
}

function handleKeydown(event) {
  if (!props.open) return
  if (event.key === 'Escape') {
    event.preventDefault()
    emit('close')
    return
  }
  if (event.key !== 'Tab' || !panelEl.value) return
  const focusable = panelEl.value.querySelectorAll(
    'a[href], button:not([disabled]), [tabindex]:not([tabindex="-1"])',
  )
  if (!focusable.length) return
  const first = focusable[0]
  const last = focusable[focusable.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      lastActive = document.activeElement
      lockScroll()
      nextTick(() => closeBtn.value?.focus())
    } else {
      unlockScroll()
      if (lastActive && typeof lastActive.focus === 'function') {
        lastActive.focus()
      }
      lastActive = null
    }
  },
  { immediate: true },
)

onMounted(() => {
  document.addEventListener('keydown', handleKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('keydown', handleKeydown)
  unlockScroll()
})
</script>

<template>
  <Transition name="drawer">
    <div
      v-if="open && chapter"
      class="drawer-overlay"
      role="presentation"
      @click.self="$emit('close')"
    >
      <aside
        ref="panelEl"
        class="drawer-panel"
        role="dialog"
        aria-modal="true"
        aria-labelledby="chapter-drawer-title"
      >
        <header class="drawer-head">
          <div class="drawer-head__main">
            <h2 id="chapter-drawer-title">{{ name }}</h2>
            <div class="drawer-head__tags">
              <span class="an-status" :class="`an-status--${status.tone || 'neutral'}`">
                {{ status.label }}
              </span>
              <span
                v-for="tag in tags"
                :key="tag.label"
                class="an-problem-tag"
                :class="`an-problem-tag--${tag.tone || 'danger'}`"
              >
                {{ tag.label }}
              </span>
            </div>
          </div>
          <button
            ref="closeBtn"
            type="button"
            class="drawer-close"
            aria-label="关闭章节详情"
            @click="$emit('close')"
          >
            <AnIcon name="close" :size="17" />
          </button>
        </header>

        <div class="drawer-body">
          <section class="detail-hero" aria-label="章节关键指标">
            <div class="detail-hero__main">
              <span class="detail-hero__label">最新正确率 · {{ rangeLabel }}</span>
              <strong class="detail-hero__value" :class="{ 'is-muted': !latestHasValue }">
                {{ latestValue }}
              </strong>
              <span class="detail-hero__note">{{ latestNote }}</span>
            </div>
            <dl class="detail-hero__stats">
              <div>
                <dt>累计正确率</dt>
                <dd>{{ cumulativeValue }}</dd>
              </div>
              <div>
                <dt>正确率变化</dt>
                <dd>{{ deltaValue }}</dd>
              </div>
              <div>
                <dt>练习天数</dt>
                <dd>{{ daysValue }}<small> 天</small></dd>
              </div>
            </dl>
          </section>

          <section class="detail-section" aria-labelledby="drawer-trend-title">
            <div class="detail-section__head">
              <h3 id="drawer-trend-title">趋势观察</h3>
            </div>

            <div v-if="chart" class="detail-chart" role="img" :aria-label="chartAriaLabel">
              <svg
                :viewBox="`0 0 ${chart.width} ${chart.height}`"
                preserveAspectRatio="xMidYMid meet"
                aria-hidden="true"
              >
                <line
                  :x1="chart.left"
                  :y1="chart.top"
                  :x2="chart.left + chart.innerWidth"
                  :y2="chart.top"
                  class="detail-chart__grid"
                />
                <line
                  :x1="chart.left"
                  :y1="chart.thresholdY"
                  :x2="chart.left + chart.innerWidth"
                  :y2="chart.thresholdY"
                  class="detail-chart__threshold"
                />
                <line
                  :x1="chart.left"
                  :y1="chart.top + chart.innerHeight"
                  :x2="chart.left + chart.innerWidth"
                  :y2="chart.top + chart.innerHeight"
                  class="detail-chart__grid"
                />
                <text :x="chart.left - 6" :y="chart.top + 3" class="detail-chart__label" text-anchor="end">
                  100%
                </text>
                <text
                  :x="chart.left - 6"
                  :y="chart.thresholdY + 3"
                  class="detail-chart__label detail-chart__label--threshold"
                  text-anchor="end"
                >
                  {{ WEAK_THRESHOLD_PERCENT }}%
                </text>
                <text
                  :x="chart.left - 6"
                  :y="chart.top + chart.innerHeight + 3"
                  class="detail-chart__label"
                  text-anchor="end"
                >
                  0%
                </text>

                <polyline
                  v-if="chart.points.length > 1"
                  :points="chart.polyline"
                  fill="none"
                  :stroke="chapter?.color || '#e8590c'"
                  stroke-width="2"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
                <g v-for="point in chart.points" :key="point.date">
                  <circle
                    :cx="point.x"
                    :cy="point.y"
                    :r="
                      point === chart.points[chart.points.length - 1] ? 4 : 3
                    "
                    :fill="chapter?.color || '#e8590c'"
                    stroke="#ffffff"
                    stroke-width="1.4"
                  >
                    <title>{{ formatDateKey(point.date) }} · {{ formatPercent(point.accuracy, 1) }}</title>
                  </circle>
                </g>

                <text :x="chart.left" :y="chart.height - 5" class="detail-chart__axis" text-anchor="start">
                  {{ chart.firstLabel }}
                </text>
                <text
                  v-if="chart.lastLabel !== chart.firstLabel"
                  :x="chart.left + chart.innerWidth"
                  :y="chart.height - 5"
                  class="detail-chart__axis"
                  text-anchor="end"
                >
                  {{ chart.lastLabel }}
                </text>
              </svg>
            </div>
            <div v-else class="detail-empty">
              <AnIcon name="trend" :size="18" />
              <span>这段时间没有作答，可切换到全部时间查看。</span>
            </div>
          </section>

          <section class="detail-section" aria-labelledby="drawer-finding-title">
            <div class="detail-section__head">
              <h3 id="drawer-finding-title">问题诊断</h3>
            </div>
            <p>{{ cumulativeText }} {{ dimensionText }}</p>
          </section>

          <section class="detail-section" aria-labelledby="drawer-advice-title">
            <div class="detail-section__head">
              <h3 id="drawer-advice-title">复习建议</h3>
            </div>
            <div class="detail-advice">
              <p>{{ advice }}</p>
            </div>
          </section>
        </div>

        <footer class="drawer-foot">
          <button type="button" class="an-btn" @click="$emit('ask', name)">
            <AnIcon name="sparkle" :size="16" /> 问 AI
          </button>
          <router-link to="/practice" class="an-btn an-btn--primary" @click="$emit('close')">
            去练习
            <AnIcon name="arrow-up-right" :size="13" />
          </router-link>
        </footer>
      </aside>
    </div>
  </Transition>
</template>

<style scoped>
.drawer-overlay {
  position: fixed;
  inset: 0;
  z-index: 300;
  display: flex;
  justify-content: flex-end;
  background: rgba(16, 24, 40, 0.46);
  backdrop-filter: blur(2px);
}

.drawer-panel {
  display: flex;
  flex-direction: column;
  width: min(468px, 100vw);
  height: 100%;
  min-height: 0;
  border-left: 1px solid var(--an-line, #e6e9f0);
  background: #ffffff;
  box-shadow: -24px 0 60px -28px rgba(16, 24, 40, 0.45);
  outline: none;
}

.drawer-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  flex: none;
  padding: 20px 20px 15px;
  border-bottom: 1px solid var(--an-line-soft, #eef1f5);
}

.drawer-head__main {
  min-width: 0;
}

.drawer-head h2 {
  color: var(--an-ink, #171b26);
  font-size: 20px;
  font-weight: 750;
  line-height: 1.35;
  letter-spacing: -0.025em;
  overflow-wrap: anywhere;
}

.drawer-head__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 5px;
  margin-top: 9px;
}

.drawer-close {
  display: grid;
  place-items: center;
  flex: none;
  width: 32px;
  height: 32px;
  border: 0;
  border-radius: 9px;
  background: #f4f6f9;
  color: var(--an-muted, #677084);
  cursor: pointer;
  transition:
    background 0.18s ease,
    color 0.18s ease;
}

.drawer-close:hover {
  background: #e9edf3;
  color: var(--an-ink, #171b26);
}

.drawer-close:focus-visible {
  outline: 2px solid #d85315;
  outline-offset: 2px;
}

.drawer-body {
  display: flex;
  flex: 1;
  flex-direction: column;
  gap: 18px;
  min-height: 0;
  padding: 18px 20px 22px;
  overflow-y: auto;
  overscroll-behavior: contain;
}

.detail-hero {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 14px;
  flex-wrap: wrap;
  padding: 14px 15px;
  border: 1px solid var(--an-line, #e6e9f0);
  border-radius: 14px;
  background:
    radial-gradient(ellipse at 100% 0%, rgba(250, 97, 28, 0.07), transparent 55%),
    #fcfcfd;
}

.detail-hero__main {
  display: grid;
  gap: 3px;
  min-width: 118px;
}

.detail-hero__label {
  color: var(--an-muted, #677084);
  font-size: 11px;
  font-weight: 600;
}

.detail-hero__value {
  color: var(--an-ink, #171b26);
  font-size: 30px;
  font-weight: 760;
  line-height: 1.08;
  letter-spacing: -0.04em;
  font-variant-numeric: tabular-nums;
}

.detail-hero__value.is-muted {
  color: var(--an-subtle, #8b93a5);
}

.detail-hero__note {
  color: var(--an-subtle, #8b93a5);
  font-size: 11px;
  line-height: 1.45;
}

.detail-hero__stats {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 10px 14px;
  margin: 0;
  flex: 1 1 200px;
}

.detail-hero__stats > div {
  min-width: 0;
}

.detail-hero__stats dt {
  color: var(--an-subtle, #8b93a5);
  font-size: 10.5px;
  font-weight: 600;
  line-height: 1.45;
}

.detail-hero__stats dd {
  margin: 2px 0 0;
  color: var(--an-ink-soft, #394154);
  font-size: 14px;
  font-weight: 700;
  line-height: 1.4;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.detail-hero__stats small {
  color: var(--an-subtle, #8b93a5);
  font-size: 10.5px;
  font-weight: 500;
}

.detail-section {
  display: grid;
  gap: 9px;
}

.detail-section__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  flex-wrap: wrap;
}

.detail-section__head h3 {
  margin: 0;
  color: var(--an-ink, #171b26);
  font-size: 13.5px;
  font-weight: 700;
  letter-spacing: -0.005em;
}

.detail-chart {
  padding: 8px 8px 4px;
  border: 1px solid var(--an-line, #e6e9f0);
  border-radius: 13px;
  background: #ffffff;
}

.detail-chart svg {
  display: block;
  width: 100%;
  height: auto;
  overflow: visible;
}

.detail-chart__grid {
  stroke: #eef1f5;
  stroke-width: 1;
}

.detail-chart__threshold {
  stroke: #b3bccb;
  stroke-width: 1;
  stroke-dasharray: 4 4;
}

.detail-chart__label {
  fill: #8b93a5;
  font-size: 10px;
  font-family: Inter, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
}

.detail-chart__label--threshold {
  fill: #7b8697;
  font-weight: 600;
}

.detail-chart__axis {
  fill: #8b93a5;
  font-size: 10px;
  font-family: Inter, 'Segoe UI', 'PingFang SC', 'Microsoft YaHei', sans-serif;
}

.detail-empty {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 12px 13px;
  border: 1px dashed var(--an-line, #e6e9f0);
  border-radius: 12px;
  background: #fbfcfd;
  color: var(--an-muted, #677084);
  font-size: 12px;
  line-height: 1.65;
}

.detail-empty svg {
  flex: none;
  margin-top: 2px;
  color: var(--an-subtle, #8b93a5);
}

.detail-advice {
  padding: 12px 13px;
  border-radius: 12px;
  border: 1px solid #f6dccf;
  background: #fff8f4;
}

.detail-advice p {
  margin: 0;
  color: #5d3a26;
  font-size: 12.5px;
  line-height: 1.8;
  white-space: pre-line;
  overflow-wrap: anywhere;
}

.drawer-foot {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 8px;
  flex: none;
  padding: 13px 20px;
  border-top: 1px solid var(--an-line-soft, #eef1f5);
  background: #ffffff;
}

.drawer-enter-active,
.drawer-leave-active {
  transition: opacity 0.22s ease;
}

.drawer-enter-active .drawer-panel,
.drawer-leave-active .drawer-panel {
  transition: transform 0.28s cubic-bezier(0.22, 1, 0.36, 1);
}

.drawer-enter-from,
.drawer-leave-to {
  opacity: 0;
}

.drawer-enter-from .drawer-panel,
.drawer-leave-to .drawer-panel {
  transform: translateX(26px);
}

@media (max-width: 560px) {
  .drawer-panel {
    width: 100vw;
  }

  .drawer-head {
    padding: 16px 16px 13px;
  }

  .drawer-body {
    padding: 15px 16px 18px;
  }

  .drawer-foot {
    padding: 11px 16px;
  }

  .detail-hero__value {
    font-size: 27px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .drawer-enter-active,
  .drawer-leave-active,
  .drawer-enter-active .drawer-panel,
  .drawer-leave-active .drawer-panel {
    transition: none;
  }
}
</style>
