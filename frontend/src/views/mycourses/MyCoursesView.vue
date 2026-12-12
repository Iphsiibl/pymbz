<script setup>
/**
 * 我的课程 —— 组长维护。
 *
 * 视觉基准：docs/设计稿/my-courses-mockup.jpg（H3 生成的效果图）。
 * 数据来自 `GET /api/v1/me/courses`（组长新增的平台接口），
 * 后端读 `student_course_purchase`（购课）与 course / video / student_video_progress 表，
 * **不调用上游课程系统接口**。
 *
 * 口径说明（决策 D-20）：「我的课程」= 当前账号**已购**的课程
 * （在课程详情页点「购课」，退课即消失）；进度 = 已完成视频数 / 该课视频总数。
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { fetchMyCourses } from '@/api/me'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()

const PAGE_SIZE = 8

const courses = ref([])
const total = ref(0)
const totalPages = ref(0)
const page = ref(1)
const keyword = ref('')
const loading = ref(false)
const loadError = ref('')

const displayName = computed(() => auth.user?.displayName || '码帮智学员')
const avatarText = computed(() => displayName.value.trim().slice(0, 1) || '学')

const filteredCount = computed(() => courses.value.length)

async function loadCourses() {
  loading.value = true
  loadError.value = ''
  try {
    const data = await fetchMyCourses({
      keyword: keyword.value || undefined,
      page: page.value,
      pageSize: PAGE_SIZE,
    })
    courses.value = data.items || []
    total.value = data.total || 0
    totalPages.value = data.totalPages || 0
  } catch (error) {
    loadError.value = error?.message || '加载失败，请稍后重试'
    courses.value = []
    total.value = 0
  } finally {
    loading.value = false
  }
}

function refresh() {
  page.value = 1
  loadCourses()
}

function onSearch() {
  page.value = 1
  loadCourses()
}

function changePage(next) {
  page.value = next
  loadCourses()
}

function openCourse(course) {
  router.push({ name: 'course-detail', params: { courseId: course.courseId } })
}

function formatDuration(seconds) {
  if (seconds === null || seconds === undefined) return '暂无时长'
  const minutes = Math.round(seconds / 60)
  if (minutes < 60) return `${minutes} 分钟`
  return `${Math.floor(minutes / 60)} 小时 ${minutes % 60} 分`
}

function formatTime(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}-${String(
    date.getDate(),
  ).padStart(2, '0')}`
}

onMounted(() => {
  if (auth.isLoggedIn) loadCourses()
})
</script>

<template>
  <div class="my-courses">
    <div class="wrap">
      <!-- 未登录：引导去登录 -->
      <section v-if="!auth.isLoggedIn" class="state-panel">
        <div class="state-panel__icon">🔒</div>
        <h2>登录后查看我的课程</h2>
        <p>登录码帮智账号，即可看到自己的学习记录、课程进度，并随时回到教室继续学习。</p>
        <div class="state-panel__actions">
          <RouterLink to="/login" class="btn btn--solid">立即登录</RouterLink>
          <RouterLink to="/" class="btn btn--ghost">先浏览全部课程</RouterLink>
        </div>
      </section>

      <template v-else>
        <!-- 学习空间横幅 -->
        <section class="banner">
          <div class="banner__orb" />
          <div class="banner__left">
            <div class="avatar">{{ avatarText }}</div>
            <div>
              <div class="banner__badges">
                <span class="badge">我的学习空间</span>
              </div>
              <h1 class="banner__title">欢迎继续学习，{{ displayName }}</h1>
              <p class="banner__sub">
                点击任意课程即可进入课程详情继续学习，学习进度会自动记录在本地。
              </p>
            </div>
          </div>

          <div class="banner__right">
            <div class="stat-card">
              <span class="stat-card__value">{{ total }}</span>
              <span class="stat-card__label">我的课程总数</span>
            </div>
            <div class="banner__buttons">
              <RouterLink to="/profile" class="btn btn--solid btn--sm">个人中心</RouterLink>
              <button class="btn btn--ghost btn--sm" type="button" :disabled="loading" @click="refresh">
                刷新
              </button>
            </div>
          </div>
        </section>

        <!-- 列表工具条 -->
        <div class="toolbar">
          <div class="toolbar__title">
            <h2>我的课程</h2>
            <span class="count-pill">{{ filteredCount }} / {{ total }} 门</span>
          </div>
          <div class="toolbar__controls">
            <el-input
              v-model="keyword"
              class="toolbar__search"
              placeholder="快速筛选我的课程..."
              clearable
              @keyup.enter="onSearch"
              @clear="onSearch"
            />
            <el-button class="btn btn--outline" @click="onSearch">搜索</el-button>
            <RouterLink to="/" class="btn btn--outline">发现更多课程</RouterLink>
          </div>
        </div>

        <p class="scope-note">
          口径说明：这里展示的是当前账号<strong>已购</strong>的课程（在课程详情页点「购课」即可加入，退课即移除）；
          进度按「已完成视频数 / 该课视频总数」计算。
        </p>

        <!-- 课程卡片 -->
        <section v-loading="loading" class="course-grid">
          <article
            v-for="course in courses"
            :key="course.courseId"
            class="course-card"
            @click="openCourse(course)"
          >
            <div class="course-card__cover">
              <img v-if="course.coverUrl" :src="course.coverUrl" :alt="course.title" />
              <div v-else class="course-card__fallback">{{ course.title.slice(0, 1) }}</div>
              <span class="chip">{{ course.subjectLevel2 || course.subjectLevel1 || '课程' }}</span>
              <span class="chip chip--right">{{ formatDuration(course.durationSeconds) }}</span>
            </div>

            <h3 class="course-card__title">{{ course.title }}</h3>
            <p class="course-card__desc">{{ course.description || '暂无课程简介' }}</p>

            <div class="progress">
              <div class="progress__bar">
                <span class="progress__fill" :style="{ width: `${course.progressPercent}%` }" />
              </div>
              <span class="progress__percent">{{ course.progressPercent }}%</span>
            </div>

            <div class="course-card__foot">
              <span class="course-card__meta">
                已学 {{ course.completedVideoCount }} / {{ course.videoCount }} 课时
                <template v-if="course.lastLearnedAt">
                  · 最近 {{ formatTime(course.lastLearnedAt) }}
                </template>
              </span>
              <button
                class="btn btn--solid btn--xs"
                type="button"
                @click.stop="openCourse(course)"
              >
                继续学习
              </button>
            </div>
          </article>
        </section>

        <el-empty
          v-if="!loading && !courses.length && !loadError"
          description="暂无已购课程——去课程中心挑一门，点「购课」即可加入这里"
        >
          <RouterLink to="/" class="btn btn--solid">去课程中心购课</RouterLink>
        </el-empty>

        <div v-if="loadError" class="state-panel state-panel--error">
          <h2>加载我的课程失败</h2>
          <p>{{ loadError }}</p>
          <div class="state-panel__actions">
            <button class="btn btn--solid" type="button" @click="loadCourses">重试加载</button>
            <RouterLink to="/login" class="btn btn--ghost">重新登录</RouterLink>
          </div>
        </div>

        <div v-if="totalPages > 1" class="pagination">
          <el-pagination
            background
            layout="prev, pager, next"
            :current-page="page"
            :page-size="PAGE_SIZE"
            :total="total"
            @current-change="changePage"
          />
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.my-courses {
  background: var(--mbz-bg);
  min-height: 100%;
}

.wrap {
  max-width: 1360px;
  margin: 0 auto;
  padding: 32px 64px 72px;
}

/* ---------------- 横幅 ---------------- */
.banner {
  position: relative;
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 24px;
  padding: 28px 32px;
  border-radius: var(--mbz-radius-lg);
  border: 1px solid var(--mbz-line);
  background: linear-gradient(120deg, #eef6f3 0%, #fdfcf8 52%, #f7efe1 100%);
  box-shadow: var(--mbz-shadow-sm);
}

.banner__orb {
  position: absolute;
  top: -120px;
  right: 220px;
  width: 260px;
  height: 260px;
  border-radius: 50%;
  background: rgba(14, 90, 84, 0.16);
  filter: blur(70px);
  pointer-events: none;
}

.banner__left {
  position: relative;
  display: flex;
  align-items: center;
  gap: 22px;
}

.avatar {
  width: 64px;
  height: 64px;
  flex-shrink: 0;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 26px;
  font-weight: 700;
  color: #fff;
  background: var(--mbz-brand);
  box-shadow: 0 8px 18px rgba(14, 90, 84, 0.22);
}

.banner__badges {
  display: flex;
  gap: 8px;
  margin-bottom: 8px;
}

.badge {
  font-size: 12px;
  font-weight: 600;
  padding: 3px 12px;
  border-radius: 999px;
  color: var(--mbz-brand);
  background: var(--mbz-brand-soft);
  border: 1px solid rgba(14, 90, 84, 0.18);
}

.banner__title {
  margin: 0 0 6px;
  font-size: 28px;
  font-weight: 800;
  color: var(--mbz-ink);
}

.banner__sub {
  margin: 0;
  font-size: 14px;
  color: var(--mbz-muted);
}

.banner__right {
  position: relative;
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 16px;
}

.stat-card {
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-md);
  padding: 12px 24px;
  text-align: center;
  min-width: 132px;
}

.stat-card__value {
  display: block;
  font-size: 26px;
  font-weight: 800;
  color: var(--mbz-brand);
  line-height: 1.15;
}

.stat-card__label {
  display: block;
  margin-top: 2px;
  font-size: 12px;
  color: var(--mbz-muted);
}

.banner__buttons {
  display: flex;
  gap: 10px;
}

/* ---------------- 工具条 ---------------- */
.toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 16px;
  margin: 28px 0 6px;
}

.toolbar__title {
  display: flex;
  align-items: center;
  gap: 10px;
}

.toolbar__title h2 {
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  color: var(--mbz-ink);
}

.count-pill {
  font-size: 12px;
  font-weight: 600;
  padding: 3px 12px;
  border-radius: 999px;
  color: var(--mbz-brand);
  background: var(--mbz-brand-soft);
}

.toolbar__controls {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 12px;
}

.toolbar__search {
  width: 240px;
}

.toolbar__search :deep(.el-input__wrapper) {
  border-radius: 999px;
  box-shadow: 0 0 0 1px var(--mbz-line) inset;
}

.toolbar__search :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px var(--mbz-brand) inset;
}

.scope-note {
  margin: 0 0 20px;
  font-size: 12.5px;
  color: var(--mbz-muted);
}

/* ---------------- 课程卡片 ---------------- */
.course-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 24px;
  min-height: 140px;
}

.course-card {
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  padding: 14px 14px 16px;
  cursor: pointer;
  transition: transform 0.2s ease, box-shadow 0.2s ease;
}

.course-card:hover {
  transform: translateY(-4px);
  box-shadow: var(--mbz-shadow-md);
}

.course-card__cover {
  position: relative;
  border-radius: var(--mbz-radius-md);
  overflow: hidden;
  aspect-ratio: 16 / 9;
  background: var(--mbz-brand-soft);
}

.course-card__cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.course-card__fallback {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 34px;
  font-weight: 700;
  color: var(--mbz-brand);
}

.chip {
  position: absolute;
  top: 10px;
  left: 10px;
  padding: 4px 12px;
  border-radius: 999px;
  font-size: 12px;
  color: #fff;
  background: rgba(14, 90, 84, 0.88);
}

.chip--right {
  left: auto;
  right: 10px;
  background: rgba(30, 43, 41, 0.72);
}

.course-card__title {
  margin: 14px 0 6px;
  font-size: 17px;
  font-weight: 700;
  color: var(--mbz-ink);
}

.course-card__desc {
  margin: 0 0 12px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--mbz-muted);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  min-height: 42px;
}

.progress {
  display: flex;
  align-items: center;
  gap: 10px;
  margin-bottom: 12px;
}

.progress__bar {
  flex: 1;
  height: 6px;
  border-radius: 999px;
  background: #eceadf;
  overflow: hidden;
}

.progress__fill {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: var(--mbz-brand);
}

.progress__percent {
  font-size: 12px;
  color: var(--mbz-muted);
  min-width: 38px;
  text-align: right;
}

.course-card__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.course-card__meta {
  font-size: 12.5px;
  color: var(--mbz-muted);
}

/* ---------------- 状态 / 分页 ---------------- */
.state-panel {
  margin: 48px auto;
  max-width: 560px;
  text-align: center;
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  padding: 44px 32px;
  box-shadow: var(--mbz-shadow-sm);
}

.state-panel__icon {
  font-size: 30px;
}

.state-panel h2 {
  margin: 14px 0 8px;
  font-size: 20px;
  color: var(--mbz-ink);
}

.state-panel p {
  margin: 0 0 22px;
  font-size: 14px;
  line-height: 1.7;
  color: var(--mbz-muted);
}

.state-panel__actions {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 12px;
}

.state-panel--error {
  border-color: rgba(190, 90, 70, 0.3);
}

.pagination {
  display: flex;
  justify-content: center;
  margin-top: 32px;
}

/* ---------------- 按钮 ---------------- */
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 40px;
  padding: 0 22px;
  border-radius: 999px;
  font-size: 14px;
  cursor: pointer;
  border: 1px solid transparent;
  transition: all 0.2s ease;
  white-space: nowrap;
}

.btn--solid {
  background: var(--mbz-brand);
  color: #fff;
}

.btn--solid:hover {
  background: var(--mbz-brand-dark);
}

.btn--ghost {
  background: var(--mbz-surface);
  border-color: var(--mbz-brand);
  color: var(--mbz-brand);
}

.btn--ghost:hover {
  background: var(--mbz-brand-soft);
}

.btn--outline {
  background: var(--mbz-surface);
  border-color: var(--mbz-line);
  color: var(--mbz-muted);
  height: 34px;
  padding: 0 16px;
  font-size: 13px;
}

.btn--outline:hover {
  border-color: var(--mbz-brand);
  color: var(--mbz-brand);
}

.btn--sm {
  height: 36px;
  padding: 0 18px;
  font-size: 13.5px;
}

.btn--xs {
  height: 32px;
  padding: 0 16px;
  font-size: 13px;
}

@media (max-width: 1100px) {
  .course-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 760px) {
  .wrap {
    padding: 24px 20px 56px;
  }

  .course-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .banner__left {
    flex-direction: column;
    align-items: flex-start;
    gap: 14px;
  }
}
</style>
