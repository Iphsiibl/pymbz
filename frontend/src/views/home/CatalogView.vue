<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { fetchCategories, fetchCourses } from '@/api/catalog'
import SearchBox from '@/components/SearchBox.vue'
import CourseSkeleton from '@/components/CourseSkeleton.vue'
import CourseCard from '@/components/CourseCard.vue'
import RequestState from '@/components/RequestState.vue'
import { useRequest } from '@/composables/useRequest'
const route = useRoute(),
  router = useRouter()
const filters = computed(() => {
  const { level1, level2, q, page } = Object.fromEntries(
    Object.entries(route.query).filter(([, value]) => typeof value === 'string'),
  )
  return { level1, level2, keyword: q, page: Math.max(1, parseInt(page) || 1), pageSize: 12 }
})
const {
  data: categories,
  error: categoryError,
  retry: reloadCategories,
} = useRequest(() => null, fetchCategories)
const children = computed(
  () => categories.value?.find((c) => c.level1 === filters.value.level1)?.children,
)
const { data, loading, error, retry } = useRequest(filters, fetchCourses)
function update(changes) {
  router.push({ path: '/courses', query: { ...route.query, page: undefined, ...changes } })
}
</script>
<template>
  <div class="page shell stack">
    <section class="panel filters">
      <div class="line spread heading">
        <h1>课程中心</h1>
        <SearchBox catalog />
      </div>
      <button v-if="categoryError" class="text-link" @click="reloadCategories">重新加载分类</button>
      <div class="line">
        <b>方向</b>
        <button
          class="chip-option"
          v-for="item in ['', ...(categories || []).map((c) => c.level1)]"
          :key="item"
          :aria-pressed="(filters.level1 || '') === item"
          @click="update({ level1: item || undefined, level2: undefined })"
        >
          {{ item || '全部' }}
        </button>
      </div>
      <div class="line" v-if="children?.length">
        <b>分类</b>
        <button
          class="chip-option"
          v-for="item in ['', ...children]"
          :key="item"
          :aria-pressed="(filters.level2 || '') === item"
          @click="update({ level2: item || undefined })"
        >
          {{ item || '全部' }}
        </button>
      </div>
    </section>
    <div class="line spread">
      <h2 aria-live="polite">
        {{
          filters.keyword
            ? '“' + filters.keyword + '” 的搜索结果'
            : filters.level2 || filters.level1 || '全部课程'
        }}
        <span v-if="data" class="muted">{{ data.total }} 门</span>
      </h2>
      <RouterLink class="text-link accent" v-if="Object.keys(route.query).length" to="/courses"
        >清空筛选</RouterLink
      >
    </div>
    <CourseSkeleton v-if="loading" :count="12" />
    <div class="card-grid" v-else-if="data?.items.length">
      <CourseCard v-for="course in data.items" :key="course.courseId" :course="course" />
    </div>
    <RequestState
      v-else
      :loading="loading"
      :error="error"
      @retry="retry"
      empty="没有匹配的课程，试试其他关键词或方向。"
      ><RouterLink class="action" to="/courses">浏览全部课程</RouterLink></RequestState
    >
    <el-pagination
      v-if="data?.totalPages > 1"
      layout="prev,pager,next"
      background
      :pager-count="5"
      :page-count="data.totalPages"
      :current-page="filters.page"
      @current-change="(page) => update({ page })"
    />
  </div>
</template>
<style scoped>
.filters {
  background: linear-gradient(120deg, white 52%, #fff6ef);
  padding: clamp(18px, 2.5vw, 32px);
}
.heading {
  padding-bottom: 20px;
  margin-bottom: 18px;
  border-bottom: 1px solid var(--mbz-line);
}
.heading h1 {
  font-size: clamp(24px, 2.3vw, 32px);
}
h2 {
  display: flex;
  align-items: baseline;
  flex-wrap: wrap;
  gap: 10px;
}
h2 span {
  font-size: 14px;
  font-weight: 400;
}
.filters .line:not(.heading) {
  gap: 6px;
}
.panel .line + .line {
  margin-top: 14px;
}
.panel b {
  margin-right: 16px;
}
.el-pagination {
  justify-self: center;
}
.muted {
  overflow-wrap: anywhere;
  min-width: 0;
}
@media (max-width: 600px) {
  .filters .line:not(.heading) {
    gap: 2px;
  }
  .panel b {
    margin-right: 5px;
  }
  .chip-option {
    padding: 6px 9px;
  }
}
</style>
