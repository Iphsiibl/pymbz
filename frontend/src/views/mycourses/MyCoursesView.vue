<script setup>
import { ref } from 'vue'
import { fetchMyCourses } from '@/api/me'
import { fetchVip } from '@/api/vip'
import { useRequest } from '@/composables/useRequest'
import StudyLinks from '@/components/StudyLinks.vue'
import CourseSkeleton from '@/components/CourseSkeleton.vue'
import CourseCard from '@/components/CourseCard.vue'
import RequestState from '@/components/RequestState.vue'
import Icon from '@/components/Icon.vue'
const keyword = ref('')
const params = ref({ page: 1 })
const { data, loading, error, retry } = useRequest(params, fetchMyCourses)
const { data: vip } = useRequest(() => null, fetchVip)
function search() {
  params.value = { page: 1, keyword: keyword.value.trim() || undefined }
}
function clear() {
  keyword.value = ''
  search()
}
</script>
<template>
  <div class="shell page stack">
    <div class="line spread">
      <h1>学习中心</h1>
      <RouterLink class="text-link" to="/profile"><Icon name="user" />个人中心</RouterLink>
    </div>
    <StudyLinks />
    <div v-if="vip?.current" class="panel line spread">
      <RouterLink class="text-link" to="/vip">{{ vip.current.planName }} · 管理订阅</RouterLink>
      <RouterLink class="action" to="/courses">畅学全站课程 <Icon name="arrow"/></RouterLink>
    </div>
    <div class="line spread heading">
      <h2>
        {{ vip?.current ? '单独购买的课程' : '我的课程' }} <small v-if="data">{{ data.total }} 门</small>
      </h2>
      <form class="line" @submit.prevent="search">
        <input
          class="field"
          v-model="keyword"
          type="search"
          placeholder="搜索已购课程"
          aria-label="搜索已购课程"
          @search="!keyword && clear()"
        />
        <button class="action secondary">搜索</button>
      </form>
    </div>
    <CourseSkeleton v-if="loading" />
    <div class="card-grid" v-else-if="data?.items.length">
      <CourseCard v-for="item in data.items" :key="item.courseId" :course="item" owned>
        <div v-if="item.videoCount" class="progress">
          <div class="line spread muted">
            <span>已学 {{ item.completedVideoCount }} / {{ item.videoCount }} 课时</span
            >{{ item.progressPercent }}%
          </div>
          <progress :value="item.progressPercent" max="100" aria-label="学习进度" />
        </div>
        <span class="muted" v-else>课程概览 · 学习笔记</span>
        <span class="action"
          >{{ item.completedVideoCount ? '继续学习' : '进入学习' }}<Icon name="arrow"
        /></span>
      </CourseCard>
    </div>
    <RequestState
      v-else
      :loading="loading"
      :error="error"
      @retry="retry"
      :empty="params.keyword ? '没有找到匹配的已购课程' : vip?.current ? '暂无单独购买的课程，VIP 可直接从课程中心学习' : '你还没有购买课程'"
    >
      <button v-if="params.keyword" @click="clear" class="action secondary">清空筛选</button>
      <RouterLink v-else class="action" to="/courses">去选课<Icon name="arrow" /></RouterLink>
    </RequestState>
    <el-pagination
      v-if="data?.totalPages > 1"
      layout="prev,pager,next"
      background
      :pager-count="5"
      :page-count="data.totalPages"
      :current-page="params.page"
      @current-change="(page) => (params = { ...params, page })"
    />
  </div>
</template>
<style scoped>
.heading {
  margin-top: 12px;
}
small,
.muted {
  font-size: 13px;
  font-weight: 400;
  color: var(--mbz-muted);
}
progress {
  display: block;
  width: 100%;
  height: 6px;
  margin: 6px 0 2px;
  accent-color: var(--mbz-brand);
}
form {
  flex-wrap: nowrap;
  max-width: 100%;
}
.field {
  width: 220px;
  padding-block: 9px;
}
.el-pagination {
  justify-self: center;
}
.card-grid .action {
  margin-top: auto;
}
@media (max-width: 560px) {
  form {
    width: 100%;
  }
  .field {
    flex: 1;
    width: 0;
  }
  .card-grid {
    grid-template-columns: 100%;
  }
}
</style>
