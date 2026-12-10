<script setup>
import { ref } from 'vue'

import ChatPanel from '@/components/ChatPanel.vue'
import { askTeaching } from '@/api/teaching'
import { useSessionStore } from '@/stores/session'

/**
 * 答疑对话窗口 —— 负责人：组员 3
 *
 * TODO（组员 3）：
 * 1. 用 askTeaching 调接口，展示 answer 与 sources（溯源到课件位置）
 * 2. 点击溯源可跳到课件位置（如果有对应页面）
 * 3. 需求依据：FR-008~FR-009；契约见 docs/契约/API契约.md §2.4
 */
const session = useSessionStore()
const conversationId = ref(session.newConversationId('teaching'))
const messages = ref([])
const loading = ref(false)

async function onSend(text) {
  messages.value.push({ role: 'user', content: text })
  loading.value = true
  try {
    const data = await askTeaching({
      conversationId: conversationId.value,
      studentId: session.studentId,
      question: text,
    })
    messages.value.push({ role: 'assistant', content: data.answer, sources: data.sources })
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="teaching-chat">
    <ChatPanel :messages="messages" :loading="loading" placeholder="学习上遇到什么问题？" @send="onSend" />
    <p class="hint">TODO（组员 3）：溯源列表展示与跳转</p>
  </div>
</template>

<style scoped>
.hint {
  margin-top: 8px;
  font-size: 12px;
  color: #9ca3af;
}
</style>
