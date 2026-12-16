<script setup>
import { computed, reactive, watch } from 'vue'
import { advanceAdventure, jumpAdventure, newAdventure } from './adventureRun.js'

const props = defineProps({ paused: Boolean })
const state = reactive(newAdventure())
const playerY = computed(() => 166 - state.playerY)
const gameActive = computed(() => state.started && !state.gameOver && !props.paused)

watch(gameActive, (active, _, cleanup) => {
  if (!active) return
  let previous = performance.now()
  let frame
  function tick(now) {
    advanceAdventure(state, Math.max(0, now - previous) / 1000)
    previous = now
    if (!state.gameOver) frame = requestAnimationFrame(tick)
  }
  frame = requestAnimationFrame(tick)
  cleanup(() => cancelAnimationFrame(frame))
})

function onKeydown(event) {
  if (['Space', 'ArrowUp', 'KeyW'].includes(event.code)) {
    event.preventDefault()
    jumpAdventure(state)
  }
}
</script>

<template>
  <div class="game">
    <div
      class="scene"
      tabindex="0"
      role="application"
      aria-label="小码闯关。点击或按空格、向上键跳跃，躲开路障并收集金币。"
      @pointerdown.prevent="jumpAdventure(state)"
      @keydown="onKeydown"
    >
      <svg viewBox="0 0 480 216" aria-hidden="true">
        <defs>
          <linearGradient id="run-sky" x2="0" y2="1">
            <stop stop-color="#8bd8f4" /><stop offset="1" stop-color="#e3f7ff" />
          </linearGradient>
          <linearGradient id="run-hill" x2="0" y2="1">
            <stop stop-color="#a6d777" /><stop offset="1" stop-color="#58a86c" />
          </linearGradient>
          <linearGradient id="run-coat" x2="0" y2="1">
            <stop stop-color="#ffb24f" /><stop offset="1" stop-color="#ed6a27" />
          </linearGradient>
          <linearGradient id="run-gold" x2="0" y2="1">
            <stop stop-color="#fff3a0" /><stop offset="1" stop-color="#ffaf24" />
          </linearGradient>
          <pattern id="run-cloud" width="178" height="68" patternUnits="userSpaceOnUse">
            <path d="M22 34h48m54-20h37" stroke="white" stroke-width="3" stroke-linecap="round" opacity=".45" />
            <circle cx="100" cy="52" r="1.5" fill="white" opacity=".65" />
          </pattern>
          <g id="run-coin">
            <ellipse rx="9" ry="13" fill="url(#run-gold)" stroke="#e28d19" stroke-width="2" />
            <path d="M0-7v14" stroke="#fff9d0" stroke-width="2.5" stroke-linecap="round" />
          </g>
        </defs>
        <rect width="480" height="216" fill="url(#run-sky)" />
        <rect width="480" height="155" fill="url(#run-cloud)" />
        <circle cx="409" cy="40" r="20" fill="#ffe477" opacity=".78" />
        <path d="M0 144Q66 95 137 142T276 128Q355 81 480 130V180H0Z" fill="#b9e6a0" />
        <path d="M0 158Q67 117 137 156T280 145Q374 101 480 148V185H0Z" fill="url(#run-hill)" />
        <path d="M0 170H480V216H0Z" fill="#8a573d" />
        <path d="M0 170H480V180H0Z" fill="#5caa5f" />
        <path d="M0 191H480" stroke="#b8794d" stroke-width="3" stroke-dasharray="17 12" :stroke-dashoffset="state.distance % 29" />
        <g v-for="(coin, index) in state.collectibles" :key="`coin-${index}`" :transform="`translate(${coin.x} ${coin.y})`">
          <use href="#run-coin" />
        </g>
        <g v-for="(obstacle, index) in state.obstacles" :key="`obstacle-${index}`" :transform="`translate(${obstacle.x} ${170 - obstacle.height})`">
          <rect :width="obstacle.width" :height="obstacle.height" rx="4" fill="#9d6145" stroke="#70412f" stroke-width="2" />
          <path :d="`M2 7h${Math.max(4, obstacle.width - 4)}M4 15h${Math.max(3, obstacle.width - 8)}`" stroke="#d89961" stroke-width="3" stroke-linecap="round" />
        </g>
        <g :transform="`translate(82 ${playerY})`">
          <ellipse cy="7" rx="18" ry="3" fill="#634936" opacity=".35" />
          <rect x="-13" y="-4" width="11" height="10" rx="3" fill="#27345c" />
          <rect x="3" y="-4" width="11" height="10" rx="3" fill="#27345c" />
          <path d="M-14-8Q-17-2-13 1M13-8q4 5 0 9" stroke="#e45d35" stroke-width="5" stroke-linecap="round" />
          <rect x="-14" y="-31" width="28" height="28" rx="9" fill="url(#run-coat)" stroke="#b94e2b" stroke-width="2" />
          <path d="M-11-20H11" stroke="#ffd078" stroke-width="3" opacity=".8" />
          <rect x="-12" y="-53" width="24" height="23" rx="9" fill="#f0c39c" stroke="#a46d52" stroke-width="1.5" />
          <path d="M-15-48Q-13-64 3-60Q14-58 15-47Q5-51-2-55Q-4-47-15-48Z" fill="#40558b" stroke="#283c70" stroke-width="2" />
          <path d="M-7-43v2M6-43v2" stroke="#263858" stroke-width="2.5" stroke-linecap="round" />
          <path d="M-3-36q3 2 6 0" fill="none" stroke="#a84e40" stroke-width="1.5" stroke-linecap="round" />
          <path d="M-6-55H11" stroke="#ffca55" stroke-width="3" stroke-linecap="round" />
        </g>
        <g transform="translate(16 13)">
          <rect width="83" height="25" rx="12" fill="#ffffffd9" />
          <text x="12" y="17" fill="#314b6a" font-size="12" font-weight="700">距离 {{ Math.floor(state.distance / 10) }} m</text>
        </g>
        <g transform="translate(112 13)">
          <rect width="80" height="25" rx="12" fill="#ffffffd9" />
          <text x="11" y="17" fill="#314b6a" font-size="12" font-weight="700">金币 {{ state.coins }}</text>
        </g>
        <g v-if="!state.started" class="start-prompt">
          <rect x="145" y="75" width="190" height="46" rx="18" fill="#173256dc" />
          <text x="240" y="103" text-anchor="middle" fill="white" font-size="15" font-weight="700">点击开始，小码出发！</text>
        </g>
        <g v-if="state.gameOver" class="end-prompt">
          <rect x="129" y="70" width="222" height="66" rx="18" fill="#173256eb" />
          <text x="240" y="96" text-anchor="middle" fill="white" font-size="16" font-weight="700">撞到路障啦！</text>
          <text x="240" y="119" text-anchor="middle" fill="#ffdc82" font-size="12">点击画面再来一次</text>
        </g>
      </svg>
      <span class="sr-only" aria-live="polite">金币 {{ state.coins }}，距离 {{ Math.floor(state.distance / 10) }} 米{{ state.gameOver ? '，闯关结束，点击重试' : '' }}</span>
    </div>
    <div class="hint">
      <strong>小码闯关</strong>
      <span class="mouse">点击或按空格 / ↑ 跳跃，躲开路障、收集金币</span>
      <span class="touch">轻点画面跳跃，躲开路障、收集金币</span>
    </div>
  </div>
</template>

<style scoped>
.scene {
  overflow: hidden;
  border-radius: 14px;
  touch-action: manipulation;
  cursor: pointer;
  outline-offset: 3px;
  background: #91dff7;
}
.scene svg { display: block; width: 100%; }
.hint {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 4px 10px;
  flex-wrap: wrap;
  margin: 11px 5px 0;
  color: var(--mbz-muted);
  font-size: 13px;
}
.hint strong { color: var(--mbz-ink); font-size: 14px; }
.sr-only { position: absolute; clip-path: inset(50%); width: 1px; height: 1px; overflow: hidden; }
.touch { display: none; }
@media (pointer: coarse) {
  .touch { display: inline; }
  .mouse { display: none; }
}
</style>
