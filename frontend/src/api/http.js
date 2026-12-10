import axios from 'axios'
import { ElMessage } from 'element-plus'

/**
 * 统一 HTTP 客户端（组长维护，决策 P-02）。
 *
 * 后端响应统一 { code, message, data }（决策 D-04）：
 * - code === 0 → 直接 resolve(data)，业务代码拿到的就是 data
 * - code !== 0 → reject 一个带 code / message 的 Error，并弹一次提示
 *
 * 各领域只写自己的 src/api/<领域>.js，不要改本文件。
 */
const http = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

http.interceptors.response.use(
  (response) => {
    const body = response.data
    if (body && typeof body === 'object' && 'code' in body) {
      if (body.code === 0) return body.data
      const error = new Error(body.message || '请求失败')
      error.code = body.code
      error.data = body.data
      ElMessage.error(error.message)
      return Promise.reject(error)
    }
    return body
  },
  (error) => {
    const body = error.response?.data
    const message = body?.message || error.message || '网络异常'
    const wrapped = new Error(message)
    wrapped.code = body?.code ?? -1
    wrapped.status = error.response?.status
    ElMessage.error(message)
    return Promise.reject(wrapped)
  },
)

export default http
