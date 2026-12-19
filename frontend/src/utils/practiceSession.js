/** 练习 / 考试草稿、复用旧卷与后台出题状态的纯函数（便于单测）。 */

export const DRAFT_SAVED_MESSAGE = '已暂存，可在练习记录中继续答题'
export const BLANK_EXAM_MESSAGE = '章节考试不允许交白卷，请至少作答一道题后再提交'

/** 详情 / 历史响应里的出题状态；旧接口没有该字段时按 ready 处理。 */
export function detailGenerationStatus(record) {
  return record?.generationStatus || 'ready'
}

/** 历史记录状态：generating / failed / draft / ready / submitted。 */
export function recordState(record) {
  if (!record) return 'submitted'
  const status = detailGenerationStatus(record)
  if (status === 'generating') return 'generating'
  if (status === 'failed') return 'failed'
  if (record.status === 'in_progress') {
    if (record.sessionType === 'practice' && record.draftSavedAt) return 'draft'
    return 'ready'
  }
  return 'submitted'
}

export function isDraftRecord(record) {
  return recordState(record) === 'draft'
}

/** 等待出题期间的页面提示（关闭/刷新不中断出题）。 */
export function generationWaitHint(sessionType = 'practice') {
  const target = sessionType === 'chapter_exam' ? '考试记录' : '练习记录'
  return `现在关闭或刷新页面不会中断出题，完成后会出现在${target}中，可稍后继续作答。`
}

/** 页面内离开确认弹窗文案（刷新/关闭由浏览器原生确认框拦截）。 */
export function generationLeaveCopy(sessionType = 'practice') {
  const target = sessionType === 'chapter_exam' ? '考试记录' : '练习记录'
  return {
    title: '出题仍在后台继续',
    eyebrow: '离开页面',
    message: `现在离开不会中断出题，完成后会出现在${target}中；重新回到本页会自动接回等待或直接进入答题。`,
    confirmText: '离开页面',
    cancelText: '继续等待',
  }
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

/** 单题作答是否有效：数组里至少有一个非空白项，文本去除空白后非空。 */
export function hasAnswer(value) {
  if (value === undefined || value === null) return false
  if (Array.isArray(value)) return value.some((item) => String(item ?? '').trim())
  return Boolean(String(value).trim())
}

/**
 * 提交前校验：
 * - 章节考试全部未作答 → 不允许提交（交白卷）；
 * - 其他情况允许提交，有未作答题时 needConfirm=true 走二次确认。
 */
export function submissionCheck({
  sessionType = 'practice',
  questions = [],
  answers = {},
} = {}) {
  const list = Array.isArray(questions) ? questions : []
  const unansweredQuestions = list.filter(
    (question) => !hasAnswer(answers?.[question?.questionId]),
  )
  const total = list.length
  const unanswered = unansweredQuestions.length
  const answered = total - unanswered
  if (sessionType === 'chapter_exam' && total > 0 && answered === 0) {
    return {
      total,
      answered,
      unanswered,
      unansweredQuestions,
      allowed: false,
      needConfirm: false,
      reason: 'blank_exam',
      message: BLANK_EXAM_MESSAGE,
    }
  }
  return {
    total,
    answered,
    unanswered,
    unansweredQuestions,
    allowed: true,
    needConfirm: unanswered > 0,
    reason: '',
    message: '',
  }
}

/** 提交二次确认弹窗的标题与按钮文案。 */
export function submitDialogCopy(sessionType) {
  if (sessionType === 'chapter_exam') {
    return { title: '确认交卷？', confirmText: '确认交卷', cancelText: '继续检查' }
  }
  return { title: '确认提交练习？', confirmText: '仍然提交', cancelText: '继续检查' }
}

export function retryLabel(sessionType) {
  return sessionType === 'chapter_exam' ? '再次考试' : '再次练习'
}

export function retryDialogTitle(sessionType) {
  return `${retryLabel(sessionType)}？`
}

export function retryConfirmMessage(sessionType) {
  return `${retryLabel(sessionType)}将复用本次试卷并清空当前答题页内容；原成绩仍保留在学情分析中。`
}
