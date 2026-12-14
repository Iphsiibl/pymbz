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

const route = useRoute()
const router = useRouter()
const waiting = ref(false)
const failed = ref('')
let pending
let timer
let preloadTimer
const nextPages = {
  login: ['home', 'courses', 'my-courses'],
  register: ['home', 'courses', 'my-courses'],
  home: ['courses', 'course-detail', 'learn'],
  courses: ['course-detail', 'learn'],
  'course-detail': ['learn'],
  'my-courses': ['learn'],
}
function schedulePreload(name) {
  clearTimeout(preloadTimer)
  const names = nextPages[name]
  if (!names) return
  // 等首屏数据与图片先开始加载；预取只影响下一次跳转，不占用首屏关键路径。
  preloadTimer = setTimeout(() => {
    for (const next of names) preloadRoute(next)
  }, 1200)
}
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
const afterPreload = router.afterEach((to) => schedulePreload(to.name))
const onError = router.onError((error, to) => {
  finish(to)
  if (!pending) failed.value = router.resolve(to).href
})
onUnmounted(() => {
  clearTimeout(timer)
  clearTimeout(preloadTimer)
  before()
  after()
  afterPreload()
  onError()
})
router.isReady().then(() => schedulePreload(router.currentRoute.value.name))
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
