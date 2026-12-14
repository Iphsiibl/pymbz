export const typeNames = {
  indefinite: '不定项选择题',
  essay: '论述题',
  code: '代码填空题',
  scenario: '场景分析题',
}

export function submittedTime(value) {
  return value ? value.replace('T', ' ').slice(0, 16) : '—'
}

export function isSubmittedPaper(paper, record) {
  return (
    paper?.status === 'submitted' &&
    paper.practiceId === record.practiceId &&
    paper.sessionType === record.sessionType
  )
}

// 实际作答为数组或字符串，参考答案用 answer / points，学情演示数据还会用 text。
export function answerText(question, value) {
  const answer = value?.answer ?? value?.points ?? value?.text ?? value
  if (!Array.isArray(answer)) return typeof answer === 'string' ? answer.trim() : ''
  if (question.type === 'indefinite') {
    return answer.map((index) => question.options?.[index]?.label ?? String(index)).join('、')
  }
  if (question.type === 'code') {
    const parts = answer.map((part) => String(part ?? ''))
    if (!parts.some((part) => part.trim())) return ''
    return parts.map((part, i) => `第 ${i + 1} 空　${part.trim() ? part : '未填写'}`).join('\n')
  }
  return answer.join('\n')
}
