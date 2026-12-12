<script setup>
import BrandMark from '@/components/BrandMark.vue'
import Icon from '@/components/Icon.vue'
</script>
<template>
  <div class="auth shell">
    <header class="line spread">
      <RouterLink to="/"><BrandMark /></RouterLink
      ><RouterLink class="text-link" to="/courses"><Icon name="back" />浏览课程</RouterLink>
    </header>
    <main>
      <aside>
        <h2>让编程学习<span>更有趣</span></h2>
        <img src="/images/desk.webp" alt="" />
      </aside>
      <RouterView :key="$route.name" />
    </main>
  </div>
</template>
<style scoped>
.auth {
  display: flex;
  min-height: 100dvh;
  flex-direction: column;
  padding-block: 26px 60px;
}
main {
  display: grid;
  grid-template-columns: 1fr 1fr;
  margin: auto;
  width: min(100%, 1020px);
  background: white;
  border-radius: 24px;
  overflow: hidden;
  box-shadow: var(--mbz-shadow-md);
}
aside {
  display: grid;
  place-content: center;
  background: linear-gradient(#fff1df, #ffe5ce 50%);
  padding: 9%;
}
h2 {
  margin: 0 0 42px;
  font-size: clamp(26px, 2.4vw, 36px);
  text-align: center;
}
span {
  color: var(--mbz-brand);
}
img {
  width: 100%;
  mask-image: linear-gradient(90deg, transparent, black 7%, black 94%, transparent);
}
@media (max-width: 800px) {
  aside {
    display: none;
  }
  main {
    grid-template-columns: 100%;
    max-width: 470px;
  }
  .auth {
    gap: 22px;
  }
}
</style>
