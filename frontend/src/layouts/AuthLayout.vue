<script setup>
/**
 * 整屏布局（登录页用，组长维护）：不带顶部导航，内容铺满一屏。
 * 视觉基准：docs/设计稿/login-mockup.jpg。
 */
import { RouterView } from 'vue-router'
</script>

<template>
  <div class="auth-layout">
    <RouterView />
  </div>
</template>

<style scoped>
.auth-layout {
  min-height: 100vh;
  background: var(--mbz-bg);
}
</style>
