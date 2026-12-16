// 小码闯关的无 DOM 规则，方便测试且不依赖真实时间。
export const adventureWidth = 480
export const groundY = 0
export const clampPlayerX = (x) => Math.min(420, Math.max(42, x))

export function newAdventure() {
  return {
    started: false,
    gameOver: false,
    playerX: 78,
    playerY: groundY,
    velocityY: 0,
    score: 0,
    coins: 0,
    distance: 0,
    obstacles: [
      { x: 350, width: 25, height: 28 },
      { x: 590, width: 31, height: 39 },
    ],
    collectibles: [
      { x: 250, y: 45 },
      { x: 390, y: 78 },
      { x: 530, y: 52 },
    ],
  }
}

export function jumpAdventure(state) {
  if (state.gameOver) {
    Object.assign(state, newAdventure())
  }
  state.started = true
  if (state.playerY <= groundY + 0.01) {
    state.playerY = groundY
    state.velocityY = 470
  }
}

export function advanceAdventure(state, seconds, random = Math.random) {
  if (!state.started || state.gameOver) return
  const dt = Math.min(Math.max(seconds, 0), 0.05)
  const speed = 134 + Math.min(state.distance * 0.015, 68)
  state.distance += speed * dt
  state.score = Math.floor(state.distance / 80) + state.coins * 5

  state.playerY += state.velocityY * dt
  state.velocityY -= 1120 * dt
  if (state.playerY <= groundY) {
    state.playerY = groundY
    state.velocityY = 0
  }

  for (const obstacle of state.obstacles) obstacle.x -= speed * dt
  for (const coin of state.collectibles) coin.x -= speed * dt

  const playerLeft = state.playerX - 16
  const playerRight = state.playerX + 16
  for (const obstacle of state.obstacles) {
    const overlapsX = obstacle.x < playerRight && obstacle.x + obstacle.width > playerLeft
    const tooLow = state.playerY < obstacle.height - 8
    if (overlapsX && tooLow) {
      state.gameOver = true
      return
    }
  }

  for (const coin of state.collectibles) {
    if (Math.abs(coin.x - state.playerX) < 23 && Math.abs(coin.y - (state.playerY + 18)) < 26) {
      coin.x = -100
      state.coins++
      state.score = Math.floor(state.distance / 80) + state.coins * 5
    }
  }

  const lastObstacle = state.obstacles[state.obstacles.length - 1]
  if (lastObstacle.x < 330) {
    state.obstacles.push({
      x: lastObstacle.x + 185 + random() * 105,
      width: 22 + random() * 17,
      height: 24 + random() * 24,
    })
  }
  const lastCoin = state.collectibles[state.collectibles.length - 1]
  if (lastCoin.x < 330) {
    state.collectibles.push({ x: lastCoin.x + 125 + random() * 100, y: 42 + random() * 56 })
  }
  while (state.obstacles.length > 5 && state.obstacles[0].x < -60) state.obstacles.shift()
  while (state.collectibles.length > 8 && state.collectibles[0].x < -60) state.collectibles.shift()
}
