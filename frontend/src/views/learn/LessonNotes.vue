<script setup>
import { computed, ref, watch } from 'vue'
import LearnIcon from './components/LearnIcon.vue'

const props = defineProps({
  storageKey: { type: String, default: '' },
  lessonTitle: { type: String, default: '' },
  chapterTitle: { type: String, default: '' },
})

const MAX_LENGTH = 8000
const note = ref('')
const status = ref('仅保存在此浏览器')
const statusTone = ref('muted')

const charCount = computed(() => [...note.value].length)

function load() {
  statusTone.value = 'muted'
  if (!props.storageKey) {
    note.value = ''
    status.value = '仅保存在此浏览器'
    return
  }
  try {
    note.value = localStorage.getItem(props.storageKey) || ''
    status.value = '仅保存在此浏览器'
  } catch {
    note.value = ''
    status.value = '本机存储不可用'
    statusTone.value = 'error'
  }
}

function save(event) {
  note.value = event.target.value
  try {
    if (note.value) localStorage.setItem(props.storageKey, note.value)
    else localStorage.removeItem(props.storageKey)
    status.value = note.value ? '已自动保存到本机' : '已清空本机笔记'
    statusTone.value = 'saved'
  } catch {
    status.value = '保存失败，请复制笔记备份'
    statusTone.value = 'error'
  }
}

watch(() => props.storageKey, load, { immediate: true })
</script>

<template>
  <div class="notes">
    <div class="notes-head">
      <div>
        <h3 class="aux-title"><LearnIcon name="note" :size="18" />学习笔记</h3>
        <p v-if="lessonTitle" class="aux-sub">
          记录《{{ lessonTitle }}》的重点、疑问或代码片段。
        </p>
      </div>
      <span class="notes-status" :data-tone="statusTone" role="status">
        <span class="notes-dot" aria-hidden="true"></span>{{ status }}
      </span>
    </div>

    <div class="notes-editor">
      <textarea
        class="field notes-textarea"
        rows="8"
        :maxlength="MAX_LENGTH"
        :value="note"
        aria-label="学习笔记"
        placeholder="记下关键概念、代码片段或待解决的问题…"
        @input="save"
      />
      <div class="notes-foot">
        <span>按课时保存在当前浏览器，不会同步到其他设备。</span>
        <span>{{ charCount }} / {{ MAX_LENGTH }}</span>
      </div>
    </div>
  </div>
</template>
