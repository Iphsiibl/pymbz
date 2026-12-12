import assert from 'node:assert/strict'
import test from 'node:test'
import { createPublicCache } from '../src/utils/publicCache.js'

test('相同目录请求复用结果，搜索条件独立，超出容量后重新加载', async () => {
  const read = createPublicCache(60000, 2)
  let calls = 0
  const load = async () => ++calls
  const first = read('java', load)
  assert.equal(read('java', load), first)
  assert.equal(await first, 1)
  assert.equal(await read('java', load), 1)
  assert.equal(await read('git', load), 2)
  assert.equal(await read('mysql', load), 3)
  assert.equal(await read('java', load), 4)
})

test('失败和过期的公开数据允许立即重新获取', async () => {
  const read = createPublicCache()
  await assert.rejects(read('courses', () => Promise.reject(new Error('offline'))))
  assert.equal(await read('courses', () => 'ok'), 'ok')
  const uncached = createPublicCache(0)
  assert.equal(await uncached('categories', () => 1), 1)
  assert.equal(await uncached('categories', () => 2), 2)
})
