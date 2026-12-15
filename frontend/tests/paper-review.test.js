import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  answerText,
  isSubmittedPaper,
  paperToMarkdown,
  questionsToMarkdown,
  submittedTime,
} from '../src/views/practice/review.js'

test('仅允许回顾与选中记录编号、类型一致的已提交试卷', () => {
  for (const sessionType of ['practice', 'chapter_exam']) {
    const record = { practiceId: 'pr_01', sessionType }
    const paper = { ...record, status: 'submitted' }
    assert.ok(isSubmittedPaper(paper, record))
    assert.equal(isSubmittedPaper({ ...paper, status: 'in_progress' }, record), false)
    assert.equal(isSubmittedPaper({ ...paper, practiceId: 'pr_02' }, record), false)
    assert.equal(isSubmittedPaper({ ...paper, sessionType: 'other' }, record), false)
    assert.equal(isSubmittedPaper(null, record), false)
  }
})

test('选择题按题目本身的选项标签展示我的作答与参考答案', () => {
  const q = { type: 'indefinite', options: [{ label: 'A' }, { label: 'B' }, { label: 'C' }] }
  assert.equal(answerText(q, [0, 2]), 'A、C')
  assert.equal(answerText(q, { answer: [1] }), 'B')
  assert.equal(answerText(q, []), '')
  assert.equal(answerText(q, null), '')
})

test('代码填空保留空位编号，主观题支持原文、参考要点和演示记录', () => {
  const code = { type: 'code' }
  assert.equal(answerText(code, ['', 'len(a)']), '第 1 空　未填写\n第 2 空　len(a)')
  assert.equal(answerText(code, { answer: ['sum(a)'] }), '第 1 空　sum(a)')
  assert.equal(answerText(code, ['', '']), '')
  for (const type of ['essay', 'scenario']) {
    assert.equal(answerText({ type }, '第一段\n第二段'), '第一段\n第二段')
    assert.equal(answerText({ type }, { points: ['定义', '举例'] }), '定义\n举例')
    assert.equal(answerText({ type }, { text: '演示作答' }), '演示作答')
    assert.equal(answerText({ type }, {}), '')
  }
})

test('提交时间沿用接口返回的北京时间，缺少时间时不伪造日期', () => {
  assert.equal(submittedTime('2026-12-12T05:15:00+08:00'), '2026-12-12 05:15')
  assert.equal(submittedTime(null), '—')
})

test('试卷导出为包含成绩摘要与逐题作答解析的 Markdown', () => {
  const paper = {
    practiceId: 'pr_01',
    sessionType: 'chapter_exam',
    courseTitle: '机器学习入门',
    status: 'submitted',
    submittedAt: '2026-12-12T05:15:00+08:00',
    totalScore: 22.5,
    fullScore: 27,
    correctCount: 1,
    questionCount: 2,
    questions: [
      {
        questionId: 'q1',
        type: 'indefinite',
        stem: '下列哪些属于监督学习？',
        options: [
          { label: 'A', text: '回归' },
          { label: 'B', text: '聚类' },
        ],
        myAnswer: [0],
        referenceAnswer: { answer: [0] },
        isCorrect: true,
        score: 1.5,
        feedback: '回答正确',
        explanation: '回归有标签，聚类无标签。',
      },
      {
        questionId: 'q2',
        type: 'essay',
        stem: '谈谈你对正则化的理解',
        myAnswer: 'L2 通过惩罚大权重抑制过拟合',
        isCorrect: null,
      },
    ],
  }
  const record = { practiceId: 'pr_01', sessionType: 'chapter_exam', courseTitle: '机器学习入门' }
  const md = paperToMarkdown(paper, record)

  assert.ok(md.includes('# 机器学习入门 · 章节考试回顾'))
  assert.ok(md.includes('- 提交时间：2026-12-12 05:15'))
  assert.ok(md.includes('- 得分：22.5 / 27 分'))
  assert.ok(md.includes('- 答对：1 / 2 题'))
  assert.ok(md.includes('## 第 1 题 · 不定项选择题（正确，1.5 分）'))
  assert.ok(md.includes('- **A.** 回归'))
  assert.ok(md.includes('**我的作答：** A'))
  assert.ok(md.includes('**参考答案：** A'))
  assert.ok(md.includes('**解析：** 回归有标签，聚类无标签。'))
  assert.ok(md.includes('## 第 2 题 · 论述题（待批改）'))
  assert.ok(md.includes('**我的作答：** L2 通过惩罚大权重抑制过拟合'))
  assert.ok(!md.split('## 第 2 题')[1].includes('参考答案'))
})

test('场景与代码题导出保留场景引用和代码围栏，空缺字段不编造', () => {
  const paper = {
    sessionType: 'practice',
    courseTitle: '课程 A',
    status: 'submitted',
    submittedAt: null,
    totalScore: null,
    fullScore: null,
    correctCount: null,
    questionCount: 1,
    questions: [
      {
        questionId: 'q3',
        type: 'code',
        scenario: '先阅读这段代码再作答',
        stem: '补全函数使其返回 1',
        code: 'def f():\n    pass',
        myAnswer: ['return 1'],
        referenceAnswer: { answer: ['return 1'] },
        isCorrect: true,
        score: 5,
      },
    ],
  }
  const md = paperToMarkdown(paper, null)

  assert.ok(md.includes('# 课程 A · 自主练习回顾'))
  assert.ok(md.includes('- 提交时间：—'))
  assert.ok(md.includes('- 得分：— / — 分'))
  assert.ok(md.includes('> 场景：先阅读这段代码再作答'))
  assert.ok(md.includes('```'))
  assert.ok(md.includes('def f():'))
  assert.ok(md.includes('## 第 1 题 · 代码填空题（正确，5 分）'))
})

test('试题 Markdown 只导出题面，不泄露任何作答、答案、成绩或解析', () => {
  const paper = {
    sessionType: 'chapter_exam',
    courseTitle: '算法基础',
    submittedAt: '2026-12-15T10:00:00+08:00',
    totalScore: 90,
    questions: [
      {
        type: 'indefinite',
        stem: '哪些属于排序算法？',
        options: [
          { label: 'A', text: '快速排序' },
          { label: 'B', text: '二分查找' },
        ],
        myAnswer: [0],
        referenceAnswer: { answer: [0] },
        isCorrect: true,
        score: 5,
        feedback: '作答正确',
        explanation: '快速排序是排序算法。',
      },
      {
        type: 'code',
        scenario: '补充函数实现',
        stem: '补全返回语句',
        code: 'def answer():\n    pass',
        myAnswer: ['return 42'],
        referenceAnswer: { answer: ['return 42'] },
        explanation: '解析保密',
      },
    ],
  }
  const md = questionsToMarkdown(paper, null)
  assert.ok(md.includes('# 算法基础 · 章节考试试题'))
  assert.ok(md.includes('哪些属于排序算法？'))
  assert.ok(md.includes('- **A.** 快速排序'))
  assert.ok(md.includes('> 场景：补充函数实现'))
  assert.ok(md.includes('def answer():'))
  const forbiddenContent = [
    '我的作答',
    '参考答案',
    '快速排序是排序算法',
    '作答正确',
    '解析保密',
    'return 42',
    '90',
  ]
  for (const secret of forbiddenContent) {
    assert.ok(!md.includes(secret), `试题导出不应包含：${secret}`)
  }
})
