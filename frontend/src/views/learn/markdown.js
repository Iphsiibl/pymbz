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
