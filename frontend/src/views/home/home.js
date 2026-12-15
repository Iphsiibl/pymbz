import { featuredCourses } from '../../utils/courses.js'

// 优先使用主分支的首页聚合接口。旧版目录模块由 loadCatalog 处理分页。
export async function loadHomePage(api) {
  if (api.fetchHomeCatalog) {
    const page = await api.fetchHomeCatalog()
    return { items: page?.items || [], subjects: page?.subjects || [] }
  }
  return { items: (await api.loadCatalog()) || [], subjects: [] }
}

export async function loadHomeCourses(api) {
  return (await loadHomePage(api)).items
}

// 优先推荐 Transformer。其余沿用目录的编辑顺序，缺课时用实际在架课程补足。
export function homeFeatured(items) {
  const picks = featuredCourses(items)
  const lead = picks.find((course) => /Transformer/i.test(course.title)) || picks[0]
  return { main: lead, rest: picks.filter((course) => course !== lead).slice(0, 3) }
}

export function directionStats(items) {
  const stats = Object.create(null)
  for (const { subjectLevel1, lessonNum } of items) {
    if (!subjectLevel1) continue
    const entry = (stats[subjectLevel1] ||= { courses: 0, lessons: 0 })
    entry.courses++
    entry.lessons += Number(lessonNum) || 0
  }
  return stats
}

// 工具课分布在现有分类下，直接链接对应课程，避免虚构一个新分类。
const tools = ['Git', 'Docker', 'Linux', 'Redis', 'RabbitMQ', 'Elasticsearch']

// 新增的一级分类不在这四张固定方向卡里，用轻量入口承接，避免新方向首页完全看不到。
export function extraSubjects(subjects, known) {
  const seen = new Set(known || [])
  return (subjects || []).filter((name) => {
    if (!name || seen.has(name)) return false
    seen.add(name)
    return true
  })
}
export function toolCourses(items) {
  return tools.flatMap((name) => {
    const match = items.find(({ title }) => title.toLowerCase().startsWith(name.toLowerCase()))
    return match ? [{ name, courseId: match.courseId, title: match.title }] : []
  })
}
