<script setup>
import { ref } from 'vue'

import ChatPanel from '@/components/ChatPanel.vue'
import { sendSalesChat } from '@/api/sales'
import { useSessionStore } from '@/stores/session'

/**
 * 营销对话窗口 —— 负责人：组员 2
 *
 * TODO（组员 2）：
 * 1. 用 sendSalesChat 调接口，把返回的 reply / courses / intent 渲染出来
 * 2. 选定二级分类后展示课程卡片（courseId / title / durationSeconds / description）
 * 3. needLead 为 true 时展示留资表单，调 submitSalesLead
 * 4. 需求依据：FR-001~FR-006；契约见 docs/契约/API契约.md §2.2 / §2.3
 */
const session = useSessionStore()
const conversationId = ref(session.newConversationId('sales'))
const messages = ref([])
const loading = ref(false)

async function onSend(text) {
  messages.value.push({ role: 'user', content: text })
  loading.value = true
  try {
    const data = await sendSalesChat({ conversationId: conversationId.value, message: text })
    messages.value.push({
      role: 'assistant',
      content: data.reply,
      courses: data.courses,
      intent: data.intent,
    })
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="sales-chat">
    <ChatPanel :messages="messages" :loading="loading" placeholder="想了解什么课程？" @send="onSend" />
    <p class="hint">TODO（组员 2）：课程卡片、留资表单、意图澄清提示</p>
  </div>
</template>

<style scoped>
.hint {
  margin-top: 8px;
  font-size: 12px;
  color: #9ca3af;
}
</style>
