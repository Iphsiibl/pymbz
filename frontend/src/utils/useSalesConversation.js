import { ref } from 'vue'

const WELCOME = '你好，我是码帮智的选课助手。想学什么方向，或者想了解学费、试听，直接问我就行。'

/** SSE 的 delta 往往一次涌到，这里匀速放出，模拟真人打字；标点稍停顿更自然。 */
const TYPE_INTERVAL_MS = 30
const PAUSE_AFTER_PUNCTUATION_MS = 120

export function useSalesConversation({
  newId,
  sendSalesChat,
  streamSalesChat,
  submitSalesLead,
  scrollToBottom,
  typeIntervalMs = TYPE_INTERVAL_MS,
}) {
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

    // 没注入流式通道时退回一次性接口（兼容旧调用方 / 测试替身）
    if (!streamSalesChat) return sendOnce(content, atSend)

    // 先插空气泡：delta 入队后匀速放出，避免 LLM 一次吐完整段、逐字效果一闪而过
    const bubble = { role: 'assistant', content: '', courses: [], streaming: true }
    messages.value.push(bubble)
    let gotDelta = false
    let doneData = null
    let pending = ''
    let timer = null
    let streamFinished = false
    let finalized = false

    function stopTyping() {
      if (timer !== null) {
        clearTimeout(timer)
        timer = null
      }
    }

    function finalize() {
      if (finalized || revision !== atSend) return
      finalized = true
      stopTyping()
      bubble.streaming = false
      if (doneData) {
        // 终审文本以 done 为准（replace 已覆盖；无 replace 时与 delta 拼接一致）
        bubble.content = doneData.reply ?? bubble.content
        bubble.courses = doneData.courses || []
        if (doneData.intent) intent.value = doneData.intent
        if (doneData.conversationId) conversationId.value = doneData.conversationId
        needLead.value = Boolean(doneData.needLead)
      }
      if (revision === atSend) {
        loading.value = false
        scrollToBottom()
      }
    }

    function pump() {
      timer = null
      if (revision !== atSend) return
      if (!pending) {
        if (streamFinished) finalize()
        return
      }
      const char = pending[0]
      pending = pending.slice(1)
      bubble.content += char
      scrollToBottom()
      const pause = /[，。！？；：,.!?;:]/.test(char) ? PAUSE_AFTER_PUNCTUATION_MS : 0
      timer = setTimeout(pump, typeIntervalMs + pause)
    }

    function queueText(value, replace = false) {
      if (revision !== atSend) return
      if (replace) {
        pending = value || ''
        bubble.content = '' // 不合规内容不再停留，重新匀速显示终审合规话术
      } else {
        pending += value || ''
      }
      if (timer === null) timer = setTimeout(pump, 0)
    }

    try {
      await streamSalesChat(
        { conversationId: conversationId.value, message: content },
        {
          onDelta(text) {
            gotDelta = true
            queueText(text)
          },
          onReplace(text) {
            queueText(text, true)
          },
          onDone(data) {
            if (revision !== atSend) return
            doneData = data
            streamFinished = true
            if (timer === null && !pending) finalize()
          },
        },
      )
    } catch {
      if (revision !== atSend) return
      if (!gotDelta) {
        // 一个字都没出来：用气泡承接兜底，留资入口照常给出，避免卡死
        needLead.value = true
        queueText('老师这会儿可能不在线，你可以先留个联系方式，稍后让老师直接回复你。')
      }
      // 已出部分文本：保留已显示内容，不追加错误提示打断阅读
      streamFinished = true
      if (timer === null && !pending) finalize()
    } finally {
      if (revision === atSend) {
        streamFinished = true
        if (timer === null && !pending) finalize()
      } else {
        stopTyping()
      }
    }
  }

  /** 非流式降级路径：一次性拿完整结果（保留原行为）。 */
  async function sendOnce(content, atSend) {
    try {
      const data = await sendSalesChat({ conversationId: conversationId.value, message: content })
      if (revision !== atSend) return
      if (data.intent) intent.value = data.intent
      if (data.conversationId) conversationId.value = data.conversationId
      pushAssistant(data.reply, data.courses || [])
      needLead.value = Boolean(data.needLead)
    } catch {
      if (revision !== atSend) return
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
