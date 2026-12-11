<script setup>
import { ref } from 'vue'

import ChatPanel from '@/components/ChatPanel.vue'
import { askTeaching } from '@/api/teaching'
import { useSessionStore } from '@/stores/session'

/**
 * 答疑对话窗口 —— 负责人：组员 3
 * 展示 answer 与可展开的 sources（溯源到课件位置）。
 * 需求依据：FR-008~FR-009；契约见 docs/契约/API契约.md §2.4
 */
const session = useSessionStore()
const conversationId = ref(session.newConversationId('teaching'))
const messages = ref([])
const loading = ref(false)
const errorText = ref('')
const openSources = ref({}) // messageIndex -> bool

async function onSend(text) {
  errorText.value = ''
  messages.value.push({ role: 'user', content: text })
  loading.value = true
  try {
    const data = await askTeaching({
      conversationId: conversationId.value,
      studentId: session.studentId,
      question: text,
    })
    const idx = messages.value.length
    messages.value.push({
      role: 'assistant',
      content: data?.answer || '（无回答）',
      sources: data?.sources || [],
      hasEvidence: data?.hasEvidence !== false,
    })
    if (data?.sources?.length) openSources.value[idx] = false
  } catch (e) {
    errorText.value = e?.message || '答疑服务暂时不可用，请稍后重试'
    messages.value.push({
      role: 'assistant',
      content: '抱歉，答疑服务暂时不可用，请稍后重试。',
      sources: [],
    })
  } finally {
    loading.value = false
  }
}

function toggleSources(idx) {
  openSources.value[idx] = !openSources.value[idx]
}
</script>

<template>
  <div class="teaching-chat">
    <ChatPanel :messages="messages" :loading="loading" placeholder="学习上遇到什么问题？" @send="onSend" />

    <p v-if="errorText" class="error">{{ errorText }}</p>

    <div v-for="(msg, idx) in messages" :key="idx" class="sources-wrap">
      <template v-if="msg.role === 'assistant' && msg.sources && msg.sources.length">
        <button class="sources-toggle" type="button" @click="toggleSources(idx)">
          {{ openSources[idx] ? '▾' : '▸' }} 参考课件（{{ msg.sources.length }}）
        </button>
        <ul v-if="openSources[idx]" class="sources-list">
          <li v-for="(s, si) in msg.sources" :key="si" class="source-item">
            <div class="source-title">{{ s.chapterTitle || s.chapterId }}</div>
            <div class="source-anchor">位置：{{ s.anchor }}</div>
            <blockquote class="source-excerpt">{{ s.excerpt }}</blockquote>
          </li>
        </ul>
      </template>
    </div>
  </div>
</template>

<style scoped>
.teaching-chat {
  display: flex;
  flex-direction: column;
}
.sources-wrap {
  margin-top: 4px;
}
.sources-toggle {
  border: none;
  background: none;
  color: #409eff;
  font-size: 12px;
  cursor: pointer;
  padding: 2px 0;
}
.sources-list {
  margin: 6px 0 12px;
  padding-left: 16px;
}
.source-item {
  margin-bottom: 10px;
  font-size: 12px;
  color: #606266;
}
.source-title {
  font-weight: 600;
  color: #303133;
}
.source-anchor {
  color: #909399;
  margin: 2px 0;
}
.source-excerpt {
  margin: 4px 0 0;
  padding: 6px 10px;
  border-left: 3px solid #409eff;
  background: #f4f4f5;
  line-height: 1.6;
}
.error {
  margin-top: 8px;
  font-size: 12px;
  color: #f56c6c;
}
</style>
