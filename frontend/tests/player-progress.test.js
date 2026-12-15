import assert from 'node:assert/strict'
import test from 'node:test'
import { createProgressReporter, resumePosition } from '../src/views/learn/progress.js'
import '../public/fake-video-engine.js'

test('续播按实际时间选择位置，同时兼容单侧记录和零位置', () => {
  const server = { lastWatchedAt: '2026-12-15T09:00:00+08:00', positionSeconds: 200 }
  const local = { lastAt: '2026-12-15T01:01:00Z', pos: 50 }
  assert.equal(resumePosition(server, local), 50)
  assert.equal(resumePosition(server, null), 200)
  assert.equal(resumePosition(null, local), 50)
  assert.equal(resumePosition({ ...server, positionSeconds: 0 }, { ...local, lastAt: '2026-12-15T00:00:00Z' }), 0)
})

test('同课时按顺序发送，失败后仍能同步，切换账号丢弃旧队列', async () => {
  const sent = []
  let token = 'first'
  let rejectFirst
  const blocked = new Promise((_, reject) => { rejectFirst = reject })
  const report = createProgressReporter((id, n) => {
    sent.push(n)
    if (n === 1) return blocked
    if (n === 2) token = 'second'
  }, () => token)
  const first = report('v1', 1)
  const second = report('v1', 2)
  const third = report('v1', 3)
  await report('v2', 4)
  assert.deepEqual(sent, [1, 4])
  rejectFirst(new Error('offline'))
  await assert.rejects(first, /offline/)
  await Promise.all([second, third])
  assert.deepEqual(sent, [1, 4, 2])
})

function player() {
  const calls = []
  const engine = Object.create(globalThis.FakeVideoEngine.prototype)
  Object.assign(engine, {
    cfg: {
      duration: 300,
      onProgress: (pos, watched) => calls.push([pos, watched]),
      onEnded: watched => calls.push(['end', watched]),
    },
    _render() {}, _buffer() {}, _setPlaying() {},
    _lastReport: 0, t: 0, playing: false,
  })
  return { engine, calls }
}

test('恢复播放不写入进度，快进不累计跳过的时长，暂停时也能标记看完', () => {
  const { engine, calls } = player()
  engine.seek(120, { silent: true })
  assert.deepEqual(calls, [])
  engine.t = 124
  engine.seek(240)
  engine.seek(300)
  engine._finish()
  assert.deepEqual(calls, [[240, 4], ['end', 0]])
})

test('拖动过程只预览一次提交，正常播放到末尾不重复上报', () => {
  const { engine, calls } = player()
  engine._dragging = true
  for (let t = 1; t <= 295; t++) engine.seek(t)
  assert.deepEqual(calls, [])
  engine._dragging = false
  engine._commitSeek(2)
  engine.t = 300
  engine._maybeProgress()
  engine._finish()
  assert.deepEqual(calls, [[295, 2], ['end', 5]])
})
