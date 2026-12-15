function escapeHtml(text) {
  return String(text ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
    .replace(/'/g, '&#39;')
}

function renderInline(escaped) {
  return escaped
    .replace(/`([^`]+)`/g, '<code>$1</code>')
    .replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>')
    .replace(/__([^_]+)__/g, '<strong>$1</strong>')
}

/**
 * 将 AI 回答中的轻量 Markdown（标题、列表、加粗、行内代码、代码块）转换为安全 HTML。
 * 先做 HTML 转义，再套用固定标签，避免把模型输出直接注入为 HTML。
 */
export function renderMarkdown(raw) {
  if (!raw) return ''
  const lines = String(raw).replace(/\r\n?/g, '\n').split('\n')
  const html = []
  let inCode = false
  let codeLines = []
  let listType = ''
  let paragraph = []

  const flushParagraph = () => {
    if (!paragraph.length) return
    html.push(`<p>${paragraph.map(renderInline).join('<br>')}</p>`)
    paragraph = []
  }
  const flushList = () => {
    if (!listType) return
    html.push(`</${listType}>`)
    listType = ''
  }
  const flush = () => {
    flushParagraph()
    flushList()
  }

  for (const line of lines) {
    if (/^\s*```/.test(line)) {
      flush()
      if (inCode) {
        html.push(`<pre><code>${escapeHtml(codeLines.join('\n'))}</code></pre>`)
        codeLines = []
        inCode = false
      } else {
        inCode = true
      }
      continue
    }
    if (inCode) {
      codeLines.push(line)
      continue
    }
    if (!line.trim()) {
      flush()
      continue
    }
    const heading = line.match(/^\s{0,3}#{1,6}\s+(.+?)\s*#*$/)
    if (heading) {
      flush()
      html.push(`<h4 class="md-heading">${renderInline(escapeHtml(heading[1]))}</h4>`)
      continue
    }
    const unordered = line.match(/^\s*[-*+]\s+(.+)$/)
    const ordered = line.match(/^\s*\d+[.)]\s+(.+)$/)
    if (unordered || ordered) {
      flushParagraph()
      const type = unordered ? 'ul' : 'ol'
      if (listType && listType !== type) flushList()
      if (!listType) {
        listType = type
        html.push(`<${type}>`)
      }
      html.push(`<li>${renderInline(escapeHtml((unordered || ordered)[1]))}</li>`)
      continue
    }
    flushList()
    paragraph.push(escapeHtml(line.trim()))
  }
  if (inCode) html.push(`<pre><code>${escapeHtml(codeLines.join('\n'))}</code></pre>`)
  flush()
  return html.join('')
}

/** 后端检索可能在同一锚点返回多条分片，展示前按课件/章节/锚点去重。 */
export function dedupeSources(sources) {
  const seen = new Set()
  const out = []
  for (const source of Array.isArray(sources) ? sources : []) {
    const key = [
      source?.docTitle || source?.chapterTitle || '',
      source?.docId || '',
      source?.chapterId || '',
      source?.anchor || '',
    ].join('|')
    if (seen.has(key)) continue
    seen.add(key)
    out.push(source)
  }
  return out
}

/** 来源对应的课件标识：文件来源是文件名，DB 来源是 chapter/video ID。 */
export function sourceDocId(source) {
  return String(source?.docTitle || source?.docId || '').trim()
}

/** 文件来源的 docTitle 即课件文件名；chap_/vid_/doc_ 占位 ID 不对应原始文件。 */
export function docIdOf(source) {
  const title = sourceDocId(source)
  if (!title || /^(chap|vid|doc)_/i.test(title)) return ''
  return title
}

/** 是否为可打开原始 PDF / Markdown 文件来源。 */
export function isFileSource(source) {
  return Boolean(docIdOf(source))
}

export function anchorLabel(anchor) {
  const text = String(anchor ?? '').trim()
  if (!text || text === '#') return ''
  return text.replace(/^#+\s*/, '').trim() || text
}

export function sourceLabel(source) {
  const name = source?.chapterTitle || source?.docTitle || '课件'
  const anchor = anchorLabel(source?.anchor)
  const usefulAnchor = anchor && !name.includes(anchor) && !anchor.includes(name)
  return usefulAnchor ? `${name} · ${anchor}` : name
}

export function excerptSnippet(excerpt, max = 110) {
  const text = String(excerpt ?? '').replace(/\s+/g, ' ').trim()
  if (!text) return ''
  return text.length > max ? `${text.slice(0, max)}…` : text
}

function parseDate(value) {
  if (!value) return null
  if (value instanceof Date) return Number.isNaN(value.getTime()) ? null : value
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? null : date
}

const pad = (n) => String(n).padStart(2, '0')

export function formatConversationTime(value, now = new Date()) {
  const date = parseDate(value)
  if (!date) return ''
  const day = `${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
  const dayText =
    date.getFullYear() === now.getFullYear() ? day : `${date.getFullYear()}-${day}`
  return `${dayText} ${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function formatMessageTime(value, now = new Date()) {
  const date = parseDate(value)
  if (!date) return ''
  const time = `${pad(date.getHours())}:${pad(date.getMinutes())}`
  const sameDay =
    date.getFullYear() === now.getFullYear() &&
    date.getMonth() === now.getMonth() &&
    date.getDate() === now.getDate()
  if (sameDay) return time
  return `${formatConversationTime(value, now)}`
}

function startOfDay(date) {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate()).getTime()
}

/** 按最近一次使用时间从新到旧分组，供历史会话侧栏展示。 */
export function groupConversations(list, now = new Date()) {
  const dayMs = 24 * 60 * 60 * 1000
  const today = startOfDay(now)
  const sorted = [...(Array.isArray(list) ? list : [])]
    .filter((item) => item && item.conversationId)
    .sort((a, b) => (parseDate(b.lastTime)?.getTime() || 0) - (parseDate(a.lastTime)?.getTime() || 0))
  const groups = new Map()
  for (const item of sorted) {
    const date = parseDate(item.lastTime)
    let key = 'unknown'
    let label = '更早'
    if (date) {
      const diff = Math.max(0, Math.round((today - startOfDay(date)) / dayMs))
      if (diff === 0) {
        key = 'today'
        label = '今天'
      } else if (diff === 1) {
        key = 'yesterday'
        label = '昨天'
      } else if (diff <= 6) {
        key = 'week'
        label = '近 7 天'
      } else {
        key = `date-${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
        label = `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
      }
    }
    if (!groups.has(key)) groups.set(key, { key, label, items: [] })
    groups.get(key).items.push(item)
  }
  return [...groups.values()]
}

export function buildLessonContext({
  courseTitle = '',
  chapterTitle = '',
  lessonTitle = '',
  lessonSummary = '',
} = {}) {
  const parts = []
  if (courseTitle) parts.push(`课程《${courseTitle}》`)
  if (chapterTitle) parts.push(`章节《${chapterTitle}》`)
  if (lessonTitle) parts.push(`课时《${lessonTitle}》`)
  const where = parts.length ? `我正在学习${parts.join('、')}。` : ''
  const summary = lessonSummary ? `本课时简介：${lessonSummary} ` : ''
  return `${where}${summary}`
}

export function buildLessonQuestion(question, context = '') {
  const text = String(question ?? '').trim()
  return context ? `${context}我的问题是：${text}` : text
}
