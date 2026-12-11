/**
 * 课程目录接口（组长维护，对应 docs/契约/API契约.md §2.12 / §2.13）。
 *
 * 后端只读本地 course / chapter / video 三张表，支持一级 / 二级分类、关键词与分页。
 * http.js 已统一解包 {code, message, data}，这里拿到的就是 data 本身。
 */
import http from './http'

/**
 * @param {{level1?: string, level2?: string, keyword?: string, page?: number, pageSize?: number}} params
 * @returns {Promise<{items: Array, total: number, page: number, pageSize: number, totalPages: number}>}
 */
export async function fetchCourses(params = {}) {
  const { level1, level2, keyword, page = 1, pageSize = 8 } = params
  return http.get('/catalog/courses', {
    params: { level1, level2, keyword, page, pageSize },
  })
}

/**
 * 分类导航：一级分类 + 各自的二级分类。
 * @returns {Promise<Array<{level1: string, children: string[]}>>}
 */
export async function fetchCategories() {
  const data = await http.get('/catalog/categories')
  return data?.categories || []
}
