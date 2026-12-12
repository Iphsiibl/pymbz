<script setup>
/**
 * 主页（课程页）—— 组长维护。
 *
 * 视觉基准：docs/设计稿/home-mockup.jpg（H3 生成的效果图）。
 * 数据来自 `GET /api/v1/catalog/courses` 与 `GET /api/v1/catalog/categories`，
 * 只读本地 course / chapter / video；未登录也能浏览。
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { fetchCategories, fetchCourses } from '@/api/catalog'
import SalesAssistant from '@/components/SalesAssistant.vue'

const router = useRouter()

const PAGE_SIZE = 8

const courses = ref([])
const categories = ref([])
const total = ref(0)
const totalPages = ref(0)
const page = ref(1)
const level1 = ref('')
const level2 = ref('')
const keyword = ref('')
const loading = ref(false)

const activeCategory = computed(() =>
  categories.value.find((item) => item.level1 === level1.value),
)

const sectionTitle = computed(() => {
  if (keyword.value) return '搜索结果'
  if (level2.value) return `${level2.value}`
  if (level1.value) return `${level1.value}课程`
  return '热门课程'
})

async function loadCourses() {
  loading.value = true
  try {
    const data = await fetchCourses({
      level1: level1.value || undefined,
      level2: level2.value || undefined,
      keyword: keyword.value || undefined,
      page: page.value,
      pageSize: PAGE_SIZE,
    })
    courses.value = data.items || []
    total.value = data.total || 0
    totalPages.value = data.totalPages || 0
  } finally {
    loading.value = false
  }
}

async function loadCategories() {
  categories.value = await fetchCategories()
}

function selectLevel1(value) {
  level1.value = level1.value === value ? '' : value
  level2.value = ''
  page.value = 1
  loadCourses()
}

function selectLevel2(value) {
  level2.value = level2.value === value ? '' : value
  page.value = 1
  loadCourses()
}

function onSearch() {
  page.value = 1
  loadCourses()
}

function clearCategories() {
  level1.value = ''
  level2.value = ''
  page.value = 1
  loadCourses()
}

function resetFilters() {
  level1.value = ''
  level2.value = ''
  keyword.value = ''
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

function scrollToCourses() {
  document.getElementById('course-list')?.scrollIntoView({ behavior: 'smooth' })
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

/** 卡片底部信息行：章节数（本地课程才有）+ 课时数 + 时长。 */
function metaText(course) {
  const parts = []
  if (course.chapterCount > 0) parts.push(`${course.chapterCount} 章`)
  parts.push(lessonText(course))
  parts.push(formatDuration(course.durationSeconds))
  return parts.join(' · ')
}

onMounted(async () => {
  await Promise.all([loadCategories(), loadCourses()])
})
</script>

<template>
  <div class="home">
    <!-- 头图 -->
    <section class="hero">
      <div class="hero__text">
        <p class="eyebrow">AI 教育智能体平台</p>
        <h1>
          每一次练习，<br />
          都有人陪你学到底
        </h1>
        <p class="hero__sub">智能营销 · 智能答疑 · 自主练习 · 章节考试 · 学情分析</p>

        <div class="hero__search">
          <el-input
            v-model="keyword"
            placeholder="搜索课程、方向或知识点"
            clearable
            @keyup.enter="onSearch"
          />
          <el-button type="primary" @click="onSearch">搜索</el-button>
        </div>

        <div class="hero__actions">
          <el-button @click="scrollToCourses">浏览课程</el-button>
          <el-button @click="router.push('/chat')">了解平台</el-button>
        </div>
      </div>

      <div class="hero__art">
        <img src="/images/hero.jpg" alt="码帮智课程平台" />
      </div>
    </section>

    <!-- 分类导航 -->
    <section class="filters">
      <div class="pills">
        <button
          class="pill"
          :class="{ 'pill--active': level1 === '' && level2 === '' }"
          type="button"
          @click="clearCategories"
        >
          全部
        </button>
        <button
          v-for="item in categories"
          :key="item.level1"
          class="pill"
          :class="{ 'pill--active': level1 === item.level1 }"
          type="button"
          @click="selectLevel1(item.level1)"
        >
          {{ item.level1 }}
        </button>
        <button
          v-for="child in activeCategory?.children || []"
          :key="child"
          class="pill pill--sub"
          :class="{ 'pill--active': level2 === child }"
          type="button"
          @click="selectLevel2(child)"
        >
          {{ child }}
        </button>
      </div>
      <span class="filters__count">共 {{ total }} 门课程</span>
    </section>

    <!-- 课程列表 -->
    <section id="course-list" class="courses">
      <div class="section-head">
        <h2>{{ sectionTitle }}</h2>
        <button class="link" type="button" @click="resetFilters">查看全部 →</button>
      </div>

      <div v-loading="loading" class="course-grid">
        <article
          v-for="course in courses"
          :key="course.courseId"
          class="course-card"
          @click="openCourse(course)"
        >
          <div class="course-card__cover">
            <img v-if="course.coverUrl" :src="course.coverUrl" :alt="course.title" />
            <div v-else class="course-card__fallback">{{ course.title.slice(0, 1) }}</div>
            <span class="chip chip--light">{{ course.subjectLevel2 || course.subjectLevel1 }}</span>
            <span class="chip chip--light chip--right">{{ lessonText(course) }}</span>
          </div>
          <h3 class="course-card__title">{{ course.title }}</h3>
          <p class="course-card__desc">{{ course.description }}</p>
          <div class="course-card__meta">{{ metaText(course) }}</div>
        </article>
      </div>

      <el-empty v-if="!loading && !courses.length" description="没有匹配的课程，换个关键词试试" />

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
    </section>

    <!-- 能力条 -->
    <section class="features">
      <div class="feature">
        <h3>智能营销</h3>
        <p>按方向推荐课程，把咨询变成可跟进的线索。</p>
      </div>
      <div class="feature">
        <h3>智能答疑</h3>
        <p>基于课件检索作答，每个结论都能溯源到原文。</p>
      </div>
      <div class="feature">
        <h3>自主练习与章节考试</h3>
        <p>按视频出题、客观题自动判分，练完立刻看掌握度。</p>
      </div>
    </section>

    <footer class="footer">
      <span class="footer__brand">码帮智 · 让学习更高效</span>
      <span class="footer__links">关于我们 · 联系我们 · 帮助中心</span>
      <span class="footer__copy">© 2026 码帮智 · 教育智能体平台</span>
    </footer>

    <!-- 右下角咨询助手（组员 2）：固定定位，随页面滚动不动 -->
    <SalesAssistant />
  </div>
</template>

<style scoped>
.home {
  background: var(--mbz-bg);
}

/* ---------------- 头图 ---------------- */
.hero {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 40px;
  align-items: center;
  padding: 72px 64px 56px;
  max-width: 1360px;
  margin: 0 auto;
}

.eyebrow {
  margin: 0 0 18px;
  font-size: 14px;
  letter-spacing: 3px;
  color: var(--mbz-brand);
  font-weight: 600;
}

.hero h1 {
  margin: 0 0 18px;
  font-size: 52px;
  line-height: 1.24;
  font-weight: 800;
  letter-spacing: 1px;
  color: var(--mbz-ink);
}

.hero__sub {
  margin: 0 0 30px;
  font-size: 17px;
  color: var(--mbz-muted);
  letter-spacing: 1px;
}

.hero__search {
  display: flex;
  gap: 12px;
  max-width: 560px;
}

.hero__search :deep(.el-input__wrapper) {
  border-radius: 999px;
  padding: 4px 18px;
  box-shadow: 0 0 0 1px var(--mbz-line) inset;
  background: var(--mbz-surface);
}

.hero__search :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px var(--mbz-brand) inset;
}

.hero__search :deep(.el-button) {
  height: 44px;
  padding: 0 30px;
  border-radius: 999px;
  font-size: 15px;
}

.hero__actions {
  display: flex;
  gap: 14px;
  margin-top: 24px;
}

.hero__actions :deep(.el-button) {
  height: 42px;
  padding: 0 26px;
  border-radius: 999px;
  border-color: var(--mbz-brand);
  color: var(--mbz-brand);
  background: transparent;
}

.hero__actions :deep(.el-button:hover) {
  background: var(--mbz-brand-soft);
  border-color: var(--mbz-brand);
  color: var(--mbz-brand);
}

.hero__art {
  display: flex;
  justify-content: flex-end;
}

.hero__art img {
  width: 100%;
  max-width: 620px;
  border-radius: var(--mbz-radius-lg);
}

/* ---------------- 分类导航 ---------------- */
.filters {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 24px;
  padding: 0 64px;
  max-width: 1360px;
  margin: 0 auto 34px;
}

.pills {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
}

.pill {
  height: 38px;
  padding: 0 22px;
  border-radius: 999px;
  border: 1px solid var(--mbz-line);
  background: var(--mbz-surface);
  color: var(--mbz-muted);
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.pill:hover {
  border-color: var(--mbz-brand);
  color: var(--mbz-brand);
}

.pill--active {
  background: var(--mbz-brand);
  border-color: var(--mbz-brand);
  color: #fff;
}

.pill--sub {
  border-style: dashed;
}

.filters__count {
  color: var(--mbz-muted);
  font-size: 14px;
  white-space: nowrap;
}

/* ---------------- 课程列表 ---------------- */
.courses {
  padding: 0 64px 72px;
  max-width: 1360px;
  margin: 0 auto;
}

.section-head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  margin-bottom: 24px;
}

.section-head h2 {
  margin: 0;
  font-size: 28px;
  font-weight: 700;
  color: var(--mbz-ink);
}

.link {
  background: none;
  border: none;
  color: var(--mbz-muted);
  font-size: 14px;
  cursor: pointer;
  padding: 0;
}

.link:hover {
  color: var(--mbz-brand);
}

.course-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 26px;
  min-height: 120px;
}

.course-card {
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  padding: 14px 14px 18px;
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
  padding: 4px 12px;
  border-radius: 999px;
  font-size: 12px;
  background: rgba(255, 255, 255, 0.92);
  color: var(--mbz-ink);
}

.chip--right {
  right: 10px;
  color: var(--mbz-brand);
}

.course-card__title {
  margin: 16px 4px 8px;
  font-size: 18px;
  font-weight: 700;
  color: var(--mbz-ink);
}

.course-card__desc {
  margin: 0 4px 14px;
  font-size: 13px;
  line-height: 1.6;
  color: var(--mbz-muted);
  min-height: 42px;
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
}

.course-card__meta {
  margin: 0 4px;
  padding: 8px 12px;
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-sm);
  text-align: center;
  font-size: 13px;
  color: var(--mbz-ink);
}

.pagination {
  display: flex;
  justify-content: center;
  margin-top: 32px;
}

/* ---------------- 能力条 / 页脚 ---------------- */
.features {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 26px;
  padding: 48px 64px;
  background: var(--mbz-surface);
  border-top: 1px solid var(--mbz-line);
}

.feature h3 {
  margin: 0 0 10px;
  font-size: 19px;
  color: var(--mbz-brand);
}

.feature p {
  margin: 0;
  color: var(--mbz-muted);
  font-size: 14px;
  line-height: 1.7;
}

.footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 20px;
  padding: 22px 64px;
  background: var(--mbz-surface);
  border-top: 1px solid var(--mbz-line);
  color: var(--mbz-muted);
  font-size: 13px;
}

.footer__brand {
  color: var(--mbz-ink);
  font-weight: 600;
}

@media (max-width: 1100px) {
  .course-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 900px) {
  .hero {
    grid-template-columns: minmax(0, 1fr);
    padding: 44px 20px 32px;
  }

  .hero h1 {
    font-size: 36px;
  }

  .filters,
  .courses {
    padding-left: 20px;
    padding-right: 20px;
  }

  .features {
    grid-template-columns: minmax(0, 1fr);
    padding: 36px 20px;
  }

  .footer {
    flex-direction: column;
    align-items: flex-start;
    padding: 20px;
  }
}

@media (max-width: 640px) {
  .course-grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
