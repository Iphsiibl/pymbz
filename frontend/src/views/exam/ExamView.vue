<script setup>
/**
 * 章节考试页 —— 组长按上游 mbz-edu.cn/practice/chapter 的结构重做。
 *
 * 上游流程：选择课程 → 「开始考试」按钮 → 答题页（20 不定项 + 5 论述 + 1 代码 + 1 场景）。
 * 上游还有一条「你有一场未完成的章节考试 → 继续考试」的提示，本地没有
 * 「继续未完成会话」的接口，页面里不编造这条提示（详见回报里的缺口说明）。
 *
 * 数据全部来自本系统后端：
 * - `GET /me/learning-courses` 有学习权限的课程（单课优先）
 * - `POST /practice/chapter-exam` 出题（出题上下文 = 各视频标题 + 摘要）
 * - `POST /practice/grade` 判分
 * - `GET /practice/history` 和 `GET /practice/{practiceId}` 已提交记录与试卷回顾
 */
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { fetchKnowledgePoints } from '@/api/catalog'
import { fetchPracticeDetail, retryPractice, startChapterExam } from '@/api/practice'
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
import { PAGE_SIZE, useCourseSelection } from '../practice/useCourseSelection.js'
import { useGenerationLeaveGuard, useGenerationTask } from '../practice/useGenerationTask.js'
import PracticeHistory from '../practice/PracticeHistory.vue'
import QuestionSheet from '@/components/QuestionSheet.vue'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const route = useRoute()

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
  sessionType: 'chapter_exam',
  studentId,
  onReady: handleGenerationReady,
  onFailed: handleGenerationFailed,
})
/** 同步请求中或后台出题等待中，都算忙碌（禁用选课并触发离开提醒）。 */
const busy = computed(() => submitting.value || taskWaiting.value)

const { leaveConfirmVisible, leaveCopy, confirmLeave, cancelLeave } = useGenerationLeaveGuard({
  busy,
  sessionType: 'chapter_exam',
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
} = useCourseSelection(fetchLearningCourses, busy, 'exam')

// Learning-page shortcut preselects the course for this chapter exam.
watch(
  () => [coursePage.value, route.query.courseId],
  ([page, rawCourseId]) => {
    const courseId = Array.isArray(rawCourseId) ? rawCourseId[0] : rawCourseId
    if (!courseId || !page?.items?.length || selectedCourse.value) return
    const course = page.items.find((item) => String(item.courseId) === String(courseId))
    if (course) chooseCourseWithScope(course)
  },
  { immediate: true },
)
/** 前往课程中心选课。 */
function goBuyCourses() {
  router.push('/courses')
}

/**
 * 本课观看情况：**视频没看到 80% 就不给对应章节出题和考试**（2026-12-14 组长决定）。
 *
 * 数据来自观看记录表 `student_video_progress`（契约 §2.22，与学情分析同源），
 * 接口直接给出每节课的 `watchedPercent` / `examReady`，前端不再自己算。
 */
const outline = ref(null)

/** 本课全部课时（打平章节）。 */
const courseVideos = computed(() =>
  (outline.value?.chapters || []).flatMap((chapter) =>
    (chapter.videos || []).map((video) => ({
      ...video,
      chapterTitle: chapter.chapterTitle,
    })),
  ),
)
/** 达标的课时：观看 ≥ 80%（或已看完）→ 可以出题考试。 */
const readyVideos = computed(() => courseVideos.value.filter((video) => video.examReady))
/** 没看完的课时 → 提醒卡里逐条给「去观看」。 */
const pendingVideos = computed(() => courseVideos.value.filter((video) => !video.examReady))
/** 能拿去出题的：达标 + 有摘要（摘要全空时后端会回 20005）。 */
const examVideos = computed(() => readyVideos.value.filter((video) => video.summary?.trim()))
/** 能不能开考：没选课 / 没加载目录 / 一个可考的课时都没有。 */
const canStartExam = computed(() => !outline.value || examVideos.value.length > 0)

// 观看目录加载令牌：快速换课时不让旧课程的响应覆盖当前展示（与 useRequest 同思路）。
let scopeToken = 0

async function loadScope(course) {
  const token = ++scopeToken
  outline.value = null
  try {
    const data = await fetchCourseVideos(course.courseId)
    if (token !== scopeToken || selectedCourse.value?.courseId !== course.courseId) return
    outline.value = data
  } catch {
    // 拿不到观看记录时不阻断考试（出题仍按课程目录走）。
    if (token === scopeToken) outline.value = null
  }
}

function chooseCourseWithScope(course) {
  chooseCourse(course)
  loadScope(course)
}

/**
 * 开始考试：把该课程下**看完 ≥80%** 的视频（标题 + 摘要）交给后端出题。
 * 摘要全为空时后端返回 20005「该章节暂无可考内容」。
 */
async function startExam() {
  const course = selectedCourse.value
  if (!course || busy.value) return
  if (!studentId.value) {
    ElMessage.error('当前登录账号没有关联学员编号，请重新登录或联系管理员')
    return
  }
  submitting.value = true
  try {
    let videos = examVideos.value
    if (!outline.value) {
      // 观看记录拿不到时的兜底：退回课程目录，不阻断考试。
      const points = await fetchKnowledgePoints(course.courseId)
      videos = (points?.items || []).filter((item) => item.summary?.trim())
    }
    if (!videos.length) {
      ElMessage.warning(
        outline.value
          ? '这门课还没有看完到 80% 的视频——先去学习页补看再回来考试'
          : '该课程暂无可用考试摘要',
      )
      return
    }
    const data = await startChapterExam({
      studentId: studentId.value,
      courseId: course.courseId,
      courseTitle: course.title,
      videos: videos.map((item) => ({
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
 * 从考试记录继续：出题中回到等待，待作答打开答题页，
 * 失败记录给出原因（不占用次数，可重新开始）。
 */
function resumeRecord(record) {
  if (!record?.practiceId) return
  const state = recordState(record)
  if (state === 'failed') {
    ElMessage.error(record.generationError || '本次出题失败，请重新开始考试')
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
      ElMessage.error(paper.generationError || record.generationError || '本次出题失败，请重新开始考试')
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

/** 复用已提交旧卷再次考试：打开确认弹窗，确认后重建会话，章节考试不提供暂存。 */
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
    if (error?.code == null) ElMessage.error('再次考试失败，请稍后重试')
  } finally {
    retrying.value = false
  }
}
</script>

<template>
  <div class="exam">
    <header class="exam__head">
      <div>
        <h1 class="exam__title">章节考试</h1>
        <p class="exam__sub">选择课程，一键生成整章考试（20 选择 + 5 论述 + 1 代码 + 1 场景）</p>
      </div>
      <button class="exam__records" type="button" @click="recordsVisible = true">考试记录</button>
    </header>

    <QuestionSheet
      v-if="phase === 'answer' && session"
      :key="session.practiceId"
      title="章节考试"
      session-type="chapter_exam"
      :subtitle="session.courseTitle"
      :practice-id="session.practiceId"
      :questions="session.questions"
      @back="backToSetup"
      @retry="retrySession(session)"
    />

    <template v-else>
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
            @click="chooseCourseWithScope(course)"
          />
        </div>

        <p v-if="selectedCourse && courseVideos.length" class="scope-line">
          「{{ selectedCourse.title }}」共 {{ courseVideos.length }} 个视频，已看完
          {{ readyVideos.length }} 个——只有看完 80% 的视频才出题考试。
        </p>

        <WatchGateNotice
          v-if="selectedCourse && pendingVideos.length"
          class="scope-gate"
          :videos="pendingVideos"
          :course-id="selectedCourse.courseId"
          title="还有视频没看完，补看后即可开考"
        />

        <RequestState v-if="courseError" :error="courseError" @retry="retryCourses" />
        <el-empty
          v-else-if="!loadingCourses && !coursePage?.items?.length"
          :description="scope === 'purchase' ? '还没有单独购买的课程' : scope === 'vip' && coursePage?.vip.active ? '暂无额外的 VIP 课程' : '暂无可用课程，请购买单课或开通 VIP'"
        >
          <button class="exam__records" type="button" @click="goBuyCourses">去选课</button>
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

      <div class="exam__actions">
        <button
          class="exam__submit"
          type="button"
          :disabled="!selectedCourse || busy || !canStartExam"
          @click="startExam"
        >
          {{ busy ? '出题中…' : '开始考试' }}
        </button>
        <div class="exam__notice">
          <span class="exam__notice__icon" aria-hidden="true">i</span>
          <div class="exam__notice__body">
            <p class="exam__notice__main">章节考试每天限 1 次，开始前请确认时间充裕</p>
            <p class="exam__notice__sub">
              整章固定出 20 道不定项 + 5 道论述 + 1 道代码 + 1 道场景；出题需调用大模型，请耐心等待
            </p>
          </div>
        </div>
      </div>
    </template>

    <PracticeHistory
      v-model="recordsVisible"
      :student-id="studentId"
      session-type="chapter_exam"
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
      :title="retryDialogTitle('chapter_exam')"
      eyebrow="复用旧卷"
      tone="brand"
      :confirm-text="retryLabel('chapter_exam')"
      cancel-text="取消"
      :loading="retrying"
      @confirm="confirmRetry"
      @cancel="cancelRetry"
    >
      <div class="retry-dialog">
        <p class="mbz-retry-lead">{{ retryConfirmMessage('chapter_exam') }}</p>
        <div class="mbz-retry-facts">
          <div>
            <strong>复用原卷</strong>
            <span>沿用本次试卷题目，不重新调用大模型出题</span>
          </div>
          <div>
            <strong>重新作答</strong>
            <span>当前答题页内容会清空，章节考试不支持暂存</span>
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
.exam {
  max-width: 1180px;
  margin: 0 auto;
  padding: 36px 24px 72px;
}

.exam__head {
  display: flex;
  align-items: flex-start;
  justify-content: space-between;
  gap: 20px;
  margin-bottom: 26px;
}

.exam__title {
  margin: 0;
  font-size: 34px;
  font-weight: 800;
  color: var(--mbz-ink);
}

.exam__sub {
  margin: 10px 0 0;
  font-size: 15px;
  color: var(--mbz-muted);
}

.exam__records {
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

.exam__records:hover {
  background: var(--mbz-brand-soft);
}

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

.exam__actions {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 10px;
  padding-top: 6px;
}

.exam__submit {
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

.exam__submit:disabled {
  background: #b9d3d0;
  color: #fff;
  cursor: not-allowed;
}

.exam__notice {
  display: flex;
  align-items: flex-start;
  gap: 12px;
  width: min(640px, 100%);
  box-sizing: border-box;
  padding: 14px 20px;
  border: 1px solid #f0d9a8;
  border-radius: var(--mbz-radius-md);
  background: #fff7e8;
  text-align: left;
}

.exam__notice__icon {
  flex: none;
  width: 22px;
  height: 22px;
  margin-top: 2px;
  border-radius: 50%;
  background: #e2a23b;
  color: #fff;
  font-size: 13px;
  font-weight: 800;
  font-style: normal;
  display: inline-flex;
  align-items: center;
  justify-content: center;
}

.exam__notice__main {
  margin: 0;
  font-size: 14px;
  font-weight: 700;
  color: #8a5a00;
}

.exam__notice__sub {
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 1.6;
  color: #a4741c;
}

.scope-line {
  margin: 0;
  padding: 10px 4px 0;
  font-size: 13px;
  line-height: 1.6;
  color: var(--mbz-muted);
}

@media (max-width: 1100px) {
  .courses {
    grid-template-columns: repeat(3, minmax(0, 1fr));
  }
}

@media (max-width: 900px) {
  .exam {
    padding: 24px 14px 56px;
  }

  .exam__title {
    font-size: 26px;
  }

  .exam__head {
    flex-direction: column;
    align-items: flex-start;
    gap: 14px;
  }

  .courses {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    padding: 16px;
    gap: 14px;
  }

  .card__head {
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
