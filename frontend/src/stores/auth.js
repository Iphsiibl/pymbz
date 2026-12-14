import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { login as loginApi, register as registerApi } from '@/api/auth'

/**
 * 登录态（组长维护）。
 *
 * 决策 D-19：学员端**正式登录**——手机号 + 口令，后端签发 JWT。
 * token 存在 localStorage（`mbz_token`），刷新后仍保留；
 * 请求拦截器（src/api/http.js）会统一带上 `Authorization: Bearer <token>`。
 */
const TOKEN_KEY = 'mbz_token'
const USER_KEY = 'mbz_user'

function readUser() {
  try {
    const raw = localStorage.getItem(USER_KEY)
    return raw ? JSON.parse(raw) : null
  } catch (error) {
    return null
  }
}

export const useAuthStore = defineStore('auth', () => {
  const token = ref(localStorage.getItem(TOKEN_KEY) || '')
  const user = ref(readUser())
  const isLoggedIn = computed(() => Boolean(token.value))
  /** 当前学员 id（受保护接口由后端从令牌取，前端只用于展示与请求参数对齐） */
  const studentId = computed(() => user.value?.studentId || '')

  /** 登录 / 注册成功后的会话落盘（token + user），两处共用同一份存储逻辑 */
  function applySession(data) {
    if (!data?.token || !data?.user?.studentId) throw new Error('登录信息不完整，请重试')
    token.value = data.token
    user.value = data.user
    localStorage.setItem(TOKEN_KEY, data.token)
    localStorage.setItem(USER_KEY, JSON.stringify(data.user))
  }

  async function login(mobile, password) {
    const data = await loginApi(mobile, password)
    applySession(data)
    return data
  }

  /** 注册即登录（决策 D-21）：后端注册成功直接签发 token，前端与登录同样落盘 */
  async function register(mobile, password) {
    const data = await registerApi(mobile, password)
    applySession(data)
    return data
  }

  function logout() {
    token.value = ''
    user.value = null
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
  }

  function syncAvatar(avatar) {
    if (!user.value || user.value.avatar === avatar) return
    user.value = { ...user.value, avatar }
    if (localStorage.getItem(TOKEN_KEY) === token.value) {
      localStorage.setItem(USER_KEY, JSON.stringify(user.value))
    }
  }

  return { token, user, studentId, isLoggedIn, login, register, logout, syncAvatar }
})
