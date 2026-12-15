<script setup>
import { watch } from 'vue'
import { useEditor, EditorContent } from '@tiptap/vue-3'
import StarterKit from '@tiptap/starter-kit'
import { Markdown } from '@tiptap/markdown'

/**
 * Markdown 编辑/渲染两用框架（决策 D-24，个人中心「我的笔记」用）。
 * - `editable=false`：只读渲染（Markdown → 富文本）；
 * - `editable=true` + `toolbar`：轻量工具栏编辑；`getMarkdown()` 取源文本。
 * 内容源文本一律 Markdown，与学习页笔记同一存储格式。
 */
const props = defineProps({
  content: { type: String, default: '' },
  editable: { type: Boolean, default: false },
  toolbar: { type: Boolean, default: false },
})

const editor = useEditor({
  extensions: [StarterKit, Markdown],
  content: '',
  editable: props.editable,
  editorProps: { attributes: { class: 'mn-prose' } },
})

// 初始与后续内容都显式按 Markdown 解析，避免 `**加粗**` 之类被当纯文本渲染；
// editor 也在侦听源里：immediate 触发时实例尚未创建，等它就绪后再灌内容
watch(
  [() => props.content, editor],
  ([value, ed]) => {
    if (ed && (value || '') !== toMarkdown()) {
      ed.commands.setContent(value || '', {
        emitUpdate: false,
        contentType: 'markdown',
      })
    }
  },
  { immediate: true },
)

watch(
  () => props.editable,
  (value) => editor.value?.setEditable(value),
)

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

defineExpose({
  getMarkdown: toMarkdown,
})
</script>

<template>
  <div class="mn-frame" :class="{ editable: props.editable }">
    <div v-if="toolbar && editor" class="mn-toolbar" role="toolbar" aria-label="笔记格式工具栏">
      <button
        type="button"
        class="mn-btn mn-btn--b"
        :class="{ on: editor.isActive('bold') }"
        title="粗体"
        @click="editor.chain().focus().toggleBold().run()"
      >
        B
      </button>
      <button
        type="button"
        class="mn-btn mn-btn--i"
        :class="{ on: editor.isActive('italic') }"
        title="斜体"
        @click="editor.chain().focus().toggleItalic().run()"
      >
        I
      </button>
      <span class="mn-sep" aria-hidden="true"></span>
      <button
        type="button"
        class="mn-btn"
        :class="{ on: editor.isActive('heading', { level: 2 }) }"
        title="标题 2"
        @click="editor.chain().focus().toggleHeading({ level: 2 }).run()"
      >
        H2
      </button>
      <button
        type="button"
        class="mn-btn"
        :class="{ on: editor.isActive('heading', { level: 3 }) }"
        title="标题 3"
        @click="editor.chain().focus().toggleHeading({ level: 3 }).run()"
      >
        H3
      </button>
      <span class="mn-sep" aria-hidden="true"></span>
      <button
        type="button"
        class="mn-btn"
        :class="{ on: editor.isActive('bulletList') }"
        title="无序列表"
        @click="editor.chain().focus().toggleBulletList().run()"
      >
        •—
      </button>
      <button
        type="button"
        class="mn-btn"
        :class="{ on: editor.isActive('orderedList') }"
        title="有序列表"
        @click="editor.chain().focus().toggleOrderedList().run()"
      >
        1.
      </button>
      <button
        type="button"
        class="mn-btn"
        :class="{ on: editor.isActive('blockquote') }"
        title="引用"
        @click="editor.chain().focus().toggleBlockquote().run()"
      >
        ❝
      </button>
      <button
        type="button"
        class="mn-btn mn-btn--mono"
        :class="{ on: editor.isActive('codeBlock') }"
        title="代码块"
        @click="editor.chain().focus().toggleCodeBlock().run()"
      >
        &lt;/&gt;
      </button>
    </div>
    <EditorContent :editor="editor" class="mn-host" />
  </div>
</template>

<style scoped>
.mn-frame {
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-sm);
  background: #fff;
  overflow: hidden;
}
.mn-frame.editable:focus-within {
  border-color: var(--mbz-brand);
  box-shadow: 0 0 0 3px rgba(250, 97, 28, 0.12);
}
.mn-toolbar {
  display: flex;
  align-items: center;
  gap: 2px;
  flex-wrap: wrap;
  border-bottom: 1px solid var(--mbz-line);
  background: #f6f7f9;
  padding: 6px 8px;
}
.mn-btn {
  min-width: 30px;
  height: 28px;
  padding: 0 7px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border: 0;
  background: transparent;
  border-radius: 7px;
  font-size: 13px;
  line-height: 1;
  color: var(--mbz-ink);
  cursor: pointer;
}
.mn-btn:hover {
  background: #ececf0;
}
.mn-btn.on {
  background: var(--mbz-brand-soft);
  color: var(--mbz-brand);
  font-weight: 700;
}
.mn-btn--b {
  font-weight: 800;
}
.mn-btn--i {
  font-style: italic;
  font-family: Georgia, serif;
}
.mn-btn--mono {
  font-family: ui-monospace, Consolas, monospace;
  font-size: 12px;
}
.mn-sep {
  width: 1px;
  height: 18px;
  background: var(--mbz-line);
  margin: 0 6px;
}
.mn-host :deep(.mn-prose) {
  padding: 13px 16px 16px;
  min-height: 110px;
  outline: none;
  font-size: 14.5px;
  line-height: 1.8;
  color: var(--mbz-ink);
  overflow-wrap: anywhere;
}
.mn-host :deep(.mn-prose > * + *) {
  margin-top: 0.55em;
}
.mn-host :deep(.mn-prose h2) {
  font-size: 1.25em;
  font-weight: 750;
}
.mn-host :deep(.mn-prose h3) {
  font-size: 1.1em;
  font-weight: 750;
}
.mn-host :deep(.mn-prose ul),
.mn-host :deep(.mn-prose ol) {
  padding-left: 1.5em;
}
.mn-host :deep(.mn-prose blockquote) {
  border-left: 3px solid var(--mbz-brand-soft);
  padding: 2px 0 2px 12px;
  color: var(--mbz-muted);
}
.mn-host :deep(.mn-prose code) {
  font-family: ui-monospace, Consolas, monospace;
  font-size: 0.9em;
  background: #f6f8fa;
  border-radius: 5px;
  padding: 1px 5px;
}
.mn-host :deep(.mn-prose pre) {
  background: #f6f8fa;
  border: 1px solid var(--mbz-line);
  border-radius: 8px;
  padding: 10px 12px;
  overflow: auto;
}
.mn-host :deep(.mn-prose pre code) {
  background: none;
  padding: 0;
}
</style>
