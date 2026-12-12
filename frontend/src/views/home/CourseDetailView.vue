<script setup>
/**
 * 课程详情页 —— 组长维护。
 *
 * 从首页课程卡片进入。本次交付范围仍是「课程信息 + 入口」，课程详情与学习页
 * 内容在建设中；本次新增**自助购课**（决策 D-20）：
 * - 联调阶段无下单流程，登录后点「购课」按钮，点一下就算购课，再点一下就退课；
 * - 未登录点「购课」→ 引导去登录（登录后跳回本页）；
 * - 已购课程会出现在「我的课程」与自主练习 / 章节考试页；
 * - 退课是软删除，学习进度与练习 / 考试记录不受影响。
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { fetchCourses } from '@/api/catalog'
import { cancelPurchase, fetchPurchaseStatus, purchaseCourse } from '@/api/me'
import { useAuthStore } from '@/stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

const course = ref(null)
const loading = ref(false)

const courseId = computed(() => String(route.params.courseId || ''))

/** 购课状态（决策 D-20）：按钮初始状态从后端查，不靠本地猜。 */
const purchased = ref(false)
const purchaseBusy = ref(false)

async function loadCourse() {
  loading.value = true
  try {
    // 课程总数超过单页上限（24），按页翻找，不能只取第一页
    let page = 1
    let totalPages = 1
    do {
      const data = await fetchCourses({ page, pageSize: 24 })
      const found = (data.items || []).find((item) => item.courseId === courseId.value)
      if (found) {
        course.value = found
        return
      }
      totalPages = data.totalPages || 1
      page += 1
    } while (page <= totalPages)
    course.value = null
  } finally {
    loading.value = false
  }
}

async function refreshPurchaseStatus() {
  if (!auth.isLoggedIn) return
  try {
    const data = await fetchPurchaseStatus(courseId.value)
    purchased.value = Boolean(data?.purchased)
  } catch {
    // 状态查不到就当未购，点按钮时后端会给出准确结果
    purchased.value = false
  }
}

/** 购课 / 退课：登录后点一下切换一次（决策 D-20）。 */
async function togglePurchase() {
  if (!auth.isLoggedIn) {
    ElMessage.warning('购课前请先登录')
    router.push({ path: '/login', query: { redirect: route.fullPath } })
    return
  }
  if (purchaseBusy.value) return
  purchaseBusy.value = true
  try {
    if (purchased.value) {
      await cancelPurchase(courseId.value)
      purchased.value = false
      ElMessage.success('已退课，该课程已从练习 / 考试 / 我的课程中移除')
    } else {
      await purchaseCourse(courseId.value)
      purchased.value = true
      ElMessage.success('购课成功！可去「我的课程」或练习 / 章节考试页查看')
    }
  } catch {
    // 错误提示由 http.js 统一弹出
  } finally {
    purchaseBusy.value = false
  }
}

/** 时长：上游给的是秒；上游没给（null）就如实写「暂无时长」，不编造 0。 */
function formatDuration(seconds) {
  if (seconds === null || seconds === undefined) return '暂无时长'
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `${minutes} 分钟`
  return `${Math.floor(minutes / 60)} 小时 ${minutes % 60} 分`
}

/** 课时数：上游课程用上游字段，本地课程用视频条数；都没有就如实写「暂无课时」。 */
function lessonText(course) {
  const count = course.lessonNum ?? course.videoCount ?? 0
  return count > 0 ? `${count} 课时` : '暂无课时'
}

onMounted(() => {
  loadCourse()
  refreshPurchaseStatus()
})
</script>

<template>
  <div class="detail" v-loading="loading">
    <div class="detail__inner">
      <button class="back" type="button" @click="router.push('/')">← 返回课程列表</button>

      <div v-if="course" class="card">
        <div class="card__cover">
          <img v-if="course.coverUrl" :src="course.coverUrl" :alt="course.title" />
          <div v-else class="card__fallback">{{ course.title.slice(0, 1) }}</div>
        </div>
        <div class="card__body">
          <p class="card__tag">{{ course.subjectLevel1 }} / {{ course.subjectLevel2 }}</p>
          <h1>{{ course.title }}</h1>
          <p class="card__desc">{{ course.description }}</p>
          <p class="card__meta">
            <template v-if="course.chapterCount > 0">{{ course.chapterCount }} 章 · </template>
            {{ lessonText(course) }} · {{ formatDuration(course.durationSeconds) }}
          </p>
          <p class="card__notice">
            课程详情与学习页正在建设中。联调阶段无需下单：点下方「购课」按钮，
            点一下就算购课，再点一下就退课；已购课程会出现在「我的课程」与练习 / 章节考试页。
          </p>
          <div class="card__actions">
            <el-button
              :type="purchased ? 'warning' : 'primary'"
              :plain="purchased"
              :loading="purchaseBusy"
              data-testid="purchase-button"
              @click="togglePurchase"
            >
              {{ purchased ? '已购 · 点击退课' : '购课' }}
            </el-button>
            <el-button @click="router.push('/chat')">咨询该课程</el-button>
            <el-button @click="router.push('/practice')">去自主练习</el-button>
          </div>
        </div>
      </div>

      <el-empty v-else-if="!loading" description="没有找到这门课程" />
    </div>
  </div>
</template>

<style scoped>
.detail {
  min-height: 100vh;
  background: var(--mbz-bg);
  padding: 48px 24px;
}

.detail__inner {
  max-width: 960px;
  margin: 0 auto;
}

.back {
  background: none;
  border: none;
  color: var(--mbz-muted);
  cursor: pointer;
  padding: 0;
  margin-bottom: 20px;
  font-size: 14px;
}

.back:hover {
  color: var(--mbz-brand);
}

.card {
  display: grid;
  grid-template-columns: 320px minmax(0, 1fr);
  gap: 32px;
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  padding: 26px;
}

.card__cover {
  border-radius: var(--mbz-radius-md);
  overflow: hidden;
  aspect-ratio: 16 / 9;
  background: var(--mbz-brand-soft);
}

.card__cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.card__fallback {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 34px;
  font-weight: 700;
  color: var(--mbz-brand);
}

.card__tag {
  margin: 0 0 10px;
  color: var(--mbz-brand);
  font-size: 13px;
  letter-spacing: 1px;
}

.card__body h1 {
  margin: 0 0 12px;
  font-size: 30px;
  color: var(--mbz-ink);
}

.card__desc {
  margin: 0 0 14px;
  color: var(--mbz-muted);
  line-height: 1.8;
}

.card__meta {
  margin: 0 0 18px;
  font-size: 14px;
  color: var(--mbz-ink);
}

.card__notice {
  margin: 0 0 22px;
  padding: 12px 16px;
  background: var(--mbz-sand-soft);
  border-radius: var(--mbz-radius-sm);
  color: var(--mbz-muted);
  font-size: 13px;
}

.card__actions {
  display: flex;
  gap: 12px;
  flex-wrap: wrap;
}

.card__actions :deep(.el-button) {
  border-radius: 999px;
  padding: 0 24px;
}

@media (max-width: 760px) {
  .card {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
