<script setup>
/**
 * 章节考试页 —— 组长按上游 mbz-edu.cn/practice/chapter 的结构重做。
 *
 * 上游流程：选择课程 → 「开始考试」按钮 → 答题页（20 不定项 + 5 论述 + 1 代码 + 1 场景）。
 * 上游还有一条「你有一场未完成的章节考试 → 继续考试」的提示，本地没有
 * 「继续未完成会话」的接口，页面里不编造这条提示（详见回报里的缺口说明）。
 *
 * 数据全部来自本系统后端：
 * - `GET /me/courses` 课程列表（只列**已购**课程，决策 D-20；空态给「去购课」引导）
 * - `POST /practice/chapter-exam` 出题（出题上下文 = 各视频标题 + 摘要）
 * - `POST /practice/grade` 判分
 * - `GET /me/practice-records?sessionType=chapter_exam` 考试记录
 */
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { fetchKnowledgePoints } from '@/api/catalog'
import { fetchHistory, startChapterExam } from '@/api/practice'
import { fetchMyCourses } from '@/api/me'
import QuestionSheet from '@/components/QuestionSheet.vue'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const PAGE_SIZE = 12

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
const starting = ref(false)
const session = ref(null)

const recordsVisible = ref(false)
const records = ref([])
const recordsLoading = ref(false)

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

function chooseCourse(course) {
  selectedCourse.value = course
}

/**
 * 开始考试：把该课程下的视频（标题 + 摘要）交给后端出题。
 * 摘要全为空时后端返回 20005「该章节暂无可考内容」。
 */
async function startExam() {
  if (!selectedCourse.value || starting.value) return
  if (!studentId.value) {
    ElMessage.error('当前登录账号没有关联学员编号，请重新登录或联系管理员')
    return
  }
  starting.value = true
  try {
    const points = await fetchKnowledgePoints(selectedCourse.value.courseId)
    const data = await startChapterExam({
      studentId: studentId.value,
      courseId: selectedCourse.value.courseId,
      courseTitle: selectedCourse.value.title,
      videos: (points?.items || []).map((item) => ({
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
    starting.value = false
  }
}

function backToSetup() {
  phase.value = 'setup'
}

async function openRecords() {
  recordsVisible.value = true
  recordsLoading.value = true
  try {
    const data = await fetchHistory(studentId.value, 'chapter_exam')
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
  <div class="exam">
    <header class="exam__head">
      <div>
        <h1 class="exam__title">章节考试</h1>
        <p class="exam__sub">选择课程，一键生成整章考试（20 选择 + 5 论述 + 1 代码 + 1 场景）</p>
      </div>
      <button class="exam__records" type="button" @click="openRecords">考试记录</button>
    </header>

    <QuestionSheet
      v-if="phase === 'answer' && session"
      title="章节考试"
      :subtitle="selectedCourse?.title"
      :practice-id="session.practiceId"
      :questions="session.questions"
      @back="backToSetup"
    />

    <template v-else>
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
          description="还没有已购课程——去课程中心挑一门，点「购课」后再来考试"
        >
          <button class="exam__records" type="button" @click="goBuyCourses">去购课</button>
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

      <div class="exam__actions">
        <button
          class="exam__submit"
          type="button"
          :disabled="!selectedCourse || starting"
          @click="startExam"
        >
          {{ starting ? '出题中…' : '开始考试' }}
        </button>
        <p class="exam__tip">
          章节考试每天限 1 次（决策 FR-040），出题上下文取课程下各视频的标题与摘要
        </p>
      </div>
    </template>

    <el-drawer v-model="recordsVisible" title="考试记录" size="420px">
      <p class="drawer__sub">回顾你每次章节考试的成绩与作答</p>
      <div v-loading="recordsLoading" class="records">
        <el-empty v-if="!recordsLoading && !records.length" description="还没有考试记录，去开始一次考试吧" />
        <article v-for="record in records" :key="record.practiceId" class="record">
          <h3 class="record__title">{{ record.courseTitle || '未命名课程' }}</h3>
          <p class="record__meta">章节考试 · {{ formatTime(record.submittedAt) }}</p>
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

.exam__tip {
  margin: 0;
  font-size: 13px;
  color: var(--mbz-muted);
  text-align: center;
}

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
