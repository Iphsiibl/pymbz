import test from 'node:test'
import assert from 'node:assert/strict'
import { chapters, courseActionState, cover, duration, featuredCourses, isActivePurchase } from '../src/utils/courses.js'

test('选课卡片将原始已购课程封面映射为统一插画，保留新课自带封面', () => {
  assert.equal(cover({ coverUrl: '/covers/upstream/c8-java-oop-prep.jpg' }), '/images/c8.webp')
  assert.equal(cover({ coverUrl: '/covers/upstream/c9-java-oop-core.jpg' }), '/images/c9.webp')
  assert.equal(cover({ coverUrl: '/covers/ai-ml.jpg' }), '/images/ai.webp')
  assert.equal(cover({ coverUrl: '/covers/new.jpg' }), '/covers/new.jpg')
})

test('精选只从可见列表选课，按方向过滤且不重复', () => {
  const items = [
    { title: 'VueJS深度讲解', subjectLevel1: '前端开发' },
    { title: 'JavaSE 第一部分', subjectLevel1: '后端开发' },
  ]
  assert.deepEqual(featuredCourses(items), [items[1], items[0]])
  assert.deepEqual(featuredCourses(items, '前端开发'), [items[0]])
  assert.deepEqual(featuredCourses(items, '人工智能'), [])
  assert.equal(
    featuredCourses(Array.from({ length: 12 }, (_, i) => ({ title: String(i) }))).length,
    8,
  )
})
test('仅接受当前课程且有效的购课记录', () => {
  const valid = { courseId: 'a', status: 'active', purchased: true }
  assert.ok(isActivePurchase(valid, 'a'))
  assert.equal(isActivePurchase(valid, 'b'), false)
  for (const state of [
    null,
    {},
    { ...valid, status: 'cancelled' },
    { ...valid, purchased: false },
    { ...valid, purchased: 'true' },
  ]) {
    assert.equal(isActivePurchase(state, 'a'), false)
  }
})
test('按章节 ID 分组，保留原始顺序和同名章节', () => {
  const items = ['a', 'b', 'a'].map((chapterId, i) => ({
    chapterId,
    chapterTitle: '概述',
    videoId: i,
  }))
  assert.deepEqual(
    chapters(items).map((c) => c.items.map((x) => x.videoId)),
    [[0, 2], [1]],
  )
  assert.deepEqual(chapters([]), [])
})
test('缺失时长不补零，整小时省略分钟', () => {
  assert.equal(duration(3600), '1 小时')
  assert.equal(duration(90 * 60), '1 小时 30 分钟')
  assert.equal(duration(null), '')
})

test('单课和 VIP 响应不同步时不误导购买，永久课程不依赖会员查询成功', () => {
  assert.equal(courseActionState({ vipLoading: true }), 'loading')
  assert.equal(courseActionState({ vipError: new Error() }), 'error')
  assert.equal(courseActionState({ vipActive: true }), 'learn')
  assert.equal(courseActionState({ owned: true, vipError: new Error() }), 'learn')
  assert.equal(courseActionState({ owned: true, vipLoading: true }), 'learn')
  assert.equal(courseActionState({ loading: true, vipActive: true }), 'loading')
  assert.equal(courseActionState({ error: new Error() }), 'error')
  assert.equal(courseActionState({ owned: false, vipActive: false }), 'buy')
})
