<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { lessonDuration } from '../model'

/**
 * 复用现有 FakeVideoEngine（/fake-video-engine.js）的播放器外壳。
 * 引擎在组件内部按课时创建/销毁，通过事件把进度交给父页面入库；
 * 阅读模式只隐藏本组件，不卸载引擎，因此切换模式后播放位置不丢。
 */
const props = defineProps({
  lesson: { type: Object, default: null },
  courseTitle: { type: String, default: '' },
  chapterIndex: { type: Number, default: 0 },
  resumePosition: { type: Number, default: 0 },
})

const emit = defineEmits(['progress', 'ended', 'ready', 'error'])

const ENGINE_SRC = '/fake-video-engine.js'

const host = ref(null)
const status = ref('loading')
const errorMessage = ref('')

let enginePromise = null
let engine = null
let setupToken = 0
let suppressProgress = false

/** 只在画布上渲染低干扰的背景，标题由顶部课节栏承担，避免播放器内重复堆叠标题。 */
function ambientRenderer(ctx, w, h, t, info) {
  const grad = ctx.createLinearGradient(0, 0, w, h)
  grad.addColorStop(0, info.c1)
  grad.addColorStop(1, info.c2)
  ctx.fillStyle = grad
  ctx.fillRect(0, 0, w, h)

  ctx.save()
  ctx.strokeStyle = 'rgba(255,255,255,0.045)'
  ctx.lineWidth = 1
  for (let x = 0; x <= w; x += 64) {
    ctx.beginPath()
    ctx.moveTo(x, 0)
    ctx.lineTo(x, h)
    ctx.stroke()
  }
  for (let y = 0; y <= h; y += 64) {
    ctx.beginPath()
    ctx.moveTo(0, y)
    ctx.lineTo(w, y)
    ctx.stroke()
  }
  ctx.restore()

  const glow = ctx.createRadialGradient(
    w * 0.52,
    h * 0.5,
    20,
    w * 0.52,
    h * 0.5,
    Math.max(w, h) * 0.55,
  )
  glow.addColorStop(0, 'rgba(255,255,255,0.08)')
  glow.addColorStop(0.55, 'rgba(255,255,255,0.02)')
  glow.addColorStop(1, 'rgba(255,255,255,0)')
  ctx.fillStyle = glow
  ctx.fillRect(0, 0, w, h)

  ctx.save()
  ctx.fillStyle = 'rgba(255,255,255,0.55)'
  for (let i = 0; i < 12; i += 1) {
    const phase = t * 0.012 + i * 0.83
    const x = w * 0.08 + ((i * 137.5 + t * (3 + (i % 3))) % (w * 0.84))
    const y = h * 0.16 + ((i * 211.3 + Math.sin(phase) * 24) % (h * 0.62))
    ctx.globalAlpha = 0.14 + 0.18 * Math.abs(Math.sin(phase))
    ctx.beginPath()
    ctx.arc(x, y, 2.4 + (i % 3) * 0.8, 0, Math.PI * 2)
    ctx.fill()
  }
  ctx.restore()
}

function loadEngineLib() {
  if (window.FakeVideoEngine) return Promise.resolve()
  if (!enginePromise) {
    enginePromise = new Promise((resolve, reject) => {
      const script = document.createElement('script')
      script.src = ENGINE_SRC
      script.async = true
      script.onload = () => {
        if (window.FakeVideoEngine) resolve()
        else {
          enginePromise = null
          reject(new Error('视频引擎未就绪'))
        }
      }
      script.onerror = () => {
        enginePromise = null
        script.remove()
        reject(new Error('视频引擎加载失败，请检查网络后重试'))
      }
      document.head.appendChild(script)
    })
  }
  return enginePromise
}

function destroyEngine() {
  suppressProgress = true
  try {
    engine?.destroy?.()
  } catch {
    /* 播放器已被外部移除时忽略 */
  }
  engine = null
  suppressProgress = false
}

async function setup() {
  const lesson = props.lesson
  const token = ++setupToken
  destroyEngine()
  errorMessage.value = ''
  if (!lesson || !host.value) {
    status.value = 'loading'
    return
  }
  status.value = 'loading'
  try {
    await loadEngineLib()
    if (token !== setupToken) return
    await nextTick()
    if (token !== setupToken || !host.value) return

    const total = lessonDuration(lesson)
    const hue = (210 + (Number(props.chapterIndex) || 0) * 67) % 360
    suppressProgress = true
    engine = new window.FakeVideoEngine(host.value, {
      title: props.courseTitle || '课程',
      subtitle: lesson.chapterTitle || '课程内容',
      duration: total,
      sceneCount: 1,
      palette: [{ c1: `hsl(${hue} 45% 20%)`, c2: `hsl(${hue} 55% 36%)` }],
      renderer: ambientRenderer,
      showTimecode: false,
      // 不自动播放：视频优先展示，由学习者主动开始，避免打开页面就消耗进度。
      autoplay: false,
      onProgress: (t) => {
        if (!suppressProgress && token === setupToken) emit('progress', t)
      },
      onEnded: () => {
        if (!suppressProgress && token === setupToken) emit('ended')
      },
    })
    const badge = host.value.querySelector('.fve-badge')
    if (badge) badge.textContent = '演示视频'
    engine.root?.setAttribute(
      'aria-label',
      `视频播放器：${props.courseTitle || '课程'}，空格播放暂停，左右键快退快进 5 秒`,
    )
    // 续播位置由父页面根据服务端/本机较新的进度算出；初始 seek 不重复上报 watchedDelta。
    if (props.resumePosition > 0 && props.resumePosition < total * 0.95) {
      engine.seek(props.resumePosition)
    }
    suppressProgress = false
    status.value = 'ready'
    emit('ready', { duration: total })
  } catch (error) {
    suppressProgress = false
    if (token !== setupToken) return
    destroyEngine()
    status.value = 'error'
    errorMessage.value = error?.message || '视频暂时无法加载'
    emit('error', errorMessage.value)
  }
}

watch(
  () => [props.lesson?.videoId, props.courseTitle],
  ([videoId]) => {
    if (!videoId) {
      setupToken += 1
      destroyEngine()
      return
    }
    setup()
  },
)

onMounted(() => {
  if (props.lesson) setup()
})

onBeforeUnmount(() => {
  setupToken += 1
  destroyEngine()
})

function pause() {
  if (!engine) return
  engine.pause()
}

function play() {
  if (engine) engine.play()
}

function seek(seconds) {
  if (engine) engine.seek(seconds)
}

/** 不改变播放状态，立即把当前播放位置交给父页面（用于切后台/离页补报）。 */
function flush() {
  if (engine && typeof engine._report === 'function') engine._report()
}

/** 标记完成时把画面停在结尾，同时抑制一次多余进度事件，由父页面统一落完成态。 */
function completeVisual() {
  if (!engine) return
  suppressProgress = true
  try {
    engine.pause()
    engine.seek(engine.cfg.duration)
  } finally {
    suppressProgress = false
  }
}

function position() {
  return engine?.t || 0
}

defineExpose({ pause, play, seek, flush, completeVisual, position })
</script>

<template>
  <div class="lp-player">
    <div ref="host" class="lp-host"></div>
    <div v-if="status === 'loading'" class="lp-placeholder" role="status" aria-live="polite">
      <span class="lp-spinner" aria-hidden="true"></span>
      <span>正在载入课程视频…</span>
    </div>
    <div v-else-if="status === 'error'" class="lp-placeholder lp-placeholder--error" role="alert">
      <strong>视频暂时无法加载</strong>
      <span>{{ errorMessage }}</span>
      <button type="button" class="lp-btn lp-btn--light" @click="setup">重新加载</button>
    </div>
  </div>
</template>
