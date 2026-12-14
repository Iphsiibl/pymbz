<script setup>
import { computed, ref, watch } from 'vue'
import AnIcon from './AnIcon.vue'
import {
  buildSparkline,
  formatDateKey,
  formatPercent,
  formatPointDelta,
} from '../model.js'

const props = defineProps({
  chapters: { type: Array, default: () => [] },
  range: { type: String, default: 'all' },
  rangeLabel: { type: String, default: '全部时间' },
})

defineEmits(['open-detail', 'reset-range'])

const STATUS_FILTERS = [
  { value: 'all', label: '全部状态' },
  { value: 'priority', label: '优先加强' },
  { value: 'watch', label: '近期偏低' },
  { value: 'sparse', label: '样本较少' },
  { value: 'steady', label: '近期达标' },
]

const STATUS_ORDER = { priority: 0, watch: 1, sparse: 2, steady: 3 }

const query = ref('')
const statusFilter = ref('all')
const sortKey = ref('latestDate')
const sortDir = ref('desc')

const filteredRows = computed(() => {
  const keyword = query.value.trim().toLowerCase()
  return props.chapters.filter((row) => {
    if (statusFilter.value !== 'all' && row.status?.key !== statusFilter.value) return false
    if (!keyword) return true
    return String(row.name || '').toLowerCase().includes(keyword)
  })
})

function compareNullable(left, right, compare) {
  const leftMissing = left === null || left === undefined || left === ''
  const rightMissing = right === null || right === undefined || right === ''
  if (leftMissing && rightMissing) return 0
  if (leftMissing) return 1
  if (rightMissing) return -1
  return compare(left, right)
}

const rows = computed(() => {
  const sorted = [...filteredRows.value].sort((a, b) => {
    let result = 0
    switch (sortKey.value) {
      case 'chapter':
        result = compareNullable(a.name, b.name, (x, y) => x.localeCompare(y, 'zh-CN'))
        break
      case 'days':
        result = (a.days || 0) - (b.days || 0)
        break
      case 'accuracy':
        result = compareNullable(a.latestAccuracy, b.latestAccuracy, (x, y) => x - y)
        break
      case 'delta':
        result = compareNullable(a.delta, b.delta, (x, y) => x - y)
        break
      case 'status':
        result = (STATUS_ORDER[a.status?.key] ?? 9) - (STATUS_ORDER[b.status?.key] ?? 9)
        break
      case 'latestDate':
      default:
        result = compareNullable(a.latestDate, b.latestDate, (x, y) => x.localeCompare(y))
        break
    }
    if (result === 0) {
      result = String(a.name || '').localeCompare(String(b.name || ''), 'zh-CN')
    }
    return sortDir.value === 'asc' ? result : -result
  })
  return sorted
})

const statusFilterOptions = computed(() =>
  STATUS_FILTERS.map((option) => ({
    ...option,
    count:
      option.value === 'all'
        ? props.chapters.length
        : props.chapters.filter((row) => row.status?.key === option.value).length,
  })),
)

function toggleSort(key) {
  if (sortKey.value === key) {
    sortDir.value = sortDir.value === 'asc' ? 'desc' : 'asc'
    return
  }
  sortKey.value = key
  sortDir.value = key === 'chapter' ? 'asc' : 'desc'
}

function ariaSort(key) {
  if (sortKey.value !== key) return 'none'
  return sortDir.value === 'asc' ? 'ascending' : 'descending'
}

function sortMark(key) {
  if (sortKey.value !== key) return '↕'
  return sortDir.value === 'asc' ? '↑' : '↓'
}

function clearFilters() {
  query.value = ''
  statusFilter.value = 'all'
}

function sparklineOf(row) {
  return buildSparkline(row.observations, 72, 22, 3)
}

watch(
  () => props.range,
  () => {
    query.value = ''
    statusFilter.value = 'all'
    sortKey.value = 'latestDate'
    sortDir.value = 'desc'
  },
)
</script>

<template>
  <section class="an-panel chapter-table-panel" aria-labelledby="chapter-table-title">
    <header class="an-panel__head">
      <div class="an-panel__title">
        <h2 id="chapter-table-title">章节明细</h2>
        <span v-if="range !== 'all'" class="range-caption">{{ rangeLabel }}</span>
      </div>
      <span class="an-panel__state">
        {{ rows.length === chapters.length ? `${chapters.length} 个章节` : `${rows.length} / ${chapters.length} 个章节` }}
      </span>
      <div v-if="chapters.length" class="table-toolbar">
        <label class="table-search">
          <AnIcon name="search" :size="14" />
          <span class="sr-only">搜索章节</span>
          <input
            v-model="query"
            type="search"
            placeholder="搜索章节名称"
            autocomplete="off"
            spellcheck="false"
          />
        </label>

        <label class="table-filter">
          <span class="sr-only">按学习状态筛选</span>
          <select v-model="statusFilter">
            <option v-for="option in statusFilterOptions" :key="option.value" :value="option.value">
              {{ option.label }}（{{ option.count }}）
            </option>
          </select>
          <AnIcon name="chevron-down" :size="13" />
        </label>
      </div>
    </header>

    <div v-if="chapters.length && rows.length" class="table-scroll">
      <table>
        <caption class="sr-only">
          章节掌握度明细：展示章节名称、练习天数、最新正确率、正确率变化、最近练习时间和学习状态
        </caption>
        <thead>
          <tr>
            <th :aria-sort="ariaSort('chapter')" scope="col">
              <button type="button" class="sort-btn" @click="toggleSort('chapter')">
                章节
                <span class="sort-mark" aria-hidden="true">{{ sortMark('chapter') }}</span>
              </button>
            </th>
            <th :aria-sort="ariaSort('days')" scope="col" class="col-center col-days">
              <button type="button" class="sort-btn" @click="toggleSort('days')">
                练习天数
                <span class="sort-mark" aria-hidden="true">{{ sortMark('days') }}</span>
              </button>
            </th>
            <th :aria-sort="ariaSort('accuracy')" scope="col" class="col-accuracy">
              <button type="button" class="sort-btn" @click="toggleSort('accuracy')">
                最新正确率
                <span class="sort-mark" aria-hidden="true">{{ sortMark('accuracy') }}</span>
              </button>
            </th>
            <th :aria-sort="ariaSort('delta')" scope="col" class="col-delta">
              <button type="button" class="sort-btn" @click="toggleSort('delta')">
                正确率变化
                <span class="sort-mark" aria-hidden="true">{{ sortMark('delta') }}</span>
              </button>
            </th>
            <th :aria-sort="ariaSort('latestDate')" scope="col" class="col-latest">
              <button type="button" class="sort-btn" @click="toggleSort('latestDate')">
                最近练习
                <span class="sort-mark" aria-hidden="true">{{ sortMark('latestDate') }}</span>
              </button>
            </th>
            <th :aria-sort="ariaSort('status')" scope="col">
              <button type="button" class="sort-btn" @click="toggleSort('status')">
                复习状态
                <span class="sort-mark" aria-hidden="true">{{ sortMark('status') }}</span>
              </button>
            </th>
            <th scope="col" class="col-action">
              <span class="sr-only">操作</span>
            </th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rows" :key="row.id">
            <td class="cell-chapter">
              <button
                type="button"
                class="chapter-name-btn"
                :title="`查看「${row.name}」诊断详情`"
                @click="$emit('open-detail', row.id)"
              >
                <span class="chapter-dot" :style="{ background: row.color }"></span>
                <span class="chapter-name">{{ row.name }}</span>
              </button>
            </td>
            <td class="cell-center col-days">
              <span class="num-cell">{{ row.days }}</span>
              <span class="unit-cell">天</span>
            </td>
            <td class="col-accuracy">
              <div class="accuracy-cell">
                <div class="accuracy-cell__top">
                  <strong class="num-strong">{{ formatPercent(row.latestAccuracy, 1) }}</strong>
                  <svg
                    class="mini-spark"
                    width="72"
                    height="22"
                    viewBox="0 0 72 22"
                    aria-hidden="true"
                  >
                    <polyline
                      v-if="sparklineOf(row).hasLine"
                      :points="sparklineOf(row).polyline"
                      fill="none"
                      :stroke="row.color"
                      stroke-width="1.6"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    />
                    <circle
                      v-if="sparklineOf(row).hasPoints"
                      :cx="sparklineOf(row).lastX"
                      :cy="sparklineOf(row).lastY"
                      r="2.4"
                      :fill="row.color"
                    />
                  </svg>
                </div>
              </div>
            </td>
            <td class="col-delta">
              <span
                v-if="row.delta !== null && row.delta !== undefined"
                class="delta-cell"
                :class="row.delta > 0 ? 'is-up' : row.delta < 0 ? 'is-down' : 'is-flat'"
                title="最近一次与首次正确率之差（百分点）"
              >
                <AnIcon
                  :name="row.delta < 0 ? 'arrow' : 'arrow-up-right'"
                  :size="11"
                />
                {{ formatPointDelta(row.delta, '个百分点') }}
              </span>
              <span v-else class="muted-cell">—</span>
            </td>
            <td class="col-latest">
              <span class="date-cell">{{ formatDateKey(row.latestDate) }}</span>
            </td>
            <td>
              <span class="an-status" :class="`an-status--${row.status?.tone || 'neutral'}`">
                {{ row.status?.label || '暂无判定' }}
              </span>
            </td>
            <td class="col-action">
              <button
                type="button"
                class="an-link-btn"
                :aria-label="`查看章节 ${row.name} 的详情`"
                @click="$emit('open-detail', row.id)"
              >
                详情
                <AnIcon name="arrow" :size="12" />
              </button>
            </td>
          </tr>
        </tbody>
      </table>
    </div>

    <div v-else-if="chapters.length" class="an-empty table-empty">
      <span class="an-empty__icon"><AnIcon name="search" :size="20" /></span>
      <span class="an-empty__title">没有匹配的章节</span>
      <span class="an-empty__desc">调整搜索关键词或学习状态筛选后再试。</span>
      <button type="button" class="an-btn" @click="clearFilters">清除筛选</button>
    </div>

    <div v-else class="an-empty table-empty">
      <span class="an-empty__icon"><AnIcon name="book" :size="20" /></span>
      <span class="an-empty__title">所选时间范围内暂无章节明细</span>
      <span class="an-empty__desc">
        换个时间范围，或完成一次练习。
      </span>
      <button v-if="range !== 'all'" type="button" class="an-btn" @click="$emit('reset-range')">
        查看全部时间
      </button>
    </div>

  </section>
</template>

<style scoped>
.chapter-table-panel .an-panel__head { align-items: center; justify-content: flex-start; margin-bottom: 18px; }
.chapter-table-panel .an-panel__title { display: flex; align-items: center; gap: 10px; }
.range-caption { font-size: 13px; color: var(--an-muted); }
.table-toolbar {
  margin-left: auto;
  width: min(100%, 405px);
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;

}

.table-search {
  position: relative;
  display: flex;
  align-items: center;
  flex: 1 1 190px;
  min-width: 150px;
  height: 38px;
  padding: 0 10px;
  gap: 7px;
  border: 1px solid var(--an-line);
  border-radius: 9px;
  background: #ffffff;
  color: var(--an-subtle);
  transition:
    border-color 0.18s ease,
    box-shadow 0.18s ease;
}

.table-search:focus-within {
  border-color: #e7a98a;
  box-shadow: 0 0 0 3px rgba(250, 97, 28, 0.1);
}

.table-search input {
  width: 100%;
  min-width: 0;
  height: 100%;
  padding: 0;
  border: 0;
  outline: none;
  background: transparent;
  color: var(--an-ink);
  font-size: 14px;
  line-height: 1.4;
}

.table-search input::placeholder {
  color: var(--an-subtle);
}

.table-search input::-webkit-search-cancel-button {
  cursor: pointer;
}

.table-filter {
  position: relative;
  display: flex;
  align-items: center;
  flex: none;
  height: 38px;
  color: var(--an-muted);
}

.table-filter select {
  height: 100%;
  padding: 0 27px 0 10px;
  border: 1px solid var(--an-line);
  border-radius: 9px;
  outline: none;
  background: #ffffff;
  color: var(--an-ink-soft);
  font-size: 14px;
  font-weight: 550;
  cursor: pointer;
  appearance: none;
}

.table-filter select:focus-visible {
  border-color: #e7a98a;
  box-shadow: 0 0 0 3px rgba(250, 97, 28, 0.1);
}

.table-filter > svg {
  position: absolute;
  right: 9px;
  pointer-events: none;
  color: var(--an-subtle);
}

.table-scroll {
  width: 100%;
  overflow-x: auto;
  border: 1px solid var(--an-line);
  border-radius: 12px;
  background: #ffffff;
}

.table-scroll table {
  width: 100%;
  min-width: 0;
  border-collapse: collapse;
  table-layout: auto;
}

.table-scroll thead {
  background: #f8f9fb;
}

.table-scroll th {
  padding: 13px 12px;
  border-bottom: 1px solid var(--an-line);
  color: var(--an-muted);
  font-size: 13px;
  font-weight: 650;
  letter-spacing: 0.02em;
  text-align: left;
  white-space: nowrap;
}

.table-scroll td {
  padding: 17px 12px;
  border-bottom: 1px solid var(--an-line-soft);
  color: var(--an-ink-soft);
  font-size: 14px;
  line-height: 1.45;
  vertical-align: middle;
}

.table-scroll tbody tr:last-child td {
  border-bottom: 0;
}

.table-scroll tbody tr {
  transition: background 0.16s ease;
}

.table-scroll tbody tr:hover {
  background: #fbfcfd;
}

.col-center {
  text-align: center !important;
}

.col-action {
  width: 76px;
  text-align: right !important;
}

.sort-btn {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  padding: 0;
  border: 0;
  background: transparent;
  color: inherit;
  font-size: inherit;
  font-weight: inherit;
  letter-spacing: inherit;
  cursor: pointer;
  white-space: nowrap;
}

.sort-btn:hover {
  color: var(--an-ink);
}

.sort-btn:focus-visible {
  outline: 2px solid #d85315;
  outline-offset: 2px;
  border-radius: 3px;
}

.sort-mark {
  color: #b3bccb;
  font-size: 10px;
  line-height: 1;
}

th[aria-sort='ascending'] .sort-mark,
th[aria-sort='descending'] .sort-mark {
  color: var(--an-brand-deep);
}

.cell-chapter {
  min-width: 190px;
}

.chapter-name-btn {
  display: inline-flex;
  align-items: flex-start;
  gap: 7px;
  max-width: 100%;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--an-ink);
  font-size: 14px;
  font-weight: 600;
  line-height: 1.45;
  text-align: left;
  cursor: pointer;
}

.chapter-name-btn:hover .chapter-name {
  color: var(--an-brand-deep);
}

.chapter-dot {
  flex: none;
  width: 7px;
  height: 7px;
  margin-top: 6px;
  border-radius: 50%;
}

.chapter-name {
  overflow-wrap: anywhere;
  transition: color 0.16s ease;
}

.cell-center {
  text-align: center;
  white-space: nowrap;
}

.num-cell {
  color: var(--an-ink-soft);
  font-weight: 650;
  font-variant-numeric: tabular-nums;
}

.unit-cell {
  margin-left: 2px;
  color: var(--an-subtle);
  font-size: 13px;
}

.accuracy-cell {
  display: grid;
  gap: 4px;
  min-width: 118px;
}

.accuracy-cell__top {
  display: flex;
  align-items: center;
  gap: 6px;
}

.num-strong {
  color: var(--an-ink);
  font-size: 14px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.mini-spark {
  display: block;
  flex: none;
  overflow: visible;
}

.delta-cell {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  font-size: 13px;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  white-space: nowrap;
}

.delta-cell.is-up {
  color: #0b6b47;
}

.delta-cell.is-down {
  color: #b42318;
}

.delta-cell.is-flat {
  color: var(--an-muted);
}

.muted-cell {
  color: var(--an-subtle);
}

.date-cell {
  color: var(--an-muted);
  font-size: 13px;
  white-space: nowrap;
}

.table-empty {
  min-height: 210px;
  border: 1px dashed var(--an-line);
  border-radius: 12px;
}

@media (max-width: 1080px) {
  .mini-spark { display: none; }
  .accuracy-cell { min-width: 0; }
  .table-scroll th, .table-scroll td { padding-inline: 8px; }
}
@media (max-width: 880px) {
  .table-toolbar { width: 100%; }
  .table-search { flex: 1; min-width: 0; }
  .table-filter select { font-size: 13px; }

  /* 移动端收敛为核心列，避免横向滚动与页面级溢出。 */
  .table-scroll table {
    min-width: 0;
  }

  .table-scroll .col-days,
  .table-scroll .col-delta,
  .table-scroll .col-latest {
    display: none;
  }

  .table-scroll th,
  .table-scroll td {
    padding: 9px 7px;
  }

  .cell-chapter {
    min-width: 0;
  }

  .accuracy-cell {
    min-width: 68px;
    gap: 3px;
  }

  .mini-spark {
    display: none;
  }

  .col-action {
    width: 44px;
  }
}

@media (max-width: 550px) {
  .table-scroll .col-action { display: none; }
  .chapter-name-btn { font-size: 13px; }
  .chapter-name { color: var(--an-brand-deep); }
  .table-scroll th, .table-scroll td { padding: 12px 5px; font-size: 12px; }
  .chapter-dot { display: none; }
  .table-scroll .an-status { padding: 3px 6px; }
}
@media (prefers-reduced-motion: reduce) {
  .table-scroll tbody tr,
  .chapter-name,
  .table-search {
    transition: none;
  }
}
</style>
