<script setup>
import { computed } from 'vue'
import Icon from '@/components/Icon.vue'

const props = defineProps({
  /** 已登录用户：用于首屏欢迎语 */
  user: { type: Object, default: null },
  /** 最近学习的一门课（真实接口），没有则为 null */
  recent: { type: Object, default: null },
  recentLoading: { type: Boolean, default: false },
})

const greeting = computed(() => {
  const name = props.user?.displayName
  return name ? `欢迎回来，${name}` : '欢迎回来'
})

function scrollToDirections(event) {
  const target = document.getElementById('directions')
  if (!target) return
  event.preventDefault()
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
  target.scrollIntoView({ behavior: reduce ? 'auto' : 'smooth', block: 'start' })
  target.setAttribute('tabindex', '-1')
  target.focus({ preventScroll: true })
}
</script>

<template>
  <section class="hero" aria-labelledby="hero-title">
    <div class="home-wrap hero-grid">
      <div class="hero-copy">
        <p class="home-eyebrow">HELLO, FUTURE DEVELOPER.<i aria-hidden="true"></i></p>
        <h1 id="hero-title">从第一行代码，<br />到<span class="mark">无限可能</span>。</h1>
        <p class="hero-lead">
          跟着视频写代码，遇到难题就问小码。<br />从入门到实战，AI 助教陪你边学边练。
        </p>

        <div class="hero-actions">
          <a class="home-btn primary" href="#directions" @click="scrollToDirections">
            探索学习方向
            <Icon name="arrow" :size="18" />
          </a>
          <RouterLink class="home-btn ghost" to="/teaching">
            <Icon name="sparkle" :size="18" />体验 AI 助教
          </RouterLink>
        </div>

        <p v-if="!user" class="hero-foot">
          <RouterLink to="/courses">全部课程</RouterLink>
          <span aria-hidden="true">·</span>
          <span>免登录体验 AI 答疑</span>
        </p>

        <!-- 已登录且有学习记录：紧凑的继续学习入口（真实进度） -->
        <div v-if="recent" class="continue">
          <div class="continue-text">
            <span class="continue-label">{{
              recent.access === 'locked' ? '权益已失效 · 进度已保留' : '最近学习'
            }}</span>
            <strong>{{ recent.title }}</strong>
            <span v-if="recent.videoCount" class="continue-meta">
              已学 {{ recent.completedVideoCount }} / {{ recent.videoCount }} 课时 · 进度
              {{ recent.progressPercent }}%
            </span>
          </div>
          <RouterLink v-if="recent.access === 'locked'" class="continue-go" to="/my-courses"
            >查看课程</RouterLink
          >
          <RouterLink
            v-else
            class="continue-go"
            :to="{ name: 'learn', params: { courseId: recent.courseId } }"
          >
            继续学习<Icon name="arrow" :size="16" />
          </RouterLink>
        </div>
        <p v-else-if="user && !recentLoading" class="welcome">{{ greeting }}，今天想学点什么？</p>
      </div>

      <div class="hero-stage">
        <figure class="stage">
          <img
            src="/images/home/hero-xiaoma.webp"
            width="1120"
            height="751"
            fetchpriority="high"
            alt="小码：码帮智的 AI 学习伙伴，一台奶油白与活力橙配色的复古电脑机器人，屏幕上是橙色像素笑脸"
          />
        </figure>

        <div class="chip terminal" aria-hidden="true">
          <span class="dots"><i></i><i></i><i></i></span>
          <code>print("Hello, World!")</code>
          <code class="dim">▸ Hello, World!</code>
        </div>

        <RouterLink class="chip ask" to="/teaching">
          <span class="face" aria-hidden="true"><i></i><i></i></span>
          <span>嗨，我是小码！</span>
        </RouterLink>
      </div>
    </div>
  </section>
</template>

<style scoped>
.hero {
  padding: clamp(36px, 5vw, 76px) 0 clamp(20px, 2.6vw, 40px);
}

.hero-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.02fr) minmax(0, 0.98fr);
  gap: clamp(28px, 4.4vw, 76px);
  align-items: center;
}

.hero-copy {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: clamp(16px, 1.6vw, 22px);
  justify-items: start;
}

.hero h1 {
  font-size: clamp(38px, 4.6vw, 66px);
  line-height: 1.22;
  letter-spacing: -0.03em;
  font-weight: 800;
  text-wrap: balance;
}

.mark {
  position: relative;
  isolation: isolate;
  color: #dc490d;
  white-space: nowrap;
}

.mark::after {
  content: '';
  position: absolute;
  left: -2px;
  right: -2px;
  bottom: 0.06em;
  height: 0.26em;
  background: #ff642238;
  border-radius: 6px;
  z-index: -1;
}

.hero-lead {
  font-size: clamp(16px, 1.25vw, 19px);
  color: var(--h-ink-soft);
  max-width: 30em;
  text-wrap: balance;
}

.hero-actions {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
  margin-top: 6px;
}

.hero-foot {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
  font-size: 14px;
  color: var(--h-ink-soft);
}

.hero-foot a {
  display: inline-flex;
  align-items: center;
  min-height: 44px;
  font-weight: 700;
  color: var(--h-ink);
  text-decoration: underline;
  text-decoration-color: #ff6422aa;
  text-underline-offset: 4px;
}

.hero-foot a:hover {
  color: var(--h-brand-deep);
}

.welcome {
  font-size: 15px;
  color: var(--h-ink-soft);
}

.continue {
  display: flex;
  align-items: center;
  gap: 18px;
  width: min(100%, 460px);
  margin-top: 4px;
  padding: 14px 16px 14px 18px;
  background: #fff;
  border: 1px solid var(--h-line);
  border-radius: 18px;
  box-shadow: 0 12px 30px #20242c0d;
}

.continue-text {
  display: grid;
  gap: 2px;
  min-width: 0;
}

.continue-label {
  font:
    700 11px/1.2 'Cascadia Mono',
    Consolas,
    monospace;
  letter-spacing: 0.14em;
  color: var(--h-brand-deep);
}

.continue strong {
  font-size: 16px;
  line-height: 1.45;
}

.continue-meta {
  font-size: 13px;
  color: var(--h-ink-soft);
}

.continue-go {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  flex: none;
  min-height: 44px;
  margin-left: auto;
  padding: 0 16px;
  border-radius: 12px;
  background: var(--h-ink);
  color: #fff;
  font-weight: 700;
  font-size: 14px;
  transition: background 0.2s;
}

.continue-go:hover {
  background: var(--h-brand-deep);
}

/* ---------- 右侧视觉舞台 ---------- */
.hero-stage {
  position: relative;
  isolation: isolate;
}

.stage {
  position: relative;
}

.stage img {
  display: block;
  width: 100%;
  height: auto;
  /* 透明背景素材：补一层暖色落地阴影，让角色站在页面上而不是悬空 */
  filter: drop-shadow(0 26px 26px #7c4a201f);
}

.chip {
  position: absolute;
  z-index: 2;
  border-radius: 16px;
  box-shadow: 0 16px 34px #20242c1f;
}

.terminal {
  left: clamp(-18px, -1.4vw, -8px);
  bottom: clamp(14px, 2vw, 26px);
  display: grid;
  gap: 5px;
  padding: 12px 16px 13px;
  background: var(--h-dark);
  color: #f6efe6;
  font:
    13px/1.45 'Cascadia Mono',
    Consolas,
    'Courier New',
    monospace;
}

.terminal .dots {
  display: flex;
  gap: 5px;
  margin-bottom: 2px;
}

.terminal .dots i {
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: #ff6422;
}

.terminal .dots i:nth-child(2) {
  background: #f5a72a;
}

.terminal .dots i:nth-child(3) {
  background: #c5e7d5;
}

.terminal .dim {
  color: #c9c2b8;
}

.ask {
  right: 0;
  top: clamp(16px, 2.2vw, 30px);
  display: inline-flex;
  align-items: center;
  gap: 10px;
  padding: 10px 16px 10px 12px;
  background: #fff;
  color: var(--h-ink);
  font-size: 14px;
  font-weight: 700;
  transition: transform 0.24s var(--h-ease);
}

.ask:hover {
  transform: translateY(-2px);
}

.face {
  display: grid;
  grid-auto-flow: column;
  gap: 4px;
  place-content: center;
  width: 26px;
  height: 26px;
  border-radius: 8px;
  background: var(--h-dark);
}

.face i {
  width: 4px;
  height: 8px;
  background: var(--h-brand);
  border-radius: 1px;
}

@media (prefers-reduced-motion: no-preference) {
  .stage img {
    animation: hero-rise 0.7s var(--h-ease) both;
  }

  .chip.ask {
    animation: hero-float 4s ease-in-out;
  }

  .chip.terminal {
    animation: hero-float 4s ease-in-out 0.5s;
  }

  @keyframes hero-rise {
    from {
      opacity: 0;
      transform: translateY(14px) scale(0.985);
    }
  }

  @keyframes hero-float {
    50% {
      transform: translateY(-6px);
    }
  }
}

@media (max-width: 1040px) {
  .hero-actions {
    gap: 10px;
  }
  .hero-actions .home-btn {
    padding-inline: 16px;
    font-size: 15px;
  }
  .terminal {
    bottom: -14px;
    font-size: 12px;
  }
  .ask {
    top: -16px;
  }
}

@media (max-width: 820px) {
  .hero-grid {
    grid-template-columns: minmax(0, 1fr);
    gap: 24px;
  }
  .hero-copy {
    justify-items: center;
    text-align: center;
  }
  .hero h1 {
    font-size: clamp(38px, 8.8vw, 56px);
  }
  .hero-stage {
    max-width: 490px;
    margin-inline: auto;
    width: 100%;
  }
  .continue {
    text-align: left;
  }
  .terminal {
    left: 0;
  }
  .ask {
    right: 0;
    top: 0;
  }
}

@media (max-width: 520px) {
  .hero {
    padding-top: 28px;
  }
  .hero-copy {
    gap: 14px;
  }
  .hero-actions {
    width: 100%;
  }
  .hero-actions .home-btn {
    padding-inline: 6px;
    flex: 1;
    gap: 5px;
    font-size: 14px;
  }
  .hero-lead {
    font-size: clamp(14px, 4vw, 16px);
  }
  .hero-foot {
    font-size: 13px;
  }
  .chip.terminal {
    display: none;
  }
  .chip.ask {
    right: 0;
    top: -12px;
    font-size: 12px;
    padding: 9px;
    gap: 5px;
  }
  .continue {
    padding: 12px;
    gap: 10px;
  }
  .continue-go {
    padding-inline: 10px;
  }
}
</style>
