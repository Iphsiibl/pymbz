import { defineStore } from 'pinia'
import { computed, ref } from 'vue'

import { login as loginApi } from '@/api/auth'

/**
 * 登录态（组长维护）。
 *
 * v1.0 学员端本来不做登录（决策 P-04），本次新增**演示账号版登录**：
 * 后端发一个简单 token，前端存在 localStorage，刷新后仍保留。
 * 这只为页面完整与演示观感，不是安全方案。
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

  async function login(username, password) {
    const data = await loginApi(username, password)
    token.value = data.token
    user.value = data.user
    localStorage.setItem(TOKEN_KEY, data.token)
    localStorage.setItem(USER_KEY, JSON.stringify(data.user))
    return data
  }

  function logout() {
    token.value = ''
    user.value = null
    localStorage.removeItem(TOKEN_KEY)
    localStorage.removeItem(USER_KEY)
  }

  return { token, user, isLoggedIn, login, logout }
})
