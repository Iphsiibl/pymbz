import assert from 'node:assert/strict'
import test from 'node:test'
import { ElMessage } from 'element-plus'
import http from '../src/api/http.js'

test('仅当前会话的 401 可以清除登录状态并跳转', async (t) => {
  t.mock.method(ElMessage, 'error', () => {})
  const values = new Map()
  const redirects = []
  const originalStorage = Object.getOwnPropertyDescriptor(globalThis, 'localStorage')
  Object.defineProperty(globalThis, 'localStorage', {
    configurable: true,
    value: {
      getItem: (key) => values.get(key) ?? null,
      removeItem: (key) => values.delete(key),
    },
  })
  globalThis.window = {
    location: { pathname: '/my-courses', search: '', replace: (url) => redirects.push(url) },
  }
  t.after(() => {
    delete globalThis.window
    if (originalStorage) Object.defineProperty(globalThis, 'localStorage', originalStorage)
    else delete globalThis.localStorage
  })

  const unauthorized = (currentToken) => http.get('/me/profile', {
    adapter: async (config) => {
      // 旧请求返回前，另一个标签页完成登录。
      values.set('mbz_token', currentToken)
      values.set('mbz_user', 'current-user')
      throw Object.assign(new Error('expired'), { config, response: { status: 401 } })
    },
  })
  values.set('mbz_token', 'previous')
  await assert.rejects(unauthorized('current'), { status: 401 })
  assert.equal(values.get('mbz_token'), 'current')
  assert.equal(values.get('mbz_user'), 'current-user')
  assert.deepEqual(redirects, [])

  await assert.rejects(unauthorized('current'), { status: 401 })
  assert.equal(values.size, 0)
  assert.deepEqual(redirects, ['/login?redirect=%2Fmy-courses'])
})
