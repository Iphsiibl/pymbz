/**
 * 课程目录接口（组长维护，对应 docs/契约/API契约.md §2.12 / §2.13）。
 *
 * 后端只读本地 course / chapter / video 三张表，支持一级 / 二级分类、关键词与分页。
 * http.js 已统一解包 {code, message, data}，这里拿到的就是 data 本身。
 */
import http from './http'
import { createPublicCache } from '@/utils/publicCache'

const cached = createPublicCache()
const recentCourses = new Map()

/**
 * @param {{level1?: string, level2?: string, keyword?: string, page?: number, pageSize?: number, includeUnlisted?: boolean}} params
 * @returns {Promise<{items: Array, total: number, page: number, pageSize: number, totalPages: number}>}
 */
export async function fetchCourses(options = {}) {
  const { level1, level2, keyword, page = 1, pageSize = 8, includeUnlisted = false } = options
  const params = { level1, level2, keyword, page, pageSize, includeUnlisted }
  const load = () => http.get('/catalog/courses', { params })
  if (includeUnlisted) return load()
  return cached(JSON.stringify(params), async () => {
    const data = await load()
    for (const course of data.items) {
      if (recentCourses.size >= 96) recentCourses.delete(recentCourses.keys().next().value)
      recentCourses.set(course.courseId, { course, until: Date.now() + 60000 })
    }
    return data
  })
}

/**
 * 分类导航：一级分类 + 各自的二级分类。
 * @returns {Promise<Array<{level1: string, children: string[]}>>}
 */
export async function fetchCategories() {
  const data = await cached('categories', () => http.get('/catalog/categories'))
  return data?.categories || []
}

/**
 * 某门课的知识点（= 该课课时 / 视频）列表：练习页「选择知识点」用。
 *
 * 只返回 videoId / 标题 / 时长 / 摘要 / 有没有讲解内容，**不返回课件正文**
 * （决策 D-18：课件由后端出题时自己从 video.content_md 读）。
 *
 * @param {string} courseId
 * @returns {Promise<{courseId: string, courseTitle: string, lessonNum: number, total: number, items: Array}>}
 */
export async function fetchKnowledgePoints(courseId) {
  if (!courseId) return { courseId: '', courseTitle: '', lessonNum: 0, total: 0, items: [] }
  return http.get(`/catalog/courses/${encodeURIComponent(courseId)}/knowledge-points`)
}

// 目录接口每页最多 24 门。详情也要能定位未在首页展示的已购课程。
export async function loadCatalog(courseId) {
  const recent = recentCourses.get(courseId)
  if (recent && recent.until > Date.now()) return recent.course
  const items = []
  let page = 1
  do {
    const result = await fetchCourses({ page, pageSize: 24, includeUnlisted: Boolean(courseId) })
    if (courseId) {
      const match = result.items.find((item) => item.courseId === courseId)
      if (match) return match
    } else {
      items.push(...result.items)
    }
    if (page >= (result.totalPages || 1)) break
    page++
  } while (true)
  return courseId ? null : items
}
