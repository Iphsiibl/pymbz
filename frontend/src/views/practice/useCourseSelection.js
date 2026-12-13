import { ref, watch } from 'vue'
import { useRequest } from '../../composables/useRequest.js'

export const PAGE_SIZE = 12

// 练习和考试都只能从当前页的已购课程中出题。
export function useCourseSelection(fetchMyCourses, generating) {
  const page = ref(1)
  const selectedCourse = ref(null)
  const {
    data: coursePage,
    loading: loadingCourses,
    error: courseError,
    retry: retryCourses,
  } = useRequest(page, (page) => fetchMyCourses({ page, pageSize: PAGE_SIZE }))

  function changePage(next) {
    if (generating.value || next === page.value) return
    selectedCourse.value = null
    page.value = next
  }

  function chooseCourse(course) {
    if (generating.value || !coursePage.value?.items?.includes(course)) return
    selectedCourse.value = course
  }

  return {
    page, coursePage, loadingCourses, courseError, retryCourses,
    selectedCourse, changePage, chooseCourse,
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
    if (generating.value || !knowledgePoints.value?.includes(point)) return
    const index = selectedPoints.value.findIndex((item) => item.videoId === point.videoId)
    if (index === -1) selectedPoints.value.push(point)
    else selectedPoints.value.splice(index, 1)
  }

  return { knowledgePoints, loadingPoints, pointsError, retryPoints, selectedPoints, togglePoint }
}
