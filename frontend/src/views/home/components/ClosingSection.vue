<script setup>
import { vNearImage } from '../nearImage.js'
import Icon from '@/components/Icon.vue'

defineProps({
  loggedIn: { type: Boolean, default: false },
})
</script>

<template>
  <section class="closing" aria-labelledby="closing-title">
    <div class="home-wrap">
      <div class="closing-panel">
        <div class="copy">
          <p class="home-eyebrow">START TODAY</p>
          <h2 id="closing-title" class="home-h2">你的第一行代码，<br />从这里开始。</h2>
          <p class="lead">选一门课，今天就动手试试。</p>
          <div class="actions">
            <RouterLink class="home-btn primary" to="/courses">
              探索全部课程<Icon name="arrow" :size="18" />
            </RouterLink>
            <RouterLink class="home-btn ghost" to="/teaching">
              <Icon name="sparkle" :size="18" />体验 AI 助教
            </RouterLink>
            <RouterLink v-if="loggedIn" class="home-btn ghost" to="/my-courses">
              继续学习
            </RouterLink>
          </div>
        </div>
        <figure class="art">
          <img
            v-near-image="'/images/home/closing-xiaoma.webp'"
            width="820"
            height="598"
            loading="lazy"
            decoding="async"
            alt="小码在庆祝：屏幕上是星星眼和大笑的像素表情，周围飘着橙色与奶油色的彩纸和彩带"
          />
        </figure>
      </div>
    </div>
  </section>
</template>

<style scoped>
.closing {
  padding: clamp(32px, 4vw, 64px) 0 clamp(64px, 8vw, 120px);
}

.closing-panel {
  display: grid;
  grid-template-columns: minmax(0, 1.1fr) minmax(0, 0.9fr);
  gap: clamp(24px, 3vw, 48px);
  align-items: center;
  padding: clamp(28px, 3.6vw, 56px);
  border-radius: clamp(26px, 3vw, 40px);
  background: linear-gradient(120deg, #ffe9d8, #ffd9bd 62%, #ffcfb0);
  overflow: hidden;
}

.copy {
  display: grid;
  gap: 16px;
  justify-items: start;
}

.lead {
  font-size: clamp(17px, 1.4vw, 21px);
  font-weight: 700;
  color: #9b330a;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  margin-top: 6px;
}

.art {
  margin: 0;
  border-radius: 24px;
  overflow: hidden;
  /* 背景取自插画自身的米色底，图片边缘与容器无缝 */
  background: #f1e2cc;
  box-shadow: 0 18px 40px #b4530f1f;
}

.art img {
  display: block;
  width: 100%;
  height: auto;
}

@media (max-width: 960px) {
  .closing-panel {
    grid-template-columns: minmax(0, 1fr);
  }

  .copy {
    justify-items: center;
    text-align: center;
  }
  .actions {
    justify-content: center;
  }
  .art {
    margin-inline: auto;
    max-width: 460px;
  }
}

@media (max-width: 600px) {
  .actions .home-btn {
    flex: 1 1 100%;
  }
}
</style>
