<script setup>
/**
 * 开始练习页 —— 自主练习（组长按上游 mbz-edu.cn/practice 的结构重做）。
 *
 * 上游流程：① 选择课程（卡片，选中打勾）→ ② 选择知识点（胶囊标签，可多选，
 * 头部显示「已选 N 个 · 约 X 分钟」）→ 「出 题」按钮 → 答题页。
 *
 * 数据全部来自本系统后端，不调上游接口：
 * - `GET /me/learning-courses` 有学习权限的课程（单课优先）
 * - `GET /catalog/courses/{id}/knowledge-points` 该课程的知识点（= 本地 video）
 * - `POST /practice/generate` 出题（后端自己从 video.content_md 读课件）
 * - `POST /practice/grade` 判分
 * - `GET /practice/history` 和 `GET /practice/{practiceId}` 已提交记录与试卷回顾
 *
 * 时长准入按决策 D-01：**前端按 45–120 分钟校验，后端不校验**。
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import {
  fetchAvailableVideos,
  fetchPracticeDetail,
  generatePractice,
  retryPractice,
} from '@/api/practice'
import {
  detailGenerationStatus,
  recordState,
  retryConfirmMessage,
  retryDialogTitle,
  retryLabel,
} from '@/utils/practiceSession'
import { fetchCourseVideos } from '@/api/me'
import { fetchLearningCourses } from '@/api/vip'
import ConfirmDialog from '@/components/ConfirmDialog.vue'
import CourseAccessFilters from '@/components/CourseAccessFilters.vue'
import CourseCard from '@/components/CourseCard.vue'
import RequestState from '@/components/RequestState.vue'
import WatchGateNotice from '@/components/WatchGateNotice.vue'
import { PAGE_SIZE, useCourseSelection, usePracticePoints } from './useCourseSelection.js'
import { useGenerationLeaveGuard, useGenerationTask } from './useGenerationTask.js'
import PracticeHistory from './PracticeHistory.vue'
import QuestionSheet from '@/components/QuestionSheet.vue'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const route = useRoute()

/** 决策 D-01：练习时长准入区间（分钟），前端校验、后端不校验。 */
const MIN_MINUTES = 45
const MAX_MINUTES = 120

/** 时长进度条刻度上限（分钟）：覆盖上限 120 再留余量，保证达标窗口可见。 */
const BAR_MAX_MINUTES = 180

const auth = useAuthStore()

/** 学员 id 来自当前登录身份，不允许回退到固定演示学员。 */
const studentId = computed(
  () => auth.user?.studentId || auth.user?.student_id || auth.studentId || '',
)

const phase = ref('setup') // setup | answer
const submitting = ref(false)
const session = ref(null)
const retrying = ref(false)
const retryConfirmVisible = ref(false)
const retryTarget = ref(null)
const recordsVisible = ref(false)

/** 打开一份已就绪的试卷进入答题页。 */
function openPaper(data, fallbackTitle = '') {
  session.value = {
    practiceId: data.practiceId,
    courseTitle: data.courseTitle || fallbackTitle || '',
    questions: data.questions || [],
    warnings: data.warnings || [],
  }
  recordsVisible.value = false
  phase.value = 'answer'
}

function handleGenerationReady(detail) {
  if (!detail) {
    ElMessage.error('出题失败，请稍后重试')
    return
  }
  if (!(detail.questions || []).length) {
    ElMessage.error(detail.generationError || '本次没有出成题目，请稍后重试')
    return
  }
  openPaper(detail)
}

function handleGenerationFailed(detail) {
  ElMessage.error(detail?.generationError || '出题失败，请稍后重试')
}

const {
  waiting: taskWaiting,
  begin: beginGeneration,
  resume: resumeGeneration,
} = useGenerationTask({
  sessionType: 'practice',
  studentId,
  onReady: handleGenerationReady,
  onFailed: handleGenerationFailed,
})
/** 同步请求中或后台出题等待中，都算忙碌（禁用选课并触发离开提醒）。 */
const busy = computed(() => submitting.value || taskWaiting.value)

const { leaveConfirmVisible, leaveCopy, confirmLeave, cancelLeave } = useGenerationLeaveGuard({
  busy,
  sessionType: 'practice',
})

onMounted(() => {
  if (studentId.value) resumeGeneration()
})
watch(studentId, (id) => {
  if (id) resumeGeneration()
})

const {
  page, coursePage, loadingCourses, courseError, retryCourses,
  selectedCourse, changePage, chooseCourse, scope, changeScope,
} = useCourseSelection(fetchLearningCourses, busy, 'practice')

// Learning-page shortcuts pass the course and current chapter videos in the URL.
watch(
  () => [coursePage.value, route.query.courseId],
  ([page, rawCourseId]) => {
    const courseId = Array.isArray(rawCourseId) ? rawCourseId[0] : rawCourseId
    if (!courseId || !page?.items?.length || selectedCourse.value) return
    const course = page.items.find((item) => String(item.courseId) === String(courseId))
    if (course) chooseCourse(course)
  },
  { immediate: true },
)
const {
  knowledgePoints, loadingPoints, pointsError, retryPoints, selectedPoints, togglePoint, watchKnown,
  pointLockReason, preselectPoints,
} = usePracticePoints(
  selectedCourse,
  (courseId) => fetchAvailableVideos(studentId.value, courseId),
  busy,
  (courseId) => fetchCourseVideos(courseId),
)

let appliedVideoSelectionKey = ''
watch(
  () => [knowledgePoints.value, route.query.videoIds, selectedCourse.value?.courseId],
  ([points, rawVideoIds, courseId]) => {
    const queryValue = Array.isArray(rawVideoIds) ? rawVideoIds[0] : rawVideoIds
    const target = route.query.courseId
    if (!courseId || String(courseId) !== (Array.isArray(target) ? target[0] : target)) return
    if (!points?.length || !queryValue) return
    const key = `${courseId}:${queryValue}`
    if (key === appliedVideoSelectionKey) return
    const videoIds = new Set(String(queryValue).split(',').filter(Boolean))
    preselectPoints(videoIds)
    appliedVideoSelectionKey = key
  },
  { immediate: true },
)
/** 选中的知识点总时长（分钟）。 */
const selectedMinutes = computed(() => {
  const seconds = selectedPoints.value.reduce(
    (sum, item) => sum + Number(item.durationSeconds || 0),
    0,
  )
  return Math.round(seconds / 60)
})

const selectedCount = computed(() => selectedPoints.value.length)

/**
 * 出题门槛：**视频没看完 80% 就不给出题**（2026-12-14 组长决定）。
 *
 * 观看记录取不到时（`watchKnown` 为 false）不设门槛，避免把页面卡死。
 */
// 未达标的小节仍保留原编号，方便对照补看提示。
const pendingPoints = computed(() =>
  watchKnown.value ? (knowledgePoints.value || []).filter((item) => !item.examReady) : [],
)

/** 时长是否落在 45–120 分钟区间。 */
const durationOk = computed(
  () => selectedMinutes.value >= MIN_MINUTES && selectedMinutes.value <= MAX_MINUTES,
)

/**
 * 知识点标题展示前剥掉自带序号前缀（「1、」「1.1 」「1. 」等），
 * 避免和列表序号叠成「1、 1、」。仅用于展示；出题上下文仍传原始标题。
 */
function displayTitle(title) {
  return String(title || '').replace(/^\s*\d+\s*(?:[、，,]|\.\d+|\.(?!\d))\s*/, '')
}

/** 时长状态：empty 未勾选 / low 不足 / ok 达标 / high 超出，驱动提示条配色。 */
const durationState = computed(() => {
  if (!selectedCount.value) return 'empty'
  if (selectedMinutes.value < MIN_MINUTES) return 'low'
  if (selectedMinutes.value > MAX_MINUTES) return 'high'
  return 'ok'
})

/** 步骤二的提示文案：常驻展示已选时长与达标差距，配合右侧固定区间标签。 */
const durationHint = computed(() => {
  if (!selectedCount.value) return '尚未勾选知识点，在上方点选要练习的视频'
  const text = `已选 ${selectedCount.value} 个知识点 · 总时长约 ${selectedMinutes.value} 分钟`
  if (selectedMinutes.value < MIN_MINUTES) {
    return `${text}，未达 ${MIN_MINUTES} 分钟，还差 ${MIN_MINUTES - selectedMinutes.value} 分钟`
  }
  if (selectedMinutes.value > MAX_MINUTES) {
    return `${text}，超出 ${MAX_MINUTES} 分钟上限 ${selectedMinutes.value - MAX_MINUTES} 分钟`
  }
  return `${text}，已满足出题要求`
})

/** 进度条几何：填充 = 已选时长，高亮窗口 = 45–120 达标区间。 */
const durationBar = computed(() => ({
  fill: (Math.min(selectedMinutes.value, BAR_MAX_MINUTES) / BAR_MAX_MINUTES) * 100,
  windowLeft: (MIN_MINUTES / BAR_MAX_MINUTES) * 100,
  windowWidth: ((MAX_MINUTES - MIN_MINUTES) / BAR_MAX_MINUTES) * 100,
}))

const canGenerate = computed(
  () => Boolean(selectedCourse.value) && selectedCount.value > 0 && durationOk.value && !busy.value,
)

/** 前往课程中心选课。 */
function goBuyCourses() {
  router.push('/courses')
}

/** 出题：把选中的知识点 id 交给后端，后端自己读课件（决策 D-18）。 */
async function generate() {
  if (!canGenerate.value) return
  if (!studentId.value) {
    ElMessage.error('当前登录账号没有关联学员编号，请重新登录或联系管理员')
    return
  }
  const course = selectedCourse.value
  submitting.value = true
  try {
    const data = await generatePractice({
      studentId: studentId.value,
      courseId: course.courseId,
      courseTitle: course.title,
      videos: selectedPoints.value.map((item) => ({
        videoId: item.videoId,
        title: item.title,
        summary: item.summary,
      })),
    })
    const status = detailGenerationStatus(data)
    if (status === 'failed') {
      ElMessage.error(data.generationError || '出题失败，请稍后重试')
      return
    }
    if (status === 'generating') {
      // 接口立即返回会话 id，出题在后台继续；等待面板与轮询由任务标记驱动。
      beginGeneration({
        practiceId: data.practiceId,
        courseTitle: data.courseTitle || course.title,
        startedAt: Date.now(),
      })
      return
    }
    // 兼容仍以空题目列表表示出题失败的旧服务。
    if (!(data.questions || []).length) {
      const detail = (data.warnings || []).join('；')
      ElMessage.warning(detail || '本次没有出成题目，请稍后重试')
      return
    }
    openPaper(data, course.title)
  } catch (error) {
    if (error?.code === 70007) retryCourses()
    // http 拦截器已展示接口错误，避免重复弹窗。
    if (error?.code == null) ElMessage.error('出题失败，请稍后重试')
  } finally {
    submitting.value = false
  }
}

function backToSetup() {
  phase.value = 'setup'
}

/**
 * 从练习记录继续：出题中回到等待，待作答/草稿打开答题页，
 * 失败记录给出原因（不占用次数，可重新出题）。
 */
function resumeRecord(record) {
  if (!record?.practiceId) return
  const state = recordState(record)
  if (state === 'failed') {
    ElMessage.error(record.generationError || '本次出题失败，请重新出题')
    return
  }
  if (state === 'generating') {
    recordsVisible.value = false
    beginGeneration({
      practiceId: record.practiceId,
      courseTitle: record.courseTitle || '',
      startedAt: record.startedAt ? Date.parse(record.startedAt) || Date.now() : Date.now(),
    })
    return
  }
  loadPaper(record)
}

/** 详情接口会回填草稿 myAnswer；同时兼容出题尚未完成 / 已失败的竞态。 */
async function loadPaper(record) {
  try {
    const paper = await fetchPracticeDetail(record.practiceId)
    const status = detailGenerationStatus(paper)
    if (status === 'generating') {
      recordsVisible.value = false
      beginGeneration({
        practiceId: paper.practiceId || record.practiceId,
        courseTitle: paper.courseTitle || record.courseTitle || '',
        startedAt: paper.startedAt ? Date.parse(paper.startedAt) || Date.now() : Date.now(),
      })
      return
    }
    if (status === 'failed') {
      ElMessage.error(paper.generationError || record.generationError || '本次出题失败，请重新出题')
      return
    }
    if (!(paper.questions || []).length) {
      ElMessage.warning((paper.warnings || []).join('；') || '本次没有出成题目，请稍后重试')
      return
    }
    openPaper(paper, record.courseTitle || '')
  } catch (error) {
    // http 拦截器已展示接口错误，避免重复弹窗。
    if (error?.code == null) ElMessage.error('加载试卷失败，请稍后重试')
  }
}

/** 复用旧卷再次练习：打开确认弹窗，确认后重建会话，题目不做任何修改。 */
function retrySession(target) {
  const practiceId = target?.practiceId || session.value?.practiceId
  if (!practiceId || retrying.value) return
  retryTarget.value = target || session.value
  retryConfirmVisible.value = true
}

function cancelRetry() {
  retryTarget.value = null
}

async function confirmRetry() {
  const target = retryTarget.value || session.value
  const practiceId = target?.practiceId || session.value?.practiceId
  if (!practiceId || retrying.value) return
  retrying.value = true
  try {
    const data = await retryPractice(practiceId)
    session.value = {
      practiceId: data.practiceId,
      courseTitle:
        data.courseTitle || target?.courseTitle || session.value?.courseTitle || '',
      questions: data.questions || [],
      warnings: data.warnings || [],
    }
    recordsVisible.value = false
    retryConfirmVisible.value = false
    retryTarget.value = null
    phase.value = 'answer'
  } catch (error) {
    retryConfirmVisible.value = false
    retryTarget.value = null
    if (error?.code == null) ElMessage.error('再次练习失败，请稍后重试')
  } finally {
    retrying.value = false
  }
}
</script>

<template>
  <div class="practice">
    <header class="practice__head">
      <div>
        <h1 class="practice__title">开始练习</h1>
        <p class="practice__sub">选择课程和知识点，一键生成练习题</p>
      </div>
      <button class="practice__records" type="button" @click="recordsVisible = true">练习记录</button>
    </header>

    <QuestionSheet
      v-if="phase === 'answer' && session"
      :key="session.practiceId"
      title="练习答题"
      session-type="practice"
      :subtitle="session.courseTitle"
      :practice-id="session.practiceId"
      :questions="session.questions"
      @back="backToSetup"
      @retry="retrySession(session)"
    />

    <template v-else>
      <!-- ① 选择课程 -->
      <section class="card">
        <header class="card__head">
          <span class="card__step">1</span>
          <h2 class="card__title">选择课程</h2>
          <span v-if="coursePage" class="card__meta">共 {{ coursePage.total }} 门课程</span>
        </header>

        <CourseAccessFilters class="access-tabs" :scope="scope" :disabled="busy" @change="changeScope" />
        <div v-loading="loadingCourses" class="courses">
          <CourseCard
            v-for="course in coursePage?.items"
            :key="course.courseId"
            :course="course"
            selectable
            :disabled="busy || !course.hasMaterial"
            :selected="selectedCourse?.courseId === course.courseId"
            @click="chooseCourse(course)"
          />
        </div>

        <RequestState v-if="courseError" :error="courseError" @retry="retryCourses" />
        <el-empty
          v-else-if="!loadingCourses && !coursePage?.items?.length"
          :description="scope === 'purchase' ? '还没有单独购买的课程' : scope === 'vip' && coursePage?.vip.active ? '暂无额外的 VIP 课程' : '暂无可用课程，请购买单课或开通 VIP'"
        >
          <button class="practice__records" type="button" @click="goBuyCourses">去选课</button>
          <RouterLink v-if="!coursePage?.vip.active" to="/vip" class="text-link vip-link">开通或续订 VIP</RouterLink>
        </el-empty>

        <div v-if="coursePage?.totalPages > 1" class="pagination">
          <el-pagination
            background
            layout="prev, pager, next"
            :current-page="page"
            :page-size="PAGE_SIZE"
            :total="coursePage.total"
            :disabled="busy"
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

        <RequestState v-else-if="pointsError" :error="pointsError" @retry="retryPoints" />

        <div v-else-if="!knowledgePoints.length" class="hint hint--empty">
          该课程暂无知识点（本地还没有导入课件）
        </div>

        <template v-else>
          <WatchGateNotice
            v-if="pendingPoints.length"
            class="practice__gate"
            :videos="pendingPoints"
            :course-id="selectedCourse.courseId"
            title="这些视频还没看完，补看后即可出题"
          />
          <p class="point-guide">请从第 1 节开始依次选择。取消某一节时，后续已选小节也会一并取消。</p>
          <div class="points">
            <button
              v-for="(point, index) in knowledgePoints"
              :key="point.videoId"
              class="point"
              :class="{ 'point--active': index < selectedCount }"
              type="button"
              :aria-pressed="index < selectedCount"
              :disabled="busy || Boolean(pointLockReason(index))"
              :title="pointLockReason(index) || undefined"
              @click="togglePoint(point)"
            >
              {{ index + 1 }}、{{ displayTitle(point.title) }}
              <span v-if="point.hasContent === false">（暂无课件）</span>
              <span v-else-if="watchKnown && !point.examReady">（待补看）</span>
            </button>
          </div>
          <div class="duration" :class="`duration--${durationState}`">
            <div class="duration__row">
              <span class="duration__text">{{ durationHint }}</span>
              <span class="duration__range">允许区间 {{ MIN_MINUTES }}~{{ MAX_MINUTES }} 分钟</span>
            </div>
            <div class="duration__bar">
              <span
                class="duration__window"
                :style="{ left: durationBar.windowLeft + '%', width: durationBar.windowWidth + '%' }"
              />
              <span class="duration__fill" :style="{ width: durationBar.fill + '%' }" />
            </div>
          </div>
        </template>
      </section>

      <div class="practice__actions">
        <button class="practice__submit" type="button" :disabled="!canGenerate" @click="generate">
          {{ busy ? '出题中…' : '出 题' }}
        </button>
      </div>
    </template>

    <!-- 练习记录 -->
    <PracticeHistory
      v-model="recordsVisible"
      :student-id="studentId"
      session-type="practice"
      @resume="resumeRecord"
      @retry="retrySession"
    />

    <ConfirmDialog
      v-model="leaveConfirmVisible"
      :title="leaveCopy.title"
      :eyebrow="leaveCopy.eyebrow"
      tone="warning"
      :confirm-text="leaveCopy.confirmText"
      :cancel-text="leaveCopy.cancelText"
      @confirm="confirmLeave"
      @cancel="cancelLeave"
    >
      <p class="mbz-retry-lead">{{ leaveCopy.message }}</p>
    </ConfirmDialog>

    <ConfirmDialog
      v-model="retryConfirmVisible"
      :title="retryDialogTitle('practice')"
      eyebrow="复用旧卷"
      tone="brand"
      :confirm-text="retryLabel('practice')"
      cancel-text="取消"
      :loading="retrying"
      @confirm="confirmRetry"
      @cancel="cancelRetry"
    >
      <div class="retry-dialog">
        <p class="mbz-retry-lead">{{ retryConfirmMessage('practice') }}</p>
        <div class="mbz-retry-facts">
          <div>
            <strong>复用原卷</strong>
            <span>沿用本次试卷题目，不重新调用大模型出题</span>
          </div>
          <div>
            <strong>重新作答</strong>
            <span>当前答题页内容会清空，提交判分成功后计入当天次数</span>
          </div>
          <div>
            <strong>保留旧成绩</strong>
            <span>原成绩与作答继续保留在学情分析中</span>
          </div>
        </div>
      </div>
    </ConfirmDialog>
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

.access-tabs { margin: 18px 24px 0; }
.vip-link { margin-left: 14px; }
@media (max-width: 900px) {
  .access-tabs { margin-inline: 16px; }
}
.courses {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 20px;
  padding: 24px;
  min-height: 120px;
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

.point-guide {
  margin: 16px 24px 0;
  font-size: 14px;
  color: var(--mbz-muted);
}
.point:disabled {
  background: #f6f7f9;
  border-color: #e4e7ed;
  color: #727c8d;
  cursor: not-allowed;
}
.point:not(:disabled):hover {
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

/* ---------------- 时长提示条（决策 D-01：45–120 分钟常驻可见） ---------------- */

.duration {
  display: grid;
  gap: 10px;
  margin: 0 24px 22px;
  padding: 14px 18px;
  border: 1px solid transparent;
  border-radius: var(--mbz-radius-md);
}

.duration--empty {
  background: #f5f6fa;
  color: var(--mbz-muted);
}

.duration--low {
  background: #fff7e8;
  border-color: #f0d9a8;
  color: #8a5a00;
}

.duration--ok {
  background: #e9f7ef;
  border-color: #bfe4cd;
  color: #1e7a4f;
}

.duration--high {
  background: #fdeeee;
  border-color: #f0c4c0;
  color: #a83a31;
}

.duration__row {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  justify-content: space-between;
  gap: 6px 16px;
}

.duration__text {
  font-size: 14px;
  font-weight: 600;
}

.duration__range {
  flex: none;
  font-size: 12px;
  font-weight: 600;
  opacity: 0.72;
  white-space: nowrap;
}

.duration__bar {
  position: relative;
  height: 6px;
  border-radius: 999px;
  background: rgba(28, 32, 44, 0.08);
  overflow: hidden;
}

.duration__window {
  position: absolute;
  top: 0;
  height: 100%;
  background: rgba(28, 32, 44, 0.1);
}

.duration__fill {
  position: absolute;
  left: 0;
  top: 0;
  height: 100%;
  border-radius: 999px;
  transition: width 0.25s ease;
}

.duration--empty .duration__fill { background: #c9ced9; }
.duration--low .duration__fill { background: #e2a23b; }
.duration--ok .duration__fill { background: #2e9e6b; }
.duration--high .duration__fill { background: #d05a4e; }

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

  .duration {
    margin-left: 16px;
    margin-right: 16px;
  }
}

@media (max-width: 560px) {
  .courses {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
