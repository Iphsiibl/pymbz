<script setup>
import { computed, ref } from 'vue'
import { loadCatalog, fetchCategories } from '@/api/catalog'
import { useRequest } from '@/composables/useRequest'
import { featuredCourses } from '@/utils/courses'
import Icon from '@/components/Icon.vue'
import CourseSkeleton from '@/components/CourseSkeleton.vue'
import CourseCard from '@/components/CourseCard.vue'
import RequestState from '@/components/RequestState.vue'
const subject = ref('')
const { data, loading, error, retry } = useRequest(
  () => null,
  async () => {
    const [items, categories] = await Promise.all([
      loadCatalog(),
      fetchCategories().catch(() => []),
    ])
    const subjects = new Set([
      ...categories.map((x) => x.level1),
      ...items.map((x) => x.subjectLevel1).filter(Boolean),
    ])
    return { items, subjects: ['', ...subjects] }
  },
)
const courses = computed(() => featuredCourses(data.value?.items || [], subject.value))
</script>
<template>
  <div class="page shell home">
    <section class="hero">
      <div class="intro">
        <div class="hello">
          <Icon name="code" :size="21" /> HELLO, WORLD!<i aria-hidden="true"></i>
        </div>
        <h1>
          让编程学习<br />更简单，<span
            >更有趣<svg viewBox="0 0 180 14" aria-hidden="true">
              <path
                fill="currentColor"
                d="M2 11C50 0 134 -3 177 6Q182 9 175 10C114 5 68 8 4 14Q-2 14 2 11"
              /></svg
          ></span>
        </h1>
        <p>从基础入门到项目实战，AI 助教陪你边学边练。</p>
        <div class="line">
          <RouterLink class="action" to="/courses">探索课程<Icon name="arrow" /></RouterLink>
          <RouterLink class="action secondary" to="/teaching"
            ><Icon name="sparkle" />体验 AI 助教</RouterLink
          >
        </div>
      </div>
      <img src="/images/desk.webp" fetchpriority="high" alt="" width="1672" height="941" />
    </section>
    <section class="selection">
      <div class="toolbar">
        <h2>精选课程</h2>
        <div class="subjects">
          <button
            v-for="value in data?.subjects"
            :key="value"
            class="chip-option"
            :aria-pressed="subject === value"
            @click="subject = value"
          >
            {{ value || '全部' }}
          </button>
        </div>
        <RouterLink
          class="text-link"
          :to="{ path: '/courses', query: { level1: subject || undefined } }"
          >查看全部<Icon name="next" :size="16"
        /></RouterLink>
      </div>
      <CourseSkeleton v-if="loading" />
      <div v-else-if="courses.length" :key="subject" class="card-grid">
        <CourseCard v-for="course in courses" :course="course" :key="course.courseId" />
      </div>
      <RequestState
        v-else
        :loading="loading"
        :error="error"
        empty="当前方向暂无公开课程"
        @retry="retry"
      />
    </section>
  </div>
</template>
<style scoped>
.home {
  padding-top: 28px;
}
.hero {
  position: relative;
  isolation: isolate;
  background: linear-gradient(110deg, #fff6eb, #ffe5ce 68%, #ffdec1);
  box-shadow: inset 0 0 0 1px #e68f3b20;
  overflow: hidden;
  border-radius: 24px;
  display: flex;
  align-items: center;
}
.hero::before {
  content: '';
  position: absolute;
  inset: 0;
  z-index: -2;
  background: radial-gradient(#d070233b 1px, transparent 1.2px) 0 0 / 17px 17px;
  mask-image: linear-gradient(100deg, transparent 28%, black 54%, transparent 67%, black);
}
.hero img {
  position: absolute;
  right: 3%;
  width: 47%;
  height: auto;
  z-index: -1;
  mask-image:
    linear-gradient(90deg, transparent, black 7%, black 94%, transparent),
    linear-gradient(0deg, transparent, black 2%, black 98%, transparent);
  mask-composite: intersect;
}
.intro {
  padding: clamp(32px, 3.2vw, 46px) 0 clamp(34px, 3.6vw, 50px) 5.4%;
}
.hello {
  display: flex;
  align-items: center;
  gap: 9px;
  font:
    700 14px/1.3 Consolas,
    monospace;
  color: var(--mbz-brand-dark);
  letter-spacing: 1.6px;
}
.hello i {
  width: 7px;
  height: 14px;
  background: currentColor;
  margin-left: -5px;
}
@media (prefers-reduced-motion: no-preference) {
  .hello i {
    animation: blink 1.1s steps(2) 3;
  }
  h1 svg {
    animation: trace 0.6s 0.2s var(--ease-out) backwards;
  }
  .hero img {
    animation: appear 0.55s var(--ease-out);
  }
  @keyframes blink {
    50% {
      opacity: 0;
    }
  }
  @keyframes trace {
    from {
      clip-path: inset(0 100% 0 0);
    }
    to {
      clip-path: inset(0);
    }
  }
  @keyframes appear {
    from {
      transform: translateY(7px) scale(0.98);
    }
  }
}
.hero h1 {
  margin: 15px 0 18px;
  font-size: clamp(40px, 4vw, 58px);
  font-weight: 900;
  line-height: 1.22;
  color: #211f20;
  letter-spacing: -0.035em;
}
h1 span {
  color: var(--mbz-brand);
  position: relative;
  white-space: nowrap;
}
h1 svg {
  width: 102%;
  position: absolute;
  bottom: -5px;
  left: 0;
}
.intro p {
  text-wrap: balance;
  font-size: clamp(15px, 1.2vw, 17px);
  color: #625950;
}
.intro .line {
  margin-top: 27px;
  gap: 15px;
}
.intro .action {
  min-height: 48px;
  font-size: 16px;
  border-radius: 12px;
  padding: 0 24px;
  gap: 11px;
}
.intro .secondary {
  border-color: #30231b1c;
  background: #ffffffcf;
}
.intro .secondary svg {
  color: var(--mbz-brand);
}
.selection {
  margin-top: 36px;
}
.toolbar {
  display: flex;
  align-items: center;
  gap: 32px;
  margin-bottom: 22px;
}
.toolbar h2 {
  font-size: 27px;
  letter-spacing: -0.6px;
}
.toolbar a {
  margin-left: auto;
}
.subjects {
  display: flex;
  gap: 5px;
  overflow: auto;
  scrollbar-width: none;
}
@media (max-width: 950px) {
  .toolbar {
    gap: 12px;
  }
  .intro .action {
    padding: 0 16px;
    font-size: 14px;
  }
  .intro p {
    max-width: 300px;
  }
  .chip-option {
    padding-inline: 11px;
  }
}
@media (max-width: 800px) {
  .toolbar {
    flex-wrap: wrap;
    margin-bottom: 16px;
  }
  .toolbar h2 {
    font-size: 23px;
  }
  .subjects {
    order: 3;
    width: 100%;
  }
  .hero img {
    right: 1%;
    width: 48%;
  }
  .intro {
    padding-left: 4%;
  }
  .intro .line {
    gap: 8px;
  }
  .intro .action {
    padding: 0 12px;
    gap: 6px;
  }
}
@media (max-width: 700px) {
  .home {
    padding-top: 16px;
  }
  .hero {
    display: block;
    background: linear-gradient(170deg, #fff4e8, #ffe5ce 65%);
    border-radius: 19px;
  }
  .intro {
    padding: 26px 12px 0;
    text-align: center;
  }
  .hello,
  .intro .line {
    justify-content: center;
  }
  .intro .line {
    margin-top: 18px;
    gap: 10px;
  }
  .intro .action {
    min-height: 42px;
  }
  .hello {
    font-size: 12px;
  }
  .hero h1 {
    font-size: clamp(32px, 9vw, 41px);
    margin: 9px 0 14px;
  }
  .intro p {
    margin: auto;
    font-size: 13px;
    max-width: none;
  }
  .hero img {
    position: relative;
    display: block;
    width: min(74%, 288px);
    margin: 12px auto;
    right: auto;
  }
  .selection {
    margin-top: 24px;
  }
  .subjects {
    gap: 0;
  }
  .chip-option {
    font-size: 13px;
    padding: 7px 9px;
  }
}
@media (max-width: 360px) {
  .intro .action {
    font-size: 13px;
    padding-inline: 9px;
  }
  .intro p {
    max-width: 220px;
  }
  .intro .line {
    gap: 6px;
  }
}
</style>
