<script setup>
/**
 * 根组件：按路由 meta.layout 选布局。
 *
 * - 默认 AppLayout：顶部导航 + 内容区（首页 / 对话 / 练习 / 考试 / 学情）；
 * - auth 布局 AuthLayout：无顶部导航的整屏页（登录页）。
 */
import { computed, onUnmounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import AppLayout from '@/layouts/AppLayout.vue'
import AuthLayout from '@/layouts/AuthLayout.vue'
import { preloadRoute } from '@/router'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const waiting = ref(false)
const failed = ref('')
let pending
let timer
// 仅在用户接近链接时预热。访客不下载受保护的学习页，弱网保留带宽给当前页。
const auth = useAuthStore()
let preloadTimer
function prepareLink(event) {
  const link = event.target.closest?.('a[href]')
  if (!link || link.origin !== location.origin || link.target || link.hasAttribute('download')) return
  const network = navigator.connection
  if (network?.saveData || ['slow-2g', '2g'].includes(network?.effectiveType)) return
  const target = router.resolve(link.pathname)
  if (target.name === route.name || (target.meta.requiresAuth && !auth.isLoggedIn)) return
  clearTimeout(preloadTimer)
  if (event.type === 'pointerover') {
    preloadTimer = setTimeout(() => {
      if (link.matches(':hover')) preloadRoute(target.name)
    }, 100)
  } else preloadRoute(target.name)
}
const intents = ['pointerover', 'focusin', 'pointerdown']
for (const type of intents) document.addEventListener(type, prepareLink)
function finish(to) {
  if (pending && pending !== to) return
  clearTimeout(timer)
  pending = null
  waiting.value = false
}
const before = router.beforeEach((to) => {
  clearTimeout(timer)
  pending = to
  failed.value = ''
  timer = setTimeout(() => (waiting.value = true), 160)
})
const after = router.afterEach(finish)
const onError = router.onError((error, to) => {
  finish(to)
  if (!pending) failed.value = router.resolve(to).href
})
onUnmounted(() => {
  clearTimeout(timer)
  clearTimeout(preloadTimer)
  before()
  after()
  for (const type of intents) document.removeEventListener(type, prepareLink)
  onError()
})
const layout = computed(() => (route.meta.layout === 'auth' ? AuthLayout : AppLayout))
</script>

<template>
  <div v-if="waiting" role="status" class="loading-bar" aria-label="页面加载中"></div>
  <div v-if="failed" role="alert" class="route-error">
    页面加载失败，<a :href="failed">重新加载</a>
  </div>
  <RouterView v-if="route.meta.layout === 'admin'" />
  <component v-else :is="layout" />
</template>
<style scoped>
.loading-bar,
.route-error {
  position: fixed;
  z-index: 3000;
  top: 0;
  left: 0;
}
.loading-bar {
  height: 3px;
  width: 100%;
  transform-origin: left;
  background: var(--mbz-brand);
  animation: wait-page 5s ease-out forwards;
}
@keyframes wait-page {
  from {
    transform: scaleX(0.06);
  }
  to {
    transform: scaleX(0.9);
  }
}
.route-error {
  top: 16px;
  left: 50%;
  transform: translateX(-50%);
  white-space: nowrap;
  background: var(--mbz-ink);
  color: white;
  border-radius: 12px;
  padding: 10px 16px;
}
.route-error a {
  text-decoration: underline;
}
</style>
