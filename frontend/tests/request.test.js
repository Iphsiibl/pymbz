import { test } from 'node:test'
import assert from 'node:assert/strict'
import { ref, effectScope, nextTick } from 'vue'
import { useRequest } from '../src/composables/useRequest.js'

test('切换课程后忽略过期响应，失败后允许重试', async () => {
  const scope = effectScope()
  const id = ref('first')
  const queue = []
  const request = scope.run(() =>
    useRequest(id, () => new Promise((resolve, reject) => queue.push({ resolve, reject }))),
  )
  id.value = 'second'
  await nextTick()
  queue[1].resolve('current')
  await nextTick()
  queue[0].resolve('stale')
  await nextTick()
  assert.equal(request.data.value, 'current')
  request.retry()
  await nextTick()
  queue[2].reject(Error('offline'))
  await nextTick()
  assert.equal(request.error.value.message, 'offline')
  assert.equal(request.data.value, null)
  request.retry()
  await nextTick()
  queue[3].resolve('restored')
  await nextTick()
  assert.equal(request.data.value, 'restored')
  assert.equal(request.error.value, null)
  scope.stop()
})
