<script setup>
import { computed, defineAsyncComponent, ref, watch } from 'vue'
import { usePendingPost } from '@/api/http'
import { activeGenerations } from '@/utils/generationStatus'
import { generationWaitHint } from '@/utils/practiceSession'
import Icon from './Icon.vue'

const props = defineProps({ exam: Boolean })
const StarCatch = defineAsyncComponent(() => import('./StarCatch.vue'))
const AdventureRun = defineAsyncComponent(() => import('./AdventureRun.vue'))
const sessionType = computed(() => (props.exam ? 'chapter_exam' : 'practice'))
const pending = usePendingPost(props.exam ? '/practice/chapter-exam' : '/practice/generate')
const activeTask = computed(() => activeGenerations[sessionType.value])
// 发起请求的瞬间由 pending 驱动；接口返回 practiceId 后由后台任务标记接管，
// 两者共同保持等待面板可见，直到题目就绪或失败（决策 D-26）。
const busy = computed(() => pending.value || Boolean(activeTask.value))
const gameMode = ref('stars')
const lastGame = ref('adventure')
const gameComponent = computed(() => (gameMode.value === 'stars' ? StarCatch : AdventureRun))
const gameName = computed(() => (gameMode.value === 'stars' ? '接星星' : '小码闯关'))
function switchGame() {
  gameMode.value = gameMode.value === 'stars' ? 'adventure' : 'stars'
  lastGame.value = gameMode.value
}
const visible = ref(false)
const folded = ref(false)
const seconds = ref(0)
const elapsed = computed(() => {
  const minutes = Math.floor(seconds.value / 60)
  const remainder = seconds.value % 60
  return [minutes, remainder].map((part) => String(part).padStart(2, '0')).join(':')
})

watch(busy, (isBusy, _, cleanup) => {
  visible.value = false
  if (!isBusy) return
  const startedAt = Number(activeTask.value?.startedAt) || Date.now()
  const start = startedAt <= Date.now() ? startedAt : Date.now()
  seconds.value = Math.max(0, Math.floor((Date.now() - start) / 1000))
  gameMode.value = lastGame.value === 'stars' ? 'adventure' : 'stars'
  lastGame.value = gameMode.value
  folded.value = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  // 快速返回不闪屏，收起也不影响请求或计时。
  const delay = setTimeout(() => { visible.value = true }, 900)
  const timer = setInterval(() => { seconds.value = Math.max(0, Math.floor((Date.now() - start) / 1000)) }, 1000)
  cleanup(() => {
    clearTimeout(delay)
    clearInterval(timer)
  })
})
</script>

<template>
  <aside v-if="visible" class="wait" :class="{ folded }" aria-label="出题等待" @keydown.esc="folded = true">
    <div class="head">
      <span class="spinner" aria-hidden="true"></span>
      <strong role="status">{{ exam ? '正在生成章节试卷' : '正在生成练习题' }}</strong>
      <span class="elapsed" aria-label="已等待">{{ elapsed }}</span>
      <button type="button" :aria-expanded="!folded" @click="folded = !folded">
        <Icon :name="folded ? 'sparkle' : 'next'" :size="16" />{{ folded ? gameName : '收起' }}
      </button>
    </div>
    <template v-if="!folded">
      <p>题目准备好后会自动进入答题页。等待期间可以换一个小游戏。</p>
      <p class="hint" role="note">{{ generationWaitHint(sessionType) }}</p>
      <button class="game-switch" type="button" @click="switchGame">
        <Icon name="sparkle" :size="15" />切换到{{ gameMode === 'stars' ? '小码闯关' : '接星星' }}
      </button>
    </template>
    <component :is="gameComponent" :key="gameMode" v-show="!folded" :paused="folded" />
  </aside>
</template>

<style scoped>
.wait {
  position: fixed;
  z-index: 1100;
  inset: 0;
  margin: auto;
  width: min(508px, calc(100vw - 24px));
  height: fit-content;
  max-height: calc(100dvh - 24px);
  overflow: auto;
  padding: 18px 14px 14px;
  background: white;
  border: 1px solid var(--mbz-line);
  border-radius: 22px;
  box-shadow: 0 24px 80px #11193936, 0 6px 20px #11193912;
}
.head, button {
  display: flex;
  align-items: center;
  gap: 9px;
}
.head { margin: 0 6px; }
strong { font-size: 17px; line-height: 1.4; }
.spinner {
  width: 17px;
  height: 17px;
  border-radius: 50%;
  border: 3px solid #ffe2cc;
  border-top-color: var(--mbz-brand);
  flex: none;
}
@media (prefers-reduced-motion: no-preference) {
  .spinner { animation: spin 1s linear infinite; }
  @keyframes spin { to { transform: rotate(1turn); } }
}
.elapsed {
  color: var(--mbz-muted);
  font-variant-numeric: tabular-nums;
  font-size: 14px;
}
button {
  margin-left: auto;
  padding: 6px 10px;
  gap: 4px;
  flex: none;
  font-size: 13px;
  font-weight: 600;
  color: var(--mbz-muted);
  background: var(--mbz-bg);
  border: none;
  border-radius: 999px;
}
button:hover, button:focus-visible, .folded button {
  background: var(--mbz-brand-soft);
  color: var(--mbz-brand-dark);
}
.wait:not(.folded) button svg { transform: rotate(90deg); }
p { margin: 2px 6px 8px; font-size: 13px; color: var(--mbz-muted); }
p.hint { color: var(--mbz-brand-dark); }
.game-switch {
  margin: 0 6px 12px;
  padding: 6px 10px;
  color: var(--mbz-brand-dark);
  background: var(--mbz-brand-soft);
  border: 1px solid #ffd4bd;
}
.game-switch:hover,
.game-switch:focus-visible {
  background: #ffe3d4;
}
.folded {
  inset: auto 16px max(16px, env(safe-area-inset-bottom)) auto;
  width: fit-content;
  max-width: calc(100vw - 32px);
  padding: 8px 4px 8px 10px;
  border-radius: 26px;
}
.folded strong { font-size: 14px; }
@media (max-width: 420px) {
  .head { gap: 6px; margin: 0 2px; }
  strong { font-size: 15px; }
  button { padding: 6px 8px; }
  .elapsed { font-size: 12px; }
  p { margin-left: 2px; }
}
</style>
