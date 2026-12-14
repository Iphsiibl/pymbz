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

export function usePracticePoints(selectedCourse, fetchPoints, generating) {
  const selectedPoints = ref([])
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
    const data = await fetchPoints(course.courseId)
    return data?.items || []
  })

  function togglePoint(point) {
    if (generating.value || point.hasContent === false || !knowledgePoints.value?.includes(point)) return
    const index = selectedPoints.value.findIndex((item) => item.videoId === point.videoId)
    if (index === -1) selectedPoints.value.push(point)
    else selectedPoints.value.splice(index, 1)
  }

  return { knowledgePoints, loadingPoints, pointsError, retryPoints, selectedPoints, togglePoint }
}
