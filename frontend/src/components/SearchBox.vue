<script setup>
import { computed, nextTick, ref, useId, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { fetchCourses } from '@/api/catalog'
import { cover } from '@/utils/courses'
import Icon from './Icon.vue'
const props = defineProps({ catalog: Boolean })
const route = useRoute()
const router = useRouter()
const term = ref('')
watch(
  () => route.query.q,
  (q) => (term.value = typeof q === 'string' ? q : ''),
  { immediate: true },
)
const listId = useId()
const scope = computed(() => {
  if (!props.catalog) return {}
  const { level1, level2 } = route.query
  return { level1, level2 }
})
const focused = ref(false)
const results = ref([])
const active = ref(-1)
const visible = computed(() => focused.value && results.value.length > 0)
watch([term, focused], ([text, showing], _, cleanup) => {
  active.value = -1
  results.value = []
  if (!showing || !text.trim()) return
  let current = true
  const timer = setTimeout(async () => {
    try {
      const { items } = await fetchCourses({ ...scope.value, keyword: text.trim(), pageSize: 5 })
      if (current) results.value = items
    } catch {
      // 联想不可用时仍允许通过回车搜索。
    }
  }, 240)
  cleanup(() => {
    current = false
    clearTimeout(timer)
  })
})
function move(step) {
  if (!visible.value) return
  const n = results.value.length
  active.value = active.value < 0 ? (step > 0 ? 0 : n - 1) : (active.value + step + n) % n
  nextTick(() =>
    document.getElementById(listId + '-' + active.value)?.scrollIntoView({ block: 'nearest' }),
  )
}
function choose(course) {
  focused.value = false
  router.push({ name: 'course-detail', params: { courseId: course.courseId } })
}
function search() {
  if (visible.value && active.value >= 0) return choose(results.value[active.value])
  focused.value = false
  router.push({ path: '/courses', query: { ...scope.value, q: term.value.trim() || undefined } })
}
</script>
<template>
  <form role="search" @submit.prevent="search" class="search" :class="{ catalog }">
    <input
      type="search"
      role="combobox"
      autocomplete="off"
      aria-autocomplete="list"
      :aria-expanded="visible"
      :aria-controls="listId"
      :aria-activedescendant="visible && active >= 0 ? listId + '-' + active : undefined"
      @search="catalog && !term && route.query.q && search()"
      @focus="focused = true"
      @input="focused = true"
      @blur="focused = false"
      @keydown.down.prevent="move(1)"
      @keydown.up.prevent="move(-1)"
      @keydown.esc.stop.prevent="focused = false"
      maxlength="100"
      v-model="term"
      placeholder="搜索课程或技术关键词"
      :aria-label="catalog ? '课程关键词' : '搜索课程'"
    />
    <button v-if="catalog" class="action" aria-label="搜索">搜索</button>
    <button v-else aria-label="搜索"><Icon name="search" :size="19" /></button>
    <ul v-show="visible" :id="listId" role="listbox" aria-label="课程建议">
      <li
        v-for="(course, index) in results"
        :key="course.courseId"
        :id="listId + '-' + index"
        role="option"
        :aria-selected="index === active"
        @mousedown.prevent
        @click="choose(course)"
      >
        <img width="50" height="32" :src="cover(course)" alt="" />
        <span>{{ course.title }}</span>
        <Icon name="next" :size="15" />
      </li>
    </ul>
  </form>
</template>
<style scoped>
.search {
  position: relative;
  border: 1px solid #eeeef0;
  border-radius: 40px;
  display: flex;
  align-items: center;
  background: #f6f6f7;
  height: 40px;
}
ul {
  position: absolute;
  z-index: 5;
  top: calc(100% + 10px);
  right: 0;
  width: max(100%, 340px);
  max-height: 42dvh;
  overflow: auto;
  background: white;
  border: 1px solid var(--mbz-line);
  border-radius: 16px;
  box-shadow: var(--mbz-shadow-md);
  margin: 0;
  padding: 7px;
  list-style: none;
}
li {
  cursor: pointer;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  gap: 10px;
  align-items: center;
  padding: 9px;
  border-radius: 10px;
  font-size: 14px;
  white-space: normal;
}
li:hover,
li[aria-selected='true'] {
  background: var(--mbz-brand-soft);
}
li img {
  object-fit: cover;
  border-radius: 6px;
}
@media (max-width: 820px) {
  ul {
    width: 100%;
  }
  input[type='search'] {
    font-size: 16px;
  }
}
.search:focus-within {
  background: white;
  box-shadow: 0 0 0 4px #ff681810;
  border-color: var(--mbz-brand);
}
input,
button:not(.action) {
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
button:not(.action) {
  display: grid;
  place-items: center;
  padding: 0 14px;
  height: 100%;
  color: #5c606a;
}
button:not(.action):focus-visible {
  color: var(--mbz-brand);
}
.search.catalog {
  width: min(100%, 416px);
  border-radius: 14px;
  background: white;
  height: 50px;
  padding-right: 4px;
  border-color: var(--mbz-line);
}
.search.catalog:focus-within {
  border-color: var(--mbz-brand);
}
.catalog .action {
  min-height: 40px;
}
.catalog input {
  padding-inline: 14px 6px;
}
@media (max-width: 680px) {
  .search.catalog {
    width: 100%;
  }
}
</style>
