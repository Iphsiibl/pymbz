import { createRouter, createWebHistory } from 'vue-router'

import { useAuthStore } from '@/stores/auth'

// 首页直接随入口加载，避免等入口执行后再串行拉取首页组件。
import HomeView from '@/views/home/HomeView.vue'

const CatalogView = () => import('@/views/home/CatalogView.vue')
const CourseDetailView = () => import('@/views/home/CourseDetailView.vue')
const LearnView = () => import('@/views/learn/LearnView.vue')
const MyCoursesView = () => import('@/views/mycourses/MyCoursesView.vue')

const PracticeView = () => import('@/views/practice/PracticeView.vue')
const ExamView = () => import('@/views/exam/ExamView.vue')
const preloadable = {
  practice: PracticeView,
  exam: ExamView,
  courses: CatalogView,
  'course-detail': CourseDetailView,
  learn: LearnView,
  'my-courses': MyCoursesView,
}

/** 按访问意图预加载某个热点页面；失败静默，真正跳转时仍会正常加载并展示路由错误。 */
export function preloadRoute(name) {
  return preloadable[name]?.().catch(() => {}) || Promise.resolve()
}

// 路由表由组长维护（决策 P-02 / P-03）。
// 各组员只在自己负责的 views 目录里写页面，不要改这里；要加路由先在群里说。
//
// 决策 D-19：标了 `requiresAuth` 的页面**必须先登录**，没登录跳 /login。
// 受保护页面：我的课程 / 个人中心 / 自主练习 / 章节考试 / 学情看板。
// 公开页面：首页 / 课程详情 / 对话 / 助教（游客可问）。
const routes = [
  {
    path: '/vip',
    name: 'vip',
    component: () => import('@/views/vip/VipView.vue'),
  },
  {
    path: '/admin/:section(login|courses|questions|leads|conversations|unmatched)?',
    name: 'admin',
    meta: { layout: 'admin' },
    component: () => import('@/views/admin/AdminView.vue'),
  },
  { path: '/:pathMatch(.*)*', redirect: '/' },
  {
    path: '/courses',
    name: 'courses',
    component: CatalogView,
  },
  {
    path: '/',
    name: 'home',
    component: HomeView,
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
    component: CourseDetailView,
  },
  {
    path: '/course/:courseId/learn',
    name: 'learn',
    component: LearnView,
    meta: { requiresAuth: true },
  },
  {
    path: '/my-courses',
    name: 'my-courses',
    component: MyCoursesView,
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
    component: PracticeView,
    meta: { requiresAuth: true },
  },
  {
    path: '/exam',
    name: 'exam',
    component: ExamView,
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
  scrollBehavior(to, from, saved) {
    if (saved) return saved
    return { top: 0 }
  },
})

// 未登录访问受保护页面 → 跳登录页（登录后回到原来要去的页面）
router.beforeEach((to) => {
  const auth = useAuthStore()
  if (to.name === 'chat' && to.query.admin === '1') return '/admin/leads'
  if (auth.isLoggedIn && to.meta.layout === 'auth') return '/my-courses'
  if (auth.isLoggedIn || !to.meta.requiresAuth) return true
  return { path: '/login', query: { redirect: to.fullPath } }
})

const titles = {
  vip: 'VIP 会员中心',
  admin: '管理控制台',
  home: '首页',
  courses: '课程中心',
  'course-detail': '课程详情',
  learn: '课程学习',
  login: '登录',
  register: '注册',
  'my-courses': '学习中心',
  profile: '个人中心',
  chat: '对话',
  teaching: 'AI 助教',
  practice: '自主练习',
  exam: '章节考试',
  analytics: '学情分析',
}
router.afterEach((to) => {
  document.title = (titles[to.name] || '在线编程学习') + ' · 码帮智'
})

export default router
