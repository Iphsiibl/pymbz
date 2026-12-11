<script setup>
/** 品牌标识（组长维护）：几何叶形标记 + 中文字标。 */
</script>

<template>
  <span class="brand-mark">
    <svg viewBox="0 0 32 32" width="30" height="30" aria-hidden="true">
      <path d="M16 2 30 9.5 16 17 2 9.5 16 2Z" fill="currentColor" opacity="0.9" />
      <path d="M2 15.5 16 23l14-7.5V25L16 32 2 25v-9.5Z" fill="currentColor" opacity="0.55" />
    </svg>
    <span class="brand-mark__text">码帮智</span>
  </span>
</template>

<style scoped>
.brand-mark {
  display: inline-flex;
  align-items: center;
  gap: 10px;
  color: var(--mbz-brand);
}

.brand-mark__text {
  font-size: 19px;
  font-weight: 700;
  letter-spacing: 1px;
  color: var(--mbz-ink);
}
</style>
