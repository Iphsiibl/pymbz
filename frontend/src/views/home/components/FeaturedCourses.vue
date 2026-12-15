<script setup>
import { vNearImage } from '../nearImage.js'
import Icon from '@/components/Icon.vue'
import CourseMeta from '@/components/CourseMeta.vue'
import { cover } from '@/utils/courses'

defineProps({
  main: { type: Object, default: null },
  rest: { type: Array, default: () => [] },
})
</script>

<template>
  <section class="featured" aria-labelledby="featured-title">
    <div class="home-wrap">
      <div class="head">
        <div class="home-section-head">
          <p class="home-eyebrow">FEATURED COURSES</p>
          <h2 id="featured-title" class="home-h2">先从这几门开始</h2>
          <p class="home-lead">选一门感兴趣的课，打开目录看看第一节学什么。</p>
        </div>
        <RouterLink class="all" to="/courses">
          探索全部课程<Icon name="arrow" :size="17" />
        </RouterLink>
      </div>

      <p v-if="!main" role="status">暂时没有上架的课程。</p>
      <div v-else class="grid" :class="{ single: !rest.length }">
        <RouterLink
          class="main"
          :to="{ name: 'course-detail', params: { courseId: main.courseId } }"
        >
          <div class="art">
            <img
              v-near-image="cover(main)"
              width="640"
              height="360"
              loading="lazy"
              decoding="async"
              alt=""
            />
          </div>
          <div class="body">
            <div class="tags">
              <span v-if="main.subjectLevel1">{{ main.subjectLevel1 }}</span>
              <span v-if="main.subjectLevel2" class="soft">{{ main.subjectLevel2 }}</span>
            </div>
            <h3>{{ main.title }}</h3>
            <p v-if="main.description" class="desc">{{ main.description }}</p>
            <CourseMeta :course="main" />
            <span class="go">查看课程<Icon name="arrow" :size="16" /></span>
          </div>
        </RouterLink>

        <div v-if="rest.length" class="side">
          <RouterLink
            v-for="course in rest"
            :key="course.courseId"
            class="item"
            :to="{ name: 'course-detail', params: { courseId: course.courseId } }"
          >
            <div class="thumb">
              <img
                v-near-image="cover(course)"
                width="640"
                height="360"
                loading="lazy"
                decoding="async"
                alt=""
              />
            </div>
            <div class="item-body">
              <span v-if="course.subjectLevel1" class="item-tag">{{ course.subjectLevel1 }}</span>
              <h3>{{ course.title }}</h3>
              <CourseMeta :course="course" />
            </div>
          </RouterLink>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.featured {
  padding: clamp(56px, 7vw, 104px) 0 clamp(32px, 4vw, 56px);
}

.head {
  display: flex;
  align-items: end;
  justify-content: space-between;
  gap: 24px;
}

.head .home-section-head {
  margin-bottom: clamp(24px, 3vw, 40px);
}

.all {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  margin-bottom: clamp(24px, 3vw, 40px);
  padding: 12px 20px;
  border-radius: 999px;
  border: 1.5px solid var(--h-line);
  font-weight: 700;
  font-size: 15px;
  white-space: nowrap;
  transition:
    border-color 0.2s,
    color 0.2s,
    transform 0.24s var(--h-ease);
}

.all:hover {
  border-color: var(--h-brand);
  color: var(--h-brand-deep);
  transform: translateY(-2px);
}

.grid {
  display: grid;
  grid-template-columns: minmax(0, 1.32fr) minmax(0, 1fr);
  gap: clamp(16px, 1.8vw, 26px);
  align-items: stretch;
}

.main {
  display: grid;
  grid-template-rows: auto 1fr;
  background: #fff;
  border: 1px solid var(--h-line);
  border-radius: var(--h-radius);
  overflow: hidden;
  transition:
    transform 0.36s var(--h-ease),
    box-shadow 0.36s var(--h-ease);
}

.main:hover {
  transform: translateY(-4px);
  box-shadow: 0 26px 52px #20242c1a;
}

.art {
  aspect-ratio: 16 / 9;
  overflow: hidden;
  background: #fff1e4;
}

.art img,
.thumb img {
  display: block;
  width: 100%;
  height: 100%;
  object-fit: cover;
  transition: transform 0.6s var(--h-ease);
}

.main:hover .art img,
.item:hover .thumb img {
  transform: scale(1.04);
}

.body {
  display: grid;
  gap: 12px;
  align-content: start;
  padding: clamp(20px, 2.2vw, 30px);
}

.tags {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}

.tags span {
  padding: 4px 11px;
  border-radius: 999px;
  background: var(--h-ink);
  color: #fff;
  font-size: 12px;
  font-weight: 700;
}

.tags .soft {
  background: var(--h-bg);
  color: var(--h-ink);
  border: 1px solid var(--h-line);
}

.main h3 {
  font-size: clamp(22px, 2vw, 28px);
  line-height: 1.3;
  font-weight: 800;
}

.desc {
  font-size: 15px;
  color: var(--h-ink-soft);
  text-wrap: pretty;
}

.grid.single {
  grid-template-columns: minmax(0, 680px);
}
.go {
  display: inline-flex;
  align-items: center;
  gap: 7px;
  justify-self: start;
  margin-top: 4px;
  padding: 10px 18px;
  border-radius: 12px;
  background: var(--h-action);
  color: #fff;
  font-size: 14px;
  font-weight: 700;
  transition: background 0.2s;
}

.main:hover .go {
  background: var(--h-brand-deep);
}

.side {
  display: grid;
  gap: clamp(12px, 1.4vw, 18px);
  align-content: stretch;
}

.item {
  display: grid;
  grid-template-columns: minmax(0, 0.9fr) minmax(0, 1.1fr);
  gap: 16px;
  align-items: center;
  padding: 14px;
  background: #fff;
  border: 1px solid var(--h-line);
  border-radius: 22px;
  transition:
    transform 0.3s var(--h-ease),
    border-color 0.2s;
}

.item:hover {
  transform: translateX(4px);
  border-color: var(--h-brand);
}

.thumb {
  aspect-ratio: 16 / 10;
  border-radius: 14px;
  overflow: hidden;
  background: #fff1e4;
}

.item-body {
  display: grid;
  gap: 6px;
  min-width: 0;
}

.item-tag {
  font-size: 12px;
  font-weight: 700;
  color: var(--h-brand-deep);
}

.item h3 {
  font-size: 17px;
  line-height: 1.4;
  font-weight: 700;
  text-wrap: balance;
}

@media (max-width: 930px) {
  .grid {
    grid-template-columns: minmax(0, 1fr);
  }

  .side {
    grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
  }

  .item {
    align-content: start;
    grid-template-columns: minmax(0, 1fr);
  }
}

@media (max-width: 760px) {
  .head {
    flex-direction: column;
    align-items: start;
    gap: 0;
  }

  .all {
    margin-bottom: 24px;
  }

  .side {
    grid-template-columns: minmax(0, 1fr);
  }

  .item {
    grid-template-columns: minmax(0, 0.8fr) minmax(0, 1.2fr);
  }
}
</style>
