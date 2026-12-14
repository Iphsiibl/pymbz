<script setup>
import AnIcon from './AnIcon.vue'
import { MAX_WEAK_POINTS, WEAK_THRESHOLD_PERCENT, formatPercent, progressWidth } from '../model.js'

defineProps({
  weakPoints: { type: Array, default: () => [] },
  hasGradedData: Boolean,
})
defineEmits(['open-detail', 'ask'])
</script>

<template>
  <section class="an-panel weak-panel" aria-labelledby="weak-title">
    <header class="an-panel__head">
      <div class="an-panel__title"><h2 id="weak-title">优先复习</h2></div>
      <span v-if="weakPoints.length" class="threshold">累计正确率低于 {{ WEAK_THRESHOLD_PERCENT }}%</span>
    </header>
    <div v-if="weakPoints.length" class="weak-list">
      <article v-for="(item,index) in weakPoints.slice(0, MAX_WEAK_POINTS)" :key="item.chapterId">
        <button class="weak-topic" @click="$emit('open-detail', item.chapterId)">
          <span class="rank">{{ index+1 }}</span>
          <span class="name">{{ item.chapterTitle }}</span>
          <strong>{{ formatPercent(item.accuracy, 1) }}</strong>
        </button>
        <div class="bar"><span :style="{width:progressWidth(item.accuracy)}"></span></div>
        <div class="weak-links">
          <button @click="$emit('open-detail', item.chapterId)">查看详情 <AnIcon name="arrow" :size="14" /></button>
          <button class="ask" :aria-label="'问 AI 如何复习' + item.chapterTitle" @click="$emit('ask',item.chapterTitle)">
            <AnIcon name="sparkle" :size="14" />问 AI
          </button>
        </div>
      </article>
    </div>
    <div v-else class="an-empty">
      <span class="an-empty__icon"><AnIcon :name="hasGradedData ? 'check' : 'target'" :size="23" /></span>
      <span class="an-empty__title">{{ hasGradedData ? '暂无薄弱章节' : '练习后查看复习重点' }}</span>
      <RouterLink to="/practice" class="an-btn">去练习</RouterLink>
    </div>
  </section>
</template>

<style scoped>
.weak-panel .an-panel__head { align-items: center; margin-bottom: 6px; }
.threshold { font-size: 13px; color: var(--an-muted); }
.weak-list { display: flex; flex-direction: column; flex: 1; }
article { flex: 1; padding: 15px 0 10px; display: grid; align-content: center; gap: 10px; }
article + article { border-top: 1px solid var(--an-line-soft); }
article:last-child { padding-bottom: 0; }
button { background: none; border: 0; padding: 0; }
.weak-topic {
  width: 100%;
  display: grid;
  grid-template-columns: auto minmax(0,1fr) auto;
  gap: 9px;
  align-items: start;
  text-align: left;
  font-size: 14px;
  font-weight: 600;
  line-height: 1.55;
}
.name { overflow-wrap: anywhere; }
.weak-topic:hover .name, .weak-links button:hover, strong { color: var(--an-brand-deep); }
.rank { color: var(--an-brand-deep); width: 22px; border-radius: 7px; background: var(--an-brand-soft); text-align: center; }
.bar { height: 5px; background: #f2f3f7; border-radius: 6px; }
.bar span { display: block; height: 100%; background: linear-gradient(90deg,#ffa669,#fa691e); border-radius: inherit; }
.weak-links, .weak-links button { display: flex; align-items: center; gap: 5px; }
.weak-links { justify-content: space-between; }
.weak-links button { min-height: 30px; font-size: 13px; color: var(--an-muted); }
.weak-links .ask { padding: 0 10px; background: #fff5ec; color: var(--an-brand-deep); border-radius: 20px; }
.weak-links .ask:hover { background: #ffe7d7; }
.an-empty { flex: 1; }
</style>
