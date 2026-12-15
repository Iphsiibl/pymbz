<script setup>
import { vNearImage } from '../nearImage.js'
import { computed } from 'vue'
import Icon from '@/components/Icon.vue'
import { extraSubjects } from '../home.js'

const props = defineProps({
  loaded: Boolean,
  loading: Boolean,
  error: Boolean,
  stats: { type: Object, default: () => ({}) },
  subjects: { type: Array, default: () => [] },
  tools: { type: Array, default: () => [] },
})
const emit = defineEmits(['retry'])

// 方向与目录里真实存在的一级分类一一对应，点击后进入课程中心对应分类。
const directions = [
  {
    key: 'ai',
    index: '01',
    name: '人工智能与大模型',
    level1: '人工智能',
    tone: 'purple',
    size: 'tall',
    image: '/images/home/dir-ai.webp',
    w: 820,
    h: 561,
    copy: '理解 Transformer 的工作原理，动手搭建自己的 AI 智能体。',
  },
  {
    key: 'fe',
    index: '02',
    name: '前端开发',
    level1: '前端开发',
    tone: 'mint',
    size: 'short',
    image: '/images/home/dir-frontend.webp',
    w: 560,
    h: 505,
    copy: '用 Vue 构建交互界面。',
  },
  {
    key: 'be',
    index: '03',
    name: '后端开发',
    level1: '后端开发',
    tone: 'apricot',
    size: 'short',
    image: '/images/home/dir-backend.webp',
    w: 560,
    h: 527,
    copy: '用 Java 和 Spring 搭建服务。',
  },
  {
    key: 'db',
    index: '04',
    name: '数据库开发',
    level1: '数据库开发',
    tone: 'dark',
    size: 'wide',
    image: '/images/home/dir-data.webp',
    w: 900,
    h: 694,
    copy: '从建表到查询，掌握 MySQL。',
  },
]

// 四张方向卡固定展示：课程目录加载前后不增删卡片，避免首屏布局跳动。
// 数据没回来就先不显示课程数；加载失败给出重试入口，而不是静默降级。
const known = directions.map((dir) => dir.level1)
const extra = computed(() => extraSubjects(props.subjects, known))
</script>

<template>
  <section id="directions" class="directions" aria-labelledby="directions-title">
    <div class="home-wrap">
      <div class="home-section-head">
        <p class="home-eyebrow">LEARNING DIRECTIONS</p>
        <h2 id="directions-title" class="home-h2">你想成为怎样的开发者？</h2>
        <p class="home-lead">从你想做的事出发，找到第一门课。</p>
      </div>

      <p v-if="error" class="dir-error" role="alert">
        课程数据加载失败，课程数量暂时不可用。
        <button type="button" @click="emit('retry')">重新加载</button>
      </p>

      <div class="bento">
        <RouterLink
          v-for="dir in directions"
          :key="dir.key"
          class="dir"
          :class="[dir.tone, dir.size]"
          :to="{ path: '/courses', query: { level1: dir.level1 } }"
        >
          <div class="dir-text">
            <span class="dir-index">{{ dir.index }}</span>
            <h3>{{ dir.name }}</h3>
            <p>{{ dir.copy }}</p>
            <span v-if="stats[dir.level1]" class="dir-meta">
              {{ stats[dir.level1].courses }} 门课程<template v-if="stats[dir.level1].lessons">
                · {{ stats[dir.level1].lessons }} 课时</template
              >
            </span>
            <span v-else-if="loaded && !loading && !error" class="dir-meta pending">
              课程准备中
            </span>
            <span class="dir-go">探索该方向<Icon name="arrow" :size="17" /></span>
          </div>
          <div class="dir-art">
            <img
              v-near-image="dir.image"
              :width="dir.w"
              :height="dir.h"
              loading="lazy"
              decoding="async"
              alt=""
            />
          </div>
        </RouterLink>
        <!-- 工程实践工具箱：目录里没有独立的「工具」分类，这里直接列出真实课程 -->
        <div v-if="tools.length" class="toolbox">
          <div class="toolbox-head">
            <h3>工程实践工具箱</h3>
            <p>从版本管理到容器部署，按工具选课。</p>
          </div>
          <ul>
            <li v-for="course in tools" :key="course.courseId">
              <RouterLink
                :title="course.title"
                :to="{ name: 'course-detail', params: { courseId: course.courseId } }"
              >
                {{ course.name }}<Icon name="next" :size="14" />
              </RouterLink>
            </li>
          </ul>
        </div>
      </div>

      <p v-if="extra.length" class="more-dirs">
        <span>更多方向</span>
        <RouterLink
          v-for="name in extra"
          :key="name"
          :to="{ path: '/courses', query: { level1: name } }"
        >
          {{ name }}<Icon name="next" :size="14" />
        </RouterLink>
      </p>
    </div>
  </section>
</template>

<style scoped>
.directions {
  scroll-margin-top: 72px;
  padding: clamp(48px, 6vw, 96px) 0;
}

.dir-error {
  margin-bottom: 18px;
  padding: 12px 16px;
  border: 1px solid #e6a17b;
  border-radius: 14px;
  background: #fff4ec;
  color: var(--h-brand-deep);
  font-size: 14px;
}

.dir-error button {
  margin-left: 8px;
  border: 0;
  background: none;
  color: inherit;
  font: inherit;
  font-weight: 700;
  text-decoration: underline;
  cursor: pointer;
}

.more-dirs {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: clamp(14px, 1.6vw, 22px);
  font-size: 14px;
}

.more-dirs span {
  color: var(--h-ink-soft);
}

.more-dirs a {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  min-height: 44px;
  padding: 6px 16px;
  border-radius: 999px;
  border: 1px solid var(--h-line);
  background: #fff;
  color: var(--h-ink);
  font-weight: 700;
  transition:
    border-color 0.2s,
    transform 0.24s var(--h-ease);
}

.more-dirs a:hover {
  border-color: var(--h-brand);
  transform: translateY(-2px);
}

.bento {
  display: grid;
  grid-template-columns: repeat(12, minmax(0, 1fr));
  gap: clamp(14px, 1.5vw, 22px);
}

.dir {
  position: relative;
  display: grid;
  overflow: hidden;
  border-radius: var(--h-radius);
  padding: clamp(22px, 2.2vw, 32px);
  min-width: 0;
  transition:
    transform 0.36s var(--h-ease),
    box-shadow 0.36s var(--h-ease);
}

.dir:hover,
.dir:focus-visible {
  transform: translateY(-4px);
  box-shadow: 0 24px 48px #20242c1a;
}

.dir-text {
  display: grid;
  gap: 10px;
  align-content: start;
  justify-items: start;
  min-width: 0;
  position: relative;
  z-index: 1;
}

.dir-index {
  font:
    700 13px/1.2 'Cascadia Mono',
    Consolas,
    monospace;
  letter-spacing: 0.16em;
  opacity: 0.84;
}

.dir h3 {
  font-size: clamp(22px, 2vw, 30px);
  line-height: 1.25;
  font-weight: 800;
  letter-spacing: -0.01em;
}

.dir p {
  font-size: 15px;
  max-width: 22em;
  text-wrap: balance;
}

.dir-meta {
  font-size: 13px;
  font-weight: 700;
  opacity: 0.89;
}

.dir-meta.pending {
  opacity: 0.62;
  font-weight: 600;
}

.dir-go {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  margin-top: 6px;
  padding: 9px 16px;
  border-radius: 999px;
  background: #20242c;
  color: #fff;
  font-size: 14px;
  font-weight: 700;
  transition:
    background 0.2s,
    transform 0.24s var(--h-ease);
}

.dir:hover .dir-go {
  background: var(--h-brand-deep);
}

.dir-go svg {
  transition: transform 0.24s var(--h-ease);
}

.dir:hover .dir-go svg {
  transform: translateX(3px);
}

.dir-art {
  min-width: 0;
  min-height: 0;
  display: grid;
  place-items: center;
}

.dir-art img {
  display: block;
  width: 100%;
  height: 100%;
  min-width: 0;
  min-height: 0;
  object-fit: contain;
  filter: drop-shadow(0 18px 18px #20242c1f);
  transition: transform 0.6s var(--h-ease);
}

.dir:hover .dir-art img {
  transform: scale(1.05);
}

/* 主题色 */
.purple {
  background: var(--h-purple);
}

.mint {
  background: var(--h-mint);
}

.apricot {
  background: var(--h-apricot);
}

.dark {
  background: var(--h-dark);
  color: #fff8ef;
}

.dark .dir-go {
  background: var(--h-action);
}

.tall {
  grid-column: span 6;
  grid-row: span 2;
  grid-template-rows: auto 1fr;
  gap: 16px;
}

.tall .dir-art {
  height: clamp(218px, 19vw, 278px);
  align-self: center;
}

.short,
.wide,
.compact .dir {
  grid-column: span 6;
  grid-row: auto;
  grid-template-columns: minmax(0, 1.15fr) minmax(0, 1fr);
  grid-template-rows: auto;
  gap: 12px;
  align-items: center;
}

.short .dir-art,
.wide .dir-art,
.compact .dir-art {
  height: clamp(150px, 14vw, 196px);
}

.wide:last-child,
.compact > :last-child:nth-child(odd) {
  grid-column: 1 / -1;
}

.toolbox {
  grid-column: span 6;
  display: grid;
  align-content: center;
  gap: 18px;
  padding: clamp(22px, 2.2vw, 32px);
  border-radius: var(--h-radius);
  background: #fff;
  border: 1px solid var(--h-line);
}

.toolbox h3 {
  font-size: clamp(22px, 2vw, 30px);
  letter-spacing: -0.02em;
}

.toolbox-head p {
  font-size: 15px;
  color: var(--h-ink-soft);
}

.toolbox ul {
  display: grid;
  gap: 8px;
  grid-template-columns: repeat(3, minmax(0, 1fr));
}

.toolbox a {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 4px;
  min-height: 44px;
  padding: 6px 12px;
  border-radius: 999px;
  background: var(--h-bg);
  border: 1px solid var(--h-line);
  font-size: 14px;
  font-weight: 700;
  transition:
    border-color 0.2s,
    transform 0.24s;
}

.toolbox a:hover {
  border-color: var(--h-brand);
  transform: translateY(-2px);
}

@media (max-width: 970px) {
  .dir {
    padding: 20px;
  }
  .dir-text {
    gap: 7px;
  }
  .dir p {
    font-size: 14px;
  }
  .short,
  .wide {
    grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
  }
  .dir-go {
    padding: 7px 12px;
  }
  .wide,
  .toolbox {
    grid-column: span 12;
  }
  .toolbox {
    gap: 12px;
  }
}

@media (max-width: 720px) {
  .bento .dir {
    grid-column: span 12;
    grid-template-columns: minmax(0, 1.35fr) minmax(0, 1fr);
    grid-template-rows: auto;
    align-items: center;
    gap: 6px;
  }
  .dir-index {
    display: none;
  }
  .toolbox ul {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
  .toolbox a {
    padding-inline: 10px;
    font-size: 13px;
  }
  .bento .tall {
    grid-template-columns: minmax(0, 1fr);
  }
  .bento .tall .dir-art {
    height: 155px;
  }
  .bento .dir:not(.tall) .dir-art {
    height: 128px;
  }
  .dir h3 {
    font-size: 21px;
  }
  .dir-meta {
    font-size: 12px;
  }
}
</style>
