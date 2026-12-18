/** 练习 / 考试草稿与复用旧卷的纯函数（便于单测）。 */

export const DRAFT_SAVED_MESSAGE = '已暂存，可在练习记录中继续答题'

export function isDraftRecord(record) {
  return record?.status === 'in_progress'
}

/** 从 GET /practice/{id} 的题目中恢复草稿作答（数组深拷贝，避免直接改原对象）。 */
export function initialAnswers(questions) {
  const answers = {}
  for (const question of questions || []) {
    const value = question?.myAnswer
    if (!question?.questionId || value === undefined || value === null) continue
    answers[question.questionId] = Array.isArray(value) ? [...value] : value
  }
  return answers
}

export function retryLabel(sessionType) {
  return sessionType === 'chapter_exam' ? '再次考试' : '再次练习'
}

export function retryConfirmMessage(sessionType) {
  return `${retryLabel(sessionType)}将复用本次试卷并清空当前答题页内容；原成绩仍保留在学情分析中。确认继续？`
}
