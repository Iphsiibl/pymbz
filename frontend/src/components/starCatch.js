// 游戏使用 SVG 的 480 × 216 坐标，不依赖屏幕像素密度，也不保存任何学习数据。
export const width = 480
export const clampX = (x) => Math.min(width - 30, Math.max(30, x))

export function newRound() {
  return {
    x: width / 2,
    score: 0,
    streak: 0,
    stars: [
      { x: 138, y: 120, speed: 59 },
      { x: 330, y: 56, speed: 65 },
      { x: 225, y: -10, speed: 63 },
    ],
  }
}

export function advance(round, seconds, random = Math.random) {
  // 休眠或切回标签页时不追赶漏掉的帧，避免星星瞬移。
  const dt = Math.min(seconds, 0.05)
  for (const star of round.stars) {
    star.y += star.speed * dt
    const caught = star.y >= 152 && star.y <= 183 && Math.abs(star.x - round.x) <= 34
    if (!caught && star.y < 232) continue
    if (caught) {
      round.score++
      round.streak++
    } else {
      round.streak = 0
    }
    star.x = 34 + random() * (width - 68)
    star.y = -18 - random() * 48
    star.speed = 58 + random() * 16 + Math.min(round.score, 26)
  }
}
