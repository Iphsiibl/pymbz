import assert from 'node:assert/strict'
import { test } from 'node:test'
import { setImmediate as flush } from 'node:timers/promises'
import { effectScope, ref } from 'vue'

import { useCourseSelection, usePracticePoints } from '../src/views/practice/useCourseSelection.js'

async function setup(t) {
  const scope = effectScope()
  t.after(() => scope.stop())
  const generating = ref(false)
  const pending = []
  const fetchCourses = async ({ page }) => ({
    items: (page === 1 ? ['A', 'B'] : ['C']).map((courseId) => ({ courseId })),
  })
  const fetchPoints = (id) =>
    new Promise((resolve, reject) => {
      pending.push({ resolve: () => resolve({ items: [{ videoId: id }] }), reject })
    })
  const courses = scope.run(() => useCourseSelection(fetchCourses, generating))
  const points = scope.run(() =>
    usePracticePoints(courses.selectedCourse, fetchPoints, generating),
  )
  await flush()
  return { ...courses, ...points, generating, pending, items: courses.coursePage.value.items }
}

test('练习切换 A → B → A，旧请求的成功或失败都不影响当前知识点', async (t) => {
  const state = await setup(t)
  const [a, b] = state.items
  for (const course of [a, b, a]) {
    state.chooseCourse(course)
    await flush()
  }
  state.pending[0].resolve()
  await flush()
  assert.equal(state.loadingPoints.value, true)
  assert.equal(state.knowledgePoints.value, null)
  state.pending[2].resolve()
  await flush()
  state.pending[1].reject(new Error('offline'))
  await flush()
  assert.deepEqual(state.knowledgePoints.value, [{ videoId: 'A' }])
  assert.equal(state.pointsError.value, null)
})

test('切换权益筛选时回到第一页并清除原课程，缺资料和锁定课程不可选', async (t) => {
  const state = await setup(t)
  state.changePage(2)
  await flush()
  state.chooseCourse(state.coursePage.value.items[0])
  assert.equal(state.selectedCourse.value.courseId, 'C')
  state.changeScope('vip')
  await flush()
  assert.equal(state.page.value, 1)
  assert.equal(state.scope.value, 'vip')
  assert.equal(state.selectedCourse.value, null)
  const [a,b] = state.coursePage.value.items
  a.hasMaterial = false
  b.access = 'locked'
  state.chooseCourse(a)
  state.chooseCourse(b)
  assert.equal(state.selectedCourse.value, null)
})

test('视频没看完 80% 不可选，知识点带上观看百分比', async (t) => {
  const scope = effectScope()
  t.after(() => scope.stop())
  const generating = ref(false)
  const course = ref({ courseId: 'A' })
  const fetchPoints = async () => ({
    items: [
      { videoId: 'v1', title: '已看完' },
      { videoId: 'v2', title: '没看完' },
    ],
  })
  const fetchWatchOutline = async () => ({
    chapters: [
      {
        chapterId: 'c1',
        chapterTitle: '第 1 章',
        videos: [
          { videoId: 'v1', watchedPercent: 100, examReady: true },
          { videoId: 'v2', watchedPercent: 45, examReady: false },
        ],
      },
    ],
  })
  const points = scope.run(() =>
    usePracticePoints(course, fetchPoints, generating, fetchWatchOutline),
  )
  await flush()

  assert.equal(points.watchKnown.value, true)
  const [ready, pending] = points.knowledgePoints.value
  assert.equal(ready.examReady, true)
  assert.equal(pending.examReady, false)
  assert.equal(pending.watchedPercent, 45)
  // 没看完的不能勾选
  points.togglePoint(pending)
  assert.deepEqual(points.selectedPoints.value, [])
  // 看完的可以勾选
  points.togglePoint(ready)
  assert.deepEqual(
    points.selectedPoints.value.map((item) => item.videoId),
    ['v1'],
  )
})

test('取不到观看记录时不设门槛，知识点照常可选', async (t) => {
  const scope = effectScope()
  t.after(() => scope.stop())
  const generating = ref(false)
  const course = ref({ courseId: 'A' })
  const fetchPoints = async () => ({ items: [{ videoId: 'v1' }] })
  const fetchWatchOutline = async () => {
    throw new Error('offline')
  }
  const points = scope.run(() =>
    usePracticePoints(course, fetchPoints, generating, fetchWatchOutline),
  )
  await flush()

  assert.equal(points.watchKnown.value, false)
  points.togglePoint(points.knowledgePoints.value[0])
  assert.deepEqual(
    points.selectedPoints.value.map((item) => item.videoId),
    ['v1'],
  )
})

test('出题时锁定课程、分页和知识点，解锁后翻页清空所选内容', async (t) => {
  const state = await setup(t)
  const [a, b] = state.items
  state.chooseCourse(a)
  await flush()
  state.pending[0].resolve()
  await flush()
  const point = state.knowledgePoints.value[0]
  state.togglePoint(point)
  state.generating.value = true
  state.togglePoint(point)
  state.chooseCourse(b)
  state.changePage(2)
  await flush()
  assert.equal(state.page.value, 1)
  assert.equal(state.selectedCourse.value, a)
  assert.deepEqual(state.selectedPoints.value, [point])
  state.generating.value = false
  state.changePage(2)
  await flush()
  assert.equal(state.page.value, 2)
  assert.equal(state.selectedCourse.value, null)
  assert.deepEqual(state.knowledgePoints.value, [])
  assert.deepEqual(state.selectedPoints.value, [])
})
