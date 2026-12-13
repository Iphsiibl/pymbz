// true 为文本筛选项，枚举项只接受对应选项里的代码。忽略重复参数和越权来源。
export function readRecordQuery(fields, input) {
  const query = {}
  for (const [key, rule] of Object.entries({ q: true, ...fields })) {
    const raw = input[key]
    if (!rule || typeof raw !== 'string') continue
    const value = raw.trim()
    if (value && (rule === true || Object.hasOwn(rule, value))) query[key] = value
  }
  const page = Array.isArray(input.page) ? NaN : Number(input.page)
  query.page = Number.isInteger(page) && page >= 1 && page <= 1_000_000 ? page : 1
  return query
}
