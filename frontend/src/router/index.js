import { createRouter, createWebHistory } from 'vue-router'

// 路由表由组长维护（决策 P-02 / P-03）。
// 各组员只在自己负责的 views 目录里写页面，不要改这里；要加路由先在群里说。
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
    path: '/course/:courseId',
    name: 'course-detail',
    component: () => import('@/views/home/CourseDetailView.vue'),
    meta: { fullBleed: true },
  },
  {
    path: '/my-courses',
    name: 'my-courses',
    component: () => import('@/views/mycourses/MyCoursesView.vue'),
  },
  {
    path: '/profile',
    name: 'profile',
    component: () => import('@/views/profile/ProfileView.vue'),
  },
  {
    path: '/chat',
    name: 'chat',
    component: () => import('@/views/chat/ChatView.vue'),
  },
  {
    path: '/practice',
    name: 'practice',
    component: () => import('@/views/practice/PracticeView.vue'),
  },
  {
    path: '/exam',
    name: 'exam',
    component: () => import('@/views/exam/ExamView.vue'),
  },
  {
    path: '/analytics',
    name: 'analytics',
    component: () => import('@/views/analytics/AnalyticsView.vue'),
  },
]

export default createRouter({
  history: createWebHistory(),
  routes,
})
