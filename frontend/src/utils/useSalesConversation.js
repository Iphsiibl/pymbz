import { ref } from 'vue'

const WELCOME = '你好，我是码帮智的选课助手。想学什么方向，或者想了解学费、试听，直接问我就行。'

export function useSalesConversation({ newId, sendSalesChat, submitSalesLead, scrollToBottom }) {
  const conversationId = ref(newId())
  const messages = ref([{ role: 'assistant', content: WELCOME, courses: [] }])
  const draft = ref('')
  const loading = ref(false)
  const needLead = ref(false)
  const submitted = ref(false)
  const intent = ref({ level1: null, level2: null, clarified: false })
  const leadForm = ref({ phone: '', wechat: '', remark: '' })
  const leadError = ref('')
  const submitting = ref(false)

  /** 内地手机号：11 位、1 开头、第二位 3-9（与后端 domain/lead.py 同一口径） */
  const PHONE_RE = /^1[3-9]\d{9}$/

  // 收起窗口保留会话，重开后旧请求不能再写入消息、表单或加载状态。
  let revision = 0

  function pushAssistant(content, courses = []) {
    messages.value.push({ role: 'assistant', content, courses })
    scrollToBottom()
  }

  async function send(text) {
    const content = (text ?? draft.value).trim()
    if (!content || loading.value) return
    const atSend = revision
    draft.value = ''
    messages.value.push({ role: 'user', content, courses: [] })
    loading.value = true
    scrollToBottom()
    try {
      const data = await sendSalesChat({ conversationId: conversationId.value, message: content })
      if (revision !== atSend) return
      if (data.intent) intent.value = data.intent
      if (data.conversationId) conversationId.value = data.conversationId
      pushAssistant(data.reply, data.courses || [])
      needLead.value = Boolean(data.needLead)
    } catch {
      if (revision !== atSend) return
      // http.js 已弹过一次提示；这里用气泡承接，留资入口照常给出，避免用户卡死
      pushAssistant('老师这会儿可能不在线，你可以先留个联系方式，稍后让老师直接回复你。')
      needLead.value = true
    } finally {
      if (revision === atSend) {
        loading.value = false
        scrollToBottom()
      }
    }
  }

  async function submitLead() {
    if (submitting.value) return
    const atSubmit = revision
    const phone = leadForm.value.phone.trim()
    const wechat = leadForm.value.wechat.trim()
    leadError.value = ''
    if (!phone && !wechat) {
      leadError.value = '手机号和微信号至少填一个'
      return
    }
    if (phone && !PHONE_RE.test(phone)) {
      leadError.value = '手机号格式不对，请填 11 位手机号'
      return
    }
    submitting.value = true
    try {
      await submitSalesLead({
        phone: phone || null,
        wechat: wechat || null,
        intentDirection: intent.value.level1 || null,
        remark: leadForm.value.remark.trim() || null,
        conversationId: conversationId.value,
      })
      if (revision !== atSubmit) return
      submitted.value = true
      needLead.value = false
      leadForm.value = { phone: '', wechat: '', remark: '' }
      pushAssistant('已经收到啦，老师会尽快联系你。想继续了解什么，接着问我就行。')
    } catch {
      if (revision === atSubmit) leadError.value = '提交失败，请稍后再试'
    } finally {
      if (revision === atSubmit) submitting.value = false
    }
  }

  function restart() {
    revision++
    draft.value = ''
    loading.value = false
    submitting.value = false
    conversationId.value = newId()
    messages.value = []
    intent.value = { level1: null, level2: null, clarified: false }
    needLead.value = false
    submitted.value = false
    leadError.value = ''
    leadForm.value = { phone: '', wechat: '', remark: '' }
    pushAssistant(WELCOME)
  }

  return {
    messages,
    draft,
    loading,
    needLead,
    submitted,
    intent,
    leadForm,
    leadError,
    submitting,
    send,
    submitLead,
    restart,
  }
}
