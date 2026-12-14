<script setup>
import { computed, ref, watch, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { loadCatalog } from '@/api/catalog'
import { useEntitlementExpiry } from '@/composables/useEntitlementExpiry'
import { fetchStudy } from '@/api/vip'
import { useAuthStore } from '@/stores/auth'
import { useRequest } from '@/composables/useRequest'
import { duration } from '@/utils/courses'
import Icon from '@/components/Icon.vue'
import ChapterList from '@/components/ChapterList.vue'
import RequestState from '@/components/RequestState.vue'
import LessonNotes from './LessonNotes.vue'

const route = useRoute(),
  auth = useAuthStore()
const id = computed(() => route.params.courseId)
const storage = computed(() => 'mbz:study:' + auth.studentId + ':' + id.value)
const { data, loading, error, retry } = useRequest(id, async (courseId) => {
  const { source, lessons, vip } = await fetchStudy(courseId)
  if (!source) return null
  const course = await loadCatalog(courseId)
  if (!course) throw new Error('课程不存在')
  return { course, items: lessons.items, source, vip }
})
const selected = ref('')
const largeText = ref(false)
const focused = ref(false)
const index = computed(() => data.value?.items.findIndex((i) => i.videoId === selected.value) ?? -1)
const current = computed(() => data.value?.items[index.value])
useEntitlementExpiry(() => data.value?.vip, retry)
watch(data, (value) => {
  if (!value) return
  let last
  try {
    last = localStorage.getItem(storage.value)
  } catch {
    /* 隐私模式下仍可阅读 */
  }
  selected.value =
    value.items.find((i) => i.videoId === last)?.videoId || value.items[0]?.videoId || ''
})
function select(lessonId) {
  selected.value = lessonId
  try {
    localStorage.setItem(storage.value, lessonId)
  } catch {
    /* 阅读位置仅保留在当前页面 */
  }
  window.scrollTo(0, 0)
}
function checkAccess() {
  if (document.visibilityState === 'visible') retry()
}
onMounted(() => document.addEventListener('visibilitychange', checkAccess))
onUnmounted(() => document.removeEventListener('visibilitychange', checkAccess))
</script>
<template>
  <div class="shell page stack">
    <div class="line spread">
      <RouterLink to="/my-courses" class="text-link"><Icon name="back" />我的课程</RouterLink>
      <RouterLink :to="{ name: 'course-detail', params: { courseId: id } }" class="text-link"
        >课程详情</RouterLink
      >
    </div>
    <template v-if="data">
      <div class="line">
        <h1>{{ data.course.title }}</h1>
        <RouterLink v-if="data.source === 'vip'" to="/vip" class="text-link">VIP 畅学中</RouterLink>
      </div>
      <div class="room" :class="{ focused }">
        <div class="stack">
          <article class="panel stack">
            <div class="line spread accent">
              <span>{{
                current ? '课时摘要 · ' + (index + 1) + ' / ' + data.items.length : '课程概览'
              }}</span>
              <span v-if="current" class="line"
                ><Icon name="clock" />{{ duration(current.durationSeconds) }}</span
              >
            </div>
            <div class="line spread">
              <h2>{{ current?.title || '课程介绍' }}</h2>
              <div class="line reading-tools">
                <button
                  class="chip-option"
                  :aria-pressed="largeText"
                  @click="largeText = !largeText"
                >
                  大字阅读
                </button>
                <button class="chip-option" :aria-pressed="focused" @click="focused = !focused">
                  {{ focused ? '显示目录与工具' : '专注阅读' }}
                </button>
              </div>
            </div>
            <p :class="{ large: largeText }">
              {{
                current
                  ? current.summary || '暂无课时摘要'
                  : data.course.description || '暂无课程介绍'
              }}
            </p>
            <p class="notice">
              {{
                current
                  ? '当前提供课时摘要，暂未接入视频。阅读位置只保存在本机，不计入视频进度。'
                  : '本课程暂未发布章节和视频，可以阅读简介、记录学习计划或向 AI 助教提问。'
              }}
            </p>
            <div v-if="current" class="line spread">
              <button
                class="action secondary"
                :disabled="index === 0"
                @click="select(data.items[index - 1].videoId)"
              >
                <Icon name="back" />上一节
              </button>
              <button
                v-if="index + 1 < data.items.length"
                class="action"
                @click="select(data.items[index + 1].videoId)"
              >
                下一节<Icon name="next" />
              </button>
              <RouterLink v-else to="/practice" class="action"
                >自主练习<Icon name="arrow"
              /></RouterLink>
            </div>
          </article>
          <LessonNotes
            :key="storage + selected"
            :storage-key="storage + ':note:' + (selected || 'overview')"
          />
        </div>
        <aside v-show="!focused" class="stack">
          <section v-if="current" class="panel stack">
            <h2>课程目录</h2>
            <ChapterList :items="data.items" interactive :active="selected" @select="select" />
          </section>
          <section class="panel stack">
            <h2>学习工具</h2>
            <RouterLink class="action secondary" to="/teaching"
              ><Icon name="sparkle" />向 AI 助教提问</RouterLink
            >
            <div v-if="current" class="line spread">
              <RouterLink class="text-link" to="/practice"><Icon name="code" />自主练习</RouterLink>
              <RouterLink class="text-link" to="/exam"><Icon name="note" />章节考试</RouterLink>
            </div>
          </section>
        </aside>
      </div>
    </template>
    <RequestState
      v-else
      :loading="loading"
      :error="error"
      @retry="retry"
      empty="当前课程暂无有效权益，已保存的进度会保留。"
    >
      <RouterLink class="action" to="/vip">开通或续订 VIP</RouterLink>
      <RouterLink class="action secondary" :to="{ name: 'course-detail', params: { courseId: id } }"
        >查看课程详情</RouterLink
      >
    </RequestState>
  </div>
</template>
<style scoped>
.room {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(340px, 32%);
  gap: var(--gap);
}
article {
  border-top: 4px solid var(--mbz-brand);
}
article p {
  line-height: 1.95;
  white-space: pre-wrap;
}
article p:not(.notice) {
  font-size: 17px;
}
.room.focused {
  grid-template-columns: minmax(0, 820px);
  justify-content: center;
}
.reading-tools {
  gap: 4px;
}
.reading-tools button {
  padding: 7px 12px;
}
article p.large:not(.notice) {
  font-size: 21px;
  line-height: 2;
}
@media (max-width: 900px) {
  .room {
    grid-template-columns: 100%;
  }
}
</style>
