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
    const course = await loadCatalog(id)
    if (!course) return null
    const { items } = await fetchKnowledgePoints(id)
    return { course, items }
  },
)
</script>
<template>
  <div class="shell page stack">
    <div>
      <RouterLink to="/courses" class="text-link"
        ><Icon name="back" :size="16" />课程中心</RouterLink
      >
    </div>
    <template v-if="data">
      <section class="panel preview">
        <img :src="cover(data.course)" alt="" />
        <div class="stack">
          <span class="accent">{{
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
          <h2>课程目录</h2>
          <ChapterList :items="data.items" />
        </article>
        <aside class="panel stack">
          <h2>学习说明</h2>
          <p>每门课程独立购买。开通后，在学习中心的「我的课程」中即可进入学习。</p>
          <p class="notice">
            {{
              data.items.length
                ? '目前可阅读课时摘要和记录笔记，视频暂未接入。'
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
