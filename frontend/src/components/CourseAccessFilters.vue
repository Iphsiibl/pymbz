<script setup>
defineProps({ scope: String, study: Boolean, disabled: Boolean })
defineEmits(['change'])
</script>
<template>
  <div class="filters" role="group" aria-label="课程权限筛选">
    <button v-for="[key, label] in [
      ['all', study ? '全部课程' : '全部可用'],
      ['purchase', '永久购买'],
      ['vip', 'VIP 畅学'],
      ...(study ? [['recent', '最近学习']] : []),
    ]" :key="key" type="button" :disabled="disabled" :aria-pressed="scope === key" @click="$emit('change', key)">{{ label }}</button>
  </div>
</template>
<style scoped>
.filters { display:flex; gap:6px; flex-wrap:wrap; }
button { border:1px solid var(--mbz-line); border-radius:99px; background:white; padding:7px 15px; font-size:14px; color:var(--mbz-muted); transition:background .18s,color .18s }
button:hover,button[aria-pressed=true] { background:var(--mbz-brand-soft); color:var(--mbz-brand-dark); border-color:#ffccad; }
button[aria-pressed=true] {font-weight:650}
@media(max-width:560px){button{padding:7px 10px;font-size:13px}}
</style>
