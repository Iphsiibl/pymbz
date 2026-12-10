/**
 * 学情分析接口 —— 负责人：组员 4
 *
 * 现在是 mock（契约见 docs/契约/API契约.md §2.5）。
 * Day 6 起换成：return http.get(`/analytics/student/${studentId}`)
 */
import http from './http'

const USE_MOCK = true

const MOCK_ANALYTICS = {
  studentId: 'stu_1001',
  profile: {
    purchasedCourseCount: 1,
    completedVideoCount: 3,
    totalVideoCount: 3,
    overallAccuracy: 0.72,
    subjectiveAvgScore: 3.4,
    lastActiveAt: '2026-12-09T10:00:00+08:00',
  },
  trend: [
    { chapterId: 'chap_001', chapterTitle: '第 1 章 机器学习基础', date: '2026-12-08', accuracy: 0.6 },
    { chapterId: 'chap_001', chapterTitle: '第 1 章 机器学习基础', date: '2026-12-09', accuracy: 0.75 },
  ],
  weakPoints: [
    {
      chapterId: 'chap_001',
      chapterTitle: '第 1 章 机器学习基础',
      accuracy: 0.55,
      advice: '章节「第 1 章 机器学习基础」正确率 55%，建议回看对应视频并加强练习',
    },
  ],
}

export async function fetchStudentAnalytics(studentId) {
  if (!USE_MOCK) return http.get(`/analytics/student/${studentId}`)
  return { ...MOCK_ANALYTICS, studentId }
}
