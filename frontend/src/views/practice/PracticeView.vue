<script setup>
/**
 * 自主练习页 —— 负责人：组员 1
 *
 * TODO（组员 1）：
 * 1. 选课程 → 拉 available-videos → 勾选视频
 * 2. 前端按 durationSeconds 累加校验 45–120 分钟（决策 D-01），不通过则拦截并提示差额
 * 3. 只提交 videos[].videoId 调 generate（**不要拼 courseDocument**，决策 D-18）
 * 4. 逐题作答（按 type 渲染四种题型）→ 提交调 grade → 展示 totalScore / fullScore 与逐题结果
 * 5. 历史列表与回顾页
 * 契约见 docs/契约/API契约.md §2.6 / §2.7 / §2.8 / §2.10 / §2.11
 */
</script>

<template>
  <div class="placeholder">
    <h2>自主练习</h2>
    <p>TODO（组员 1）：选视频 → 出题 → 作答 → 判分 → 历史</p>
  </div>
</template>

<style scoped>
.placeholder {
  max-width: 900px;
  margin: 0 auto;
  color: #6b7280;
}
</style>
