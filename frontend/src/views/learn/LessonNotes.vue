<script setup>
import { ref } from 'vue'
import Icon from '@/components/Icon.vue'
const props = defineProps({ storageKey: String })
const note = ref(''),
  status = ref('仅保存在此浏览器')
try {
  note.value = localStorage.getItem(props.storageKey) || ''
} catch {
  status.value = '本机存储不可用'
}
function save(event) {
  note.value = event.target.value
  try {
    if (note.value) localStorage.setItem(props.storageKey, note.value)
    else localStorage.removeItem(props.storageKey)
    status.value = '已在此浏览器自动保存'
  } catch {
    status.value = '保存失败，请复制笔记备份'
  }
}
</script>
<template>
  <section class="panel stack">
    <div class="line spread">
      <h2 class="line"><Icon name="note" :size="22" />学习笔记</h2>
      <small role="status" class="muted">{{ status }}</small>
    </div>
    <textarea
      class="field"
      rows="6"
      aria-label="学习笔记"
      placeholder="记下关键概念、代码片段或待解决的问题…"
      :value="note"
      @input="save"
    />
  </section>
</template>
<style scoped>
textarea {
  resize: vertical;
  min-height: 120px;
  line-height: 1.8;
  font-family: Consolas, monospace;
}
</style>
