<script setup>
import { computed, ref } from 'vue'
import { fetchLearningCourses } from '@/api/vip'
import CourseAccessFilters from '@/components/CourseAccessFilters.vue'
import { useEntitlementExpiry } from '@/composables/useEntitlementExpiry'
import { useRequest } from '@/composables/useRequest'
import StudyLinks from '@/components/StudyLinks.vue'
import CourseSkeleton from '@/components/CourseSkeleton.vue'
import CourseCard from '@/components/CourseCard.vue'
import RequestState from '@/components/RequestState.vue'
import Icon from '@/components/Icon.vue'
const keyword = ref('')
const params = ref({ page: 1, scope: 'all' })
const { data, loading, error, retry } = useRequest(params, fetchLearningCourses)
const vip = computed(() => data.value?.vip)
const empty = computed(() => {
  if (params.value.keyword) return '没有找到匹配的课程'
  if (params.value.scope === 'recent') return '学习课时或完成练习后，可以在这里继续学习'
  if (params.value.scope === 'purchase') return '暂无单独购买的课程'
  if (params.value.scope === 'vip' && vip.value?.active) return '暂无额外的 VIP 课程'
  return '暂无可用课程，可购买单课或开通 VIP'
})
useEntitlementExpiry(vip, () => {
  params.value = { ...params.value, page: 1, scope: 'all' }
})
function changeScope(scope) {
  if (scope !== params.value.scope) params.value = { ...params.value, scope, page: 1 }
}
function search() {
  params.value = { ...params.value, page: 1, keyword: keyword.value.trim() || undefined }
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
    <div v-if="vip?.planName" class="member line spread">
      <div>
        <strong>{{ vip.planName }} · {{ vip.active ? '全站畅学中' : '已到期' }}</strong>
        <p>{{ !vip.active ? '学习记录已保留，永久购买的课程仍可继续学习' : vip.expiresAt ? '有效期至 ' + vip.expiresAt.slice(0,16).replace('T',' ') : '每月模拟续订，可随时取消' }}</p>
      </div>
      <RouterLink to="/vip">{{ vip.active ? '管理订阅' : '续订 VIP' }} <Icon name="arrow"/></RouterLink>
    </div>
    <div class="line spread heading">
      <h2>
        我的课程 <small v-if="data">{{ data.total }} 门</small>
      </h2>
      <form class="line" @submit.prevent="search">
        <input
          class="field"
          v-model="keyword"
          type="search"
          placeholder="搜索课程"
          aria-label="搜索课程"
          maxlength="100"
          @search="!keyword && clear()"
        />
        <button class="action secondary">搜索</button>
      </form>
    </div>
    <CourseAccessFilters study :scope="params.scope" @change="changeScope" />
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
        <div v-if="item.access === 'locked'" class="line lock-actions">
          <RouterLink v-if="!vip.active" class="action" to="/vip">续订 VIP</RouterLink>
          <RouterLink class="text-link" :to="{ name: 'course-detail', params: {courseId: item.courseId} }">单独购买</RouterLink>
        </div>
        <span v-else class="action"
          >{{ item.lastLearnedAt ? '继续学习' : '进入学习' }}<Icon name="arrow"
        /></span>
      </CourseCard>
    </div>
    <RequestState
      v-else
      :loading="loading"
      :error="error"
      @retry="retry"
      :empty="empty"
    >
      <button v-if="params.keyword" @click="clear" class="action secondary">清空筛选</button>
      <template v-else>
        <RouterLink class="action" to="/courses">去选课<Icon name="arrow" /></RouterLink>
        <RouterLink v-if="!vip?.active" to="/vip" class="text-link">开通 VIP</RouterLink>
      </template>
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
.member {
  padding: 20px 24px;
  border-radius: var(--mbz-radius-md);
  background: radial-gradient(ellipse at 100% 110%,#71533c,transparent 68%), #211f29;
  color: #ffdaab;
}
.member strong {font-size:18px}
.member p {font-size:13px;color:#f5e9df;margin-top:3px}
.member a {display:flex;align-items:center;gap:6px;font-weight:600}
.lock-actions {margin-top:auto;justify-content:space-between}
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
