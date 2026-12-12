<script setup>
import { computed, ref } from 'vue'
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
const activeTab = ref('teaching')
</script>

<template>
  <div class="chat-view" :class="{ 'chat-view--wide': isAdmin }">
    <SalesAdmin v-if="isAdmin" />
    <el-tabs v-else v-model="activeTab">
      <el-tab-pane label="课后答疑（助教）" name="teaching">
        <TeachingChat v-if="activeTab === 'teaching'" />
      </el-tab-pane>
    </el-tabs>
  </div>
</template>

<style scoped>
.chat-view {
  max-width: 900px;
  margin: 0 auto;
}
.chat-view--wide {
  max-width: 1100px;
}
</style>
