<script setup>
defineProps({ loading: Boolean, error: Object, empty: String })
defineEmits(['retry'])
</script>
<template>
  <section class="state" role="status">
    <template v-if="loading">正在加载…</template>
    <template v-else-if="error"
      >暂时无法加载，请稍后重试。<button class="action secondary" @click="$emit('retry')">
        重新加载
      </button></template
    >
    <template v-else>{{ empty }}<slot /></template>
  </section>
</template>
<style scoped>
.state {
  display: grid;
  min-height: 210px;
  place-content: center;
  justify-items: center;
  gap: 16px;
  color: var(--mbz-muted);
  text-align: center;
}
</style>
