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
import { computed, ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { fetchKnowledgePoints } from '@/api/catalog'
import { startChapterExam } from '@/api/practice'
import { fetchLearningCourses } from '@/api/vip'
import CourseAccessFilters from '@/components/CourseAccessFilters.vue'
import CourseCard from '@/components/CourseCard.vue'
import RequestState from '@/components/RequestState.vue'
import { PAGE_SIZE, useCourseSelection } from '../practice/useCourseSelection.js'
import PracticeHistory from '../practice/PracticeHistory.vue'
import QuestionSheet from '@/components/QuestionSheet.vue'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()

const auth = useAuthStore()

/** 学员 id 来自当前登录身份，不允许回退到固定演示学员。 */
const studentId = computed(
  () => auth.user?.studentId || auth.user?.student_id || auth.studentId || '',
)

const phase = ref('setup') // setup | answer
const starting = ref(false)
const {
  page, coursePage, loadingCourses, courseError, retryCourses,
  selectedCourse, changePage, chooseCourse, scope, changeScope,
} = useCourseSelection(fetchLearningCourses, starting, 'exam')
const session = ref(null)

const recordsVisible = ref(false)

/** 前往课程中心选课。 */
function goBuyCourses() {
  router.push('/courses')
}

/**
 * 开始考试：把该课程下的视频（标题 + 摘要）交给后端出题。
 * 摘要全为空时后端返回 20005「该章节暂无可考内容」。
 */
async function startExam() {
  const course = selectedCourse.value
  if (!course || starting.value) return
  if (!studentId.value) {
    ElMessage.error('当前登录账号没有关联学员编号，请重新登录或联系管理员')
    return
  }
  starting.value = true
  try {
    const points = await fetchKnowledgePoints(course.courseId)
    const videos = (points?.items || []).filter((item) => item.summary?.trim())
    if (!videos.length) {
      ElMessage.warning('该课程暂无可用考试摘要')
      retryCourses()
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
    // 兼容仍以空题目列表表示出题失败的旧服务。
    if (!(data.questions || []).length) {
      const detail = (data.warnings || []).join('；')
      ElMessage.warning(detail || '本次没有出成题目，请稍后重试')
      return
    }
    session.value = {
      practiceId: data.practiceId,
      courseTitle: course.title,
      questions: data.questions || [],
      warnings: data.warnings || [],
    }
    phase.value = 'answer'
  } catch (error) {
    if (error?.code === 70007) retryCourses()
    // http 拦截器已展示接口错误，避免重复弹窗。
    if (error?.code == null) ElMessage.error('出题失败，请稍后重试')
  } finally {
    starting.value = false
  }
}

function backToSetup() {
  phase.value = 'setup'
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
      title="章节考试"
      :subtitle="session.courseTitle"
      :practice-id="session.practiceId"
      :questions="session.questions"
      @back="backToSetup"
    />

    <template v-else>
      <section class="card">
        <header class="card__head">
          <span class="card__step">1</span>
          <h2 class="card__title">选择课程</h2>
          <span v-if="coursePage" class="card__meta">共 {{ coursePage.total }} 门课程</span>
        </header>

        <CourseAccessFilters class="access-tabs" :scope="scope" :disabled="starting" @change="changeScope" />
        <div v-loading="loadingCourses" class="courses">
          <CourseCard
            v-for="course in coursePage?.items"
            :key="course.courseId"
            :course="course"
            selectable
            :disabled="starting || !course.hasMaterial"
            :selected="selectedCourse?.courseId === course.courseId"
            @click="chooseCourse(course)"
          />
        </div>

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
            :disabled="starting"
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
    />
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
