<script setup>
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'

import ChatPanel from '@/components/ChatPanel.vue'
import { sendSalesChat, submitSalesLead } from '@/api/sales'
import { useSessionStore } from '@/stores/session'

/**
 * 营销对话窗口 —— 负责人：组员 2
 *
 * 需求：FR-001~FR-006；契约：docs/契约/API契约.md §2.2 / §2.3
 * - 一次窗口一个 conversationId，点「重新咨询」视为关窗重开（新会话）
 * - 课程卡片展示 courseId / title / durationSeconds / description（ACC-002）
 * - needLead=true 时出留资表单，手机号与微信至少填一个
 * - 聊天 UI 复用 ChatPanel（与组员 3 共用，不复制一份）
 */
const session = useSessionStore()

const conversationId = ref(session.newConversationId('sales'))
const messages = ref([])
const loading = ref(false)
const chatError = ref('')
const intent = ref({ level1: null, level2: null, clarified: false })
const courses = ref([])
const needLead = ref(false)

const leadForm = ref({ phone: '', wechat: '', remark: '' })
const submitting = ref(false)
const submittedLeadId = ref('')

const intentText = computed(() => {
  if (!intent.value.level1) return ''
  return intent.value.level2
    ? `${intent.value.level1} · ${intent.value.level2}`
    : intent.value.level1
})

function formatDuration(seconds) {
  if (!seconds) return ''
  const minutes = Math.round(seconds / 60)
  if (minutes >= 60) return `约 ${Number((minutes / 60).toFixed(1))} 小时`
  return `约 ${minutes} 分钟`
}

async function onSend(text) {
  messages.value.push({ role: 'user', content: text })
  loading.value = true
  chatError.value = ''
  try {
    const data = await sendSalesChat({ conversationId: conversationId.value, message: text })
    messages.value.push({ role: 'assistant', content: data.reply })
    if (data.intent) intent.value = data.intent
    courses.value = data.courses || []
    needLead.value = Boolean(data.needLead)
    if (data.conversationId) conversationId.value = data.conversationId
  } catch (error) {
    // http.js 已弹过一次提示，这里把失败原因留在页面上
    chatError.value = error?.message || '服务暂时不可用，请稍后再试'
  } finally {
    loading.value = false
  }
}

async function onSubmitLead() {
  const phone = leadForm.value.phone.trim()
  const wechat = leadForm.value.wechat.trim()
  if (!phone && !wechat) {
    ElMessage.warning('手机号和微信号至少填一个')
    return
  }
  submitting.value = true
  try {
    const data = await submitSalesLead({
      phone: phone || null,
      wechat: wechat || null,
      intentDirection: intent.value.level1 || null,
      remark: leadForm.value.remark.trim() || null,
      conversationId: conversationId.value,
    })
    submittedLeadId.value = data.leadId
    needLead.value = false
    ElMessage.success('已收到，老师会尽快联系你')
  } catch {
    // 错误提示由 http.js 拦截器统一弹出
  } finally {
    submitting.value = false
  }
}

function restart() {
  conversationId.value = session.newConversationId('sales')
  messages.value = []
  intent.value = { level1: null, level2: null, clarified: false }
  courses.value = []
  needLead.value = false
  leadForm.value = { phone: '', wechat: '', remark: '' }
  submittedLeadId.value = ''
  chatError.value = ''
}
</script>

<template>
  <div class="sales-chat">
    <div class="toolbar">
      <span v-if="intentText" class="intent">已定位方向：{{ intentText }}</span>
      <span v-else class="intent muted">还没确定方向，随便说说你的想法就行</span>
      <el-button link type="primary" @click="restart">重新咨询</el-button>
    </div>

    <div class="panel">
      <ChatPanel
        :messages="messages"
        :loading="loading"
        placeholder="想了解什么课程？比如「我想学编程」"
        @send="onSend"
      />
    </div>

    <p v-if="chatError" class="error">{{ chatError }}</p>

    <section v-if="courses.length" class="courses">
      <h4>为你推荐</h4>
      <div class="course-grid">
        <article v-for="course in courses" :key="course.courseId" class="course-card">
          <header>
            <strong>{{ course.title }}</strong>
            <span v-if="course.durationSeconds" class="duration">
              {{ formatDuration(course.durationSeconds) }}
            </span>
          </header>
          <p v-if="course.description">{{ course.description }}</p>
        </article>
      </div>
    </section>

    <section v-if="needLead" class="lead">
      <h4>留下联系方式，老师帮你详细规划</h4>
      <div class="lead-row">
        <el-input v-model="leadForm.phone" placeholder="手机号" maxlength="20" />
        <el-input v-model="leadForm.wechat" placeholder="微信号" maxlength="60" />
      </div>
      <el-input
        v-model="leadForm.remark"
        type="textarea"
        :rows="2"
        maxlength="200"
        placeholder="想了解的内容（选填）"
      />
      <div class="lead-actions">
        <span class="hint">手机号与微信号至少填一个</span>
        <el-button type="primary" :loading="submitting" @click="onSubmitLead">提交</el-button>
      </div>
    </section>

    <p v-if="submittedLeadId" class="submitted">
      留资已提交，老师会尽快联系你。想继续了解可以直接接着聊。
    </p>
  </div>
</template>

<style scoped>
.sales-chat {
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.intent {
  font-size: 13px;
  color: #2563eb;
}
.intent.muted {
  color: #9ca3af;
}
.panel {
  height: 480px;
}
.error {
  margin: 0;
  font-size: 13px;
  color: #dc2626;
}
.courses h4,
.lead h4 {
  margin: 0 0 8px;
  font-size: 14px;
  color: #374151;
}
.course-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(240px, 1fr));
  gap: 12px;
}
.course-card {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 12px;
  background: #fff;
}
.course-card header {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}
.course-card p {
  margin: 6px 0 0;
  font-size: 13px;
  color: #6b7280;
}
.duration {
  flex: none;
  font-size: 12px;
  color: #9ca3af;
}
.lead {
  border: 1px solid #e5e7eb;
  border-radius: 8px;
  padding: 12px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}
.lead-row {
  display: flex;
  gap: 8px;
}
.lead-actions {
  display: flex;
  align-items: center;
  justify-content: space-between;
}
.hint {
  font-size: 12px;
  color: #9ca3af;
}
.submitted {
  margin: 0;
  font-size: 13px;
  color: #16a34a;
}
</style>
