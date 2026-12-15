<script setup>
import { vNearImage } from '../nearImage.js'
import { computed, ref } from 'vue'
import Icon from '@/components/Icon.vue'

// 只在浏览器里对示例分数排序，不执行用户代码或调用模型。
const descending = ref(false)
const matches = [
  { label: '申请退货', score: 0.92 },
  { label: '修改地址', score: 0.31 },
  { label: '查询物流', score: 0.56 },
]
const ranked = computed(() =>
  [...matches].sort((a, b) => (descending.value ? b.score - a.score : a.score - b.score)),
)
</script>

<template>
  <section class="partner" aria-labelledby="partner-title">
    <div class="home-wrap partner-grid">
      <div class="partner-copy">
        <p class="home-eyebrow">AI LEARNING PARTNER</p>
        <h2 id="partner-title" class="home-h2">代码卡住了？<br />和小码一起找原因。</h2>
        <p class="partner-lead">
          把没看懂的地方问个明白。小码会结合课程资料讲解，你也可以点开引用，回到课件里核对。
        </p>
        <div class="partner-actions">
          <RouterLink class="home-btn on-dark" to="/teaching">
            <Icon name="sparkle" :size="19" />体验 AI 助教
          </RouterLink>
          <span>游客也能提问</span>
        </div>
        <img
          class="mascot"
          v-near-image="'/images/home/ai-partner.webp'"
          width="660"
          height="630"
          loading="lazy"
          decoding="async"
          alt="正在思考的小码"
        />
      </div>

      <div class="demo" role="group" aria-label="向量检索交互示例">
        <div class="bar">
          <span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>
          <code>search.py</code>
          <span class="tag">交互示例 · 非实时对话</span>
        </div>
        <div class="content">
          <p class="question">我搜“东西不想要了”，怎么先查出了“修改地址”？</p>
          <div class="hint">
            <strong><Icon name="sparkle" /> 小码</strong>
            <p>
              先看看排序方向。余弦相似度越高，语义越接近。Python 的
              <code>sorted()</code> 默认从小到大排序。把 reverse 改成 True 试试？
            </p>
          </div>
          <div class="editor">
            <code>scores = [<b>0.92</b>, <b>0.31</b>, <b>0.56</b>]</code>
            <code
              ><span>sorted</span>(scores, reverse=<b>{{ descending ? 'True' : 'False' }}</b
              >)</code
            >
          </div>
          <ol class="results" aria-label="示例检索结果">
            <li v-for="item in ranked" :key="item.label">
              <span>{{ item.label }}</span>
              <i aria-hidden="true"><i :style="{ width: item.score * 100 + '%' }"></i></i>
              <code>{{ item.score }}</code>
            </li>
          </ol>
          <div class="compare">
            <button type="button" @click="descending = !descending">
              {{ descending ? '恢复默认排序' : '改为降序' }}<Icon name="arrow" :size="16" />
            </button>
            <p role="status">
              {{ descending ? '“申请退货”排在第一位了！' : '当前最先显示“修改地址”' }}
            </p>
          </div>
          <p class="source"><Icon name="book" :size="16" />相关课件 · RAG 与向量检索</p>
        </div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.partner {
  background: var(--h-dark);
  color: #fff8ef;
  padding-block: clamp(48px, 6vw, 88px);
}
.partner-grid {
  display: grid;
  grid-template-columns: minmax(0, 0.85fr) minmax(0, 1.15fr);
  gap: clamp(32px, 5vw, 80px);
  align-items: center;
}
.partner-copy {
  display: grid;
  justify-items: start;
  gap: 20px;
}
.home-eyebrow,
.hint strong {
  color: #ffa675;
}
.partner-lead {
  font-size: clamp(16px, 1.25vw, 18px);
  color: #d9dce4;
  max-width: 24em;
  text-wrap: balance;
}
.partner-actions,
.bar,
.compare,
.source,
.hint strong,
button {
  display: flex;
  gap: 10px;
  align-items: center;
}
.partner-actions,
.compare {
  flex-wrap: wrap;
  gap: 12px 18px;
}
.partner-actions span,
.source,
.compare p {
  color: #c4cad6;
  font-size: 14px;
}
.mascot {
  width: min(68%, 300px);
  height: auto;
  justify-self: center;
  filter: drop-shadow(0 16px 16px #0004);
}
.demo {
  background: var(--h-dark-soft);
  border: 1px solid #ffffff24;
  border-radius: 24px;
  box-shadow: 0 24px 56px #11141a55;
}
.bar {
  padding: 14px clamp(14px, 2vw, 28px);
  border-bottom: 1px solid #ffffff20;
  font-size: 14px;
}
.dots {
  display: flex;
  gap: 5px;
}
.dots i {
  width: 9px;
  height: 9px;
  background: #ff8752;
  border-radius: 50%;
}
.dots i:nth-child(2) {
  background: #ffd286;
}
.dots i:last-child {
  background: var(--h-mint);
}
.tag {
  margin-left: auto;
  color: #dacffd;
  font-size: 13px;
}
.content {
  display: grid;
  gap: 18px;
  padding: clamp(20px, 2.4vw, 34px);
  font-size: 15px;
}
.question {
  justify-self: end;
  max-width: 86%;
  background: #ffdfc9;
  color: var(--h-ink);
  border-radius: 16px 16px 4px 16px;
  padding: 12px 16px;
  text-wrap: balance;
}
.hint {
  display: grid;
  gap: 6px;
}
.hint code {
  color: #d5c7ff;
}
.editor {
  background: #191c23;
  border-radius: 14px;
  padding: 16px 18px;
  color: #f3f4f8;
  display: grid;
  gap: 5px;
}
code {
  font-family: Consolas, monospace;
}
.editor b {
  color: #ffad7f;
}
.editor span {
  color: #bdacf9;
}
.results {
  list-style: none;
  display: grid;
  gap: 8px;
}
.results li {
  display: grid;
  align-items: center;
  grid-template-columns: auto minmax(0, 1fr) max-content;
  gap: 16px;
  font-size: 14px;
}
.results i {
  height: 7px;
  border-radius: 8px;
  background: #ffffff18;
}
.results i i {
  display: block;
  background: var(--h-purple);
}
.results li:first-child i i {
  background: var(--h-mint);
}
button {
  background: var(--h-mint);
  color: var(--h-ink);
  font-weight: 700;
  border: 0;
  border-radius: 12px;
  min-height: 44px;
  padding-inline: 16px;
  transition: background 0.2s;
}
button:hover {
  background: #e1f6eb;
}
.source {
  border-top: 1px solid #ffffff24;
  padding-top: 15px;
  font-size: 13px;
}
@media (max-width: 900px) {
  .partner-grid {
    grid-template-columns: minmax(0, 1fr);
  }
  .partner-copy {
    position: relative;
    padding-right: 34%;
  }
  .mascot {
    position: absolute;
    width: 30%;
    right: 0;
    bottom: 0;
  }
}
@media (max-width: 600px) {
  .partner-copy {
    padding-right: 0;
    gap: 16px;
  }
  .partner-lead {
    max-width: none;
  }
  .partner .home-h2 {
    font-size: clamp(23px, 6.4vw, 30px);
  }
  .home-eyebrow {
    font-size: 11px;
  }
  .mascot {
    width: 30%;
    top: 0;
    bottom: auto;
    max-height: 98px;
    object-fit: contain;
  }
  .partner-actions {
    font-size: 14px;
    gap: 10px;
  }
  .content {
    padding: 16px;
    gap: 14px;
    font-size: 14px;
  }
  .editor {
    font-size: clamp(12px, 3.5vw, 14px);
    padding: 12px;
  }
  .question {
    max-width: 95%;
  }
  .bar {
    font-size: 13px;
  }
  .tag {
    font-size: 12px;
  }
  .compare {
    gap: 10px;
  }
}
@media (max-width: 370px) {
  .mascot {
    width: 22%;
    top: 8px;
  }
  .dots {
    display: none;
  }
}
</style>
