import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  BLANK_EXAM_MESSAGE,
  DRAFT_SAVED_MESSAGE,
  detailGenerationStatus,
  generationLeaveCopy,
  generationWaitHint,
  hasAnswer,
  initialAnswers,
  isDraftRecord,
  recordState,
  retryConfirmMessage,
  retryDialogTitle,
  retryLabel,
  submissionCheck,
  submitDialogCopy,
} from '../src/utils/practiceSession.js'

test('继续草稿时恢复 myAnswer，数组做拷贝且跳过空作答', () => {
  const questions = [
    { questionId: 'q1', type: 'indefinite', myAnswer: [0, 2] },
    { questionId: 'q2', type: 'essay', myAnswer: '我的回答' },
    { questionId: 'q3', type: 'code', myAnswer: ['len(a)'] },
    { questionId: 'q4', type: 'scenario', myAnswer: null },
    { questionId: 'q5', type: 'essay' },
  ]
  const answers = initialAnswers(questions)
  assert.deepEqual(answers, {
    q1: [0, 2],
    q2: '我的回答',
    q3: ['len(a)'],
  })
  answers.q1.push(3)
  assert.deepEqual(questions[0].myAnswer, [0, 2])
  assert.deepEqual(initialAnswers(null), {})
})

test('草稿记录识别与再次练习/考试文案', () => {
  assert.equal(
    isDraftRecord({ status: 'in_progress', sessionType: 'practice', draftSavedAt: '2026-12-18T10:00:00+08:00' }),
    true,
  )
  assert.equal(isDraftRecord({ status: 'in_progress', sessionType: 'practice' }), false)
  assert.equal(isDraftRecord({ status: 'in_progress', sessionType: 'chapter_exam', draftSavedAt: '2026-12-18T10:00:00+08:00' }), false)
  assert.equal(isDraftRecord({ status: 'submitted' }), false)
  assert.equal(isDraftRecord(null), false)
  assert.equal(retryLabel('practice'), '再次练习')
  assert.equal(retryLabel('chapter_exam'), '再次考试')
  assert.ok(retryConfirmMessage('practice').startsWith('再次练习将复用本次试卷'))
  assert.ok(retryConfirmMessage('chapter_exam').includes('原成绩仍保留在学情分析中'))
  assert.equal(DRAFT_SAVED_MESSAGE, '已暂存，可在练习记录中继续答题')
  assert.equal(retryDialogTitle('practice'), '再次练习？')
  assert.equal(retryDialogTitle('chapter_exam'), '再次考试？')
})

test('后台出题状态识别：generating / failed / ready / draft / submitted', () => {
  assert.equal(detailGenerationStatus({ generationStatus: 'generating' }), 'generating')
  assert.equal(detailGenerationStatus({ generationStatus: 'failed' }), 'failed')
  assert.equal(detailGenerationStatus({ generationStatus: 'ready' }), 'ready')
  assert.equal(detailGenerationStatus({}), 'ready')
  assert.equal(detailGenerationStatus(null), 'ready')

  assert.equal(recordState({ status: 'in_progress', generationStatus: 'generating' }), 'generating')
  assert.equal(recordState({ status: 'in_progress', generationStatus: 'failed' }), 'failed')
  assert.equal(recordState({ status: 'in_progress', generationStatus: 'ready', sessionType: 'practice' }), 'ready')
  assert.equal(recordState({ status: 'in_progress', generationStatus: 'ready', sessionType: 'chapter_exam' }), 'ready')
  assert.equal(
    recordState({ status: 'in_progress', generationStatus: 'ready', sessionType: 'practice', draftSavedAt: '2026-12-18T10:00:00+08:00' }),
    'draft',
  )
  assert.equal(recordState({ status: 'submitted', generationStatus: 'ready' }), 'submitted')
  assert.equal(recordState(null), 'submitted')
})

test('出题等待提示与离开确认文案按练习/考试区分', () => {
  assert.equal(
    generationWaitHint('practice'),
    '现在关闭或刷新页面不会中断出题，完成后会出现在练习记录中，可稍后继续作答。',
  )
  assert.ok(generationWaitHint('chapter_exam').includes('考试记录'))
  const practice = generationLeaveCopy('practice')
  assert.equal(practice.title, '出题仍在后台继续')
  assert.equal(practice.eyebrow, '离开页面')
  assert.equal(practice.confirmText, '离开页面')
  assert.equal(practice.cancelText, '继续等待')
  assert.ok(practice.message.includes('练习记录'))
  assert.ok(generationLeaveCopy('chapter_exam').message.includes('考试记录'))
})

test('hasAnswer 识别各类题型的有效作答与空白作答', () => {
  assert.equal(hasAnswer(undefined), false)
  assert.equal(hasAnswer(null), false)
  assert.equal(hasAnswer(''), false)
  assert.equal(hasAnswer('   '), false)
  assert.equal(hasAnswer([]), false)
  assert.equal(hasAnswer(['', '  ']), false)
  assert.equal(hasAnswer(['', '42']), true)
  assert.equal(hasAnswer([0]), true)
  assert.equal(hasAnswer('作答内容'), true)
  assert.equal(hasAnswer(['len(a)']), true)
})

test('章节考试交白卷被拦截，部分作答仍需二次确认', () => {
  const questions = [
    { questionId: 'q1', type: 'indefinite' },
    { questionId: 'q2', type: 'essay' },
    { questionId: 'q3', type: 'code' },
  ]
  const blank = submissionCheck({
    sessionType: 'chapter_exam',
    questions,
    answers: {},
  })
  assert.equal(blank.allowed, false)
  assert.equal(blank.reason, 'blank_exam')
  assert.equal(blank.needConfirm, false)
  assert.equal(blank.message, BLANK_EXAM_MESSAGE)
  assert.equal(blank.answered, 0)
  assert.equal(blank.unanswered, 3)
  assert.deepEqual(
    blank.unansweredQuestions.map((item) => item.questionId),
    ['q1', 'q2', 'q3'],
  )

  const whitespaceOnly = submissionCheck({
    sessionType: 'chapter_exam',
    questions,
    answers: { q1: [], q2: '   ', q3: [''] },
  })
  assert.equal(whitespaceOnly.allowed, false)
  assert.equal(whitespaceOnly.reason, 'blank_exam')

  const partial = submissionCheck({
    sessionType: 'chapter_exam',
    questions,
    answers: { q1: [0], q2: '', q3: [] },
  })
  assert.equal(partial.allowed, true)
  assert.equal(partial.needConfirm, true)
  assert.equal(partial.answered, 1)
  assert.equal(partial.unanswered, 2)
  assert.deepEqual(
    partial.unansweredQuestions.map((item) => item.questionId),
    ['q2', 'q3'],
  )

  const complete = submissionCheck({
    sessionType: 'chapter_exam',
    questions,
    answers: { q1: [0], q2: '答案', q3: ['code'] },
  })
  assert.equal(complete.allowed, true)
  assert.equal(complete.needConfirm, false)
  assert.equal(complete.unanswered, 0)
})

test('自主练习允许空卷提交，但仍走二次确认', () => {
  const result = submissionCheck({
    sessionType: 'practice',
    questions: [{ questionId: 'q1' }, { questionId: 'q2' }],
    answers: {},
  })
  assert.equal(result.allowed, true)
  assert.equal(result.needConfirm, true)
  assert.equal(result.reason, '')
  assert.equal(result.answered, 0)
  assert.equal(result.unanswered, 2)

  const complete = submissionCheck({
    sessionType: 'practice',
    questions: [{ questionId: 'q1' }],
    answers: { q1: '答完' },
  })
  assert.equal(complete.allowed, true)
  assert.equal(complete.needConfirm, false)

  // 空题目列表不触发交白卷提示
  const empty = submissionCheck({ sessionType: 'chapter_exam', questions: [], answers: {} })
  assert.equal(empty.allowed, true)
  assert.equal(empty.needConfirm, false)
})

test('提交确认弹窗文案按练习 / 考试区分', () => {
  assert.deepEqual(submitDialogCopy('practice'), {
    title: '确认提交练习？',
    confirmText: '仍然提交',
    cancelText: '继续检查',
  })
  assert.deepEqual(submitDialogCopy('chapter_exam'), {
    title: '确认交卷？',
    confirmText: '确认交卷',
    cancelText: '继续检查',
  })
})
