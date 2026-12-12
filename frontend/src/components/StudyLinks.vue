<script setup>
import Icon from './Icon.vue'
const links = [
  ['/practice', '自主练习', 'code'],
  ['/exam', '章节考试', 'note'],
  ['/analytics', '学情分析', 'chart'],
  ['/teaching', 'AI 助教', 'sparkle'],
]
</script>
<template>
  <nav aria-label="学习工具" class="shortcuts">
    <RouterLink v-for="[path, label, icon] in links" :to="path" :key="path">
      <span><Icon :name="icon" :size="21" /></span>{{ label }}<Icon name="next" :size="16" />
    </RouterLink>
  </nav>
</template>
<style scoped>
.shortcuts {
  display: grid;
  gap: var(--gap);
  grid-template-columns: repeat(4, 1fr);
}
a {
  padding: 16px;
  display: flex;
  gap: 12px;
  align-items: center;
  font-weight: 600;
  background: white;
  border: 1px solid var(--mbz-line);
  border-radius: 14px;
}
a > svg {
  margin-left: auto;
  color: var(--mbz-muted);
}
a:hover {
  color: var(--mbz-brand-dark);
  border-color: #ffac81;
}
span {
  display: grid;
  place-items: center;
  width: 38px;
  height: 38px;
  background: var(--mbz-brand-soft);
  border-radius: 11px;
  color: var(--mbz-brand-dark);
}
@media (max-width: 800px) {
  .shortcuts {
    grid-template-columns: repeat(2, 1fr);
  }
  a {
    padding: 10px;
    font-size: 14px;
    gap: 8px;
  }
}
@media (max-width: 410px) {
  a > svg {
    display: none;
  }
}
</style>
