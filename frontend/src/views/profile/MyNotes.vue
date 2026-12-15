<script setup>
import { computed, ref, watch } from 'vue'
import { fetchMyNotes, saveLessonNote } from '@/api/me'
import { useRequest } from '@/composables/useRequest'
import { useAuthStore } from '@/stores/auth'
import RequestState from '@/components/RequestState.vue'
import MarkdownEditorFrame from './MarkdownEditorFrame.vue'

/**
 * 个人中心「我的笔记」（决策 D-24）：列表 / 查看 / 编辑 / 导出 Markdown。
 * 接口只认登录令牌，不查购课 / VIP——VIP 到期后仍可查看与导出历史笔记。
 *
 * 列表口径：接口一次返回全部笔记（契约 §2.28），**搜索与分页在前端做**——
 * 每页 5 条，搜索匹配课时标题 / 课程 / 章节 / 笔记内容；导出始终针对**全部**笔记。
 */
const auth = useAuthStore()
const { data, loading, error, retry } = useRequest(() => auth.studentId, fetchMyNotes)
const items = computed(() => data.value?.items || [])

const PAGE_SIZE = 5
const keyword = ref('')
const page = ref(1)

const activeId = ref('') // 当前展开的笔记（查看态）
const editingId = ref('') // 当前编辑中的笔记
const saving = ref(false)
const message = ref('')
const frame = ref(null)

/** 搜索：课时标题 / 课程 / 章节 / 正文，任一命中即保留（不区分大小写）。 */
const filtered = computed(() => {
  const key = keyword.value.trim().toLowerCase()
  if (!key) return items.value
  return items.value.filter((note) =>
    [note.videoTitle, note.courseTitle, note.chapterTitle, note.contentMd]
      .filter(Boolean)
      .some((field) => field.toLowerCase().includes(key)),
  )
})

const totalPages = computed(() => Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)))
const pageItems = computed(() =>
  filtered.value.slice((page.value - 1) * PAGE_SIZE, page.value * PAGE_SIZE),
)
const isFiltered = computed(() => Boolean(keyword.value.trim()))

// 搜索词变化后回到第一页；结果变少时把越界的页码拉回来。
watch([keyword, filtered], () => {
  if (page.value > totalPages.value) page.value = totalPages.value
  else if (page.value === 0) page.value = 1
})
watch(keyword, () => {
  page.value = 1
})

function clearSearch() {
  keyword.value = ''
  page.value = 1
}

function goToPage(next) {
  page.value = next
  activeId.value = ''
  editingId.value = ''
}

function toggleView(note) {
  if (activeId.value === note.videoId && !editingId.value) {
    activeId.value = ''
    return
  }
  editingId.value = ''
  message.value = ''
  activeId.value = note.videoId
}

function startEdit(note) {
  activeId.value = note.videoId
  editingId.value = note.videoId
  message.value = ''
}

async function saveEdit(note) {
  // v-for 里的模板 ref 会收集成数组（同时只有一张编辑卡，取第一个）
  const editorEl = Array.isArray(frame.value) ? frame.value[0] : frame.value
  if (!editorEl || saving.value) return
  saving.value = true
  message.value = ''
  try {
    await saveLessonNote(note.videoId, editorEl.getMarkdown())
    editingId.value = ''
    message.value = `《${note.videoTitle}》笔记已保存`
    await retry()
  } catch {
    message.value = '保存失败，请重试'
  } finally {
    saving.value = false
  }
}

/** 摘要：剥掉 Markdown 标记，**跳过标题行**（课时标题已单独用粗体展示，避免重复混淆）。 */
function preview(content) {
  const text = (content || '')
    .split('\n')
    .filter((line) => !/^\s{0,3}#{1,6}\s/.test(line))
    .join(' ')
    .replace(/[#>*`~[\]!()-]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim()
  return text.length > 110 ? `${text.slice(0, 110)}…` : text || '（仅标题，无正文）'
}

function formatDate(value) {
  return (value || '').slice(0, 10) || '—'
}

function safeName(name) {
  return (name || '笔记').replace(/[\\/:*?"<>|]/g, '_')
}

function download(filename, text) {
  const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

function exportOne(note) {
  const head = `# ${note.videoTitle}\n\n> ${note.courseTitle} · ${note.chapterTitle}\n\n`
  download(`${safeName(note.videoTitle)}.md`, `${head}${note.contentMd || ''}\n`)
}

function exportAll() {
  const parts = items.value.map(
    (note) =>
      `# ${note.videoTitle}\n\n> ${note.courseTitle} · ${note.chapterTitle} · 更新于 ${
        note.updatedAt || ''
      }\n\n${note.contentMd || ''}`,
  )
  const head = `# 我的笔记（码帮智）\n\n共 ${items.value.length} 条，导出于 ${new Date().toLocaleString('zh-CN')}\n\n---\n\n`
  download(
    `我的笔记-${new Date().toISOString().slice(0, 10)}.md`,
    `${head}${parts.join('\n\n---\n\n')}\n`,
  )
}
</script>

<template>
  <section class="panel stack my-notes">
    <div class="line spread mn-head">
      <h2>
        我的笔记
        <small v-if="items.length">（{{ items.length }}）</small>
        <small v-if="isFiltered" class="mn-filtered">· 筛选出 {{ filtered.length }} 条</small>
      </h2>
      <div class="line mn-tools">
        <input
          v-model="keyword"
          class="field mn-search"
          type="search"
          placeholder="搜索笔记：课时 / 课程 / 内容"
          aria-label="搜索我的笔记"
          maxlength="100"
        />
        <button v-if="isFiltered" class="action secondary" @click="clearSearch">
          清空筛选
        </button>
        <button v-if="items.length" class="action secondary" @click="exportAll">
          导出全部 Markdown
        </button>
      </div>
    </div>

    <RequestState v-if="loading || error" :loading="loading" :error="error" @retry="retry" />
    <p v-else-if="!items.length" class="notice">
      还没有笔记。在课程学习页的「学习笔记」里记下的内容会出现在这里；VIP 到期后也能在这里查看和导出。
    </p>
    <p v-else-if="!filtered.length" class="notice">
      没有匹配「{{ keyword.trim() }}」的笔记，换个关键词试试。
    </p>
    <ul v-else class="mn-list">
      <li v-for="note in pageItems" :key="note.videoId" class="mn-item">
        <div class="mn-meta">
          <b>{{ note.videoTitle }}</b>
          <span class="mn-sub">
            {{ note.courseTitle }} · {{ note.chapterTitle }} · {{ formatDate(note.updatedAt) }}
          </span>
          <p v-if="activeId !== note.videoId" class="mn-preview">
            {{ preview(note.contentMd) }}
          </p>
        </div>
        <div class="mn-actions">
          <button class="action secondary" @click="toggleView(note)">
            {{ activeId === note.videoId && !editingId ? '收起' : '查看' }}
          </button>
          <button
            v-if="editingId !== note.videoId"
            class="action secondary"
            @click="startEdit(note)"
          >
            编辑
          </button>
          <button class="action secondary" @click="exportOne(note)">导出</button>
        </div>

        <div v-if="editingId === note.videoId" class="mn-edit">
          <MarkdownEditorFrame ref="frame" :content="note.contentMd" editable toolbar />
          <div class="line">
            <button class="action" :disabled="saving" @click="saveEdit(note)">
              {{ saving ? '保存中…' : '保存' }}
            </button>
            <button class="text-link" @click="editingId = ''">取消</button>
          </div>
        </div>
        <div v-else-if="activeId === note.videoId" class="mn-view">
          <MarkdownEditorFrame :content="note.contentMd" />
        </div>
      </li>
    </ul>

    <el-pagination
      v-if="totalPages > 1"
      class="mn-pager"
      layout="prev, pager, next"
      background
      :pager-count="5"
      :page-count="totalPages"
      :current-page="page"
      @current-change="goToPage"
    />

    <small v-if="message" role="status">{{ message }}</small>
  </section>
</template>

<style scoped>
.my-notes {
  min-width: 0;
}
.mn-head {
  align-items: center;
}
.mn-head h2 {
  display: flex;
  align-items: baseline;
  gap: 4px;
  flex-wrap: wrap;
}
.mn-filtered {
  color: var(--mbz-brand-dark);
}
.mn-tools {
  gap: 10px;
  flex-wrap: wrap;
}
.mn-search {
  width: 250px;
}
.mn-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 10px;
}
/* 卡片用两列 grid：左边标题与摘要，右边固定操作按钮组——
   内容长短不影响按钮位置（不会掉到下一行左对齐）。 */
.mn-item {
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-sm);
  padding: 13px 15px;
  background: #fff;
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
  gap: 12px 14px;
}
.mn-meta {
  display: grid;
  gap: 4px;
  min-width: 0;
}
.mn-meta b {
  font-size: 15px;
}
.mn-sub {
  font-size: 12.5px;
  color: var(--mbz-muted);
}
.mn-preview {
  margin: 2px 0 0;
  font-size: 13.5px;
  color: var(--mbz-muted);
  overflow: hidden;
  text-overflow: ellipsis;
}
.mn-actions {
  display: flex;
  gap: 8px;
  flex: none;
  align-items: flex-start;
}
.mn-actions .action {
  min-width: 60px;
  padding-inline: 14px;
}
.mn-edit {
  grid-column: 1 / -1;
  display: grid;
  gap: 10px;
}
.mn-edit .line {
  gap: 12px;
}
.mn-view {
  grid-column: 1 / -1;
  background: var(--mbz-bg);
  border-radius: var(--mbz-radius-sm);
}
.mn-pager {
  justify-self: center;
}
@media (max-width: 700px) {
  .mn-item {
    grid-template-columns: minmax(0, 1fr);
  }
  .mn-actions {
    justify-content: flex-start;
  }
  .mn-search {
    width: 100%;
  }
  .mn-tools {
    width: 100%;
  }
}
</style>
