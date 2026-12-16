import axios from 'axios'
import { computed, onScopeDispose, shallowReactive } from 'vue'
import { ElMessage } from 'element-plus'

/**
 * 统一 HTTP 客户端（组长维护，决策 P-02）。
 *
 * 后端响应统一 { code, message, data }（决策 D-04）：
 * - code === 0 → 直接 resolve(data)，业务代码拿到的就是 data
 * - code !== 0 → reject 一个带 code / message 的 Error，并弹一次提示
 *
 * 鉴权（决策 D-19）：请求拦截器统一带 `Authorization: Bearer <token>`，
 * token 由 POST /auth/login 签发、存在 localStorage 的 `mbz_token`。
 * 受保护接口未登录 / 令牌失效返回 401 → 这里清掉登录态并回登录页。
 *
 * 各领域只写自己的 src/api/<领域>.js，不要改本文件。
 */
const TOKEN_KEY = 'mbz_token'
const USER_KEY = 'mbz_user'

const http = axios.create({
  baseURL: '/api/v1',
  timeout: 30000,
})

// 仅观察订阅期间发起的 POST。按请求对象配对，避免离开页面后旧响应结束新一轮等待。
const postObservers = new Set()
export function usePendingPost(url) {
  const pending = shallowReactive(new Set())
  function observe(config, started) {
    if (config?.method !== 'post' || config.url !== url) return
    if (started) pending.add(config)
    else pending.delete(config)
  }
  postObservers.add(observe)
  onScopeDispose(() => postObservers.delete(observe))
  return computed(() => pending.size > 0)
}

// 请求拦截：统一带上令牌
http.interceptors.request.use(
  (config) => {
    const token = localStorage.getItem(TOKEN_KEY) || ''
    if (token) {
      config.headers = config.headers || {}
      config.headers.Authorization = `Bearer ${token}`
    }
    for (const observe of postObservers) observe(config, true)
    return config
  },
  (error) => Promise.reject(error),
)

http.interceptors.response.use(
  (response) => {
    for (const observe of postObservers) observe(response.config, false)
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
    for (const observe of postObservers) observe(error?.config, false)
    // 页面切换、重试或重置会话时可能主动取消在途请求，不属于业务错误，不弹全局提示。
    if (
      error?.code === 'ERR_CANCELED' ||
      error?.name === 'CanceledError' ||
      error?.name === 'AbortError'
    ) {
      const canceled = new Error('请求已取消')
      canceled.name = 'CanceledError'
      canceled.code = 'ERR_CANCELED'
      canceled.isCanceled = true
      return Promise.reject(canceled)
    }
    const body = error.response?.data
    const message = body?.message || error.message || '网络异常'
    const wrapped = new Error(message)
    wrapped.code = body?.code ?? -1
    wrapped.status = error.response?.status
    const isLoginRequest = String(error.config?.url || '').includes('/auth/login')
    if (wrapped.status === 401 && !isLoginRequest) {
      // 等待响应时可能已重新登录，旧请求无权清理新会话。
      const token = localStorage.getItem(TOKEN_KEY)
      const sent = error.config?.headers?.Authorization || ''
      if (sent !== (token ? `Bearer ${token}` : '')) return Promise.reject(wrapped)
      localStorage.removeItem(TOKEN_KEY)
      localStorage.removeItem(USER_KEY)
      if (window.location.pathname !== '/login') {
        window.location.replace(
          '/login?redirect=' +
            encodeURIComponent(window.location.pathname + window.location.search),
        )
      }
    }
    ElMessage.error(message)
    return Promise.reject(wrapped)
  },
)

export default http
