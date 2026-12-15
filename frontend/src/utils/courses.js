// 精选顺序是编辑配置，只展示目录中实际存在的课程。
const selections = [
  [/JavaSE\s*第一部分/i, 'java'],
  [/VueJS/i, 'vue'],
  [/Transformer/i, 'ai'],
  [/mysql/i, 'db'],
  [/Docker/i, 'docker'],
  [/JavaScript\+/i, 'js'],
  [/Git版本/i, 'git'],
  [/SpringBoot精讲/i, 'spring'],
]
export function featuredCourses(items, subject = '') {
  const picks = selections
    .map(([pattern]) => items.find((item) => pattern.test(item.title)))
    .filter(Boolean)
  return [...new Set([...picks, ...items])]
    .filter((course) => !subject || course.subjectLevel1 === subject)
    .slice(0, 8)
}
const otherCovers = new Set([
  2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 15, 16, 17, 18, 20, 21, 22, 23, 24, 25, 27, 29, 30, 32,
])
export function cover(course) {
  // 课程中心接口给 coverUrl，咨询助手 sales 接口给 cover，两者复用同一套封面映射
  const raw = course.coverUrl || course.cover || ''
  const key = selections.find(([pattern]) => pattern.test(course.title))?.[1]
  if (key) return '/images/' + key + '.webp'
  const number = raw.match(/^\/covers\/upstream\/c(\d+)-/)?.[1]
  if (number && otherCovers.has(Number(number))) return '/images/c' + number + '.webp'
  if (raw === '/covers/ai-ml.jpg') return '/images/ai.webp'
  return raw || '/images/desk.webp'
}
export function duration(seconds) {
  if (!seconds) return ''
  const minutes = Math.max(1, Math.round(seconds / 60))
  return [
    minutes >= 60 ? Math.floor(minutes / 60) + ' 小时' : '',
    minutes % 60 ? (minutes % 60) + ' 分钟' : '',
  ]
    .filter(Boolean)
    .join(' ')
}
export function chapters(items) {
  const groups = new Map()
  for (const lesson of items) {
    const id = lesson.chapterId
    if (!groups.has(id)) groups.set(id, { id, title: lesson.chapterTitle || '课程内容', items: [] })
    groups.get(id).items.push(lesson)
  }
  return [...groups.values()]
}
export function isActivePurchase(status, id) {
  return status?.courseId === id && status.purchased === true && status.status === 'active'
}

// 单课已购可以直接学习。其余情况需等会员查询完成，不能把慢响应或失败当成未开通。
export function courseActionState({ owned, loading, error, vipLoading, vipError, vipActive }) {
  if (loading) return 'loading'
  if (error) return 'error'
  if (owned) return 'learn'
  if (vipLoading) return 'loading'
  if (vipError) return 'error'
  return vipActive ? 'learn' : 'buy'
}
