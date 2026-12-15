<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

import Icon from '@/components/Icon.vue'
import { locateSource, sourceMarkdownUrl, sourcePdfUrl } from '@/api/teaching'
import { anchorLabel, isFileSource, sourceDocId } from '@/utils/teaching'

const props = defineProps({
  open: { type: Boolean, default: false },
  source: { type: Object, default: null },
})

const emit = defineEmits(['close'])

const panelRef = ref(null)
const closeRef = ref(null)
const locateData = ref(null)
const locateLoading = ref(false)
const locateError = ref('')
let locateSeq = 0
let locateController = null

const title = computed(
  () => props.source?.chapterTitle || props.source?.docTitle || '课件来源',
)
const anchor = computed(() => anchorLabel(props.source?.anchor))
const excerpt = computed(() => props.source?.excerpt || '（暂无摘录）')
const docId = computed(() => sourceDocId(props.source))
const fileSource = computed(() => isFileSource(props.source))
const pdfAvailable = computed(() =>
  locateData.value ? Boolean(locateData.value.pdfAvailable) : fileSource.value,
)
const markdownAvailable = computed(() =>
  locateData.value ? Boolean(locateData.value.markdownAvailable) : fileSource.value,
)
const pdfUrl = computed(() =>
  docId.value && pdfAvailable.value
    ? sourcePdfUrl(docId.value, props.source?.anchor || '', props.source?.excerpt || '')
    : '',
)
const markdownUrl = computed(() =>
  docId.value && markdownAvailable.value ? sourceMarkdownUrl(docId.value) : '',
)
const pageLabel = computed(() => {
  const page = locateData.value?.page
  return page ? `查看 PDF 第 ${page} 页` : '打开原始 PDF'
})
let previousFocus = null
let previousOverflow = ''

function close() {
  emit('close')
}

function cancelLocate() {
  locateSeq += 1
  locateController?.abort()
  locateController = null
  locateLoading.value = false
}

async function loadLocation() {
  const currentDoc = docId.value
  if (!props.open || !currentDoc) {
    cancelLocate()
    locateData.value = null
    locateError.value = ''
    return
  }
  cancelLocate()
  const seq = locateSeq
  locateData.value = null
  locateError.value = ''
  locateLoading.value = true
  locateController = new AbortController()
  try {
    const result = await locateSource(
      currentDoc,
      {
        anchor: props.source?.anchor || '',
        excerpt: props.source?.excerpt || '',
      },
      { signal: locateController.signal },
    )
    if (seq !== locateSeq) return
    locateData.value = result || null
  } catch (error) {
    if (seq !== locateSeq) return
    if (error?.code === 'ERR_CANCELED' || error?.name === 'CanceledError') return
    locateError.value = '未能读取课件索引信息，仍可查看检索片段与可用的课件入口。'
  } finally {
    if (seq === locateSeq) locateLoading.value = false
  }
}

function onKeydown(event) {
  if (!props.open) return
  if (event.key === 'Escape') {
    event.preventDefault()
    close()
    return
  }
  if (event.key !== 'Tab') return
  const focusables = Array.from(
    panelRef.value?.querySelectorAll(
      'a[href], button:not([disabled]), input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])',
    ) || [],
  )
  if (!focusables.length) {
    event.preventDefault()
    return
  }
  const first = focusables[0]
  const last = focusables[focusables.length - 1]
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
  async (open) => {
    if (open) {
      previousFocus = document.activeElement
      previousOverflow = document.body.style.overflow
      document.body.style.overflow = 'hidden'
      await nextTick()
      closeRef.value?.focus()
    } else {
      document.body.style.overflow = previousOverflow
      if (previousFocus && typeof previousFocus.focus === 'function') {
        previousFocus.focus()
      }
      previousFocus = null
    }
  },
  { immediate: true },
)

watch(
  () => [props.open, docId.value, props.source?.anchor, props.source?.excerpt],
  ([open]) => {
    if (open) loadLocation()
    else {
      cancelLocate()
      locateData.value = null
      locateError.value = ''
    }
  },
  { immediate: true },
)

onMounted(() => window.addEventListener('keydown', onKeydown))
onBeforeUnmount(() => {
  cancelLocate()
  window.removeEventListener('keydown', onKeydown)
  if (props.open) document.body.style.overflow = previousOverflow
})
</script>

<template>
  <Teleport to="body">
    <Transition name="source-sheet">
      <div v-if="open" class="ss-backdrop" @mousedown.self="close">
        <aside
          ref="panelRef"
          class="ss-panel"
          role="dialog"
          aria-modal="true"
          aria-labelledby="ss-title"
        >
          <header class="ss-head">
            <div class="ss-head-text">
              <p class="ss-eyebrow">课件依据</p>
              <h2 id="ss-title">{{ title }}</h2>
            </div>
            <button
              ref="closeRef"
              type="button"
              class="ss-close"
              aria-label="关闭来源详情"
              @click="close"
            >
              <Icon name="close" :size="18" />
            </button>
          </header>
          <div class="ss-body">
            <section class="ss-excerpt">
              <p class="ss-label">检索片段</p>
              <blockquote>{{ excerpt }}</blockquote>
            </section>

            <section class="ss-locate" aria-live="polite">
              <div v-if="locateLoading" class="ss-locate-loading">
                <span class="ss-loading-dot" aria-hidden="true"></span>
                正在读取课件索引与 PDF 页码…
              </div>

              <p v-else-if="locateError" class="ss-locate-note">{{ locateError }}</p>
            </section>

            <dl class="ss-meta">
              <div v-if="anchor">
                <dt>课件位置</dt>
                <dd>{{ anchor }}</dd>
              </div>
              <div v-if="docId && fileSource">
                <dt>课件文件</dt>
                <dd>{{ source.docTitle }}</dd>
              </div>

              <div v-if="locateData?.pdfAvailable && locateData.page">
                <dt>PDF 页码</dt>
                <dd>第 {{ locateData.page }} 页</dd>
              </div>
              <div v-else-if="locateData?.pdfAvailable" class="ss-meta-note">
                <dt>PDF 页码</dt>
                <dd>未定位到具体页，可打开原始 PDF 核对</dd>
              </div>
              <div v-else-if="locateData && !locateData.pdfAvailable" class="ss-meta-note">
                <dt>PDF 溯源</dt>
                <dd>该来源来自课程章节/视频文本，暂无对应的原始 PDF 文件</dd>
              </div>
              <div v-else-if="!locateData && !locateLoading && !fileSource" class="ss-meta-note">
                <dt>PDF 溯源</dt>
                <dd>该来源来自课程章节/视频文本，暂无对应的原始 PDF 文件</dd>
              </div>
            </dl>
          </div>
          <footer v-if="markdownUrl || pdfUrl" class="ss-foot">
            <a
              v-if="markdownUrl"
              :href="markdownUrl"
              target="_blank"
              rel="noopener noreferrer"
              class="ss-btn"
            >
              查看 Markdown 原文
            </a>
            <a
              v-if="pdfUrl"
              :href="pdfUrl"
              target="_blank"
              rel="noopener noreferrer"
              class="ss-btn ss-btn--primary"
            >
              {{ pageLabel }}
              <Icon name="arrow" :size="15" />
            </a>
          </footer>
        </aside>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.ss-backdrop {
  position: fixed;
  inset: 0;
  z-index: 1300;
  display: flex;
  justify-content: flex-end;
  background: rgba(15, 18, 26, 0.44);
  backdrop-filter: blur(2px);
}
.ss-panel {
  display: flex;
  flex-direction: column;
  width: min(480px, 100vw);
  height: 100dvh;
  background: var(--mbz-surface, #fff);
  border-radius: 20px 0 0 20px;
  box-shadow: -18px 0 46px rgba(17, 22, 34, 0.18);
  overflow: hidden;
}
.ss-head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 14px;
  padding: 22px 22px 16px;
  border-bottom: 1px solid var(--mbz-line, #e7e9ef);
}
.ss-eyebrow {
  margin: 0 0 5px;
  color: var(--mbz-brand-dark, #c34109);
  font-size: 11px;
  font-weight: 700;
  letter-spacing: 0.08em;
}
.ss-head h2 {
  margin: 0;
  font-size: 18px;
  line-height: 1.45;
  overflow-wrap: anywhere;
}
.ss-close {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
  width: 34px;
  height: 34px;
  border: 1px solid var(--mbz-line, #e7e9ef);
  border-radius: 10px;
  background: #fff;
  color: var(--mbz-muted, #606779);
  transition: background 0.18s, color 0.18s, border-color 0.18s;
}
.ss-close:hover {
  background: var(--mbz-brand-soft, #fff0e6);
  border-color: #ffd2b8;
  color: var(--mbz-brand-dark, #c34109);
}
.ss-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  padding: 20px 22px;
}
.ss-label {
  margin: 0 0 8px;
  color: var(--mbz-muted, #606779);
  font-size: 12px;
  font-weight: 600;
}
.ss-excerpt blockquote {
  margin: 0;
  padding: 14px 16px;
  background: #fbfaf8;
  border: 1px solid #f1ebe4;
  border-left: 3px solid var(--mbz-brand, #fa611c);
  border-radius: 10px;
  color: #353a48;
  font-size: 13.5px;
  line-height: 1.8;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.ss-locate {
  margin-top: 18px;
}
.ss-locate-loading {
  display: flex;
  align-items: center;
  gap: 8px;
  padding: 12px 14px;
  border: 1px dashed var(--mbz-line, #e7e9ef);
  border-radius: 10px;
  color: var(--mbz-muted, #606779);
  font-size: 12.5px;
}
.ss-loading-dot {
  width: 7px;
  height: 7px;
  flex: none;
  border-radius: 50%;
  background: var(--mbz-brand, #fa611c);
  animation: ss-pulse 1s ease-in-out infinite alternate;
}
@keyframes ss-pulse {
  from {
    opacity: 0.35;
  }
  to {
    opacity: 1;
  }
}
.ss-locate-note {
  margin: 0;
  padding: 10px 12px;
  border-radius: 10px;
  background: #f7f8fa;
  color: var(--mbz-muted, #606779);
  font-size: 12.5px;
  line-height: 1.7;
}
.ss-meta {
  display: grid;
  gap: 10px;
  margin: 18px 0 0;
}
.ss-meta div {
  display: flex;
  gap: 12px;
  font-size: 13px;
  line-height: 1.6;
}
.ss-meta dt {
  flex: none;
  width: 68px;
  color: var(--mbz-muted, #606779);
}
.ss-meta dd {
  margin: 0;
  min-width: 0;
  color: var(--mbz-ink, #1c202c);
  overflow-wrap: anywhere;
}
.ss-meta-note dd {
  color: var(--mbz-muted, #606779);
}
.ss-foot {
  display: flex;
  flex-wrap: wrap;
  justify-content: flex-end;
  gap: 10px;
  padding: 14px 22px calc(14px + env(safe-area-inset-bottom));
  border-top: 1px solid var(--mbz-line, #e7e9ef);
  background: #fff;
}
.ss-btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  min-height: 38px;
  padding: 0 14px;
  border: 1px solid #dedee2;
  border-radius: 10px;
  background: #fff;
  color: var(--mbz-ink, #1c202c);
  font-size: 13px;
  font-weight: 600;
  transition: background 0.18s, border-color 0.18s, color 0.18s;
}
.ss-btn:hover {
  background: #fff9f5;
  border-color: #ffac81;
  color: var(--mbz-brand-dark, #c34109);
}
.ss-btn--primary {
  border-color: var(--mbz-brand, #fa611c);
  background: var(--mbz-brand, #fa611c);
  color: #fff;
}
.ss-btn--primary:hover {
  border-color: var(--mbz-brand-dark, #c34109);
  background: var(--mbz-brand-dark, #c34109);
  color: #fff;
}
.source-sheet-enter-active,
.source-sheet-leave-active {
  transition: opacity 0.2s ease;
}
.source-sheet-enter-active .ss-panel,
.source-sheet-leave-active .ss-panel {
  transition: transform 0.26s var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1));
}
.source-sheet-enter-from,
.source-sheet-leave-to {
  opacity: 0;
}
.source-sheet-enter-from .ss-panel,
.source-sheet-leave-to .ss-panel {
  transform: translateX(100%);
}
@media (max-width: 560px) {
  .ss-panel {
    width: 100vw;
    border-radius: 0;
  }
  .ss-head,
  .ss-body {
    padding-inline: 18px;
  }
  .ss-foot {
    padding-inline: 18px;
  }
  .ss-foot .ss-btn {
    flex: 1;
  }
}
</style>
