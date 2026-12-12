/**
 * 自主练习 / 章节考试接口 —— 负责人：组员 1（本次由组长按上游结构重做两页时接真实接口）
 *
 * 契约见 docs/契约/API契约.md §2.6 ~ §2.11。注意决策 D-03：路径是 generate / grade，
 * 不是规划文档里的 start / submit。
 *
 * 两处**后端尚未实现**的契约接口，用平台上下文（组长维护）的只读接口顶上，
 * 字段已经归一到页面要用的形状：
 * - §2.6 `GET /practice/available-videos` → `GET /catalog/courses/{id}/knowledge-points`
 * - §2.10 `GET /practice/history`         → `GET /me/practice-records`
 *
 * 登录令牌由 `src/api/http.js` 的请求拦截器统一带上（决策 D-19），这里不再自己拼 header。
 */
import http from './http'

import { fetchKnowledgePoints } from './catalog'
import { fetchPracticeRecords } from './me'

/** 出题 / 判分要走真实 LLM，比默认 30 秒长，单独放宽超时。 */
const GENERATE_TIMEOUT = 180000
const EXAM_TIMEOUT = 300000

/**
 * 可选视频（知识点）列表。
 *
 * 契约里的 `available-videos` 后端还没实现；这里用平台的只读知识点接口：
 * 同样只给 videoId / 标题 / 时长 / 摘要，**不返回课件正文**（决策 D-18）。
 *
 * @param {string} studentId
 * @param {string} courseId
 * @returns {Promise<{courseId: string, courseTitle: string, lessonNum: number, total: number, items: Array}>}
 */
export async function fetchAvailableVideos(studentId, courseId) {
  return fetchKnowledgePoints(courseId)
}

/**
 * 发起自主练习（D-18：后端按 videoId 自己读 video.content_md）。
 * @param {{studentId: string, courseId?: string, courseTitle?: string, videos: Array}} payload
 */
export async function generatePractice(payload) {
  return http.post('/practice/generate', payload, { timeout: GENERATE_TIMEOUT })
}

/**
 * 提交作答并判分；判分响应才返回参考答案与解析（防作弊）。
 * @param {{practiceId: string, answers: Array}} payload
 */
export async function gradePractice(payload) {
  return http.post('/practice/grade', payload, { timeout: GENERATE_TIMEOUT })
}

/**
 * 发起章节考试（固定 20 不定项 + 5 论述 + 1 代码 + 1 场景）。
 * @param {{studentId: string, courseId?: string, courseTitle?: string, chapterId?: string, videos: Array}} payload
 */
export async function startChapterExam(payload) {
  return http.post('/practice/chapter-exam', payload, { timeout: EXAM_TIMEOUT })
}

/**
 * 练习 / 考试记录（只列已提交的）。
 * @param {string} studentId
 * @param {'practice' | 'chapter_exam'} [sessionType]
 * @returns {Promise<{sessions: Array}>}
 */
export async function fetchHistory(studentId, sessionType) {
  const data = await fetchPracticeRecords({ studentId, sessionType })
  return { sessions: data?.sessions || [] }
}

/**
 * 练习回顾（未提交不返回参考答案与解析）。
 * @param {string} practiceId
 */
export async function fetchPracticeDetail(practiceId) {
  return http.get(`/practice/${practiceId}`)
}
