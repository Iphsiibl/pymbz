import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import test from 'node:test'
import { effectScope, nextTick, ref } from 'vue'
import { avatarFor, avatars } from '../src/utils/avatars.js'
import { useEntitlementExpiry } from '../src/composables/useEntitlementExpiry.js'

test('四个头像只读取站内 SVG，空头像和未知值显示默认狐狸', () => {
  assert.deepEqual(avatars.map(item => item.id).sort(), ['bot', 'cat', 'fox', 'penguin'])
  for (const item of avatars) {
    const url = new URL('../public/avatars/' + item.id + '.svg', import.meta.url)
    assert.match(readFileSync(url, 'utf8'), /^<svg /)
    assert.equal(avatarFor(item.id), item)
  }
  assert.equal(avatarFor(null).id, 'fox')
  assert.equal(avatarFor('https://invalid.example/avatar').id, 'fox')
})

test('按服务器时间到期移除会员标识，连续订阅无截止时间时不触发', async () => {
  const scope = effectScope()
  const vip = ref({ active: true, expiresAt: null, serverTime: '2027-01-03T10:00:00+08:00' })
  scope.run(() => useEntitlementExpiry(vip, () => { vip.value = null }))
  assert.ok(vip.value.active)
  vip.value = { ...vip.value, expiresAt: vip.value.serverTime }
  await nextTick()
  assert.equal(vip.value, null)
  scope.stop()
})
