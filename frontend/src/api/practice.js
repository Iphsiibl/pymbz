/**
 * 自主练习 / 章节考试接口 —— 负责人：组员 1
 *
 * 现在是 mock（契约见 docs/契约/API契约.md §2.6 ~ §2.11）。
 * Day 6 起逐个把 USE_MOCK 分支换成真实调用，函数签名与返回结构不要改。
 *
 * 注意决策 D-03：路径是 generate / grade，不是规划文档里的 start / submit。
 */
import http from './http'

const USE_MOCK = true

const MOCK_VIDEOS = {
  courses: [{ courseId: 'course_001', title: '机器学习入门' }],
  // 注意：不返回 contentMd（决策 D-18）。课件内容由后端出题时从 video.content_md 读。
  videos: [
    {
      videoId: 'vid_01',
      title: '1.1 机器学习概述与监督学习',
      durationSeconds: 1500,
      summary: '监督学习与无监督学习的区别；训练集/验证集/测试集的划分原则。',
      completedAt: '2026-12-08T20:00:00+08:00',
    },
    {
      videoId: 'vid_02',
      title: '1.2 过拟合与正则化',
      durationSeconds: 1800,
      summary: '过拟合与欠拟合的判别；L1/L2 正则化、交叉验证与早停的作用。',
      completedAt: '2026-12-08T20:30:00+08:00',
    },
  ],
}

const MOCK_QUESTIONS = [
  {
    questionId: 'q1',
    type: 'indefinite',
    videoId: 'vid_01',
    stem: '下列哪些属于监督学习？',
    options: [
      { label: 'A', text: '分类' },
      { label: 'B', text: '聚类' },
      { label: 'C', text: '回归' },
      { label: 'D', text: '降维' },
    ],
  },
  {
    questionId: 'q2',
    type: 'essay',
    videoId: 'vid_01',
    stem: '简述过拟合的成因与缓解手段',
  },
  {
    questionId: 'q3',
    type: 'code',
    videoId: 'vid_02',
    stem: '补全下列代码',
    code: 'n = ___(1)___\nfor i in range(n):\n    print(i)',
    blanks: 1,
  },
  {
    questionId: 'q4',
    type: 'scenario',
    videoId: 'vid_02',
    scenario: '你是某电商平台的数据分析师，模型在训练集上准确率 99%、测试集 62%。',
    stem: '请给出你的判断与处理思路',
  },
]

export async function fetchAvailableVideos(studentId, courseId) {
  if (!USE_MOCK) return http.get('/practice/available-videos', { params: { studentId, courseId } })
  return MOCK_VIDEOS
}

export async function generatePractice(payload) {
  if (!USE_MOCK) return http.post('/practice/generate', payload)
  return { practiceId: 'pr_demo', sessionType: 'practice', questions: MOCK_QUESTIONS, warnings: [] }
}

export async function gradePractice(payload) {
  if (!USE_MOCK) return http.post('/practice/grade', payload)
  return {
    practiceId: payload.practiceId,
    totalScore: 8.5,
    fullScore: 10,
    correctCount: 2,
    questionCount: MOCK_QUESTIONS.length,
    results: MOCK_QUESTIONS.map((q) => ({
      questionId: q.questionId,
      isCorrect: q.questionId === 'q1',
      score: q.questionId === 'q1' ? 1 : 0,
      feedback: q.questionId === 'q1' ? '正确' : '要点不全',
      referenceAnswer: { answer: [0, 2] },
      explanation: '（mock 解析）',
    })),
  }
}

export async function startChapterExam(payload) {
  if (!USE_MOCK) return http.post('/practice/chapter-exam', payload)
  return { practiceId: 'pr_exam_demo', sessionType: 'chapter_exam', questions: MOCK_QUESTIONS, warnings: [] }
}

export async function fetchHistory(studentId, sessionType) {
  if (!USE_MOCK) return http.get('/practice/history', { params: { studentId, sessionType } })
  return {
    sessions: [
      {
        practiceId: 'pr_demo',
        sessionType: sessionType || 'practice',
        courseTitle: '机器学习入门',
        startedAt: '2026-11-28T10:00:00+08:00',
        submittedAt: '2026-11-28T10:20:00+08:00',
        status: 'submitted',
        totalScore: 8.5,
        fullScore: 10,
        correctCount: 2,
        questionCount: 4,
      },
    ],
  }
}

export async function fetchPracticeDetail(practiceId) {
  if (!USE_MOCK) return http.get(`/practice/${practiceId}`)
  return {
    practiceId,
    sessionType: 'practice',
    courseTitle: '机器学习入门',
    status: 'submitted',
    startedAt: '2026-11-28T10:00:00+08:00',
    submittedAt: '2026-11-28T10:20:00+08:00',
    totalScore: 8.5,
    fullScore: 10,
    correctCount: 2,
    questionCount: MOCK_QUESTIONS.length,
    questions: MOCK_QUESTIONS.map((q) => ({
      ...q,
      myAnswer: null,
      isCorrect: q.questionId === 'q1',
      score: q.questionId === 'q1' ? 1 : 0,
      feedback: q.questionId === 'q1' ? '正确' : '要点不全',
      referenceAnswer: { answer: [0, 2] },
      explanation: '（mock 解析）',
    })),
  }
}
