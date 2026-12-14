/**
 * 课程目录接口（组长维护，对应 docs/契约/API契约.md §2.12 / §2.13）。
 *
 * 后端只读本地 course / chapter / video 三张表，支持一级 / 二级分类、关键词与分页。
 * http.js 已统一解包 {code, message, data}，这里拿到的就是 data 本身。
 */
import http from './http'
import { createPublicCache } from '@/utils/publicCache'

const cached = createPublicCache()

/**
 * @param {{level1?: string, level2?: string, keyword?: string, page?: number, pageSize?: number, includeUnlisted?: boolean}} params
 * @returns {Promise<{items: Array, total: number, page: number, pageSize: number, totalPages: number}>}
 */
export async function fetchCourses(options = {}) {
  const { level1, level2, keyword, page = 1, pageSize = 8, includeUnlisted = false } = options
  const params = { level1, level2, keyword, page, pageSize, includeUnlisted }
  const load = () => http.get('/catalog/courses', { params })
  if (includeUnlisted) return load()
  return cached(JSON.stringify(params), load)
}

/**
 * 首页聚合数据：一次请求拿到已上架课程与一级分类，避免逐页扫描目录。
 * @returns {Promise<{items: Array, subjects: string[]}>}
 */
export async function fetchHomeCatalog() {
  const data = await cached('home', () => http.get('/catalog/home'))
  return { items: data?.items || [], subjects: data?.subjects || [] }
}

/**
 * 按课程 id 直查课程卡片（含未上架的联调 / 已购课程）。
 * 不存在时返回 null，让详情页和调用方展示空状态。
 * @param {string} courseId
 * @returns {Promise<Object|null>}
 */
export async function fetchCourse(courseId) {
  if (!courseId) return null
  const id = String(courseId).trim()
  if (!id) return null
  return cached(`course:${id}`, async () => {
    try {
      return await http.get(`/catalog/courses/${encodeURIComponent(id)}`)
    } catch (error) {
      if (error?.code === 70006) return null
      throw error
    }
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
