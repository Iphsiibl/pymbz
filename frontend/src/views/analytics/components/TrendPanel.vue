<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import AnIcon from './AnIcon.vue'
import {
  WEAK_THRESHOLD_PERCENT,
  TIME_RANGES,
  dateKeyToTimestamp,
  escapeHtml,
  formatAxisDate,
  formatDateKeyFull,
  formatPercent,
  pickDefaultChapterIds,
  timestampToDateKey,
} from '../model.js'

const MAX_VISIBLE_CHAPTERS = 6

const props = defineProps({
  chapters: { type: Array, default: () => [] },
  catalog: { type: Array, default: () => [] },
  modelValue: { type: Array, default: () => [] },
  range: { type: String, default: 'all' },
  rangeLabel: { type: String, default: '全部时间' },
})

const emit = defineEmits(['update:modelValue', 'reset-range', 'change-range'])

const chartEl = ref(null)
const pickerEl = ref(null)
const pickerOpen = ref(false)
const focusPrev = ref(null)
const chartFailed = ref(false)
let chart = null
let resizeObserver = null

const chapterById = computed(() => new Map(props.chapters.map((chapter) => [chapter.id, chapter])))

const selectedChapters = computed(() =>
  props.catalog
    .map((entry) => chapterById.value.get(entry.id) || null)
    .filter((chapter) => chapter && props.modelValue.includes(chapter.id)),
)

const pickerChapters = computed(() =>
  props.catalog.map((entry) => ({
    ...entry,
    stat: chapterById.value.get(entry.id) || null,
  })),
)

const isFocused = computed(
  () => props.modelValue.length === 1 && typeof focusPrev.value?.[0] === 'string',
)

const hasRenderable = computed(() =>
  selectedChapters.value.some((chapter) => chapter.observations && chapter.observations.length > 0),
)

const selectionFull = computed(() => props.modelValue.length >= MAX_VISIBLE_CHAPTERS)

const chartAriaLabel = computed(() => {
  const names = selectedChapters.value.map((chapter) => chapter.name).join('、')
  if (!hasRenderable.value) return '章节掌握度趋势图，暂无可展示数据'
  return `章节掌握度趋势图，展示 ${selectedChapters.value.length} 个章节在${props.rangeLabel}内的每日正确率：${names}`
})

function handleOutsidePointer(event) {
  if (!pickerOpen.value) return
  if (pickerEl.value && !pickerEl.value.contains(event.target)) {
    pickerOpen.value = false
  }
}

function handleEscape(event) {
  if (event.key === 'Escape') pickerOpen.value = false
}

function togglePicker() {
  pickerOpen.value = !pickerOpen.value
}

function isSelected(id) {
  return props.modelValue.includes(id)
}

function toggleChapter(id) {
  const stat = chapterById.value.get(id)
  if (!stat) return
  focusPrev.value = null
  if (isSelected(id)) {
    emit(
      'update:modelValue',
      props.modelValue.filter((item) => item !== id),
    )
    return
  }
  if (props.modelValue.length >= MAX_VISIBLE_CHAPTERS) return
  emit('update:modelValue', [...props.modelValue, id])
}

function clearSelection() {
  focusPrev.value = null
  emit('update:modelValue', [])
}

function resetToDefault() {
  focusPrev.value = null
  emit('update:modelValue', pickDefaultChapterIds(props.chapters, 3))
  pickerOpen.value = false
}

function removeChapter(id) {
  focusPrev.value = null
  emit(
    'update:modelValue',
    props.modelValue.filter((item) => item !== id),
  )
}

function focusChapter(id) {
  if (props.modelValue.length === 1 && props.modelValue[0] === id) {
    if (focusPrev.value?.length) {
      emit('update:modelValue', [...focusPrev.value])
      focusPrev.value = null
    }
    return
  }
  if (props.modelValue.length > 1) {
    focusPrev.value = [...props.modelValue]
    emit('update:modelValue', [id])
  }
}

function restoreFocus() {
  if (focusPrev.value?.length) {
    emit('update:modelValue', [...focusPrev.value])
  }
  focusPrev.value = null
}

function buildSeriesData(chapter) {
  return (chapter.observations || [])
    .map((point) => {
      const timestamp = dateKeyToTimestamp(point.date)
      if (!Number.isFinite(timestamp)) return null
      return [timestamp, Number((point.accuracy * 100).toFixed(1))]
    })
    .filter(Boolean)
}

function buildOption() {
  const seriesChapters = selectedChapters.value.filter(
    (chapter) => chapter.observations && chapter.observations.length > 0,
  )
  if (!seriesChapters.length) return null

  const timestamps = seriesChapters
    .flatMap((chapter) => chapter.observations.map((point) => dateKeyToTimestamp(point.date)))
    .filter(Number.isFinite)
  const minTime = Math.min(...timestamps)
  const maxTime = Math.max(...timestamps)
  const span = maxTime - minTime
  const pad = Math.max(span * 0.03, 12 * 3600 * 1000)

  return {
    animation: !window.matchMedia('(prefers-reduced-motion: reduce)').matches,
    animationDuration: 350,
    animationEasing: 'cubicOut',
    grid: { left: 4, right: 18, top: 18, bottom: 6, containLabel: true },
    tooltip: {
      trigger: 'axis',
      confine: true,
      backgroundColor: '#ffffff',
      borderColor: '#e6e9f0',
      borderWidth: 1,
      padding: [10, 12],
      textStyle: { color: '#1c202c', fontSize: 12 },
      extraCssText: 'border-radius:10px;box-shadow:0 12px 30px -12px rgba(16,24,40,.28);',
      axisPointer: {
        type: 'line',
        lineStyle: { color: '#cfd6e2', width: 1, type: 'solid' },
      },
      formatter(params) {
        const list = Array.isArray(params) ? params : [params]
        if (!list.length) return ''
        const rawAxis = list[0].axisValue
        const axisTimestamp = typeof rawAxis === 'number' ? rawAxis : Number(rawAxis)
        const dateLabel = Number.isFinite(axisTimestamp)
          ? formatDateKeyFull(timestampToDateKey(axisTimestamp))
          : String(rawAxis ?? '')
        const rows = list
          .map((param) => {
            const value = Array.isArray(param.value) ? param.value[1] : param.value
            if (typeof value !== 'number' || !Number.isFinite(value)) return ''
            const name = escapeHtml(param.seriesName)
            const color = escapeHtml(param.color || '#8b93a5')
            return `<div class="an-chart-tip__row"><span class="an-chart-tip__dot" style="background:${color}"></span><span class="an-chart-tip__name">${name}</span><span class="an-chart-tip__value">${value.toFixed(1)}%</span></div>`
          })
          .filter(Boolean)
          .join('')
        return `<div class="an-chart-tip"><div class="an-chart-tip__date">${escapeHtml(dateLabel)} · 已判分作答正确率</div>${rows}</div>`
      },
    },
    xAxis: {
      type: 'time',
      min: minTime - pad,
      max: maxTime + pad,
      boundaryGap: false,
      axisLine: { lineStyle: { color: '#e6e9f0' } },
      axisTick: { show: false },
      axisLabel: {
        color: '#70798c',
        fontSize: 11,
        margin: 12,
        hideOverlap: true,
        formatter: (value) => formatAxisDate(value),
      },
      splitLine: { show: false },
    },
    yAxis: {
      type: 'value',
      min: 0,
      max: 100,
      interval: 20,
      axisLine: { show: false },
      axisTick: { show: false },
      axisLabel: {
        color: '#70798c',
        fontSize: 11,
        margin: 10,
        formatter: '{value}%',
      },
      // 将复习参考线放在坐标轴刻度上，避免文字遮挡曲线。
      splitLine: {
        lineStyle: {
          color: [0, 20, 40, 60, 80, 100].map(value =>
            value === WEAK_THRESHOLD_PERCENT ? '#acb6c7' : '#e9ecf2',
          ),
          type: 'dashed',
        },
      },
    },
    series: seriesChapters.map((chapter) => ({
      name: chapter.name,
      type: 'line',
      data: buildSeriesData(chapter),
      color: chapter.color,
      smooth: false,
      connectNulls: false,
      showSymbol: true,
      symbol: 'circle',
      symbolSize: 8,
      lineStyle: { width: 2.2, color: chapter.color },
      itemStyle: { color: chapter.color, borderColor: '#ffffff', borderWidth: 1.5 },
      emphasis: {
        focus: 'series',
        scale: 1.4,
      },
    })),
  }
}

async function renderChart() {
  if (!chartEl.value) return
  if (!hasRenderable.value) {
    chart?.clear()
    return
  }
  if (!chart) {
    chartFailed.value = false
    try {
      const { init } = await import('../chart.js')
      if (!chartEl.value || !hasRenderable.value) return
      chart ??= init(chartEl.value)
    } catch {
      chartFailed.value = true
      return
    }
  }
  const option = buildOption()
  if (option) chart.setOption(option, true)
}

function scheduleRender() {
  nextTick(() => {
    renderChart()
    if (hasRenderable.value) chart?.resize()
  })
}

onMounted(() => {
  if (typeof ResizeObserver !== 'undefined' && chartEl.value) {
    resizeObserver = new ResizeObserver(() => {
      if (hasRenderable.value) chart?.resize()
    })
    resizeObserver.observe(chartEl.value)
  }
  document.addEventListener('pointerdown', handleOutsidePointer)
  document.addEventListener('keydown', handleEscape)
  renderChart()
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', handleOutsidePointer)
  document.removeEventListener('keydown', handleEscape)
  resizeObserver?.disconnect()
  resizeObserver = null
  chart?.dispose()
  chart = null
})

watch(
  () => props.range,
  () => {
    focusPrev.value = null
    pickerOpen.value = false
    scheduleRender()
  },
)

watch(
  () => [props.chapters, props.catalog, props.modelValue],
  () => {
    scheduleRender()
  },
  { deep: true },
)
</script>

<template>
  <section class="an-panel trend-panel" aria-labelledby="trend-title">
    <header class="an-panel__head">
      <div class="an-panel__title">
        <h2 id="trend-title">章节正确率趋势</h2>
      </div>

      <div class="trend-panel__head-side">
        <div class="segmented" role="group" aria-label="趋势和章节明细的时间范围">
          <button v-for="option in TIME_RANGES" :key="option.value" class="segmented__btn"
            :aria-pressed="range === option.value" @click="$emit('change-range',option.value)">
            {{ option.label }}
          </button>
        </div>
        <div ref="pickerEl" class="chapter-picker">
          <button
            type="button"
            class="picker-trigger"
            :aria-expanded="pickerOpen"
            aria-haspopup="dialog"
            @click="togglePicker"
          >
            <AnIcon name="book" :size="14" />
            <span>选章节</span>
            <span class="picker-trigger__count">
              {{ selectedChapters.length }}/{{ chapters.length }}
            </span>
            <AnIcon
              name="chevron-down"
              :size="13"
              class="picker-trigger__chevron"
              :class="{ 'is-open': pickerOpen }"
            />
          </button>

          <div
            v-if="pickerOpen"
            class="chapter-picker__pop"
            role="dialog"
            aria-label="选择趋势图展示的章节"
          >
            <div class="chapter-picker__head">
              <strong>选择章节</strong>
              <div class="chapter-picker__head-actions">
                <button type="button" class="an-link-btn" @click="resetToDefault">
                  默认 3 章
                </button>
                <button type="button" class="an-link-btn" @click="clearSelection">清空</button>
              </div>
            </div>

            <div v-if="pickerChapters.length" class="chapter-picker__list">
              <label
                v-for="chapter in pickerChapters"
                :key="chapter.id"
                class="picker-row"
                :class="{ 'is-disabled': !chapter.stat || (!isSelected(chapter.id) && selectionFull) }"
              >
                <input
                  type="checkbox"
                  :checked="isSelected(chapter.id)"
                  :disabled="!chapter.stat || (!isSelected(chapter.id) && selectionFull)"
                  @change="toggleChapter(chapter.id)"
                />
                <span class="picker-row__dot" :style="{ background: chapter.color }"></span>
                <span class="picker-row__text">
                  <span class="picker-row__name">{{ chapter.name }}</span>
                  <span class="picker-row__meta">
                    <template v-if="chapter.stat">
                      最新 {{ formatPercent(chapter.stat.latestAccuracy, 1) }} ·
                      {{ formatDateKeyFull(chapter.stat.latestDate) }}
                    </template>
                    <template v-else>这段时间没有作答</template>
                  </span>
                </span>
              </label>
            </div>
            <div v-else class="an-empty">
              <span class="an-empty__title">暂无章节数据</span>
              <span class="an-empty__desc">完成练习并产生已判分记录后，这里会出现章节趋势。</span>
            </div>

            <p class="chapter-picker__foot">
              最多选择 {{ MAX_VISIBLE_CHAPTERS }} 章，点击图例可单独查看。
            </p>
          </div>
        </div>
      </div>
    </header>

    <div v-if="selectedChapters.length" class="trend-legend" role="group" aria-label="已选章节图例">
      <div v-for="chapter in selectedChapters" :key="chapter.id" class="legend-chip">
        <button
          type="button"
          class="legend-chip__focus"
          :title="
            isFocused && modelValue[0] === chapter.id
              ? '点击恢复之前的章节选择'
              : '点击仅查看该章节'
          "
          @click="focusChapter(chapter.id)"
        >
          <span class="legend-chip__dot" :style="{ background: chapter.color }"></span>
          <span class="legend-chip__name">{{ chapter.name }}</span>
          <span class="legend-chip__value">{{ formatPercent(chapter.latestAccuracy, 1) }}</span>
        </button>
        <button
          type="button"
          class="legend-chip__remove"
          :aria-label="`取消选择章节 ${chapter.name}`"
          @click="removeChapter(chapter.id)"
        >
          <AnIcon name="close" :size="12" />
        </button>
      </div>
      <button v-if="isFocused" type="button" class="an-link-btn restore-link" @click="restoreFocus">
        恢复多章节
      </button>
    </div>

    <div class="trend-canvas-wrap">
      <div
        v-show="hasRenderable"
        ref="chartEl"
        class="trend-chart"
        role="img"
        :aria-label="chartAriaLabel"
      ></div>

      <div v-if="chartFailed && hasRenderable" class="trend-empty chart-retry">
        <button class="an-btn" type="button" @click="renderChart">重新加载趋势图</button>
      </div>
      <div v-else-if="!hasRenderable" class="trend-empty">
        <div v-if="!chapters.length" class="an-empty">
          <span class="an-empty__icon"><AnIcon name="trend" :size="20" /></span>
          <span class="an-empty__title">所选时间范围内暂无章节趋势</span>
          <span class="an-empty__desc">
            换个时间范围，或完成一次练习。
          </span>
          <button v-if="range !== 'all'" type="button" class="an-btn" @click="$emit('reset-range')">
            查看全部时间
          </button>
        </div>
        <div v-else class="an-empty">
          <span class="an-empty__icon"><AnIcon name="trend" :size="20" /></span>
          <span class="an-empty__title">还没有选择章节</span>
          <span class="an-empty__desc">
            选取想对比的章节。
          </span>
          <button type="button" class="an-btn" @click="resetToDefault">恢复默认章节</button>
        </div>
      </div>
    </div>

  </section>
</template>

<style scoped>
.trend-panel {
  padding-bottom: 16px;
}

.trend-panel__head-side {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.chapter-picker {
  position: relative;
}

.picker-trigger {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  height: 38px;
  padding: 0 10px;
  border: 1px solid var(--an-line);
  border-radius: 9px;
  background: #ffffff;
  color: var(--an-ink-soft);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
  transition:
    border-color 0.18s ease,
    background 0.18s ease;
}

.picker-trigger:hover {
  border-color: #cfd6e2;
  background: #fafbfc;
}

.picker-trigger:focus-visible {
  outline: 2px solid #d85315;
  outline-offset: 2px;
}

.picker-trigger__count {
  padding: 1px 6px;
  border-radius: 999px;
  background: #f1f4f8;
  color: var(--an-muted);
  font-size: 10.5px;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}

.picker-trigger__chevron {
  color: var(--an-subtle);
  transition: transform 0.18s ease;
}

.picker-trigger__chevron.is-open {
  transform: rotate(180deg);
}

.chapter-picker__pop {
  position: absolute;
  top: calc(100% + 8px);
  right: 0;
  z-index: 40;
  display: flex;
  flex-direction: column;
  gap: 8px;
  width: min(336px, calc(100vw - 48px));
  max-height: min(440px, 70vh);
  padding: 10px;
  border: 1px solid var(--an-line);
  border-radius: 14px;
  background: #ffffff;
  box-shadow:
    0 2px 6px rgba(16, 24, 40, 0.05),
    0 18px 44px -14px rgba(16, 24, 40, 0.28);
  animation: picker-in 0.14s ease-out;
}

@keyframes picker-in {
  from {
    opacity: 0;
    transform: translateY(-4px) scale(0.985);
  }
  to {
    opacity: 1;
    transform: translateY(0) scale(1);
  }
}

.chapter-picker__head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  padding: 2px 2px 0;
}

.chapter-picker__head strong {
  color: var(--an-ink);
  font-size: 12.5px;
  font-weight: 700;
}

.chapter-picker__head-actions {
  display: inline-flex;
  align-items: center;
  gap: 10px;
}

.chapter-picker__list {
  display: grid;
  gap: 1px;
  overflow-y: auto;
  overscroll-behavior: contain;
  padding-right: 2px;
}

.picker-row {
  display: flex;
  align-items: flex-start;
  gap: 8px;
  padding: 7px 7px;
  border-radius: 8px;
  cursor: pointer;
}

.picker-row:hover {
  background: #f7f9fc;
}

.picker-row.is-disabled {
  cursor: not-allowed;
  opacity: 0.5;
}

.picker-row input[type='checkbox'] {
  flex: none;
  width: 14px;
  height: 14px;
  margin: 2px 0 0;
  accent-color: var(--mbz-action, #ce4309);
  cursor: inherit;
}

.picker-row__dot {
  flex: none;
  width: 8px;
  height: 8px;
  margin-top: 5px;
  border-radius: 50%;
}

.picker-row__text {
  display: grid;
  gap: 1px;
  min-width: 0;
}

.picker-row__name {
  color: var(--an-ink);
  font-size: 12.5px;
  font-weight: 550;
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.picker-row__meta {
  color: var(--an-subtle);
  font-size: 11px;
  line-height: 1.45;
}

.chapter-picker__foot {
  margin: 0;
  padding: 8px 2px 0;
  border-top: 1px solid var(--an-line-soft);
  color: var(--an-subtle);
  font-size: 11px;
  line-height: 1.55;
}

.trend-legend {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px 7px;
  margin: 2px 0 4px;
}

.legend-chip {
  display: inline-flex;
  align-items: stretch;
  max-width: 100%;
  border: 1px solid var(--an-line);
  border-radius: 9px;
  background: #fbfcfd;
  transition:
    border-color 0.18s ease,
    background 0.18s ease;
}

.legend-chip:hover {
  border-color: #d6dce6;
  background: #ffffff;
}

.legend-chip__focus {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  padding: 5px 3px 5px 9px;
  border: 0;
  border-radius: 8px;
  background: transparent;
  color: var(--an-ink-soft);
  font-size: 12px;
  line-height: 1.4;
  text-align: left;
  cursor: pointer;
}

.legend-chip__focus:hover {
  color: var(--an-ink);
}

.legend-chip__dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
}

.legend-chip__name {
  min-width: 0;
  overflow-wrap: anywhere;
}

.legend-chip__value {
  flex: none;
  color: var(--an-muted);
  font-size: 11px;
  font-weight: 650;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.legend-chip__remove {
  display: grid;
  place-items: center;
  flex: none;
  padding: 0 6px;
  border: 0;
  border-left: 1px solid var(--an-line-soft);
  border-radius: 0 8px 8px 0;
  background: transparent;
  color: var(--an-subtle);
  cursor: pointer;
  transition:
    color 0.18s ease,
    background 0.18s ease;
}

.legend-chip__remove:hover {
  background: #fff1ef;
  color: var(--an-danger);
}

.restore-link {
  margin-left: 2px;
}

.trend-canvas-wrap {
  position: relative;
  min-width: 0;
  flex: 1 1 235px;
  min-height: 235px;
  margin-top: 4px;
}

.trend-chart {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
}

.chart-retry { position: relative; }
.trend-empty {
  display: flex;
  align-items: center;
  justify-content: center;
  height: 100%;
}

.trend-empty :deep(.an-empty) {
  width: 100%;
  min-height: 0;
  background: transparent;
}

@media (max-width: 760px) {
  .trend-panel .an-panel__head {
    align-items: center;
  }

  .trend-canvas-wrap {
    flex: 0 0 260px;
    min-height: 260px;
  }

  .chapter-picker__pop {
    right: 0;
  }
}

@media (max-width: 550px) {
  .trend-panel__head-side { display: contents; }
  .segmented { order: 1; width: 100%; }
  .segmented__btn { flex: 1; }
  .chapter-picker__pop { width: min(320px, calc(100vw - 56px)); }
  .legend-chip { width: 100%; }
  .legend-chip__focus { flex: 1; }
  .legend-chip__value { margin-left: auto; }
  .legend-chip__remove { width: 32px; }
}
@media (prefers-reduced-motion: reduce) {
  .chapter-picker__pop {
    animation: none;
  }

  .picker-trigger__chevron,
  .legend-chip {
    transition: none;
  }
}
</style>
