<script setup>
defineProps({ count: { type: Number, default: 8 } })
</script>
<template>
  <div class="card-grid" role="status" aria-label="正在加载课程">
    <div class="placeholder" v-for="i in count" :key="i" aria-hidden="true">
      <div class="image"></div>
      <div class="title"></div>
      <div class="info"></div>
    </div>
  </div>
</template>
<style scoped>
.placeholder {
  overflow: hidden;
  border-radius: var(--mbz-radius-md);
  background: white;
  box-shadow: var(--mbz-shadow-sm);
}
.placeholder > div {
  background: linear-gradient(105deg, #f0efed 35%, #faf9f7 50%, #f0efed 65%) 100% 0 / 260% 100%;
  animation: shimmer 1.55s ease-in-out infinite;
}
.image {
  aspect-ratio: 16/9;
}
.title,
.info {
  margin: 20px 16px;
  height: 17px;
  border-radius: 6px;
  width: 70%;
}
.info {
  height: 12px;
  width: 48%;
}
@keyframes shimmer {
  to {
    background-position: 0 0;
  }
}
@media (prefers-reduced-motion: reduce) {
  .placeholder > div {
    animation: none;
  }
}
</style>
