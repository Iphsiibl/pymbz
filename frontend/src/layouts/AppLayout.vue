<script setup>
import { RouterLink, RouterView, useRoute } from 'vue-router'

const route = useRoute()

const navItems = [
  { to: '/chat', label: '对话' },
  { to: '/practice', label: '自主练习' },
  { to: '/exam', label: '章节考试' },
  { to: '/analytics', label: '学情看板' },
]
</script>

<template>
  <div class="app-layout">
    <header class="app-header">
      <span class="brand">码帮智 · 教育智能体平台</span>
      <nav class="nav">
        <RouterLink
          v-for="item in navItems"
          :key="item.to"
          :to="item.to"
          class="nav-link"
          :class="{ active: route.path.startsWith(item.to) }"
        >
          {{ item.label }}
        </RouterLink>
      </nav>
    </header>
    <main class="app-main">
      <RouterView />
    </main>
  </div>
</template>

<style scoped>
.app-layout {
  min-height: 100vh;
  display: flex;
  flex-direction: column;
}
.app-header {
  display: flex;
  align-items: center;
  gap: 24px;
  padding: 12px 24px;
  border-bottom: 1px solid #e5e7eb;
}
.brand {
  font-weight: 600;
}
.nav {
  display: flex;
  gap: 16px;
}
.nav-link {
  color: #4b5563;
  text-decoration: none;
}
.nav-link.active {
  color: #2563eb;
  font-weight: 600;
}
.app-main {
  flex: 1;
  padding: 24px;
}
</style>
