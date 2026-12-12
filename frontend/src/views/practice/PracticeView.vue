<script setup>
/**
 * 开始练习页 —— 自主练习（组长按上游 mbz-edu.cn/practice 的结构重做）。
 *
 * 上游流程：① 选择课程（卡片，选中打勾）→ ② 选择知识点（胶囊标签，可多选，
 * 头部显示「已选 N 个 · 约 X 分钟」）→ 「出 题」按钮 → 答题页。
 *
 * 数据全部来自本系统后端，不调上游接口：
 * - `GET /me/courses` 课程列表（只列**已购**课程，决策 D-20；空态给「去购课」引导）
 * - `GET /catalog/courses/{id}/knowledge-points` 该课程的知识点（= 本地 video）
 * - `POST /practice/generate` 出题（后端自己从 video.content_md 读课件）
 * - `POST /practice/grade` 判分
 * - `GET /me/practice-records` 练习记录
 *
 * 时长准入按决策 D-01：**前端按 45–120 分钟校验，后端不校验**。
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { fetchAvailableVideos, fetchHistory, generatePractice } from '@/api/practice'
import { fetchMyCourses } from '@/api/me'
import QuestionSheet from '@/components/QuestionSheet.vue'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const PAGE_SIZE = 12

/** 决策 D-01：练习时长准入区间（分钟）。 */
const MIN_MINUTES = 45
const MAX_MINUTES = 120

const auth = useAuthStore()

/** 学员 id 来自当前登录身份，不允许回退到固定演示学员。 */
const studentId = computed(
  () => auth.user?.studentId || auth.user?.student_id || auth.studentId || '',
)

const phase = ref('setup') // setup | answer
const courses = ref([])
const total = ref(0)
const totalPages = ref(0)
const page = ref(1)
const loadingCourses = ref(false)

const selectedCourse = ref(null)
const knowledgePoints = ref([])
const loadingPoints = ref(false)
const selectedPoints = ref([])

const generating = ref(false)
const session = ref(null)

const recordsVisible = ref(false)
const records = ref([])
const recordsLoading = ref(false)

/** 选中的知识点总时长（分钟）。 */
const selectedMinutes = computed(() => {
  const seconds = selectedPoints.value.reduce(
    (sum, item) => sum + Number(item.durationSeconds || 0),
    0,
  )
  return Math.round(seconds / 60)
})

const selectedCount = computed(() => selectedPoints.value.length)

/** 时长是否落在 45–120 分钟区间。 */
const durationOk = computed(
  () => selectedMinutes.value >= MIN_MINUTES && selectedMinutes.value <= MAX_MINUTES,
)

/** 步骤二的提示文案：不足 / 超出时给红色提示，达标后给中性说明。 */
const durationHint = computed(() => {
  if (!selectedCount.value) return '请至少选择 1 个知识点'
  const text = `已选 ${selectedCount.value} 个知识点，总时长约 ${selectedMinutes.value} 分钟`
  if (selectedMinutes.value < MIN_MINUTES) return `${text}（需 ${MIN_MINUTES}~${MAX_MINUTES} 分钟）`
  if (selectedMinutes.value > MAX_MINUTES) return `${text}（需 ${MIN_MINUTES}~${MAX_MINUTES} 分钟）`
  return text
})

const canGenerate = computed(
  () => Boolean(selectedCourse.value) && selectedCount.value > 0 && durationOk.value && !generating.value,
)

async function loadCourses() {
  loadingCourses.value = true
  try {
    // 决策 D-20：只列当前学员**已购**的课程（后端按令牌取学员 id）
    const data = await fetchMyCourses({
      page: page.value,
      pageSize: PAGE_SIZE,
    })
    courses.value = data.items || []
    total.value = data.total || 0
    totalPages.value = data.totalPages || 0
  } catch (error) {
    ElMessage.error(error?.message || '课程加载失败')
  } finally {
    loadingCourses.value = false
  }
}

/** 一门都没购：引导回首页购课。 */
function goBuyCourses() {
  router.push('/')
}

function changePage(next) {
  page.value = next
  loadCourses()
}

async function chooseCourse(course) {
  selectedCourse.value = course
  selectedPoints.value = []
  knowledgePoints.value = []
  loadingPoints.value = true
  try {
    const data = await fetchAvailableVideos(studentId.value, course.courseId)
    knowledgePoints.value = data?.items || []
  } catch (error) {
    ElMessage.error(error?.message || '知识点加载失败')
  } finally {
    loadingPoints.value = false
  }
}

function togglePoint(point) {
  const index = selectedPoints.value.findIndex((item) => item.videoId === point.videoId)
  if (index === -1) selectedPoints.value = [...selectedPoints.value, point]
  else selectedPoints.value = selectedPoints.value.filter((item) => item.videoId !== point.videoId)
}

/** 出题：把选中的知识点 id 交给后端，后端自己读课件（决策 D-18）。 */
async function generate() {
  if (!canGenerate.value) return
  if (!studentId.value) {
    ElMessage.error('当前登录账号没有关联学员编号，请重新登录或联系管理员')
    return
  }
  generating.value = true
  try {
    const data = await generatePractice({
      studentId: studentId.value,
      courseId: selectedCourse.value.courseId,
      courseTitle: selectedCourse.value.title,
      videos: selectedPoints.value.map((item) => ({
        videoId: item.videoId,
        title: item.title,
        summary: item.summary,
      })),
    })
    // 出题失败隔离（决策 D-17）：全部视频都失败时会拿到空卷，不进答题页。
    if (!(data.questions || []).length) {
      const detail = (data.warnings || []).join('；')
      ElMessage.warning(detail || '本次没有出成题目，请稍后重试')
      return
    }
    session.value = {
      practiceId: data.practiceId,
      questions: data.questions || [],
      warnings: data.warnings || [],
    }
    phase.value = 'answer'
  } catch (error) {
    ElMessage.error(error?.message || '出题失败，请稍后重试')
  } finally {
    generating.value = false
  }
}

function backToSetup() {
  phase.value = 'setup'
}

async function openRecords() {
  recordsVisible.value = true
  recordsLoading.value = true
  try {
    const data = await fetchHistory(studentId.value, 'practice')
    records.value = data.sessions || []
  } catch (error) {
    ElMessage.error(error?.message || '记录加载失败')
  } finally {
    recordsLoading.value = false
  }
}

function formatTime(value) {
  if (!value) return '—'
  return String(value).replace('T', ' ').slice(0, 16)
}

/** 课时数：上游课程用上游字段，本地课程用视频条数；都没有就如实说没有。 */
function lessonText(course) {
  const count = course.lessonNum ?? course.videoCount ?? 0
  return count > 0 ? `${count} 课时` : '暂无课时'
}

onMounted(loadCourses)
</script>

<template>
  <div class="practice">
    <header class="practice__head">
      <div>
        <h1 class="practice__title">开始练习</h1>
        <p class="practice__sub">选择课程和知识点，一键生成练习题</p>
      </div>
      <button class="practice__records" type="button" @click="openRecords">练习记录</button>
    </header>

    <QuestionSheet
      v-if="phase === 'answer' && session"
      title="练习答题"
      :subtitle="selectedCourse?.title"
      :practice-id="session.practiceId"
      :questions="session.questions"
      @back="backToSetup"
    />

    <template v-else>
      <!-- ① 选择课程 -->
      <section class="card">
        <header class="card__head">
          <span class="card__step">1</span>
          <h2 class="card__title">选择课程</h2>
          <span class="card__meta">已购 {{ total }} 门课程</span>
        </header>

        <div v-loading="loadingCourses" class="courses">
          <article
            v-for="course in courses"
            :key="course.courseId"
            class="course"
            :class="{ 'course--active': selectedCourse?.courseId === course.courseId }"
            @click="chooseCourse(course)"
          >
            <div class="course__cover">
              <img v-if="course.coverUrl" :src="course.coverUrl" :alt="course.title" />
              <div v-else class="course__fallback">{{ course.title.slice(0, 1) }}</div>
              <span
                v-if="selectedCourse?.courseId === course.courseId"
                class="course__check"
                aria-label="已选中"
              >
                ✓
              </span>
            </div>
            <h3 class="course__name">{{ course.title }}</h3>
            <p class="course__meta">{{ lessonText(course) }}</p>
          </article>
        </div>

        <el-empty
          v-if="!loadingCourses && !courses.length"
          description="还没有已购课程——去课程中心挑一门，点「购课」后再来练习"
        >
          <button class="practice__records" type="button" @click="goBuyCourses">去购课</button>
        </el-empty>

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

      <!-- ② 选择知识点 -->
      <section class="card">
        <header class="card__head">
          <span class="card__step">2</span>
          <h2 class="card__title">选择知识点</h2>
          <span v-if="selectedCount" class="card__meta">
            已选 {{ selectedCount }} 个 · 约 {{ selectedMinutes }} 分钟
          </span>
        </header>

        <div v-if="!selectedCourse" class="hint hint--empty">请先选择课程</div>

        <div v-else-if="loadingPoints" v-loading="true" class="points" />

        <div v-else-if="!knowledgePoints.length" class="hint hint--empty">
          该课程暂无知识点（本地还没有导入课件）
        </div>

        <template v-else>
          <div class="points">
            <button
              v-for="(point, index) in knowledgePoints"
              :key="point.videoId"
              class="point"
              :class="{ 'point--active': selectedPoints.some((item) => item.videoId === point.videoId) }"
              type="button"
              @click="togglePoint(point)"
            >
              {{ index + 1 }}、{{ point.title }}
            </button>
          </div>
          <p class="hint" :class="{ 'hint--warn': selectedCount > 0 && !durationOk }">
            {{ durationHint }}
          </p>
        </template>
      </section>

      <div class="practice__actions">
        <button class="practice__submit" type="button" :disabled="!canGenerate" @click="generate">
          {{ generating ? '出题中…' : '出 题' }}
        </button>
      </div>
    </template>

    <!-- 练习记录 -->
    <el-drawer v-model="recordsVisible" title="练习记录" size="420px">
      <p class="drawer__sub">回顾你每次练习的成绩与作答</p>
      <div v-loading="recordsLoading" class="records">
        <el-empty v-if="!recordsLoading && !records.length" description="还没有练习记录，去开始一次练习吧" />
        <article v-for="record in records" :key="record.practiceId" class="record">
          <h3 class="record__title">{{ record.courseTitle || '未命名课程' }}</h3>
          <p class="record__meta">
            {{ record.sessionType === 'chapter_exam' ? '章节考试' : '自主练习' }} ·
            {{ formatTime(record.submittedAt) }}
          </p>
          <p class="record__score">
            {{ record.totalScore ?? 0 }} / {{ record.fullScore ?? 0 }} 分 · 答对
            {{ record.correctCount ?? 0 }} 题
          </p>
        </article>
      </div>
    </el-drawer>
  </div>
</template>

<style scoped>
.practice {
  max-width: 1180px;
  margin: 0 auto;
  padding: 36px 24px 72px;
}

.practice__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 26px;
}

.practice__title {
  margin: 0;
  font-size: 34px;
  font-weight: 800;
  color: var(--mbz-ink);
}

.practice__sub {
  margin: 10px 0 0;
  font-size: 15px;
  color: var(--mbz-muted);
}

.practice__records {
  height: 42px;
  padding: 0 26px;
  border-radius: 999px;
  border: 1px solid var(--mbz-brand);
  background: var(--mbz-surface);
  color: var(--mbz-brand);
  font-size: 15px;
  cursor: pointer;
  white-space: nowrap;
}

.practice__records:hover {
  background: var(--mbz-brand-soft);
}

/* ---------------- 步骤卡片 ---------------- */

.card {
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  margin-bottom: 22px;
  overflow: hidden;
}

.card__head {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 18px 24px;
  border-bottom: 1px solid var(--mbz-line);
}

.card__step {
  width: 30px;
  height: 30px;
  border-radius: 50%;
  background: var(--mbz-brand);
  color: #fff;
  font-size: 15px;
  font-weight: 700;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  flex: none;
}

.card__title {
  margin: 0;
  font-size: 20px;
  font-weight: 700;
  color: var(--mbz-ink);
}

.card__meta {
  margin-left: auto;
  font-size: 13px;
  color: var(--mbz-muted);
  white-space: nowrap;
}

/* ---------------- 课程卡片 ---------------- */

.courses {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 20px;
  padding: 24px;
  min-height: 120px;
}

.course {
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-md);
  overflow: hidden;
  cursor: pointer;
  background: var(--mbz-surface);
  transition: border-color 0.2s ease, transform 0.2s ease, box-shadow 0.2s ease;
}

.course:hover {
  transform: translateY(-3px);
  box-shadow: var(--mbz-shadow-sm);
}

.course--active {
  border-color: var(--mbz-brand);
  box-shadow: 0 0 0 1px var(--mbz-brand) inset;
}

.course__cover {
  position: relative;
  aspect-ratio: 16 / 9;
  background: var(--mbz-brand-soft);
  overflow: hidden;
}

.course__cover img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
}

.course__fallback {
  width: 100%;
  height: 100%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 30px;
  font-weight: 700;
  color: var(--mbz-brand);
}

.course__check {
  position: absolute;
  top: 8px;
  right: 8px;
  width: 26px;
  height: 26px;
  border-radius: 50%;
  background: var(--mbz-brand);
  color: #fff;
  font-size: 15px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.course__name {
  margin: 12px 14px 6px;
  font-size: 15px;
  font-weight: 700;
  color: var(--mbz-ink);
  display: -webkit-box;
  -webkit-line-clamp: 2;
  -webkit-box-orient: vertical;
  overflow: hidden;
  min-height: 42px;
}

.course__meta {
  margin: 0 14px 14px;
  font-size: 13px;
  color: var(--mbz-muted);
}

.pagination {
  display: flex;
  justify-content: center;
  padding: 0 24px 24px;
}

/* ---------------- 知识点胶囊 ---------------- */

.points {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  padding: 24px;
  min-height: 60px;
}

.point {
  height: 40px;
  padding: 0 20px;
  border-radius: 999px;
  border: 1px solid var(--mbz-line);
  background: var(--mbz-surface);
  color: var(--mbz-muted);
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.point:hover {
  border-color: var(--mbz-brand);
  color: var(--mbz-brand);
}

.point--active {
  border-color: var(--mbz-brand);
  background: var(--mbz-brand-soft);
  color: var(--mbz-brand);
  font-weight: 600;
}

.hint {
  margin: 0;
  padding: 0 24px 22px;
  font-size: 13px;
  color: var(--mbz-muted);
}

.hint--warn {
  color: #b34a4a;
}

.hint--empty {
  padding: 40px 24px;
  text-align: center;
  font-size: 14px;
}

/* ---------------- 出题按钮 ---------------- */

.practice__actions {
  display: flex;
  justify-content: center;
  padding-top: 6px;
}

.practice__submit {
  min-width: 220px;
  height: 54px;
  border: none;
  border-radius: 999px;
  background: var(--mbz-brand);
  color: #fff;
  font-size: 18px;
  font-weight: 700;
  cursor: pointer;
}

.practice__submit:disabled {
  background: #b9d3d0;
  color: #fff;
  cursor: not-allowed;
}

/* ---------------- 记录抽屉 ---------------- */

.drawer__sub {
  margin: 0 0 18px;
  font-size: 13px;
  color: var(--mbz-muted);
}

.records {
  min-height: 120px;
}

.record {
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-md);
  padding: 14px 16px;
  margin-bottom: 12px;
}

.record__title {
  margin: 0 0 6px;
  font-size: 15px;
  font-weight: 700;
  color: var(--mbz-ink);
}

.record__meta,
.record__score {
  margin: 0;
  font-size: 13px;
  color: var(--mbz-muted);
}

@media (max-width: 1100px) {
  .courses {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 900px) {
  .practice {
    padding: 24px 14px 56px;
  }

  .practice__title {
    font-size: 26px;
  }

  .practice__head {
    flex-direction: column;
    align-items: flex-start;
    gap: 14px;
  }

  .courses {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    padding: 16px;
    gap: 14px;
  }

  .card__head,
  .points,
  .hint {
    padding-left: 16px;
    padding-right: 16px;
  }
}

@media (max-width: 560px) {
  .courses {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
