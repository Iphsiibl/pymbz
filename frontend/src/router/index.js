import { createRouter, createWebHistory } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

// 路由表由组长维护（决策 P-02 / P-03）。
// 各组员只在自己负责的 views 目录里写页面，不要改这里；要加路由先在群里说。
//
// 决策 D-19：标了 `requiresAuth` 的页面**必须先登录**，没登录跳 /login。
// 受保护页面：我的课程 / 个人中心 / 自主练习 / 章节考试 / 学情看板。
// 公开页面：首页 / 课程详情 / 对话 / 助教（游客可问）。
const routes = [
  {
    path: '/',
    name: 'home',
    component: () => import('@/views/home/HomeView.vue'),
    meta: { fullBleed: true },
  },
  {
    path: '/login',
    name: 'login',
    component: () => import('@/views/auth/LoginView.vue'),
    meta: { layout: 'auth' },
  },
  {
    // 学员自助注册（决策 D-21）：公开页面，从登录页「立即注册」进入
    path: '/register',
    name: 'register',
    component: () => import('@/views/auth/RegisterView.vue'),
    meta: { layout: 'auth' },
  },
  {
    path: '/course/:courseId',
    name: 'course-detail',
    component: () => import('@/views/home/CourseDetailView.vue'),
    meta: { fullBleed: true },
  },
  {
    path: '/my-courses',
    name: 'my-courses',
    component: () => import('@/views/mycourses/MyCoursesView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/profile',
    name: 'profile',
    component: () => import('@/views/profile/ProfileView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/chat',
    name: 'chat',
    component: () => import('@/views/chat/ChatView.vue'),
  },
  {
    // 智能助教单独入口：直接渲染组员 3 的助教窗口（不再经过 ChatView 的 tab）
    path: '/teaching',
    name: 'teaching',
    component: () => import('@/views/chat/teaching.vue'),
  },
  {
    path: '/practice',
    name: 'practice',
    component: () => import('@/views/practice/PracticeView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/exam',
    name: 'exam',
    component: () => import('@/views/exam/ExamView.vue'),
    meta: { requiresAuth: true },
  },
  {
    path: '/analytics',
    name: 'analytics',
    component: () => import('@/views/analytics/AnalyticsView.vue'),
    meta: { requiresAuth: true },
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

// 未登录访问受保护页面 → 跳登录页（登录后回到原来要去的页面）
router.beforeEach((to) => {
  if (!to.meta?.requiresAuth) return true
  const auth = useAuthStore()
  if (auth.isLoggedIn) return true
  return { path: '/login', query: { redirect: to.fullPath } }
})

export default router
