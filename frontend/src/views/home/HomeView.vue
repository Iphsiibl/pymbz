<script setup>
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import * as catalog from '@/api/catalog'
import { fetchLearningCourses } from '@/api/vip'
import { useAuthStore } from '@/stores/auth'
import { directionStats, homeFeatured, loadHomeCourses, toolCourses } from './home.js'
import { useRequest } from '@/composables/useRequest'
import { useEntitlementExpiry } from '@/composables/useEntitlementExpiry'
import HeroSection from './components/HeroSection.vue'
import DirectionsSection from './components/DirectionsSection.vue'
import AiPartnerSection from './components/AiPartnerSection.vue'
import FeaturedCourses from './components/FeaturedCourses.vue'
import LearningFlow from './components/LearningFlow.vue'
import ClosingSection from './components/ClosingSection.vue'
import './home.css'

const auth = useAuthStore()
const root = ref(null)

const { data, loading, error, retry } = useRequest(
  () => null,
  () => loadHomeCourses(catalog),
)
const courses = computed(() => data.value || [])
const stats = computed(() => directionStats(courses.value))
const tools = computed(() => toolCourses(courses.value))
const featured = computed(() => homeFeatured(courses.value))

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
      <DirectionsSection :loaded="!!data" :stats="stats" :tools="tools" />
    </div>

    <div class="home-reveal">
      <AiPartnerSection />
    </div>

    <div class="home-reveal">
      <FeaturedCourses v-if="!loading && !error" :main="featured.main" :rest="featured.rest" />
      <section v-else class="home-wrap featured-skeleton" aria-live="polite">
        <p v-if="error" class="error">
          课程暂时加载失败。<button class="retry" @click="retry">重新加载</button>
        </p>
        <div v-else class="skeleton-grid" role="status" aria-label="正在加载课程">
          <div class="sk-main"></div>
          <div class="sk-side"><i></i><i></i><i></i></div>
        </div>
      </section>
    </div>

    <div class="home-reveal">
      <LearningFlow />
    </div>

    <div class="home-reveal">
      <ClosingSection :logged-in="auth.isLoggedIn" />
    </div>
  </div>
</template>

<style scoped>
.featured-skeleton {
  padding: clamp(56px, 7vw, 104px) 0 clamp(32px, 4vw, 56px);
}

.skeleton-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.32fr) minmax(0, 1fr);
  gap: 22px;
}

.sk-main,
.sk-side i {
  border-radius: var(--h-radius);
  background: linear-gradient(100deg, #fff 30%, #fff4e8 50%, #fff 70%);
  background-size: 200% 100%;
  animation: sk 1.4s linear infinite;
}

.sk-main {
  min-height: 420px;
}

.sk-side {
  display: grid;
  gap: 16px;
}

.sk-side i {
  min-height: 120px;
  border-radius: 22px;
}

@keyframes sk {
  to {
    background-position: -200% 0;
  }
}

.error {
  padding: 28px;
  border-radius: var(--h-radius);
  background: #fff;
  border: 1px solid var(--h-line);
  color: var(--h-ink-soft);
}

.retry {
  margin-left: 8px;
  border: 0;
  background: none;
  min-height: 44px;
  color: var(--h-brand-deep);
  font-weight: 700;
  text-decoration: underline;
}

@media (max-width: 1040px) {
  .skeleton-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .sk-main {
    min-height: 260px;
  }
}

@media (prefers-reduced-motion: reduce) {
  .sk-main,
  .sk-side i {
    animation: none;
  }
}
</style>
