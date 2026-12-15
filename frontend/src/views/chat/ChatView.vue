<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'

import SalesAdmin from './SalesAdmin.vue'
import TeachingChat from './teaching.vue'

/**
 * 对话页容器（组长维护）。
 *
 * - 默认只保留「课后答疑（助教）」这一步，营销咨询已搬到首页右下角浮层（组员 2）；
 * - `?admin=1` 直接渲染销售线索后台（不新增路由，避免改 router 表）。
 */
const route = useRoute()
const isAdmin = computed(() => route.query.admin === '1')
</script>

<template>
  <div class="chat-view" :class="{ 'chat-view--wide': isAdmin }">
    <SalesAdmin v-if="isAdmin" />
    <TeachingChat v-else />
  </div>
</template>

<style scoped>
.chat-view {
  max-width: 1280px;
  margin: 0 auto;
}
.chat-view--wide {
  max-width: 1100px;
}
</style>
