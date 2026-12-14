/**
 * 课程学习工作台的纯函数模型。
 *
 * 这里的规则与后端契约保持同一口径（docs/契约/API契约.md §2.22 / §2.23）：
 * - watchedPercent：完成记 100，否则按 position / duration 四舍五入；时长未知为 0；
 * - examReady：先取整再比较，watchedPercent >= 80 视为达到出题/考试观看门槛；
 * - 续播：服务端与本机镜像取较新的一方，只对 15 秒之后、95% 之前的位置做续播。
 *
 * 不依赖 Vue / DOM，方便 node:test 直接覆盖。
 */
export const EXAM_WATCH_THRESHOLD = 80
export const RESUME_MIN_SECONDS = 15
export const RESUME_MAX_RATIO = 0.95

export function formatClock(seconds) {
  const total = Math.max(0, Math.round(Number(seconds) || 0))
  const minutes = Math.floor(total / 60)
  const secs = total % 60
  return `${String(minutes).padStart(2, '0')}:${String(secs).padStart(2, '0')}`
}

export function lessonDuration(lesson) {
  return Math.max(30, Number(lesson?.durationSeconds) || 600)
}

export function computeWatchedPercent(positionSeconds, durationSeconds, completed = false) {
  if (completed) return 100
  const total = Number(durationSeconds)
  const position = Number(positionSeconds)
  if (!Number.isFinite(total) || total <= 0 || !Number.isFinite(position)) return 0
  return Math.min(100, Math.max(0, Math.round((position / total) * 100)))
}

export function isExamReady(watchedPercent) {
  return Number(watchedPercent) >= EXAM_WATCH_THRESHOLD
}

/** 按章节顺序分组课时，保留接口返回的原始顺序。 */
export function groupLessons(items = []) {
  const groups = new Map()
  for (const lesson of items || []) {
    const id = lesson.chapterId || '__course__'
    if (!groups.has(id)) {
      groups.set(id, {
        id,
        title: lesson.chapterTitle || '课程内容',
        items: [],
      })
    }
    groups.get(id).items.push(lesson)
  }
  return [...groups.values()]
}

/** 目录状态：done / learning / new（不把暂无进度的课时误标成低掌握度）。 */
export function lessonState(progress) {
  if (progress?.completed || progress?.completedAt) return 'done'
  if (
    (Number(progress?.positionSeconds) || 0) > 0 ||
    (Number(progress?.watchedPercent) || 0) > 0
  ) {
    return 'learning'
  }
  return 'new'
}

/**
 * 续播位置：服务端与本机镜像取较新的一方；已完成或越界不续播。
 * server 形如 {positionSeconds, lastWatchedAt, completed}，local 形如旧镜像记录
 * {pos, lastAt, completedAt}。
 */
export function pickResume(server, local, durationSeconds) {
  const total = Number(durationSeconds) || 0
  const serverTime = server?.lastWatchedAt || ''
  const localTime = local?.lastAt || ''
  const serverNewer = Boolean(server) && (!local || serverTime >= localTime)
  const serverPos = Number(server?.positionSeconds)
  const localPos = Number(local?.pos)
  let raw = 0
  if (serverNewer) raw = Number.isFinite(serverPos) ? serverPos : 0
  else raw = Number.isFinite(localPos) ? localPos : 0
  const completed = Boolean(server?.completed || local?.completedAt)
  if (completed || total <= 0) return { position: 0, resumable: false }
  if (raw > RESUME_MIN_SECONDS && raw < total * RESUME_MAX_RATIO) {
    return { position: raw, resumable: true }
  }
  return { position: 0, resumable: false }
}

/**
 * 合并服务端大纲进度、本机离线镜像，生成页面统一使用的进度表。
 * 返回 { [videoId]: { videoId, positionSeconds, totalWatchSeconds, lastWatchedAt,
 *   completedAt, completed, watchedPercent, examReady } }。
 */
export function buildProgressMap(items = [], outlineChapters = [], localMap = {}) {
  const outlineByVideo = new Map()
  for (const chapter of outlineChapters || []) {
    for (const video of chapter.videos || []) {
      outlineByVideo.set(video.videoId, video)
    }
  }
  const map = {}
  for (const lesson of items || []) {
    const outlineVideo = outlineByVideo.get(lesson.videoId)
    const server = outlineVideo?.progress || null
    const local = localMap?.[lesson.videoId] || null
    const serverTime = server?.lastWatchedAt || ''
    const localTime = local?.lastAt || ''
    const serverNewer = Boolean(server) && (!local || serverTime >= localTime)
    const rawPosition = serverNewer
      ? Number(server?.positionSeconds ?? 0)
      : Number(local?.pos ?? server?.positionSeconds ?? 0)
    const positionSeconds = Math.max(0, Math.round(Number.isFinite(rawPosition) ? rawPosition : 0))
    const completedAt = server?.completedAt || local?.completedAt || null
    const completed =
      Boolean(server?.completed || completedAt) ||
      (Number(lesson.durationSeconds) > 0 && positionSeconds >= Number(lesson.durationSeconds))
    const totalWatchSeconds = Math.max(
      Number(server?.totalWatchSeconds) || 0,
      Math.round(Number(local?.watched) || 0),
    )
    const watchedPercent = computeWatchedPercent(
      positionSeconds,
      lesson.durationSeconds,
      completed,
    )
    map[lesson.videoId] = {
      videoId: lesson.videoId,
      positionSeconds,
      totalWatchSeconds,
      lastWatchedAt: serverNewer ? server?.lastWatchedAt || null : local?.lastAt || server?.lastWatchedAt || null,
      completedAt,
      completed,
      watchedPercent,
      examReady: isExamReady(watchedPercent),
    }
  }
  return map
}

/** 把一次本机进度事件落进进度表（乐观更新，保证页面离线也不丢状态）。 */
export function withLocalProgress(prev, lesson, patch, nowIso = new Date().toISOString()) {
  const positionSeconds = Math.max(
    0,
    Math.round(Number(patch.positionSeconds ?? prev?.positionSeconds ?? 0) || 0),
  )
  const delta = Math.max(0, Number(patch.watchedDeltaSeconds) || 0)
  const totalWatchSeconds = Math.max(0, Math.round((Number(prev?.totalWatchSeconds) || 0) + delta))
  const completedAt = patch.completedAt || prev?.completedAt || null
  const duration = Number(lesson?.durationSeconds) || 0
  const completed = Boolean(completedAt) || (duration > 0 && positionSeconds >= duration)
  const watchedPercent = computeWatchedPercent(positionSeconds, duration, completed)
  return {
    videoId: lesson?.videoId || prev?.videoId || '',
    positionSeconds,
    totalWatchSeconds,
    lastWatchedAt: patch.lastWatchedAt || nowIso,
    completedAt,
    completed,
    watchedPercent,
    examReady: isExamReady(watchedPercent),
  }
}

export function summarizeProgress(items = [], progressMap = {}) {
  const totalCount = items.length
  const completedCount = items.filter((item) => progressMap[item.videoId]?.completed).length
  const percent = totalCount ? Math.round((completedCount / totalCount) * 100) : 0
  return { completedCount, totalCount, percent }
}

export function chapterReadyCount(chapter, progressMap = {}) {
  const items = chapter?.items || []
  const readyCount = items.filter((item) => progressMap[item.videoId]?.examReady).length
  return { readyCount, totalCount: items.length, percent: items.length ? Math.round((readyCount / items.length) * 100) : 0 }
}
