<script setup>
/**
 * 根组件：按路由 meta.layout 选布局。
 *
 * - 默认 AppLayout：顶部导航 + 内容区（首页 / 对话 / 练习 / 考试 / 学情）；
 * - auth 布局 AuthLayout：无顶部导航的整屏页（登录页）。
 */
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import AppLayout from '@/layouts/AppLayout.vue'
import AuthLayout from '@/layouts/AuthLayout.vue'

const route = useRoute()
const layout = computed(() => (route.meta.layout === 'auth' ? AuthLayout : AppLayout))
</script>

<template>
  <component :is="layout" />
</template>
