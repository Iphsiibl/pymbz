import { createRouter, createWebHistory } from 'vue-router'

// 路由表由组长维护（决策 P-02 / P-03）。
// 各组员只在自己负责的 views 目录里写页面，不要改这里；要加路由先在群里说。
const routes = [
  { path: '/', redirect: '/chat' },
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
