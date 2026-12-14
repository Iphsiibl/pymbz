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
  const selectedPoints = ref([])
  const watchKnown = ref(false)
  watch(selectedCourse, () => {
    selectedPoints.value = []
  })
  const {
    data: knowledgePoints,
    loading: loadingPoints,
    error: pointsError,
    retry: retryPoints,
  } = useRequest(selectedCourse, async (course) => {
    if (!course) return []
    const [data, outline] = await Promise.all([
      fetchPoints(course.courseId),
      fetchWatchOutline ? fetchWatchOutline(course.courseId).catch(() => null) : null,
    ])
    if (!fetchWatchOutline) {
      watchKnown.value = false
      return data?.items || []
    }
    watchKnown.value = Boolean(outline)
    const progressMap = new Map()
    for (const chapter of outline?.chapters || []) {
      for (const video of chapter.videos || []) progressMap.set(video.videoId, video)
    }
    return (data?.items || []).map((item) => {
      const watch = progressMap.get(item.videoId)
      return {
        ...item,
        watchedPercent: watch?.watchedPercent ?? 0,
        examReady: watch?.examReady ?? false,
      }
    })
  })

  function togglePoint(point) {
    if (generating.value || point.hasContent === false || !knowledgePoints.value?.includes(point)) return
    if (watchKnown.value && point.examReady === false) return
    const index = selectedPoints.value.findIndex((item) => item.videoId === point.videoId)
    if (index === -1) selectedPoints.value.push(point)
    else selectedPoints.value.splice(index, 1)
  }

  return {
    knowledgePoints,
    loadingPoints,
    pointsError,
    retryPoints,
    selectedPoints,
    togglePoint,
    watchKnown,
  }
}
