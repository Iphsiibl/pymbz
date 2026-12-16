<script setup>
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import GenerationWait from '@/components/GenerationWait.vue'
import SalesAssistant from '@/components/SalesAssistant.vue'
import BrandMark from '@/components/BrandMark.vue'
import SearchBox from '@/components/SearchBox.vue'
import Icon from '@/components/Icon.vue'
import StudentAvatar from '@/components/StudentAvatar.vue'
import { useAvatarStore } from '@/stores/avatar'
import { useAuthStore } from '@/stores/auth'
const route = useRoute()
const router = useRouter()
const auth = useAuthStore()
const badge = useAvatarStore()
const expanded = ref(false)
const showSales = computed(() => ['home', 'courses', 'course-detail'].includes(route.name))
watch(
  () => route.fullPath,
  () => (expanded.value = false),
)
const nav = [
  ['/', '首页', ['home']],
  ['/courses', '课程中心', ['courses', 'course-detail']],
  ['/my-courses', '学习中心', ['my-courses', 'learn', 'profile', 'practice', 'exam', 'analytics']],
  ['/teaching', 'AI 助教', ['chat', 'teaching']],
  ['/vip', 'VIP 会员', ['vip']],
]
function logout() {
  auth.logout()
  router.replace('/')
}
</script>
<template>
  <a href="#page-main" class="skip">跳到主要内容</a>
  <header v-if="route.name !== 'learn'" @keydown.esc="expanded = false">
    <div class="shell bar">
      <RouterLink to="/" aria-label="码帮智首页"><BrandMark /></RouterLink>
      <nav :class="{ expanded }" id="main-nav">
        <RouterLink
          v-for="[path, label, names] in nav"
          :key="path"
          :to="path"
          :class="{ current: names.includes(route.name) }"
          @click="expanded = false"
        >
          <svg v-if="path === '/vip'" class="crown" viewBox="0 0 24 24" aria-hidden="true">
            <path fill="currentColor" d="m2 6 5.7 4L12 3l4.3 7L22 6l-2.5 11h-15zM5 19h14v2H5z" />
          </svg>{{ label }}
        </RouterLink>
        <SearchBox class="mobile-search" @submit="expanded = false" />
      </nav>
      <div class="account">
        <SearchBox v-if="route.name !== 'courses'" class="desktop-search" />
        <template v-if="auth.isLoggedIn">
          <RouterLink class="person" to="/profile" :aria-label="badge.isVip ? '个人中心，VIP 会员' : '个人中心'">
            <StudentAvatar />
            <span class="person-name">{{ auth.user?.displayName || '个人中心' }}</span>
          </RouterLink>
          <button class="text-link" @click="logout">退出</button>
        </template>
        <template v-else>
          <RouterLink :to="{ path: '/login', query: { redirect: route.fullPath } }"
            >登录</RouterLink
          >
          <RouterLink
            class="action"
            :to="{ path: '/register', query: { redirect: route.fullPath } }"
            >免费注册</RouterLink
          >
        </template>
        <button
          class="menu"
          aria-label="导航菜单"
          aria-controls="main-nav"
          :aria-expanded="expanded"
          @click="expanded = !expanded"
        >
          <Icon :name="expanded ? 'close' : 'menu'" :size="23" />
        </button>
      </div>
    </div>
  </header>
  <main
    id="page-main"
    tabindex="-1"
    :class="{ legacy: ['chat', 'teaching', 'practice', 'exam', 'analytics'].includes(route.name) }"
  >
    <RouterView />
  </main>
  <GenerationWait
    v-if="route.name === 'practice' || route.name === 'exam'"
    :key="route.name"
    :exam="route.name === 'exam'"
  />
  <SalesAssistant v-if="showSales" :key="auth.user?.studentId || 'guest'" />
  <footer
    :class="{ 'with-sales': showSales }"
    v-if="!['chat', 'teaching', 'learn'].includes(route.name)"
  >
    <div class="shell line spread">
      <span>码帮智 · 在线编程学习</span>
      <div class="line">
        <RouterLink to="/courses">课程中心</RouterLink
        ><RouterLink to="/my-courses">我的课程</RouterLink
        ><RouterLink to="/profile">个人中心</RouterLink>
        <RouterLink to="/admin">管理端</RouterLink>
      </div>
    </div>
  </footer>
</template>
<style scoped>
.skip {
  position: fixed;
  left: 12px;
  top: -80px;
  z-index: 1300;
  background: white;
  padding: 10px 16px;
}
.skip:focus {
  top: 12px;
}
main:focus {
  outline: none;
}
header {
  background: #ffffffed;
  backdrop-filter: blur(18px);
  border-bottom: 1px solid var(--mbz-line);
  position: sticky;
  top: 0;
  z-index: 100;
}
.bar,
.account,
nav,
nav a,
.bar > a,
.person {
  display: flex;
  align-items: center;
  white-space: nowrap;
}
.bar {
  height: 76px;
  gap: clamp(28px, 4.3vw, 64px);
}
nav {
  height: 100%;
  gap: clamp(22px, 2.55vw, 38px);
  font-weight: 500;
  font-size: 16px;
}
nav a {
  height: 100%;
  position: relative;
}
nav a.current,
nav a:hover,
.account > a:not(.action):hover,
footer a:hover {
  color: var(--mbz-brand-dark);
}
nav a.current {
  font-weight: bold;
}
nav a {
  transition: color 0.18s;
}
.current::after {
  content: '';
  position: absolute;
  bottom: 12px;
  left: calc(50% - 12px);
  width: 24px;
  height: 3px;
  border-radius: 4px;
  background: currentColor;
}
.account {
  margin-left: auto;
  gap: 22px;
  font-weight: 500;
}
.person {
  gap: 10px;
  min-height: 46px;
}
.person-name {
  max-width: 8em;
  text-overflow: ellipsis;
  overflow: hidden;
}
.account .action {
  min-height: 39px;
  padding: 0 19px;
  border-radius: 24px;
}
.desktop-search {
  width: clamp(185px, 19vw, 270px);
  margin-right: 8px;
}
.menu,
.mobile-search {
  display: none;
}
main {
  min-height: calc(100vh - 176px);
}
.legacy {
  padding: 24px var(--gutter);
  margin: auto;
  max-width: 1380px;
}
footer {
  border-top: 1px solid var(--mbz-line);
  padding: 28px 0;
  color: var(--mbz-muted);
  font-size: 14px;
}
footer.with-sales {
  padding-bottom: calc(86px + env(safe-area-inset-bottom));
}
footer .line .line {
  gap: 24px;
}
.crown { width: 20px; margin-right: 5px; color: #c87712; }
@media (max-width: 1290px) {
  .desktop-search {
    display: none;
  }
}
@media (max-width: 925px) {
  .bar {
    height: 64px;
    gap: 12px;
  }
  .account {
    gap: 14px;
    font-size: 14px;
  }
  .account .action {
    padding-inline: 14px;
    min-height: 35px;
  }
  nav {
    display: none;
    position: absolute;
    left: 0;
    top: 100%;
    height: auto;
    background: white;
    width: 100%;
    padding: 12px var(--gutter) 20px;
    box-shadow: var(--mbz-shadow-md);
  }
  .expanded {
    display: grid;
    gap: 4px;
    animation: reveal 0.2s var(--ease-out);
  }
  .mobile-search {
    display: flex;
    margin-top: 10px;
  }
  nav a {
    padding: 9px 0;
  }
  nav a {
    transition: color 0.18s;
  }
  .current::after {
    display: none;
  }
  .menu {
    display: flex;
    border: none;
    background: none;
    padding: 5px 0 5px 4px;
  }
  .legacy {
    padding: 14px 10px;
  }
}
@media (min-width: 926px) and (max-width: 1060px), (min-width: 1291px) and (max-width: 1360px) {
  .bar, nav { gap: 20px; }
  .account { gap: 14px; }
}
@media (max-width: 440px), (min-width: 926px) and (max-width: 980px) {
  .person-name { display: none; }
}
@media (max-width: 380px) {
  .account {
    gap: 9px;
  }
}
</style>
