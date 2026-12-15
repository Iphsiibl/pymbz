import { computed, getCurrentScope, onScopeDispose, ref } from 'vue'

import { dedupeSources } from '../utils/teaching.js'

function fallbackConversationId() {
  return `teaching_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`
}

function isCanceledError(error) {
  return (
    error?.code === 'ERR_CANCELED' ||
    error?.name === 'CanceledError' ||
    error?.name === 'AbortError' ||
    error?.isCanceled === true
  )
}

/**
 * AI 助教共享状态层：独立助教页与课程学习页内嵌 AI 助教共用。
 * 接口依赖由页面注入，便于测试与按页面裁剪历史会话能力。
 */
export function useTeachingChat({
  session,
  ask,
  listConversations,
  loadMessages,
  buildQuestion = (question) => question,
  withHistory = true,
} = {}) {
  if (typeof ask !== 'function') {
    throw new Error('useTeachingChat 需要注入 ask 函数')
  }
  const store = session || {
    studentId: null,
    newConversationId: fallbackConversationId,
  }
  const studentId = computed(() => store.studentId || null)
  const isGuest = computed(() => !studentId.value)
  const makeConversationId = () =>
    typeof store.newConversationId === 'function'
      ? store.newConversationId('teaching')
      : fallbackConversationId()

  const conversationId = ref(makeConversationId())
  const messages = ref([])
  const loading = ref(false)
  const loadingHistory = ref(false)
  const loadingConversations = ref(false)
  const errorText = ref('')
  const failedQuestion = ref('')
  const conversationError = ref('')
  const historyError = ref('')
  const conversations = ref([])

  let sendSeq = 0
  let historySeq = 0
  let listSeq = 0
  let messageSeq = 0
  let sendController = null
  let historyController = null
  let listController = null

  const nextMessageId = () => `msg_${Date.now()}_${++messageSeq}`

  function normalizeMessages(items = []) {
    return (Array.isArray(items) ? items : []).map((item) => ({
      id: nextMessageId(),
      role: item?.role === 'user' ? 'user' : 'assistant',
      content: item?.message ?? item?.content ?? '',
      sources: dedupeSources(item?.sources || []),
      hasEvidence: item?.hasEvidence,
      createdAt: item?.createTime || item?.createdAt || null,
    }))
  }

  function abortSend() {
    sendSeq += 1
    if (sendController) {
      sendController.abort()
      sendController = null
    }
    loading.value = false
  }

  function abortHistoryLoad() {
    historySeq += 1
    if (historyController) {
      historyController.abort()
      historyController = null
    }
    loadingHistory.value = false
  }

  async function loadConversations({ silent = false } = {}) {
    if (!withHistory || isGuest.value || typeof listConversations !== 'function') {
      if (isGuest.value) conversations.value = []
      return false
    }
    if (listController) listController.abort()
    const seq = ++listSeq
    const controller = new AbortController()
    listController = controller
    if (!silent) {
      loadingConversations.value = true
      historyError.value = ''
    }
    try {
      const data = await listConversations(studentId.value, { signal: controller.signal })
      if (seq !== listSeq || controller.signal.aborted) return false
      conversations.value = Array.isArray(data?.conversations) ? data.conversations : []
      historyError.value = ''
      return true
    } catch (error) {
      if (seq !== listSeq || controller.signal.aborted || isCanceledError(error)) return false
      if (!silent) historyError.value = error?.message || '历史会话加载失败'
      return false
    } finally {
      if (seq === listSeq) {
        loadingConversations.value = false
        if (listController === controller) listController = null
      }
    }
  }

  async function openConversation(cid) {
    if (!cid || typeof loadMessages !== 'function') return false
    if (loading.value) abortSend()
    if (loadingHistory.value) abortHistoryLoad()
    conversationId.value = cid
    messages.value = []
    errorText.value = ''
    failedQuestion.value = ''
    conversationError.value = ''
    const seq = ++historySeq
    const controller = new AbortController()
    historyController = controller
    loadingHistory.value = true
    try {
      const data = await loadMessages(cid, { signal: controller.signal })
      if (seq !== historySeq || controller.signal.aborted) return false
      messages.value = normalizeMessages(data?.messages || [])
      return true
    } catch (error) {
      if (seq !== historySeq || controller.signal.aborted || isCanceledError(error)) return false
      conversationError.value = error?.message || '历史会话加载失败'
      return false
    } finally {
      if (seq === historySeq) {
        loadingHistory.value = false
        if (historyController === controller) historyController = null
      }
    }
  }

  async function send(rawText) {
    const question = String(rawText ?? '').trim()
    if (!question || loading.value || loadingHistory.value) return false
    errorText.value = ''
    failedQuestion.value = ''
    const seq = ++sendSeq
    if (sendController) sendController.abort()
    const controller = new AbortController()
    sendController = controller
    const signal = controller.signal
    messages.value.push({
      id: nextMessageId(),
      role: 'user',
      content: question,
      sources: [],
      createdAt: new Date().toISOString(),
    })
    loading.value = true
    try {
      const data = await ask(
        {
          conversationId: conversationId.value,
          ...(studentId.value ? { studentId: studentId.value } : {}),
          question: buildQuestion(question),
        },
        { signal },
      )
      if (seq !== sendSeq || signal.aborted) return false
      if (data?.conversationId) conversationId.value = data.conversationId
      messages.value.push({
        id: nextMessageId(),
        role: 'assistant',
        content: data?.answer || '（无回答）',
        sources: dedupeSources(data?.sources || []),
        hasEvidence: data?.hasEvidence,
        createdAt: new Date().toISOString(),
      })
      if (withHistory && !isGuest.value) loadConversations({ silent: true })
      return true
    } catch (error) {
      if (seq !== sendSeq || signal.aborted || isCanceledError(error)) return false
      errorText.value = error?.message || '答疑服务暂时不可用，请稍后重试'
      failedQuestion.value = question
      return false
    } finally {
      if (seq === sendSeq) {
        loading.value = false
        if (sendController === controller) sendController = null
      }
    }
  }

  function retry() {
    const question = failedQuestion.value
    if (!question || loading.value || loadingHistory.value) return false
    const last = messages.value[messages.value.length - 1]
    if (last?.role === 'user' && last.content === question) messages.value.pop()
    errorText.value = ''
    failedQuestion.value = ''
    return send(question)
  }

  function reset() {
    abortSend()
    abortHistoryLoad()
    errorText.value = ''
    failedQuestion.value = ''
    conversationError.value = ''
    messages.value = []
    conversationId.value = makeConversationId()
  }

  function retryConversationLoad() {
    if (!conversationError.value) return false
    return openConversation(conversationId.value)
  }

  function dispose() {
    sendSeq += 1
    if (sendController) {
      sendController.abort()
      sendController = null
    }
    historySeq += 1
    if (historyController) {
      historyController.abort()
      historyController = null
    }
    listSeq += 1
    if (listController) {
      listController.abort()
      listController = null
    }
    loading.value = false
    loadingHistory.value = false
    loadingConversations.value = false
  }

  if (getCurrentScope()) onScopeDispose(dispose)

  return {
    conversationId,
    messages,
    loading,
    loadingHistory,
    loadingConversations,
    errorText,
    failedQuestion,
    conversationError,
    historyError,
    conversations,
    isGuest,
    loadConversations,
    openConversation,
    retryConversationLoad,
    send,
    retry,
    reset,
    dispose,
  }
}
