<script setup>
import { useRoute } from 'vue-router'
import { fetchKnowledgePoints, loadCatalog } from '@/api/catalog'
import { useRequest } from '@/composables/useRequest'
import { cover } from '@/utils/courses'
import PurchaseActions from '@/components/PurchaseActions.vue'
import RequestState from '@/components/RequestState.vue'
import CourseMeta from '@/components/CourseMeta.vue'
import ChapterList from '@/components/ChapterList.vue'
import Icon from '@/components/Icon.vue'
const route = useRoute()
const { data, loading, error, retry } = useRequest(
  () => route.params.courseId,
  async (id) => {
    const [course, { items }] = await Promise.all([loadCatalog(id), fetchKnowledgePoints(id)])
    return course ? { course, items } : null
  },
)
</script>
<template>
  <div class="shell page stack">
    <nav class="line crumbs" aria-label="课程路径">
      <RouterLink to="/courses" class="text-link"
        ><Icon name="back" :size="16" />课程中心</RouterLink
      >
      <template v-if="data?.course.subjectLevel1">
        <Icon name="next" :size="14" />
        <RouterLink
          class="text-link"
          :to="{ path: '/courses', query: { level1: data.course.subjectLevel1 } }"
        >
          {{ data.course.subjectLevel1 }}
        </RouterLink>
      </template>
    </nav>
    <template v-if="data">
      <section class="panel preview">
        <img :src="cover(data.course)" alt="" />
        <div class="stack">
          <span class="topic">{{
            [data.course.subjectLevel1, data.course.subjectLevel2].filter(Boolean).join(' / ')
          }}</span>
          <h1>{{ data.course.title }}</h1>
          <CourseMeta :course="data.course" />
          <PurchaseActions
            :key="data.course.courseId"
            :course="data.course"
            :has-lessons="!!data.items.length"
          />
        </div>
      </section>
      <div class="columns">
        <article class="panel stack">
          <h2>课程介绍</h2>
          <p>{{ data.course.description || '暂无课程介绍' }}</p>
          <h2 class="line">
            课程目录<small v-if="data.items.length">当前可读 {{ data.items.length }} 节</small>
          </h2>
          <ChapterList :items="data.items" />
        </article>
        <aside class="panel stack">
          <h2>学习说明</h2>
          <div class="guide">
            <Icon name="book" />
            <p>按单门课程开通，购买后可从「我的课程」进入学习。</p>
          </div>
          <div class="guide">
            <Icon name="note" />
            <p>课时笔记自动保存在此浏览器，换设备前请先备份。</p>
          </div>
          <div class="guide">
            <Icon name="sparkle" />
            <p>遇到难点可向 AI 助教提问，或在学习中心发起练习。</p>
          </div>
          <p class="notice">
            {{
              data.items.length
                ? '当前提供课时摘要，暂不含视频。'
                : '目前仅提供课程概览和学习笔记，暂无可播放的视频或课时内容。'
            }}
          </p>
        </aside>
      </div>
    </template>
    <RequestState
      v-else
      :loading="loading"
      :error="error"
      empty="没有找到这门课程"
      @retry="retry"
    />
  </div>
</template>
<style scoped>
.crumbs {
  color: var(--mbz-muted);
  gap: 8px;
}
.preview {
  background: linear-gradient(120deg, #fff4e7, #fffaf6 52%, white);
  border-color: #f1e4d8;
}
.topic {
  justify-self: start;
  background: #fff;
  border: 1px solid #f8ddc7;
  border-radius: 20px;
  color: var(--mbz-brand-dark);
  font-size: 13px;
  padding: 4px 12px;
}
.guide {
  display: flex;
  gap: 12px;
}
.guide svg {
  flex: none;
  margin-top: 5px;
  color: var(--mbz-brand-dark);
}
h2 small {
  color: var(--mbz-muted);
  font-size: 13px;
  font-weight: 400;
}
article p {
  font-size: 16px;
  color: #404658;
}

.preview,
.columns {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1.5fr);
  align-items: center;
  gap: clamp(22px, 3vw, 44px);
}
.preview img {
  width: 100%;
  aspect-ratio: 16/9;
  object-fit: cover;
  border-radius: 14px;
}
.columns {
  grid-template-columns: 2fr 1fr;
  align-items: start;
  gap: var(--gap);
}
.columns p {
  line-height: 1.9;
  white-space: pre-line;
}
article h2 + h2,
article p + h2 {
  border-top: 1px solid var(--mbz-line);
  padding-top: 20px;
}
@media (max-width: 800px) {
  .preview,
  .columns {
    grid-template-columns: 100%;
  }
}
</style>
