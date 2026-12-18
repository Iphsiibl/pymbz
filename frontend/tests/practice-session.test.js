import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  DRAFT_SAVED_MESSAGE,
  initialAnswers,
  isDraftRecord,
  retryConfirmMessage,
  retryLabel,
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
  assert.equal(isDraftRecord({ status: 'in_progress' }), true)
  assert.equal(isDraftRecord({ status: 'submitted' }), false)
  assert.equal(isDraftRecord(null), false)
  assert.equal(retryLabel('practice'), '再次练习')
  assert.equal(retryLabel('chapter_exam'), '再次考试')
  assert.ok(retryConfirmMessage('practice').startsWith('再次练习将复用本次试卷'))
  assert.ok(retryConfirmMessage('chapter_exam').includes('原成绩仍保留在学情分析中'))
  assert.equal(DRAFT_SAVED_MESSAGE, '已暂存，可在练习记录中继续答题')
})
