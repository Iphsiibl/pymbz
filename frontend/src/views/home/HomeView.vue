<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import * as catalog from '@/api/catalog'
import { fetchLearningCourses } from '@/api/vip'
import { useAuthStore } from '@/stores/auth'
import { directionStats, loadHomePage, toolCourses } from './home.js'
import { useRequest } from '@/composables/useRequest'
import { useEntitlementExpiry } from '@/composables/useEntitlementExpiry'
import HeroSection from './components/HeroSection.vue'
import DirectionsSection from './components/DirectionsSection.vue'
import AiPartnerSection from './components/AiPartnerSection.vue'
import LearningFlow from './components/LearningFlow.vue'
import './home.css'

const auth = useAuthStore()
const root = ref(null)

const { data, loading, error, retry } = useRequest(
  () => null,
  () => loadHomePage(catalog),
)
const courses = computed(() => data.value?.items || [])
const subjects = computed(() => data.value?.subjects || [])
const stats = computed(() => directionStats(courses.value))
const tools = computed(() => toolCourses(courses.value))

// 最近记录可能包含已到期的 VIP 课程。保持与学习中心相同的权限更新时机。
const history = useRequest(
  () => auth.isLoggedIn && auth.studentId,
  (id) => (id ? fetchLearningCourses({ scope: 'recent', page: 1, pageSize: 1 }) : null),
)
const recent = computed(() => history.data.value?.items?.[0])
useEntitlementExpiry(() => history.data.value?.vip, history.retry)

let observer
onMounted(() => {
  if (!window.IntersectionObserver || window.matchMedia('(prefers-reduced-motion: reduce)').matches)
    return
  observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (!entry.isIntersecting) continue
        entry.target.classList.add('in')
        observer.unobserve(entry.target)
      }
    },
    { threshold: 0, rootMargin: '0px 0px -40px' },
  )
  for (const el of root.value?.querySelectorAll('.home-reveal') || []) observer.observe(el)
})
onBeforeUnmount(() => observer?.disconnect())
</script>

<template>
  <div class="home" ref="root">
    <HeroSection :user="auth.user" :recent="recent" :recent-loading="history.loading.value" />

    <div class="home-reveal">
      <DirectionsSection
        :loaded="!!data"
        :loading="loading"
        :error="!!error"
        :stats="stats"
        :subjects="subjects"
        :tools="tools"
        @retry="retry"
      />
    </div>

    <div class="home-reveal">
      <AiPartnerSection />
    </div>

    <div class="home-reveal">
      <LearningFlow />
    </div>

    <div v-if="!auth.isLoggedIn" class="home-wrap home-join">
      还没有账号？<RouterLink to="/register">免费注册</RouterLink>，或<RouterLink to="/login"
        >登录</RouterLink
      >后开始学习，进度会自动保存。
    </div>
  </div>
</template>

<style scoped>
.home-join {
  margin: 0 auto clamp(36px, 4.5vw, 64px);
  text-align: center;
  color: var(--h-ink-soft);
  font-size: 14px;
}

.home-join a {
  color: var(--h-brand-deep);
  font-weight: 700;
  text-decoration: underline;
  text-underline-offset: 3px;
}
</style>
