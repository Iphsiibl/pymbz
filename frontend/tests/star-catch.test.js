import assert from 'node:assert/strict'
import test from 'node:test'
import { advance, clampX, newRound, width } from '../src/components/starCatch.js'

test('接星星：移动被限制在游戏边界内', () => {
  assert.equal(clampX(-20), 30)
  assert.equal(clampX(width + 20), width - 30)
  assert.equal(clampX(220), 220)
})

test('接星星：接住后加分并累计连击', () => {
  const round = newRound()
  round.x = 138
  round.stars[0].y = 151
  round.stars[0].speed = 100
  advance(round, 0.05, () => 0.5)
  assert.equal(round.score, 1)
  assert.equal(round.streak, 1)
  assert.ok(round.stars[0].y < 0)
})

test('接星星：漏接后重置连击，长暂停不会让星星瞬移', () => {
  const round = newRound()
  round.score = 3
  round.streak = 2
  round.stars[0].y = 230
  round.stars[0].speed = 100
  advance(round, 90, () => 0.5)
  assert.equal(round.score, 3)
  assert.equal(round.streak, 0)
  assert.equal(round.stars[0].y, -42)
})
