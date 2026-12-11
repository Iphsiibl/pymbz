/**
 * 智能助教接口 —— 负责人：组员 3
 * 契约见 docs/契约/API契约.md §2.4；响应经 http 拦截器解包后直接是 data。
 */
import http from './http'

/** 课后答疑：调真实后端（向量检索 + 讲解 + 溯源）。 */
export async function askTeaching(payload) {
  return http.post('/teaching/ask', payload)
}
