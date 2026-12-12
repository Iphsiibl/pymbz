/**
 * 登录接口（组长维护，对应 docs/契约/API契约.md §2.14）。
 *
 * 决策 D-19：学员端正式登录——**手机号 + 口令**，口令由后端用 bcrypt 校验，
 * 成功后签发 JWT（载荷含 studentId / role）。前端只管存 token。
 */
import http from './http'

/**
 * @param {string} mobile 手机号
 * @param {string} password 口令
 * @returns {Promise<{token: string, user: {studentId: string, mobile: string, displayName: string|null, role: string, avatar: string|null, vipLevel: number}, expiresIn: number}>}
 */
export async function login(mobile, password) {
  return http.post('/auth/login', { mobile, password })
}

/**
 * 学员自助注册（决策 D-21）。成功直接返回与登录一致的 token + user（注册即登录）。
 * 「确认密码」由前端本地校验，接口不收；手机号已注册时后端回 409 / 70008
 * （http.js 统一弹出「该手机号已注册，请直接登录」）。
 * @param {string} mobile 手机号
 * @param {string} password 口令（6~64 位）
 * @returns {Promise<{token: string, user: {studentId: string, mobile: string, displayName: string|null, role: string, avatar: string|null, vipLevel: number}, expiresIn: number}>}
 */
export async function register(mobile, password) {
  return http.post('/auth/register', { mobile, password })
}

/**
 * 演示账号清单（**含明文口令**，仅演示环境一键填充用）。
 *
 * 正式上线前这个接口要下线或加开关（决策 D-19 的遗留风险）。
 * 手机号字段是脱敏的（mobileMasked），一键填充用前端常量里的演示手机号。
 * @returns {Promise<Array<{studentId: string, displayName: string, mobileMasked: string, role: string, password: string}>>}
 */
export async function fetchDemoAccounts() {
  const data = await http.get('/auth/demo-accounts')
  return data?.accounts || []
}
