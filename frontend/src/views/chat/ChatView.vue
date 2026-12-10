<script setup>
import { ref } from 'vue'

import SalesChat from './sales.vue'
import TeachingChat from './teaching.vue'

/**
 * 对话页容器（组长维护）。
 * 营销窗口由组员 2 负责（sales.vue），答疑窗口由组员 3 负责（teaching.vue），
 * 两者共用 components/ChatPanel.vue（规划 :156）。
 */
const activeTab = ref('sales')
</script>

<template>
  <div class="chat-view">
    <el-tabs v-model="activeTab">
      <el-tab-pane label="课程咨询（营销）" name="sales">
        <SalesChat v-if="activeTab === 'sales'" />
      </el-tab-pane>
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
</style>
