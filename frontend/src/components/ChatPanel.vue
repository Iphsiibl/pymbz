<script setup>
import { nextTick, ref, watch } from 'vue'

/**
 * 聊天 UI 骨架（组长维护，决策 P-02）。
 *
 * 组员 2（营销）与组员 3（答疑）共用这一套，不要各写一份。
 * 页面负责：调接口、维护 messages 数组；本组件只负责展示与输入。
 *
 * 用法：
 *   <ChatPanel :messages="messages" :loading="loading" @send="onSend" />
 * messages 每项：{ role: 'user' | 'assistant', content: string, sources?: Array }
 */
const props = defineProps({
  messages: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  placeholder: { type: String, default: '请输入你的问题' },
})

const emit = defineEmits(['send'])

const input = ref('')
const listRef = ref(null)

function send() {
  const text = input.value.trim()
  if (!text || props.loading) return
  emit('send', text)
  input.value = ''
}

watch(
  () => props.messages.length,
  async () => {
    await nextTick()
    if (listRef.value) listRef.value.scrollTop = listRef.value.scrollHeight
  },
)
</script>

<template>
  <div class="chat-panel">
    <div ref="listRef" class="chat-list" aria-live="polite">
      <div class="welcome" v-if="!messages.length && !loading">
        <img src="/mark.svg" alt="" width="42" height="42" />
        <strong>今天想了解哪个知识点？</strong>
        <span>输入你的问题，或选择下方的示例。</span>
      </div>
      <div v-for="(m, i) in messages" :key="i" class="chat-item" :class="m.role">
        <div class="bubble">{{ m.content }}</div>
        <ul v-if="m.sources?.length" class="sources">
          <li v-for="(s, j) in m.sources" :key="j">{{ s.chapterTitle }} · {{ s.anchor }}</li>
        </ul>
      </div>
      <div v-if="loading" class="chat-item assistant">
        <div class="bubble muted">正在思考…</div>
      </div>
    </div>
    <div class="chat-input">
      <el-input
        v-model="input"
        :placeholder="placeholder"
        :disabled="loading"
        @keyup.enter="send"
      />
      <el-button type="primary" :loading="loading" @click="send">发送</el-button>
    </div>
  </div>
</template>

<style scoped>
.chat-panel {
  display: flex;
  flex-direction: column;
  height: 100%;
  min-height: 420px;
  border: 1px solid #e5e7eb;
  border-radius: 8px;
}
.chat-list {
  flex: 1;
  overflow-y: auto;
  padding: 16px;
}
.welcome {
  display: grid;
  justify-items: center;
  align-content: center;
  gap: 8px;
  text-align: center;
  min-height: 100%;
  color: var(--mbz-muted);
  font-size: 14px;
}
.welcome strong {
  font-size: 19px;
  color: var(--mbz-ink);
}
.chat-item {
  margin-bottom: 12px;
  display: flex;
  flex-direction: column;
}
.chat-item.user {
  align-items: flex-end;
}
.chat-item.assistant {
  align-items: flex-start;
}
.bubble {
  max-width: 70%;
  padding: 8px 12px;
  border-radius: 8px;
  background: #f3f4f6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.chat-item.user .bubble {
  background: var(--mbz-brand-soft);
}
.bubble.muted {
  color: #9ca3af;
}
.sources {
  margin: 4px 0 0;
  padding-left: 18px;
  font-size: 12px;
  color: #6b7280;
}
.chat-input {
  display: flex;
  gap: 8px;
  padding: 12px;
  border-top: 1px solid #e5e7eb;
}
</style>
