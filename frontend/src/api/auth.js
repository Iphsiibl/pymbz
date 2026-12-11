/**
 * 演示登录接口（组长维护，对应 docs/契约/API契约.md §2.14）。
 *
 * 演示账号口令是明文常量，登录只为一个简单 token——**不是安全方案**，
 * 仅用于演示环境让页面流程完整。
 */
import http from './http'

/**
 * @param {string} username
 * @param {string} password
 * @returns {Promise<{token: string, user: {accountId: string, username: string, displayName: string, role: string}, expiresIn: number}>}
 */
export async function login(username, password) {
  return http.post('/auth/login', { username, password })
}

/**
 * 演示账号清单（含明文口令，登录页一键填充用）。
 * @returns {Promise<Array<{accountId: string, username: string, displayName: string, role: string, password: string}>>}
 */
export async function fetchDemoAccounts() {
  const data = await http.get('/auth/demo-accounts')
  return data?.accounts || []
}
