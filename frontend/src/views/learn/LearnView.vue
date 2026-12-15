<script setup>
import { computed, nextTick, ref, watch, onMounted, onUnmounted } from 'vue'
import { useRoute } from 'vue-router'
import { fetchCourseVideos, reportVideoProgress } from '@/api/me'
import { fetchStudy } from '@/api/vip'
import { useEntitlementExpiry } from '@/composables/useEntitlementExpiry'
import { useAuthStore } from '@/stores/auth'
import { useRequest } from '@/composables/useRequest'
import { duration } from '@/utils/courses'
import Icon from '@/components/Icon.vue'
import ChapterList from '@/components/ChapterList.vue'
import RequestState from '@/components/RequestState.vue'
import { createProgressReporter, resumePosition } from './progress.js'
import LessonNotes from './LessonNotes.vue'

const route = useRoute(),
  auth = useAuthStore()
const id = computed(() => route.params.courseId)
const storage = computed(() => 'mbz:study:' + auth.studentId + ':' + id.value)
const { data, loading, error, retry } = useRequest(id, async (courseId) => {
  const { source, lessons, vip, course } = await fetchStudy(courseId)
  if (!source) return null
  if (!course) throw new Error('课程不存在')
  return { course, items: lessons.items, source, vip }
})
const selected = ref('')
const largeText = ref(false)
const focused = ref(false)
const index = computed(() => data.value?.items.findIndex((i) => i.videoId === selected.value) ?? -1)
const current = computed(() => data.value?.items[index.value])

// —— 假视频播放（引擎：/fake-video-engine.js，零媒体文件） ——
// 观看进度双写：后端 student_video_progress（学情 / 考试联动的唯一数据源）
// + 本机镜像（观看记录面板离线兜底）。
const ENGINE_SRC = '/fake-video-engine.js?v=1.2.0'
let enginePromise = null
let engineInstance = null
const report = createProgressReporter(reportVideoProgress, () =>
  auth.token === localStorage.getItem('mbz_token') ? auth.token : null,
)
const syncStatus = ref('')
let latestReport = 0
const videoOpen = ref(false)
const playerHost = ref(null)
const resumeNote = ref('')
const watchLog = ref([])
const serverProgress = ref({}) // videoId -> 服务端进度（恢复续播优先用）
let outlineRequest = null
let outlineRequestKey = ''

function loadEngineLib() {
  if (window.FakeVideoEngine) return Promise.resolve()
  if (!enginePromise) {
    enginePromise = new Promise((resolve, reject) => {
      const script = document.createElement('script')
      script.src = ENGINE_SRC
      script.onload = () => window.FakeVideoEngine ? resolve() : script.onerror()
      script.onerror = () => {
        script.remove()
        enginePromise = null
        reject(new Error('播放器加载失败，请重试'))
      }
      document.head.appendChild(script)
    })
  }
  return enginePromise
}

function watchStoreKey() {
  return 'mbz:video-watch:' + auth.studentId
}
function readStore() {
  try {
    return JSON.parse(localStorage.getItem(watchStoreKey()) || '{}')
  } catch {
    return {}
  }
}
function writeStore(map) {
  try {
    localStorage.setItem(watchStoreKey(), JSON.stringify(map))
  } catch {
    /* 隐私模式下放弃持久化 */
  }
}
function chapterTitleOf(lesson) {
  return lesson?.chapterTitle || '课程内容'
}
function chapterIndexOf(lesson) {
  const ids = [...new Set((data.value?.items || []).map((item) => item.chapterId))]
  return Math.max(0, ids.indexOf(lesson?.chapterId))
}
function saveRecord(lesson, patch) {
  if (!lesson || !data.value) return
  const map = readStore()
  const prev = map[lesson.videoId] || {}
  map[lesson.videoId] = {
    courseId: id.value,
    courseTitle: data.value.course.title,
    chapterTitle: chapterTitleOf(lesson),
    videoTitle: lesson.title,
    pos: Math.round(patch.pos ?? prev.pos ?? 0),
    watched: (prev.watched || 0) + Math.round(patch.watchedDelta || 0),
    lastAt: new Date().toISOString(),
    completedAt: patch.completedAt || prev.completedAt || null,
  }
  writeStore(map)
  refreshLog()
  // 后端上报（契约 §2.23）：写入 student_video_progress，学情 / 考试即联动。
  // 播放器给的是小数秒，这里取整再报（库里记的是整秒）。
  const version = ++latestReport
  syncStatus.value = '同步中…'
  report(lesson.videoId, {
    positionSeconds: Math.round(patch.pos ?? 0),
    watchedDeltaSeconds: Math.round(patch.watchedDelta || 0),
    completed: Boolean(patch.completedAt),
  }).then(result => {
    if (version !== latestReport || current.value !== lesson) return
    syncStatus.value = result?.videoId === lesson.videoId ? '已同步' : '未同步'
  }).catch(error => {
    if (version === latestReport && current.value === lesson) syncStatus.value = '同步失败'
    if (error?.code === 70007 && current.value === lesson) retry()
  })
}
function refreshLog() {
  const map = readStore()
  watchLog.value = Object.entries(map)
    .filter(([, record]) => record.courseId === id.value)
    .map(([videoId, record]) => ({ videoId, ...record }))
    .sort((a, b) => (b.lastAt || '').localeCompare(a.lastAt || ''))
    .slice(0, 8)
}
function recordFor(lesson) {
  return readStore()[lesson?.videoId] || null
}
function fmtSec(s) {
  s = Math.max(0, Math.round(s || 0))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}
function fmtDate(iso) {
  const date = new Date(iso)
  return Number.isNaN(date.getTime())
    ? ''
    : date.toLocaleString('zh-CN', { month: 'numeric', day: 'numeric', hour: '2-digit', minute: '2-digit' })
}

function extractServerProgress(outline) {
  const map = {}
  for (const chapter of outline.chapters || []) {
    for (const video of chapter.videos || []) {
      if (video.progress) map[video.videoId] = video.progress
    }
  }
  return map
}

// 学习页首屏恢复进度、直链进入后立即播放都会用到同一份目录，合并成一次请求。
function loadServerProgress() {
  const courseId = id.value
  if (outlineRequest && outlineRequestKey === courseId) return outlineRequest
  outlineRequestKey = courseId
  const request = fetchCourseVideos(courseId)
    .then(extractServerProgress)
    .catch(() => {
      if (outlineRequest === request) {
        outlineRequest = null
        outlineRequestKey = ''
      }
      return null
    })
  outlineRequest = request
  return request
}

/**
 * 服务端观看进度（契约 §2.22）：换设备也能接着看。
 * 直达链接（?v=videoId）时首屏就可能用到，这里按需补拉一次。
 */
async function ensureServerProgress(lesson) {
  if (serverProgress.value[lesson?.videoId]) return
  const courseId = id.value
  const map = await loadServerProgress()
  if (map && id.value === courseId) serverProgress.value = map
}

async function openVideo() {
  const lesson = current.value
  if (!lesson || !data.value) return
  try {
    await loadEngineLib()
  } catch (err) {
    resumeNote.value = err.message
    return
  }
  if (!data.value || current.value !== lesson) return
  await ensureServerProgress(lesson)
  if (!data.value || current.value !== lesson) return
  videoOpen.value = true
  await nextTick()
  if (!playerHost.value || !data.value || current.value !== lesson) return
  engineInstance?.destroy()
  const total = Math.max(30, lesson.durationSeconds || 600)
  const hue = (210 + chapterIndexOf(lesson) * 67) % 360
  const record = recordFor(lesson)
  syncStatus.value = ''
  engineInstance = new window.FakeVideoEngine(playerHost.value, {
    title: data.value.course.title,
    subtitle: `${chapterTitleOf(lesson)} · ${lesson.title}`,
    duration: total,
    sceneCount: 1,
    palette: [{ c1: `hsl(${hue} 45% 20%)`, c2: `hsl(${hue} 55% 36%)` }],
    autoplay: true,
    onProgress: (pos, watchedDelta) => saveRecord(lesson, { pos, watchedDelta }),
    onEnded: (watchedDelta) => {
      saveRecord(lesson, {
        pos: total,
        watchedDelta,
        completedAt: new Date().toISOString(),
      })
      resumeNote.value = '本节视频已看完'
    },
  })
  // 续播位置：服务端与本机取更新的一方（换设备也能接着看）
  const server = serverProgress.value[lesson.videoId]
  const resumePos = resumePosition(server, record)
  if (resumePos > 15 && resumePos < total * 0.95) {
    engineInstance.seek(resumePos, { silent: true })
    resumeNote.value = `已从上次位置 ${fmtSec(resumePos)} 继续播放`
  } else {
    resumeNote.value = ''
  }
}

function closeVideo() {
  engineInstance?.destroy()
  engineInstance = null
  videoOpen.value = false
}

function markCompleted() {
  const lesson = current.value
  if (!lesson || !engineInstance) return
  engineInstance.seek(engineInstance.cfg.duration)
}

useEntitlementExpiry(() => data.value?.vip, retry)
watch(data, (value) => {
  if (!value) {
    closeVideo()
    serverProgress.value = {}
    outlineRequest = null
    outlineRequestKey = ''
    return
  }
  let last
  try {
    last = localStorage.getItem(storage.value)
  } catch {
    /* 隐私模式下仍可阅读 */
  }
  selected.value =
    value.items.find((i) => i.videoId === last)?.videoId || value.items[0]?.videoId || ''
  refreshLog()
  // 「去观看」直达（?v=videoId）：定位到那一课时并直接展开播放器
  jumpToRequested()
  // 拉取服务端观看进度（契约 §2.22）：跨设备恢复续播 / 已看完状态
  loadServerProgress().then((map) => {
    if (data.value !== value || !map) return
    serverProgress.value = map
  })
})
/**
 * 「去观看」入口：出题 / 考试页的提醒卡点「去观看」时带 `?v=videoId` 跳过来，
 * 这里定位到那一课时并自动展开播放器（换课时后点别处的「去观看」同样生效）。
 */
function jumpToRequested() {
  const wanted = String(route.query.v || '')
  if (!wanted || !data.value) return
  const target = data.value.items.find((item) => item.videoId === wanted)
  if (!target) return
  select(target.videoId)
  // 播放器已经开着时 select() 会自己换片重开；没开则在这里展开
  if (!videoOpen.value) openVideo()
}
watch(
  () => route.query.v,
  () => jumpToRequested(),
)
function select(lessonId) {
  selected.value = lessonId
  try {
    localStorage.setItem(storage.value, lessonId)
  } catch {
    /* 阅读位置仅保留在当前页面 */
  }
  if (videoOpen.value) openVideo()
  else resumeNote.value = ''
  window.scrollTo(0, 0)
}
function checkAccess() {
  if (document.visibilityState === 'visible') retry()
}
onMounted(() => document.addEventListener('visibilitychange', checkAccess))
onUnmounted(() => {
  document.removeEventListener('visibilitychange', checkAccess)
  engineInstance?.destroy()
  engineInstance = null
})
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
          <section v-if="videoOpen" class="panel video-panel">
            <div ref="playerHost" class="player-host"></div>
            <div class="line spread video-foot">
              <span>模拟视频<span v-if="syncStatus"> · 进度{{ syncStatus }}</span></span>
              <button class="chip-option" type="button" @click="markCompleted">标记看完</button>
            </div>
          </section>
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
                  ? '视频为本地合成的假视频占位（可拖进度条）。观看进度会写入学习记录表，学情分析「已完成视频」与章节考试「可选视频」随之联动。'
                  : '本课程暂未发布章节和视频，可以阅读简介、记录学习计划或向 AI 助教提问。'
              }}
            </p>
            <div v-if="current" class="line spread watch-row">
              <button class="action watch" type="button" @click="videoOpen ? closeVideo() : openVideo()">
                {{ videoOpen ? '收起播放器' : '▶ 观看本节视频' }}
              </button>
              <span v-if="resumeNote" class="resume-note">{{ resumeNote }}</span>
              <span v-else-if="recordFor(current)" class="resume-note muted-note">
                {{
                  recordFor(current).completedAt
                    ? '已看完'
                    : '上次看到 ' + fmtSec(recordFor(current).pos)
                }}
              </span>
            </div>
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
            <h2>观看记录</h2>
            <p class="muted note-small">这里显示本机记录，学情和考试以已同步的进度为准。</p>
            <ol v-if="watchLog.length" class="watch-log">
              <li v-for="record in watchLog" :key="record.videoId">
                <span class="wl-title" :title="record.chapterTitle + ' · ' + record.videoTitle">{{
                  record.videoTitle
                }}</span>
                <span class="wl-meta">
                  {{ record.completedAt ? '✓ 已看完' : '看到 ' + fmtSec(record.pos) }}
                  · {{ fmtDate(record.lastAt) }}
                </span>
              </li>
            </ol>
            <p v-else class="muted">还没有观看记录，点上方「观看本节视频」开始。</p>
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
/* —— 视频学习（假视频占位） —— */
.video-panel {
  padding: 0;
  overflow: hidden;
}
.player-host {
  min-height: 120px;
}
.video-foot {
  padding: 10px 14px;
  color: var(--mbz-muted);
  font-size: 12.5px;
  border-top: 1px solid var(--mbz-line);
}
.watch-row {
  align-items: center;
  gap: 12px;
}
.watch {
  background: var(--mbz-brand);
  color: #fff;
  border: 0;
}
.watch:hover {
  filter: brightness(1.08);
}
.resume-note {
  color: var(--mbz-muted);
  font-size: 13px;
}
.note-small {
  font-size: 12.5px;
  margin: 0;
}
.watch-log {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 10px;
}
.watch-log li {
  display: grid;
  gap: 2px;
  border-bottom: 1px dashed var(--mbz-line);
  padding-bottom: 8px;
}
.watch-log li:last-child {
  border-bottom: 0;
  padding-bottom: 0;
}
.wl-title {
  font-weight: 600;
  font-size: 14px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.wl-meta {
  color: var(--mbz-muted);
  font-size: 12.5px;
}
@media (max-width: 900px) {
  .room {
    grid-template-columns: 100%;
  }
}
</style>
