import test from 'node:test'
import assert from 'node:assert/strict'
import {
  directionStats,
  extraSubjects,
  homeFeatured,
  loadHomeCourses,
  loadHomePage,
  toolCourses,
} from '../src/views/home/home.js'

test('首页优先展示 Transformer，精选不重复且最多四门', () => {
  const courses = [
    'VueJS深度讲解',
    'JavaSE 第一部分',
    'Git版本控制工具',
    'MYSQL技术',
    'Transformer 热身赛',
  ].map((title, courseId) => ({ title, courseId }))
  const { main, rest } = homeFeatured(courses)
  assert.equal(main, courses[4])
  assert.deepEqual(rest, [courses[1], courses[0], courses[3]])
})

test('目录缺少推荐课程时用真实课程补位，空目录不生成课程', () => {
  const fallback = { title: '新课', courseId: 'one' }
  assert.deepEqual(homeFeatured([fallback]), { main: fallback, rest: [] })
  assert.deepEqual(homeFeatured([]), { main: undefined, rest: [] })
})

test('一级方向只统计返回的课程，缺少课时不会导致总数异常', () => {
  const stats = directionStats([
    { subjectLevel1: '后端开发', lessonNum: 6 },
    { subjectLevel1: '后端开发' },
    { subjectLevel1: '前端开发', lessonNum: 3 },
    { lessonNum: 10 },
  ])
  assert.deepEqual(Object.keys(stats), ['后端开发', '前端开发'])
  assert.deepEqual(stats['后端开发'], { courses: 2, lessons: 6 })
  assert.deepEqual(stats['前端开发'], { courses: 1, lessons: 3 })
})

test('工程工具按现有课程链接，缺失的工具不出现', () => {
  const input = [
    { title: 'Docker实战分析', courseId: 'docker-01' },
    { title: '写一个 Git 客户端', courseId: 'ui' },
  ]
  assert.deepEqual(toolCourses(input), [{ name: 'Docker', ...input[0] }])
  assert.deepEqual(toolCourses([]), [])
})

test('首页使用聚合接口，兼容旧版目录，网络错误交由页面重试', async () => {
  const items = [{ courseId: '1', title: 'VueJS' }]
  const loadCatalog = () => items
  assert.equal(await loadHomeCourses({ loadCatalog }), items)
  assert.equal(await loadHomeCourses({ fetchHomeCatalog: async () => ({ items }) }), items)
  await assert.rejects(
    loadHomeCourses({
      fetchHomeCatalog: async () => {
        throw new Error('offline')
      },
      loadCatalog,
    }),
    /offline/,
  )
})

test('首页聚合数据保留一级分类，旧版目录接口无 subjects 时回退为空', async () => {
  const items = [{ courseId: '1', title: 'VueJS' }]
  const page = await loadHomePage({
    fetchHomeCatalog: async () => ({ items, subjects: ['人工智能', '前端开发'] }),
  })
  assert.deepEqual(page, { items, subjects: ['人工智能', '前端开发'] })
  assert.deepEqual(await loadHomePage({ loadCatalog: async () => items }), {
    items,
    subjects: [],
  })
})

test('新增一级分类去重后作为「更多方向」入口，不重复固定四张卡', () => {
  const known = ['人工智能', '前端开发', '后端开发', '数据库开发']
  assert.deepEqual(extraSubjects(['人工智能', '测试开发', '测试开发', ''], known), ['测试开发'])
  assert.deepEqual(extraSubjects([], known), [])
  assert.deepEqual(extraSubjects(undefined, known), [])
})
