import { test } from 'node:test'
import assert from 'node:assert/strict'
import {
  EXAM_WATCH_THRESHOLD,
  RESUME_MAX_RATIO,
  RESUME_MIN_SECONDS,
  buildProgressMap,
  chapterReadyCount,
  computeWatchedPercent,
  formatClock,
  groupLessons,
  isExamReady,
  lessonDuration,
  lessonState,
  pickResume,
  summarizeProgress,
  withLocalProgress,
} from '../src/views/learn/model.js'
import { dedupeSources, renderMarkdown } from '../src/views/learn/markdown.js'

test('课程学习：时长格式化保持两位数且不出现负值', () => {
  assert.equal(formatClock(0), '00:00')
  assert.equal(formatClock(65), '01:05')
  assert.equal(formatClock(1500), '25:00')
  assert.equal(formatClock(-12), '00:00')
  assert.equal(formatClock('bad'), '00:00')
})

test('课程学习：课时时长缺省 600 秒、下限 30 秒', () => {
  assert.equal(lessonDuration({ durationSeconds: 1500 }), 1500)
  assert.equal(lessonDuration({}), 600)
  assert.equal(lessonDuration({ durationSeconds: 5 }), 30)
})

test('课程学习：watchedPercent 完成后记 100，非法时长记 0', () => {
  assert.equal(computeWatchedPercent(750, 1500), 50)
  assert.equal(computeWatchedPercent(0, 1500), 0)
  assert.equal(computeWatchedPercent(1499, 1500), 100)
  assert.equal(computeWatchedPercent(100, 1500, true), 100)
  assert.equal(computeWatchedPercent(100, 0), 0)
  assert.equal(computeWatchedPercent(-20, 1500), 0)
  assert.equal(computeWatchedPercent(999999, 1500), 100)
})

test('课程学习：考试观看门槛与后端同口径（先取整再比较 80）', () => {
  assert.equal(EXAM_WATCH_THRESHOLD, 80)
  assert.equal(isExamReady(79), false)
  assert.equal(isExamReady(80), true)
  assert.equal(isExamReady(100), true)
  assert.equal(isExamReady(undefined), false)
})

test('课程学习：按章节分组保留原始课时顺序', () => {
  const groups = groupLessons([
    { videoId: 'v1', chapterId: 'c1', chapterTitle: '第 1 章' },
    { videoId: 'v2', chapterId: 'c2', chapterTitle: '第 2 章' },
    { videoId: 'v3', chapterId: 'c1', chapterTitle: '第 1 章' },
    { videoId: 'v4', chapterId: '', chapterTitle: '' },
  ])
  assert.equal(groups.length, 3)
  assert.deepEqual(groups[0].items.map((i) => i.videoId), ['v1', 'v3'])
  assert.equal(groups[1].title, '第 2 章')
  assert.equal(groups[2].id, '__course__')
  assert.equal(groups[2].title, '课程内容')
})

test('课程学习：目录状态不把暂无进度误判为低掌握度', () => {
  assert.equal(lessonState({ completed: true }), 'done')
  assert.equal(lessonState({ completedAt: '2026-01-01T00:00:00Z' }), 'done')
  assert.equal(lessonState({ positionSeconds: 12 }), 'learning')
  assert.equal(lessonState({ watchedPercent: 20 }), 'learning')
  assert.equal(lessonState({}), 'new')
  assert.equal(lessonState(null), 'new')
})

test('课程学习：续播位置取较新一方并遵守 15 秒 / 95% 边界', () => {
  const server = { positionSeconds: 100, lastWatchedAt: '2026-05-01T10:00:00Z' }
  const local = { pos: 200, lastAt: '2026-05-01T11:00:00Z' }
  assert.deepEqual(pickResume(server, local, 600), { position: 200, resumable: true })
  assert.deepEqual(
    pickResume(
      { positionSeconds: 200, lastWatchedAt: '2026-05-01T11:00:00Z' },
      { pos: 100, lastAt: '2026-05-01T10:00:00Z' },
      600,
    ),
    { position: 200, resumable: true },
  )
  assert.deepEqual(pickResume({ positionSeconds: RESUME_MIN_SECONDS }, null, 600), {
    position: 0,
    resumable: false,
  })
  assert.deepEqual(pickResume({ positionSeconds: RESUME_MIN_SECONDS + 1 }, null, 600), {
    position: 16,
    resumable: true,
  })
  const tooLate = 600 * RESUME_MAX_RATIO
  assert.deepEqual(pickResume({ positionSeconds: tooLate }, null, 600), {
    position: 0,
    resumable: false,
  })
  assert.deepEqual(pickResume({ positionSeconds: 500, completed: true }, local, 600), {
    position: 0,
    resumable: false,
  })
  assert.deepEqual(pickResume(null, null, 600), { position: 0, resumable: false })
})

test('学习页目录与播放器按同一时间轴续播，切换时区不会覆盖更新的本机记录', () => {
  const server = { positionSeconds: 250, lastWatchedAt: '2026-12-15T09:00:00+08:00' }
  const local = { pos: 60, lastAt: '2026-12-15T01:01:00Z' }
  const items = [{ videoId: 'v', durationSeconds: 300 }]
  const outline = [{ videos: [{ videoId: 'v', progress: server }] }]
  const { v } = buildProgressMap(items, outline, { v: local })
  assert.equal(v.positionSeconds, 60)
  assert.equal(v.lastWatchedAt, local.lastAt)
  assert.equal(v.examReady, false)
  assert.deepEqual(pickResume(server, local, 300), { position: 60, resumable: true })
  server.lastWatchedAt = '2026-12-15T09:02:00+08:00'
  assert.equal(buildProgressMap(items, outline, { v: local }).v.positionSeconds, 250)
})

test('课程学习：进度合并优先较新的服务端记录，并保留完成与考试达标', () => {
  const items = [
    { videoId: 'v1', durationSeconds: 100 },
    { videoId: 'v2', durationSeconds: 100 },
    { videoId: 'v3', durationSeconds: 0 },
  ]
  const outline = [
    {
      videos: [
        {
          videoId: 'v1',
          progress: {
            positionSeconds: 80,
            totalWatchSeconds: 300,
            lastWatchedAt: '2026-05-01T12:00:00Z',
            completed: false,
          },
        },
        {
          videoId: 'v2',
          progress: {
            positionSeconds: 10,
            totalWatchSeconds: 10,
            lastWatchedAt: '2026-05-01T09:00:00Z',
            completed: false,
          },
        },
      ],
    },
  ]
  const local = {
    v1: { pos: 30, watched: 120, lastAt: '2026-05-01T08:00:00Z' },
    v2: { pos: 100, watched: 100, lastAt: '2026-05-01T10:00:00Z', completedAt: '2026-05-01T10:00:00Z' },
  }
  const map = buildProgressMap(items, outline, local)
  assert.equal(map.v1.positionSeconds, 80)
  assert.equal(map.v1.totalWatchSeconds, 300)
  // 80% 已达看完门槛（D-23）：completed 翻真，百分比随之记 100
  assert.equal(map.v1.completed, true)
  assert.equal(map.v1.watchedPercent, 100)
  assert.equal(map.v1.examReady, true)
  assert.equal(map.v2.positionSeconds, 100)
  assert.equal(map.v2.completed, true)
  assert.equal(map.v2.completedAt, '2026-05-01T10:00:00Z')
  assert.equal(map.v2.watchedPercent, 100)
  assert.equal(map.v3.positionSeconds, 0)
  assert.equal(map.v3.completed, false)
})

test('课程学习：本地进度更新累加观看时长并在达到看完门槛（80%）时完成', () => {
  const lesson = { videoId: 'v1', durationSeconds: 100 }
  const prev = {
    videoId: 'v1',
    positionSeconds: 60,
    totalWatchSeconds: 60,
    completed: false,
    completedAt: null,
  }
  const patched = withLocalProgress(prev, lesson, {
    positionSeconds: 100,
    watchedDeltaSeconds: 40,
    lastWatchedAt: '2026-05-01T12:00:00Z',
  })
  assert.equal(patched.positionSeconds, 100)
  assert.equal(patched.totalWatchSeconds, 100)
  assert.equal(patched.completed, true)
  assert.equal(patched.watchedPercent, 100)
  assert.equal(patched.examReady, true)
  assert.equal(patched.completedAt, null)

  // 看完门槛 80%（D-23）：80% 即完成，79% 未完成
  const atThreshold = withLocalProgress(prev, lesson, { positionSeconds: 80, watchedDeltaSeconds: 20 })
  assert.equal(atThreshold.completed, true)
  assert.equal(atThreshold.watchedPercent, 100)
  assert.equal(atThreshold.completedAt, null) // 本机镜像不造完成时间，等服务端回填
  const below = withLocalProgress(prev, lesson, { positionSeconds: 79, watchedDeltaSeconds: 19 })
  assert.equal(below.completed, false)
  assert.equal(below.watchedPercent, 79)

  const completed = withLocalProgress(prev, lesson, {
    positionSeconds: 40,
    watchedDeltaSeconds: 0,
    completedAt: '2026-05-01T12:00:00Z',
  })
  assert.equal(completed.completed, true)
  assert.equal(completed.completedAt, '2026-05-01T12:00:00Z')
  assert.equal(completed.watchedPercent, 100)
})

test('课程学习：完成进度与章节考试达标数按契约计算', () => {
  const items = [{ videoId: 'v1' }, { videoId: 'v2' }, { videoId: 'v3' }]
  const map = { v1: { completed: true, examReady: true }, v2: { completed: false, examReady: false } }
  assert.deepEqual(summarizeProgress(items, map), { completedCount: 1, totalCount: 3, percent: 33 })
  assert.deepEqual(summarizeProgress([], {}), { completedCount: 0, totalCount: 0, percent: 0 })
  assert.deepEqual(chapterReadyCount({ items }, map), { readyCount: 1, totalCount: 3, percent: 33 })
  assert.deepEqual(chapterReadyCount({ items: [] }, map), { readyCount: 0, totalCount: 0, percent: 0 })
})

test('课程学习：AI 回答 Markdown 渲染会转义 HTML 并保留结构', () => {
  const html = renderMarkdown(
    '## 本节重点\n\n**监督学习** 与 `<img src=x onerror=1>`\n\n- 第一点\n- 第二点\n\n1. 步骤一\n2. 步骤二\n\n```js\nconst a = 1 < 2\n```',
  )
  assert.match(html, /<h4 class="md-heading">本节重点<\/h4>/)
  assert.match(html, /<strong>监督学习<\/strong>/)
  assert.match(html, /&lt;img src=x onerror=1&gt;/)
  assert.doesNotMatch(html, /<img/)
  assert.match(html, /<ul><li>第一点<\/li><li>第二点<\/li><\/ul>/)
  assert.match(html, /<ol><li>步骤一<\/li><li>步骤二<\/li><\/ol>/)
  assert.match(html, /<pre><code>const a = 1 &lt; 2<\/code><\/pre>/)
  assert.equal(renderMarkdown(''), '')
  assert.equal(renderMarkdown(null), '')
})

test('课程学习：AI 课件依据按课件、章节与锚点去重', () => {
  const sources = [
    { docTitle: 'vid_01', chapterId: 'c1', anchor: '# 机器学习概述', excerpt: 'a' },
    { docTitle: 'vid_01', chapterId: 'c1', anchor: '# 机器学习概述', excerpt: 'b' },
    { docTitle: 'vid_01', chapterId: 'c2', anchor: '# 验证集', excerpt: 'c' },
  ]
  assert.equal(dedupeSources(sources).length, 2)
  assert.equal(dedupeSources(sources)[0].excerpt, 'a')
  assert.deepEqual(dedupeSources(null), [])
})
