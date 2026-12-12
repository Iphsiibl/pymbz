<script setup>
defineProps({ loading: Boolean, error: Object, empty: String })
defineEmits(['retry'])
</script>
<template>
  <section class="state" role="status">
    <div v-if="loading" class="busy">正在加载…</div>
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

.busy {
  display: flex;
  align-items: center;
  gap: 10px;
}
.busy::before {
  content: '';
  width: 17px;
  height: 17px;
  border: 2px solid #ffd7c0;
  border-top-color: var(--mbz-brand-dark);
  border-radius: 50%;
  animation: request-spin 0.8s linear infinite;
}
@keyframes request-spin {
  to {
    transform: rotate(360deg);
  }
}
</style>
