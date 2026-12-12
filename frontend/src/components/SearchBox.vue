<script setup>
import { ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Icon from './Icon.vue'
const route = useRoute()
const router = useRouter()
const term = ref('')
watch(
  () => route.query.q,
  (q) => (term.value = typeof q === 'string' ? q : ''),
  { immediate: true },
)
function search() {
  router.push({ path: '/courses', query: { q: term.value.trim() || undefined } })
}
</script>
<template>
  <form role="search" @submit.prevent="search" class="search">
    <input
      type="search"
      maxlength="100"
      v-model="term"
      placeholder="搜索课程或技术关键词"
      aria-label="搜索课程"
    />
    <button aria-label="搜索"><Icon name="search" :size="19" /></button>
  </form>
</template>
<style scoped>
.search {
  border: 1px solid #eeeef0;
  border-radius: 40px;
  display: flex;
  align-items: center;
  background: #f6f6f7;
  height: 40px;
}
.search:focus-within {
  border-color: var(--mbz-brand);
}
input,
button {
  outline: none;
  background: none;
  border: 0;
}
input {
  padding: 0 0 0 17px;
  min-width: 0;
  width: 100%;
  font-size: 14px;
}
input::placeholder {
  color: #878993;
}
button {
  display: grid;
  place-items: center;
  padding: 0 14px;
  height: 100%;
  color: #5c606a;
}
button:focus-visible {
  color: var(--mbz-brand);
}
</style>
