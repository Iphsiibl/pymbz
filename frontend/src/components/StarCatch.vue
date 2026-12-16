<script setup>
import { reactive, ref, watch } from 'vue'
import { advance, clampX, newRound, width } from './starCatch.js'

const props = defineProps({ paused: Boolean })
const round = reactive(newRound())
const playing = ref(false)

function moveTo(x) {
  round.x = clampX(x)
  playing.value = true
}
function follow(event) {
  const box = event.currentTarget.getBoundingClientRect()
  if (box.width) moveTo((event.clientX - box.left) * width / box.width)
}

// 只在玩家开始操作后运行；收起、离开、出题结束都会销毁当前帧循环。
watch(() => playing.value && !props.paused, (running, _, cleanup) => {
  if (!running) return
  let previous = performance.now()
  let frame
  function tick(now) {
    advance(round, Math.max(0, now - previous) / 1000)
    previous = now
    frame = requestAnimationFrame(tick)
  }
  frame = requestAnimationFrame(tick)
  cleanup(() => cancelAnimationFrame(frame))
})
</script>

<template>
  <div class="game">
    <div
      class="sky"
      tabindex="0"
      role="slider"
      aria-label="小码接星星，使用左右方向键移动小码"
      aria-valuemin="30"
      :aria-valuemax="width - 30"
      :aria-valuenow="Math.round(round.x)"
      @pointermove="follow"
      @pointerdown="follow"
      @keydown.left.prevent="moveTo(round.x - 24)"
      @keydown.right.prevent="moveTo(round.x + 24)"
      @keydown.home.prevent="moveTo(30)"
      @keydown.end.prevent="moveTo(width - 30)"
    >
      <svg viewBox="0 0 480 216" aria-hidden="true">
        <defs>
          <linearGradient id="catch-dusk" x2="0.25" y2="1">
            <stop stop-color="#161942" />
            <stop offset=".58" stop-color="#3e4797" />
            <stop offset="1" stop-color="#b493de" />
          </linearGradient>
          <linearGradient id="catch-shell" x2="0" y2="1">
            <stop stop-color="white" /><stop offset="1" stop-color="#abc8f7" />
          </linearGradient>
          <radialGradient id="catch-glow">
            <stop stop-color="#ffe384" stop-opacity=".48" />
            <stop offset="1" stop-color="#ffc029" stop-opacity="0" />
          </radialGradient>
          <pattern id="catch-sparks" width="123" height="77" patternUnits="userSpaceOnUse">
            <g fill="#d5e8ff">
              <circle cx="5" cy="24" r=".8" /><circle cx="45" cy="68" r="1" />
              <circle cx="81" cy="20" r="1.3" /><circle cx="108" cy="59" r=".8" />
              <path d="M26 8l1 3 3 1-3 1-1 3-1-3-3-1 3-1Z" />
            </g>
          </pattern>
          <g id="catch-star">
            <circle r="24" fill="url(#catch-glow)" />
            <path d="M0-11 3.8-4 12-2.9 6 3.2 7.5 11 0 7.3-7.5 11-6 3.2-12-2.9-3.8-4Z"
              stroke="#fff4b8" stroke-width="2" stroke-linejoin="round" fill="#ffca46" />
            <path d="M0-8 0 0-8-2-2.5-2.8Z" fill="#fff9c2" />
          </g>
        </defs>
        <rect width="480" height="216" fill="url(#catch-dusk)" />
        <rect width="480" height="185" fill="url(#catch-sparks)" opacity=".65" />
        <circle cx="422" cy="45" r="32" fill="#fff9dd" opacity=".06" />
        <path d="M426 27a19 19 0 1 0 14 26 19 19 0 0 1-14-26" fill="#fff6d2" />
        <path d="M0 165 49 136 101 168 174 133 234 169 288 151 309 160 386 120 480 162V216H0Z" fill="#595796" />
        <path d="M0 161Q65 144 153 183T325 176Q414 126 480 153V216H0Z" fill="#383974" />
        <path d="M0 188Q102 168 212 198T480 174V216H0Z" fill="#202750" />
        <g v-for="(star, i) in round.stars" :key="i" :transform="`translate(${star.x} ${star.y})`">
          <path d="M0-33V-15M-7-26V-18M7-23V-17" stroke="#ffe69d" stroke-width="2" stroke-linecap="round" opacity=".44" />
          <use href="#catch-star" />
        </g>
        <!-- 小码的橙色耳罩、发光面屏与悬浮底座 -->
        <g :transform="`translate(${round.x} 180)`">
          <ellipse cy="24" rx="25" ry="4" fill="#15162f" opacity=".5" />
          <path d="M-9 12Q0 36 9 12" fill="#66fce4" />
          <rect x="-14" y="6" width="28" height="12" rx="6" fill="#88a9e3" />
          <rect x="-29" y="-9" width="58" height="18" rx="7" fill="#ff8335" />
          <rect x="-23" y="-18" width="46" height="33" rx="14" fill="url(#catch-shell)" />
          <rect x="-18" y="-13" width="36" height="22" rx="10" fill="#101e43" />
          <path d="M-7-5v5M7-5v5" stroke="#85ffef" stroke-linecap="round" stroke-width="4" />
          <path d="M-3 2q3 3 6 0" fill="none" stroke="#a9fff1" stroke-width="1.5" stroke-linecap="round" />
          <text v-if="round.score" :key="round.score" class="reward" y="-28" text-anchor="middle">+1</text>
        </g>
      </svg>
      <div class="score" aria-hidden="true">
        <svg width="18" height="18" viewBox="-14 -14 28 28"><use href="#catch-star" /></svg>
        {{ round.score }}<span v-if="round.streak >= 3">连击 ×{{ round.streak }}</span>
      </div>
    </div>
    <div class="hint">
      <strong>小码接星星</strong>
      <span class="mouse">移动鼠标或按 ← → 接住星星</span>
      <span class="touch">左右滑动，接住星星</span>
      <span class="sr-only">已接住 {{ round.score }} 颗星星</span>
    </div>
  </div>
</template>

<style scoped>
.sky {
  position: relative;
  overflow: hidden;
  border-radius: 14px;
  touch-action: none;
  user-select: none;
  cursor: ew-resize;
  background: #22284c;
}
.sky > svg { display: block; width: 100%; }
.score {
  position: absolute;
  top: 10px;
  left: 10px;
  display: flex;
  align-items: center;
  gap: 6px;
  padding: 3px 11px;
  border-radius: 20px;
  color: white;
  background: #101737c9;
  font-size: 15px;
  font-variant-numeric: tabular-nums;
  font-weight: 700;
  pointer-events: none;
}
.score span { color: #ffe091; font-size: 12px; margin-left: 3px; }
.reward { opacity: 0; fill: #fff3a6; font-weight: 800; font-size: 19px; }
@media (prefers-reduced-motion: no-preference) {
  .reward { animation: rise .55s ease-out; }
  @keyframes rise {
    from { opacity: 1; }
    to { opacity: 0; transform: translateY(-26px); }
  }
}
.hint {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 4px 10px;
  flex-wrap: wrap;
  margin: 11px 5px 0;
  font-size: 13px;
  color: var(--mbz-muted);
}
.hint strong { color: var(--mbz-ink); font-size: 14px; }
.sr-only { position: absolute; clip-path: inset(50%); width: 1px; height: 1px; overflow: hidden; }
.touch { display: none; }
@media (pointer: coarse) {
  .touch { display: inline; }
  .mouse { display: none; }
}
</style>
