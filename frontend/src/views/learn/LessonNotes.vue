<script setup>
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useEditor, EditorContent } from '@tiptap/vue-3'
import StarterKit from '@tiptap/starter-kit'
import { Markdown } from '@tiptap/markdown'
import LearnIcon from './components/LearnIcon.vue'
import { fetchLessonNote, saveLessonNote } from '@/api/me'

/**
 * 学习笔记（决策 D-24）：Tiptap 富文本编辑器，Markdown 落库。
 * 进入课时自动加载并渲染，编辑后 800ms 防抖自动保存到服务器；
 * 支持全屏编辑（Fullscreen API，Esc 退出）。
 */
const props = defineProps({
  videoId: { type: String, default: '' },
  lessonTitle: { type: String, default: '' },
})

const status = ref('')
const statusTone = ref('muted')
const notesShell = ref(null)
const isFullscreen = ref(false)

const editor = useEditor({
  extensions: [StarterKit, Markdown],
  content: '',
  editorProps: { attributes: { class: 'notes-prose' } },
  onUpdate: () => scheduleSave(),
})

const charCount = computed(() => toMarkdown().length)

/** @tiptap/markdown 的取值 API 跨版本有差异（editor 方法 / storage 包装），逐层兜底。 */
function toMarkdown() {
  const ed = editor.value
  if (!ed) return ''
  if (typeof ed.getMarkdown === 'function') return ed.getMarkdown()
  const storage = ed.storage?.markdown
  if (typeof storage?.getMarkdown === 'function') return storage.getMarkdown()
  if (typeof storage?.manager?.getMarkdown === 'function') return storage.manager.getMarkdown()
  return ''
}

function setStatus(text, tone = 'muted') {
  status.value = text
  statusTone.value = tone
}

let saveTimer = null

async function load() {
  const videoId = props.videoId
  if (!videoId || !editor.value) return
  if (saveTimer) {
    clearTimeout(saveTimer)
    saveTimer = null
  }
  try {
    const data = await fetchLessonNote(videoId)
    if (props.videoId !== videoId) return // 切换课时后旧响应作废
    // contentMd 是 Markdown，必须显式声明内容类型，否则按纯文本插入不渲染
    editor.value.commands.setContent(data.contentMd || '', {
      emitUpdate: false,
      contentType: 'markdown',
    })
    setStatus('已同步', 'saved')
  } catch (error) {
    if (props.videoId !== videoId) return
    setStatus(error?.code === 70002 ? '登录后可同步笔记' : '笔记加载失败，请稍后重试', 'error')
  }
}

function scheduleSave() {
  if (!props.videoId) return
  setStatus('编辑中…', 'muted')
  if (saveTimer) clearTimeout(saveTimer)
  saveTimer = setTimeout(() => {
    saveTimer = null
    void save()
  }, 800)
}

async function save() {
  if (!editor.value || !props.videoId) return
  const videoId = props.videoId
  const contentMd = toMarkdown()
  setStatus('保存中…', 'muted')
  try {
    await saveLessonNote(videoId, contentMd)
    if (props.videoId !== videoId) return
    setStatus('已保存到服务器', 'saved')
  } catch (error) {
    if (props.videoId !== videoId) return
    setStatus(
      error?.code === 70009 ? '本节视频不存在，无法保存' : '保存失败，继续编辑会自动重试',
      'error',
    )
  }
}

function flushPending() {
  if (saveTimer) {
    clearTimeout(saveTimer)
    saveTimer = null
    void save()
  }
}

/**
 * 全屏编辑（决策 D-24）。
 *
 * 原生 Fullscreen API 在**受限环境里会被直接拒绝**（内嵌浏览器 / iframe 没有
 * `allow="fullscreen"` 权限），而且拒绝时浏览器不报错——表现就是「点了没反应」。
 * 所以这里以 **CSS 铺满**为主路径（`position: fixed`，任何环境都生效），
 * 原生 API 只作为「顺便把浏览器地址栏也收起来」的增强：调不通就静默回落。
 */
async function toggleFullscreen() {
  if (isFullscreen.value) {
    await exitFullscreen()
    return
  }
  const el = notesShell.value
  if (el && typeof el.requestFullscreen === 'function') {
    try {
      await el.requestFullscreen()
      return // 原生成功后由 fullscreenchange 事件同步状态
    } catch {
      // 被拒绝（iframe / 权限 / 不支持）→ 落到 CSS 铺满
    }
  }
  isFullscreen.value = true
  document.body.classList.add('notes-fullscreen-open')
}

async function exitFullscreen() {
  if (document.fullscreenElement) {
    try {
      await document.exitFullscreen()
    } catch {
      /* 忽略：CSS 铺满状态照样能退出 */
    }
  }
  isFullscreen.value = false
  document.body.classList.remove('notes-fullscreen-open')
}

function onFullscreenChange() {
  isFullscreen.value = Boolean(document.fullscreenElement)
  if (!document.fullscreenElement) document.body.classList.remove('notes-fullscreen-open')
}

function onKeydown(event) {
  if (event.key === 'Escape' && isFullscreen.value && !document.fullscreenElement) {
    void exitFullscreen()
  }
}

onMounted(() => {
  window.addEventListener('pagehide', flushPending)
  window.addEventListener('keydown', onKeydown)
  document.addEventListener('fullscreenchange', onFullscreenChange)
})

onBeforeUnmount(() => {
  window.removeEventListener('pagehide', flushPending)
  window.removeEventListener('keydown', onKeydown)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
  document.body.classList.remove('notes-fullscreen-open')
  if (saveTimer) clearTimeout(saveTimer)
})

watch([() => props.videoId, editor], ([videoId, ed]) => {
  if (videoId && ed) void load()
})
</script>

<template>
  <div ref="notesShell" class="notes" :class="{ 'notes--fullscreen': isFullscreen }">
    <div class="notes-head">
      <div>
        <h3 class="aux-title"><LearnIcon name="note" :size="18" />学习笔记</h3>
        <p v-if="lessonTitle" class="aux-sub">
          记录《{{ lessonTitle }}》的重点、疑问或代码片段。
        </p>
      </div>
      <span v-if="status" class="notes-status" :data-tone="statusTone" role="status">
        <span class="notes-dot" aria-hidden="true"></span>{{ status }}
      </span>
    </div>

    <div class="notes-editor">
      <div v-if="editor" class="notes-toolbar" role="toolbar" aria-label="笔记格式工具栏">
        <button
          type="button"
          class="nt-btn"
          title="撤销（Ctrl+Z）"
          :disabled="!editor.can().undo()"
          @click="editor.chain().focus().undo().run()"
        >
          ↺
        </button>
        <button
          type="button"
          class="nt-btn"
          title="重做（Ctrl+Y）"
          :disabled="!editor.can().redo()"
          @click="editor.chain().focus().redo().run()"
        >
          ↻
        </button>
        <span class="nt-sep" aria-hidden="true"></span>
        <button
          type="button"
          class="nt-btn"
          :class="{ on: editor.isActive('heading', { level: 2 }) }"
          title="标题 2"
          @click="editor.chain().focus().toggleHeading({ level: 2 }).run()"
        >
          H2
        </button>
        <button
          type="button"
          class="nt-btn"
          :class="{ on: editor.isActive('heading', { level: 3 }) }"
          title="标题 3"
          @click="editor.chain().focus().toggleHeading({ level: 3 }).run()"
        >
          H3
        </button>
        <span class="nt-sep" aria-hidden="true"></span>
        <button
          type="button"
          class="nt-btn nt-btn--b"
          :class="{ on: editor.isActive('bold') }"
          title="粗体（Ctrl+B）"
          @click="editor.chain().focus().toggleBold().run()"
        >
          B
        </button>
        <button
          type="button"
          class="nt-btn nt-btn--i"
          :class="{ on: editor.isActive('italic') }"
          title="斜体（Ctrl+I）"
          @click="editor.chain().focus().toggleItalic().run()"
        >
          I
        </button>
        <button
          type="button"
          class="nt-btn"
          :class="{ on: editor.isActive('strike') }"
          title="删除线"
          @click="editor.chain().focus().toggleStrike().run()"
        >
          S
        </button>
        <span class="nt-sep" aria-hidden="true"></span>
        <button
          type="button"
          class="nt-btn"
          :class="{ on: editor.isActive('bulletList') }"
          title="无序列表"
          @click="editor.chain().focus().toggleBulletList().run()"
        >
          •—
        </button>
        <button
          type="button"
          class="nt-btn"
          :class="{ on: editor.isActive('orderedList') }"
          title="有序列表"
          @click="editor.chain().focus().toggleOrderedList().run()"
        >
          1.
        </button>
        <button
          type="button"
          class="nt-btn"
          :class="{ on: editor.isActive('blockquote') }"
          title="引用"
          @click="editor.chain().focus().toggleBlockquote().run()"
        >
          ❝
        </button>
        <button
          type="button"
          class="nt-btn nt-btn--mono"
          :class="{ on: editor.isActive('codeBlock') }"
          title="代码块"
          @click="editor.chain().focus().toggleCodeBlock().run()"
        >
          &lt;/&gt;
        </button>
        <span class="nt-spacer" aria-hidden="true"></span>
        <span class="nt-count">{{ charCount }} 字</span>
        <button
          type="button"
          class="nt-btn"
          :class="{ on: isFullscreen }"
          :title="isFullscreen ? '退出全屏（Esc）' : '全屏编辑'"
          @click="toggleFullscreen"
        >
          ⛶
        </button>
      </div>
      <editor-content :editor="editor" class="notes-body" />
    </div>
  </div>
</template>
