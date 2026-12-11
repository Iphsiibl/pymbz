/**
 * 「我的课程 / 个人中心」接口（组长维护，对应 docs/契约/API契约.md §2.15）。
 *
 * 后端只读本地 course / chapter / video / student_video_progress / practice_* 表，
 * **不调用任何上游课程系统接口**。
 *
 * 这两个接口需要登录态：请求头带 `Authorization: Bearer <token>`
 * （token 由 POST /auth/login 签发，存在 localStorage 的 `mbz_token`）。
 */
import http from './http'

const TOKEN_KEY = 'mbz_token'

function authHeaders() {
  const token = localStorage.getItem(TOKEN_KEY) || ''
  return token ? { Authorization: `Bearer ${token}` } : {}
}

/**
 * 我的课程：当前账号有学习记录的课程。
 * @param {{keyword?: string, page?: number, pageSize?: number}} params
 * @returns {Promise<{items: Array, total: number, page: number, pageSize: number, totalPages: number}>}
 */
export async function fetchMyCourses(params = {}) {
  const { keyword, page = 1, pageSize = 8 } = params
  return http.get('/me/courses', {
    params: { keyword, page, pageSize },
    headers: authHeaders(),
  })
}

/**
 * 个人中心：账号信息 + 本地学习事实。
 * 手机号 / 班级 / 学校学号 / VIP 等本地没有数据源时为 null，前端显示「未绑定 / 未填写」。
 * @returns {Promise<Object>}
 */
export async function fetchMyProfile() {
  return http.get('/me/profile', { headers: authHeaders() })
}

/**
 * 学情摘要：**复用组员 4 的学情接口**（GET /analytics/student/{studentId}），
 * 这里只是再包一层 Authorization，不改学情上下文任何代码。
 * @param {string} studentId
 * @returns {Promise<Object>}
 */
export async function fetchStudentAnalytics(studentId) {
  return http.get(`/analytics/student/${studentId}`)
}
