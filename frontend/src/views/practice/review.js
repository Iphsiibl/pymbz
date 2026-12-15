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

/** 试卷详情 → Markdown（练习 / 考试历史回顾导出用），与 PaperReview 的展示字段一一对应。 */
export function paperToMarkdown(paper, record) {
  if (!paper) return ''
  const typeLabel = paper.sessionType === 'chapter_exam' ? '章节考试' : '自主练习'
  const title = paper.courseTitle || record?.courseTitle || '未命名课程'
  const lines = [`# ${title} · ${typeLabel}回顾`, '', `- 提交时间：${submittedTime(paper.submittedAt)}`]
  lines.push(`- 得分：${paper.totalScore ?? '—'} / ${paper.fullScore ?? '—'} 分`)
  lines.push(`- 答对：${paper.correctCount ?? '—'} / ${paper.questionCount ?? '—'} 题`)

  ;(paper.questions || []).forEach((question, index) => {
    const mine = answerText(question, question.myAnswer)
    const reference = answerText(question, question.referenceAnswer)
    const verdict =
      question.isCorrect == null ? (mine ? '待批改' : '未作答') : question.isCorrect ? '正确' : '错误'
    const score = question.score != null && question.isCorrect != null ? `，${question.score} 分` : ''
    lines.push('', '---', '', `## 第 ${index + 1} 题 · ${typeNames[question.type] || question.type}（${verdict}${score}）`, '')
    if (question.scenario) {
      lines.push(`> 场景：${question.scenario}`, '')
    }
    lines.push(`**题干：** ${question.stem}`)
    if (question.code) {
      lines.push('', '```', question.code, '```')
    }
    if (question.options?.length) {
      lines.push('')
      question.options.forEach((option) => lines.push(`- **${option.label}.** ${option.text}`))
    }
    lines.push('', `**我的作答：** ${mine || '未作答'}`)
    if (reference) lines.push(`**参考答案：** ${reference}`)
    if (question.feedback && question.feedback !== question.explanation) {
      lines.push(`**批改反馈：** ${question.feedback}`)
    }
    if (question.explanation) lines.push(`**解析：** ${question.explanation}`)
  })
  return `${lines.join('\n')}\n`
}

/** 试题 Markdown：只导出题面，不包含作答、参考答案、得分或批改反馈。 */
export function questionsToMarkdown(paper, record) {
  if (!paper) return ''
  const typeLabel = paper.sessionType === 'chapter_exam' ? '章节考试试题' : '自主练习试题'
  const title = paper.courseTitle || record?.courseTitle || '未命名课程'
  const questions = paper.questions || []
  const lines = [`# ${title} · ${typeLabel}`, '', `- 题目数量：${questions.length} 题`]

  questions.forEach((question, index) => {
    lines.push('', '---', '', `## 第 ${index + 1} 题 · ${typeNames[question.type] || question.type}`, '')
    if (question.scenario) lines.push(`> 场景：${question.scenario}`, '')
    lines.push(`**题干：** ${question.stem || ''}`)
    if (question.code) lines.push('', '```', question.code, '```')
    if (question.options?.length) {
      lines.push('')
      question.options.forEach((option) => lines.push(`- **${option.label}.** ${option.text}`))
    }
  })
  return `${lines.join('\n')}\n`
}

export function downloadText(filename, text) {
  const blob = new Blob([text], { type: 'text/markdown;charset=utf-8' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = filename
  link.click()
  URL.revokeObjectURL(url)
}

/** 把当前试卷导出为 Markdown 文件（文件名：类型回顾-课程-日期.md）。 */
export function exportPaperMarkdown(paper, record) {
  if (!paper) return
  const typeLabel = paper.sessionType === 'chapter_exam' ? '考试' : '练习'
  const date = (paper.submittedAt || '').slice(0, 10)
  const safeName = (paper.courseTitle || record?.courseTitle || '试卷').replace(/[\\/:*?"<>|]/g, '_')
  downloadText(`${typeLabel}回顾-${safeName}-${date}.md`, paperToMarkdown(paper, record))
}

/** 导出仅含题面的 Markdown 文件，不带作答、答案、评分或解析。 */
export function exportQuestionsMarkdown(paper, record) {
  if (!paper) return
  const typeLabel = paper.sessionType === 'chapter_exam' ? '考试试题' : '练习试题'
  const date = (paper.submittedAt || '').slice(0, 10)
  const safeName = (paper.courseTitle || record?.courseTitle || '试卷').replace(/[\\/:*?"<>|]/g, '_')
  downloadText(`${typeLabel}-${safeName}-${date}.md`, questionsToMarkdown(paper, record))
}
