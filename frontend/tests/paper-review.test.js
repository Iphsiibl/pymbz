import assert from 'node:assert/strict'
import { test } from 'node:test'
import { answerText, isSubmittedPaper, submittedTime } from '../src/views/practice/review.js'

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
