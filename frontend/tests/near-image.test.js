import assert from 'node:assert/strict'
import test from 'node:test'
import { vNearImage } from '../src/views/home/nearImage.js'

test('图片接近视口时才加载最新地址，离开页面不再发请求', t => {
  let intersect
  const observed = new Set()
  globalThis.IntersectionObserver = class {
    constructor(cb) { intersect = cb }
    observe(img) { observed.add(img) }
    unobserve(img) { observed.delete(img) }
  }
  t.after(() => { delete globalThis.IntersectionObserver })
  const a = {}, b = {}
  vNearImage.mounted(a, { value: 'a' })
  vNearImage.mounted(b, { value: 'b' })
  vNearImage.updated(a, { value: 'new', oldValue: 'a' })
  vNearImage.unmounted(b)
  assert.equal(a.src, undefined)
  intersect([a, b].map(target => ({ target, isIntersecting: true })))
  assert.equal(a.src, 'new')
  assert.equal(b.src, undefined)
  assert.equal(observed.size, 0)
  vNearImage.updated(a, { value: 'next', oldValue: 'new' })
  assert.equal(a.src, 'next')
})

test('旧浏览器没有 IntersectionObserver 时立即加载', () => {
  const img = {}
  vNearImage.mounted(img, { value: 'fallback' })
  assert.equal(img.src, 'fallback')
})
