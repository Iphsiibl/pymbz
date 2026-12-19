import { ref, onBeforeUnmount, onMounted } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'

import { fetchPracticeDetail } from '@/api/practice'
import {
  clearActiveGeneration,
  clearGenerationTask,
  loadGenerationTask,
  saveGenerationTask,
  setActiveGeneration,
} from '@/utils/generationStatus'
import { detailGenerationStatus, generationLeaveCopy } from '@/utils/practiceSession'

const POLL_INTERVAL = 2000

/**
 * 后台出题任务轮询与本地恢复（决策 D-26）。
 * 页面注册 onReady / onFailed 回调；离开页面只停止轮询，任务与本地标记保留，
 * 回到页面时通过 resume() 自动接回等待或直接进入答题。
 */
export function useGenerationTask({ sessionType, studentId, onReady, onFailed }) {
  const waiting = ref(false)
  let timer = null
  let token = 0
  let stopped = false

  function clearTimer() {
    if (timer) {
      clearTimeout(timer)
      timer = null
    }
  }

  function stopPolling() {
    token += 1
    clearTimer()
  }

  function finalize(task) {
    stopPolling()
    waiting.value = false
    clearActiveGeneration(sessionType, task?.practiceId)
    if (studentId.value) clearGenerationTask(studentId.value, sessionType, task?.practiceId)
  }

  function schedulePoll(task, myToken) {
    clearTimer()
    timer = setTimeout(() => {
      if (!stopped && myToken === token) poll(task, myToken)
    }, POLL_INTERVAL)
  }

  async function poll(task, myToken) {
    try {
      const detail = await fetchPracticeDetail(task.practiceId)
      if (stopped || myToken !== token) return
      const status = detailGenerationStatus(detail)
      if (status === 'generating') {
        schedulePoll(task, myToken)
        return
      }
      if (status === 'failed') {
        finalize(task)
        onFailed?.(detail)
        return
      }
      finalize(task)
      onReady?.(detail)
    } catch (error) {
      if (stopped || myToken !== token) return
      if (error?.status === 404 || error?.status === 403) {
        finalize(task)
        onFailed?.(null)
        return
      }
      schedulePoll(task, myToken)
    }
  }

  /** 开始跟踪一个已返回 practiceId 的生成任务。 */
  function begin(task) {
    if (!task?.practiceId) return
    const normalized = {
      practiceId: task.practiceId,
      courseTitle: task.courseTitle || '',
      startedAt: task.startedAt || Date.now(),
    }
    waiting.value = true
    if (studentId.value) saveGenerationTask(studentId.value, sessionType, normalized)
    setActiveGeneration(sessionType, normalized)
    stopPolling()
    const myToken = token
    poll(normalized, myToken)
  }

  /** 读取本地未完成出题标记并恢复轮询；返回是否有待恢复任务。 */
  async function resume() {
    if (!studentId.value) return false
    const saved = loadGenerationTask(studentId.value, sessionType)
    if (!saved) return false
    waiting.value = true
    setActiveGeneration(sessionType, saved)
    stopPolling()
    const myToken = token
    try {
      const detail = await fetchPracticeDetail(saved.practiceId)
      if (stopped || myToken !== token) return true
      const status = detailGenerationStatus(detail)
      if (status === 'generating') {
        schedulePoll(saved, myToken)
        return true
      }
      finalize(saved)
      if (status === 'failed') onFailed?.(detail)
      else onReady?.(detail)
      return true
    } catch (error) {
      if (stopped || myToken !== token) return true
      if (error?.status === 404 || error?.status === 403) {
        finalize(saved)
        return false
      }
      schedulePoll(saved, myToken)
      return true
    }
  }

  function stop() {
    stopped = true
    stopPolling()
  }

  onBeforeUnmount(stop)

  return { waiting, begin, resume, stop }
}

/** 出题中离开页面提醒：路由跳转用自定义弹窗，刷新/关闭用 beforeunload 原生确认。 */
export function useGenerationLeaveGuard({ busy, sessionType }) {
  const leaveConfirmVisible = ref(false)
  const leaveCopy = generationLeaveCopy(sessionType)
  let resolveLeave = null

  function onBeforeUnload(event) {
    if (!busy.value) return
    event.preventDefault()
    event.returnValue = ''
  }

  onMounted(() => window.addEventListener('beforeunload', onBeforeUnload))
  onBeforeUnmount(() => {
    window.removeEventListener('beforeunload', onBeforeUnload)
    if (resolveLeave) {
      resolveLeave(false)
      resolveLeave = null
    }
  })

  onBeforeRouteLeave(() => {
    if (!busy.value) return true
    leaveConfirmVisible.value = true
    return new Promise((resolve) => {
      resolveLeave = resolve
    })
  })

  function confirmLeave() {
    leaveConfirmVisible.value = false
    const resolve = resolveLeave
    resolveLeave = null
    resolve?.(true)
  }

  function cancelLeave() {
    leaveConfirmVisible.value = false
    const resolve = resolveLeave
    resolveLeave = null
    resolve?.(false)
  }

  return { leaveConfirmVisible, leaveCopy, confirmLeave, cancelLeave }
}
