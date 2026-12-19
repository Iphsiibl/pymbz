import { reactive } from 'vue'

/** 当前页面在途的生成任务（供等待遮罩与离开提示共享）；null 表示没有。 */
export const activeGenerations = reactive({
  practice: null,
  chapter_exam: null,
})

const STORAGE_PREFIX = 'mbz:generation:'

export function generationStorageKey(studentId, sessionType) {
  return `${STORAGE_PREFIX}${studentId || 'guest'}:${sessionType}`
}

export function setActiveGeneration(sessionType, task) {
  if (sessionType in activeGenerations) activeGenerations[sessionType] = task || null
}

export function clearActiveGeneration(sessionType, practiceId) {
  const current = activeGenerations[sessionType]
  if (!current) return
  if (practiceId && current.practiceId !== practiceId) return
  activeGenerations[sessionType] = null
}

export function saveGenerationTask(studentId, sessionType, task) {
  if (typeof localStorage === 'undefined' || !studentId || !task?.practiceId) return
  localStorage.setItem(generationStorageKey(studentId, sessionType), JSON.stringify(task))
}

export function loadGenerationTask(studentId, sessionType) {
  if (typeof localStorage === 'undefined' || !studentId) return null
  try {
    const raw = localStorage.getItem(generationStorageKey(studentId, sessionType))
    if (!raw) return null
    const task = JSON.parse(raw)
    return task?.practiceId ? task : null
  } catch {
    return null
  }
}

export function clearGenerationTask(studentId, sessionType, practiceId) {
  if (typeof localStorage === 'undefined' || !studentId) return
  if (practiceId) {
    const current = loadGenerationTask(studentId, sessionType)
    if (current && current.practiceId !== practiceId) return
  }
  localStorage.removeItem(generationStorageKey(studentId, sessionType))
}
