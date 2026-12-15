/**
 * 「我的课程 / 个人中心 / 购课」接口（组长维护，对应 docs/契约/API契约.md §2.15/§2.16/§2.18）。
 *
 * 后端只读本地 course / chapter / video / student_video_progress / practice_* 表，
 * 购课读写 `student_course_purchase` 表（决策 D-20：联调阶段自助购课），
 * **不调用任何上游课程系统接口**。
 *
 * 这些接口需要登录态：请求头带 `Authorization: Bearer <token>`
 * （token 由 POST /auth/login 签发，存在 localStorage 的 `mbz_token`；
 * http.js 拦截器会统一带上，这里的 authHeaders 只是显式兜底）。
 */
import http from './http'

const TOKEN_KEY = 'mbz_token'

function authHeaders() {
  const token = localStorage.getItem(TOKEN_KEY) || ''
  return token ? { Authorization: `Bearer ${token}` } : {}
}

/**
 * 我的课程：当前账号**已购**的课程（决策 D-20；进度按学习记录算）。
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
 * 某门课的购课状态（课程详情页「购课」按钮的初始状态）。
 * 从未购过时后端返回 `purchased: false`（200，不会 404）。
 * @param {string} courseId
 * @returns {Promise<{courseId: string, status: string|null, purchased: boolean, purchasedAt: string|null, cancelledAt: string|null}>}
 */
export async function fetchPurchaseStatus(courseId) {
  return http.get(`/me/courses/${encodeURIComponent(courseId)}/purchase`, {
    headers: authHeaders(),
  })
}

/**
 * 购课（决策 D-20：联调阶段自助购课，点一下就算买，无支付 / 订单流程）。
 * 幂等：重复购课返回现有记录；退过课的把原记录翻回有效。
 * @param {string} courseId
 * @returns {Promise<{courseId: string, status: string, purchased: boolean, purchasedAt: string, cancelledAt: string|null}>}
 */
export async function purchaseCourse(courseId) {
  return http.post(`/me/courses/${encodeURIComponent(courseId)}/purchase`, {}, {
    headers: authHeaders(),
  })
}

/**
 * 退课（软删除：只动购课表，不动学习进度与练习 / 考试记录）。
 * @param {string} courseId
 * @returns {Promise<{courseId: string, status: string, purchased: boolean, purchasedAt: string, cancelledAt: string}>}
 */
export async function cancelPurchase(courseId) {
  return http.delete(`/me/courses/${encodeURIComponent(courseId)}/purchase`, {
    headers: authHeaders(),
  })
}

/**
 * 某门课的视频目录 + 我的观看进度（契约 §2.22，2026-12-14 假视频占位联调）。
 * 仅有效购课学员；未购 / 退课 / 课程不存在 → 404 + 70007。
 * @param {string} courseId
 * @returns {Promise<{courseId: string, courseTitle: string, chapters: Array}>}
 */
export async function fetchCourseVideos(courseId) {
  return http.get(`/me/courses/${encodeURIComponent(courseId)}/videos`, {
    headers: authHeaders(),
  })
}

/**
 * 上报一次观看进度（契约 §2.23）。positionSeconds 达到视频时长或
 * completed=true 时落 completed_at，学情分析 / 章节考试随之联动。
 * @param {string} videoId
 * @param {{positionSeconds: number, watchedDeltaSeconds?: number, completed?: boolean}} payload
 * @returns {Promise<{videoId: string, positionSeconds: number|null, totalWatchSeconds: number, lastWatchedAt: string|null, completedAt: string|null, completed: boolean}>}
 */
export async function reportVideoProgress(videoId, payload) {
  return http.post(`/me/videos/${encodeURIComponent(videoId)}/progress`, payload, {
    headers: authHeaders(),
  })
}

/**
 * 读取一节小节的笔记（契约 §2.26，决策 D-24）。登录即可，不查购课 / VIP。
 * 从未写过 → `contentMd` 为 null（前端渲染空编辑器）。
 * @param {string} videoId
 * @returns {Promise<{videoId: string, chapterId: string|null, contentMd: string|null, updatedAt: string|null}>}
 */
export async function fetchLessonNote(videoId) {
  return http.get(`/me/videos/${encodeURIComponent(videoId)}/note`, {
    headers: authHeaders(),
  })
}

/**
 * 保存一节小节的笔记（契约 §2.27，决策 D-24）。**每一小节一条**（upsert）；
 * `contentMd` 为 Markdown 源文本（Tiptap 双向转换），空串表示清空。
 * @param {string} videoId
 * @param {string} contentMd
 * @returns {Promise<{videoId: string, chapterId: string|null, contentMd: string|null, updatedAt: string|null}>}
 */
export async function saveLessonNote(videoId, contentMd) {
  return http.put(
    `/me/videos/${encodeURIComponent(videoId)}/note`,
    { contentMd },
    { headers: authHeaders() },
  )
}

/**
 * 我的全部笔记（契约 §2.28，个人中心「我的笔记」，决策 D-24）。
 * 登录即可——VIP 到期或退课后仍可查看与导出；按更新时间倒序。
 * @returns {Promise<{items: Array<{videoId: string, videoTitle: string, chapterId: string, chapterTitle: string, courseId: string, courseTitle: string, contentMd: string, updatedAt: string|null}>, total: number}>}
 */
export async function fetchMyNotes() {
  return http.get('/me/notes', { headers: authHeaders() })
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
 * 练习 / 考试记录（只列已提交的会话）。
 *
 * 后端优先按登录令牌取学员 id；没有令牌时用 studentId 兜底（v1.0 学员端无强鉴权）。
 * @param {{studentId?: string, sessionType?: 'practice' | 'chapter_exam'}} params
 * @returns {Promise<{sessions: Array}>}
 */
export async function fetchPracticeRecords(params = {}) {
  const { studentId, sessionType } = params
  return http.get('/me/practice-records', {
    params: { studentId, sessionType },
    headers: authHeaders(),
  })
}

/**
 * 学情摘要：**复用组员 4 的学情接口**（GET /analytics/student/{studentId}），
 * 这里只是再包一层 Authorization，不改学情上下文任何代码。
 *
 * 决策 D-19：学情接口是**受保护接口**，学员 id 必须与令牌一致，
 * 否则后端返回 403。
 * @param {string} studentId
 * @returns {Promise<Object>}
 */
export async function fetchStudentAnalytics(studentId) {
  return http.get(`/analytics/student/${studentId}`, { headers: authHeaders() })
}
