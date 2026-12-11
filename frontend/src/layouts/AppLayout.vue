<script setup>
/**
 * 主布局：顶部导航 + 内容区（组长维护）。
 *
 * 视觉基准：docs/设计稿/home-mockup.jpg 的顶部导航。
 * 右侧在未登录时显示「登录 / 免费试听」，登录后显示当前演示账号与退出按钮。
 */
import { computed } from 'vue'
import { RouterLink, RouterView, useRoute, useRouter } from 'vue-router'

import BrandMark from '@/components/BrandMark.vue'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const navItems = [
  { to: '/', label: '首页', exact: true },
  { to: '/chat', label: '对话' },
  { to: '/practice', label: '自主练习' },
  { to: '/exam', label: '章节考试' },
  { to: '/analytics', label: '学情看板' },
  { to: '/my-courses', label: '我的课程' },
  { to: '/profile', label: '个人中心' },
]

const isFlush = computed(() => route.meta.fullBleed === true)

function isActive(item) {
  return item.exact ? route.path === item.to : route.path.startsWith(item.to)
}

function logout() {
  auth.logout()
  router.push('/')
}
</script>

<template>
  <div class="app-layout">
    <header class="app-header">
      <RouterLink to="/" class="brand-link" aria-label="码帮智 首页">
        <BrandMark />
      </RouterLink>

      <nav class="nav">
        <RouterLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="nav-link"
          :class="{ active: isActive(item) }"
        >
          {{ item.label }}
        </RouterLink>
      </nav>

      <div class="actions">
        <template v-if="auth.isLoggedIn">
          <span class="user-chip" :title="auth.user?.displayName">
            <span class="user-chip__dot" />
            {{ auth.user?.displayName || auth.user?.username }}
          </span>
          <button class="btn btn--ghost" type="button" @click="logout">退出</button>
        </template>
        <template v-else>
          <RouterLink to="/login" class="btn btn--ghost">登录</RouterLink>
          <RouterLink to="/login" class="btn btn--solid">免费试听</RouterLink>
        </template>
      </div>
    </header>

    <main class="app-main" :class="{ 'app-main--flush': isFlush }">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.app-layout {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
  background: var(--mbz-bg);
}

.app-header {
  display: flex;
  align-items: center;
  gap: 32px;
  padding: 14px 40px;
  background: var(--mbz-surface);
  border-bottom: 1px solid var(--mbz-line);
  position: sticky;
  top: 0;
  z-index: 20;
}

.brand-link {
  display: inline-flex;
  align-items: center;
}

.nav {
  display: flex;
  align-items: center;
  gap: 30px;
  flex: 1;
}

.nav-link {
  color: var(--mbz-muted);
  font-size: 15px;
  padding: 6px 2px;
  border-bottom: 2px solid transparent;
  transition: color 0.2s ease, border-color 0.2s ease;
}

.nav-link:hover {
  color: var(--mbz-ink);
}

.nav-link.active {
  color: var(--mbz-ink);
  font-weight: 600;
  border-bottom-color: var(--mbz-brand);
}

.actions {
  display: flex;
  align-items: center;
  gap: 12px;
}

.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 38px;
  padding: 0 20px;
  border-radius: 999px;
  font-size: 14px;
  cursor: pointer;
  border: 1px solid transparent;
  transition: all 0.2s ease;
}

.btn--ghost {
  background: var(--mbz-surface);
  border-color: var(--mbz-brand);
  color: var(--mbz-brand);
}

.btn--ghost:hover {
  background: var(--mbz-brand-soft);
}

.btn--solid {
  background: var(--mbz-brand);
  color: #fff;
}

.btn--solid:hover {
  background: var(--mbz-brand-dark);
}

.user-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 38px;
  padding: 0 16px;
  border-radius: 999px;
  background: var(--mbz-brand-soft);
  color: var(--mbz-brand);
  font-size: 14px;
}

.user-chip__dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--mbz-sand);
}

.app-main {
  flex: 1;
}

.app-main--flush {
  padding: 0;
}

@media (max-width: 900px) {
  .app-header {
    padding: 12px 20px;
    gap: 16px;
  }

  .nav {
    gap: 16px;
    overflow-x: auto;
  }

  .nav-link {
    white-space: nowrap;
  }
}
</style>
