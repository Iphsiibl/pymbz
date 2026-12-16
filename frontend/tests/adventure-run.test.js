import assert from 'node:assert/strict'
import test from 'node:test'
import { advanceAdventure, jumpAdventure, newAdventure } from '../src/components/adventureRun.js'

test('小码闯关：开始前不会自动前进', () => {
  const state = newAdventure()
  advanceAdventure(state, 0.05, () => 0.5)
  assert.equal(state.distance, 0)
  assert.equal(state.started, false)
})

test('小码闯关：跳跃后可以越过路障', () => {
  const state = newAdventure()
  state.obstacles = [{ x: 82, width: 25, height: 28 }]
  jumpAdventure(state)
  for (let i = 0; i < 12; i++) advanceAdventure(state, 0.05, () => 0.5)
  assert.equal(state.gameOver, false)
  assert.ok(state.playerY > 0)
  assert.ok(state.distance > 0)
})

test('小码闯关：落地时碰撞结束，下一次点击重新出发', () => {
  const state = newAdventure()
  state.obstacles = [{ x: 82, width: 25, height: 34 }]
  state.collectibles = []
  jumpAdventure(state)
  for (let i = 0; i < 60 && !state.gameOver; i++) advanceAdventure(state, 0.05, () => 0.5)
  assert.equal(state.gameOver, true)
  jumpAdventure(state)
  assert.equal(state.gameOver, false)
  assert.equal(state.distance, 0)
  assert.equal(state.started, true)
})

test('小码闯关：收集金币记分，并持续生成前方障碍与金币', () => {
  const state = newAdventure()
  state.collectibles[0] = { x: 78, y: 18 }
  jumpAdventure(state)
  advanceAdventure(state, 0.05, () => 0.5)
  assert.equal(state.coins, 1)
  assert.equal(state.score, 5)
  state.obstacles[state.obstacles.length - 1].x = 300
  state.collectibles[state.collectibles.length - 1].x = 300
  advanceAdventure(state, 0.05, () => 0.5)
  assert.ok(state.obstacles.length > 2)
  assert.ok(state.collectibles.length > 3)
})
