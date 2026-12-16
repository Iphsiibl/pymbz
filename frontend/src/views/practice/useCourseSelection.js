import { computed, ref, watch } from 'vue'
import { useRequest } from '../../composables/useRequest.js'
import { useEntitlementExpiry } from '../../composables/useEntitlementExpiry.js'

export const PAGE_SIZE = 12

export function useCourseSelection(fetchCourses, generating, purpose = 'practice') {
  const page = ref(1)
  const scope = ref('all')
  const selectedCourse = ref(null)
  const params = computed(() => ({ page: page.value, pageSize: PAGE_SIZE, scope: scope.value, purpose }))
  const {
    data: coursePage,
    loading: loadingCourses,
    error: courseError,
    retry,
  } = useRequest(params, fetchCourses)

  function retryCourses() {
    selectedCourse.value = null
    page.value = 1
    retry()
  }
  useEntitlementExpiry(() => coursePage.value?.vip, retryCourses)
  function changeScope(next) {
    if (generating.value || next === scope.value) return
    selectedCourse.value = null
    page.value = 1
    scope.value = next
  }

  function changePage(next) {
    if (generating.value || next === page.value) return
    selectedCourse.value = null
    page.value = next
  }

  function chooseCourse(course) {
    if (generating.value || !coursePage.value?.items?.includes(course) || course.hasMaterial === false || course.access === 'locked') return
    selectedCourse.value = course
  }

  return {
    page, coursePage, loadingCourses, courseError, retryCourses,
    selectedCourse, changePage, chooseCourse, scope, changeScope,
  }
}

/**
 * 练习页的知识点列表。
 *
 * `fetchWatchOutline` 可选：传了就按观看进度给每个知识点标上
 * `watchedPercent` / `examReady`（视频没看完 80% 就不给出题），
 * 并置 `watchKnown = true`；不传（单测 / 观看记录取不到）就不设门槛。
 */
export function usePracticePoints(selectedCourse, fetchPoints, generating, fetchWatchOutline = null) {
  const selectedCount = ref(0)
  watch(selectedCourse, () => {
    selectedCount.value = 0
  })
  const {
    data: result,
    loading: loadingPoints,
    error: pointsError,
    retry: retryPoints,
  } = useRequest(selectedCourse, async (course) => {
    if (!course) return { items: [], watchKnown: false }
    const [data, outline] = await Promise.all([
      fetchPoints(course.courseId),
      fetchWatchOutline ? fetchWatchOutline(course.courseId).catch(() => null) : null,
    ])
    if (!fetchWatchOutline) return { items: data?.items || [], watchKnown: false }
    const progressMap = new Map()
    for (const chapter of outline?.chapters || []) {
      for (const video of chapter.videos || []) progressMap.set(video.videoId, video)
    }
    const items = (data?.items || []).map((item) => {
      const watch = progressMap.get(item.videoId)
      return {
        ...item,
        watchedPercent: watch?.watchedPercent ?? 0,
        examReady: watch?.examReady ?? false,
      }
    })
    return { items, watchKnown: Boolean(outline) }
  })

  // 选中范围始终是课程开头连续的 N 节，不能跨过未达标的小节。
  const knowledgePoints = computed(() => result.value?.items ?? null)
  const watchKnown = computed(() => result.value?.watchKnown ?? false)
  const selectedPoints = computed(() => knowledgePoints.value?.slice(0, selectedCount.value) ?? [])

  function pointLockReason(index) {
    const point = knowledgePoints.value?.[index]
    if (!point || point.hasContent === false) return '暂无课件'
    if (watchKnown.value && !point.examReady) return '观看进度需达到 80%'
    if (index > selectedCount.value) return '请先选择第 ' + (selectedCount.value + 1) + ' 节'
    return ''
  }

  function togglePoint(point) {
    const index = knowledgePoints.value?.indexOf(point) ?? -1
    if (generating.value || index < 0 || pointLockReason(index)) return
    selectedCount.value = index < selectedCount.value ? index : index + 1
  }

  function preselectPoints(videoIds) {
    if (generating.value) return
    selectedCount.value = 0
    for (const point of knowledgePoints.value || []) {
      if (!videoIds.has(String(point.videoId)) || pointLockReason(selectedCount.value)) break
      selectedCount.value++
    }
  }

  return {
    knowledgePoints,
    loadingPoints,
    pointsError,
    retryPoints,
    selectedPoints,
    togglePoint,
    pointLockReason,
    preselectPoints,
    watchKnown,
  }
}
