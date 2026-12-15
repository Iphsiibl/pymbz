<script setup>
import Icon from '@/components/Icon.vue'

const steps = [
  {
    no: '01',
    title: '发现学习方向',
    text: '想写网页，还是搭服务？按方向浏览课程，挑一个起点。',
    to: '/courses',
    label: '去课程中心',
  },
  {
    no: '02',
    title: '系统学习课程',
    text: '跟着视频动手做，随手记下关键步骤，下次接着学。',
    to: '/my-courses',
    label: '去学习中心',
  },
  {
    no: '03',
    title: 'AI 辅助理解',
    text: '把疑问交给小码，对照回答里的课件摘录，理清思路。',
    to: '/teaching',
    label: '去问 AI 助教',
  },
  {
    no: '04',
    title: '回顾学习成果',
    text: '做练习、参加章节考试，用学情分析找出需要复习的内容。',
    to: '/analytics',
    label: '看学情分析',
  },
]

const directions = ['人工智能', '前端开发', '后端开发', '数据库开发']
</script>

<template>
  <section class="flow" aria-labelledby="flow-title">
    <div class="home-wrap">
      <div class="home-section-head">
        <p class="home-eyebrow">HOW LEARNING WORKS</p>
        <h2 id="flow-title" class="home-h2">从想学，到学会</h2>
      </div>

      <ol class="steps">
        <li v-for="step in steps" :key="step.no">
          <div class="step-head">
            <span class="no">{{ step.no }}</span>
            <h3>{{ step.title }}</h3>
          </div>
          <p>{{ step.text }}</p>

          <!-- 界面示意：不含真实数据，仅表达对应功能的形态 -->
          <div class="preview" aria-hidden="true">
            <template v-if="step.no === '01'">
              <span v-for="item in directions" :key="item" class="pill">{{ item }}</span>
            </template>
            <template v-else-if="step.no === '02'">
              <div class="lesson"><Icon name="check" :size="14" /><span></span></div>
              <div class="lesson"><Icon name="check" :size="14" /><span></span></div>
              <div class="lesson now"><i></i><span></span></div>
              <div class="bar"><i></i></div>
            </template>
            <template v-else-if="step.no === '03'">
              <div class="mini-q">这段代码为什么报错？</div>
              <div class="mini-a">
                <span></span><span class="short"></span>
                <em>课件来源</em>
              </div>
            </template>
            <template v-else>
              <div class="chart">
                <i style="--v: 0.45"></i><i style="--v: 0.7"></i><i style="--v: 0.55"></i
                ><i style="--v: 0.9"></i><i style="--v: 0.62"></i>
              </div>
              <span class="weak">需要加强</span>
            </template>
          </div>

          <RouterLink class="step-link" :to="step.to">
            {{ step.label }}<Icon name="next" :size="15" />
          </RouterLink>
        </li>
      </ol>
    </div>
  </section>
</template>

<style scoped>
.flow {
  padding: clamp(48px, 6vw, 96px) 0 clamp(40px, 4.5vw, 72px);
}

.steps {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: clamp(14px, 1.6vw, 22px);
}

.steps li {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: clamp(20px, 2vw, 26px);
  border-radius: var(--h-radius);
  background: #fff;
  border: 1px solid var(--h-line);
  transition:
    transform 0.3s var(--h-ease),
    box-shadow 0.3s var(--h-ease);
}

.steps li:hover {
  transform: translateY(-3px);
  box-shadow: 0 20px 40px #20242c12;
}

.step-head {
  display: flex;
  align-items: baseline;
  gap: 12px;
}

.no {
  font:
    800 26px/1 'Cascadia Mono',
    Consolas,
    monospace;
  color: var(--h-brand-deep);
}

.steps h3 {
  font-size: 19px;
  font-weight: 800;
}

.steps p {
  font-size: 14.5px;
  color: var(--h-ink-soft);
  text-wrap: balance;
}

.preview {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  min-height: 92px;
  margin-top: auto;
  padding: 14px;
  border-radius: 16px;
  background: var(--h-bg);
  align-content: start;
}

.pill {
  padding: 6px 12px;
  border-radius: 999px;
  background: #fff;
  border: 1px solid var(--h-line);
  font-size: 12.5px;
  font-weight: 700;
}

.lesson {
  display: flex;
  align-items: center;
  gap: 8px;
  width: 100%;
  color: #20242c;
}

.lesson span {
  height: 8px;
  border-radius: 6px;
  background: #20242c1f;
  flex: 1;
}

.lesson.now i {
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--h-brand);
  flex: none;
}

.bar {
  width: 100%;
  height: 6px;
  border-radius: 6px;
  background: #20242c1f;
  overflow: hidden;
  margin-top: 4px;
}

.bar i {
  display: block;
  width: 58%;
  height: 100%;
  background: var(--h-brand);
  border-radius: 6px;
}

.mini-q {
  align-self: end;
  margin-left: auto;
  padding: 6px 12px;
  border-radius: 12px 12px 4px 12px;
  background: var(--h-action);
  color: #fff;
  font-size: 12.5px;
  font-weight: 600;
}

.mini-a {
  display: grid;
  gap: 6px;
  width: 86%;
  padding: 10px 12px;
  border-radius: 12px 12px 12px 4px;
  background: #fff;
  border: 1px solid var(--h-line);
}

.mini-a span {
  height: 7px;
  border-radius: 6px;
  background: #20242c24;
}

.mini-a .short {
  width: 60%;
}

.mini-a em {
  justify-self: start;
  padding: 2px 8px;
  border-radius: 999px;
  background: #c5b9f455;
  font-size: 11px;
  font-style: normal;
  color: #4a3f86;
}

.chart {
  display: flex;
  align-items: end;
  gap: 8px;
  height: 56px;
  flex: 1;
}

.chart i {
  flex: 1;
  height: calc(var(--v) * 100%);
  border-radius: 6px 6px 2px 2px;
  background: var(--h-mint);
}

.chart i:nth-child(2) {
  background: var(--h-brand);
}

.weak {
  align-self: end;
  padding: 4px 10px;
  border-radius: 999px;
  background: #ffdcc6;
  font-size: 12px;
  font-weight: 700;
  color: #8e420f;
}

.step-link {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-height: 44px;
  align-self: flex-start;
  font-size: 14px;
  font-weight: 700;
  color: var(--h-brand-deep);
}

.step-link:hover {
  text-decoration: underline;
  text-underline-offset: 4px;
}

@media (max-width: 1040px) {
  .steps {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }
}

@media (max-width: 600px) {
  .steps {
    grid-template-columns: minmax(0, 1fr);
    gap: 0;
  }
  .steps .preview {
    display: none;
  }
  .steps li {
    background: none;
    gap: 5px;
    border: none;
    border-top: 1px solid var(--h-line);
    border-radius: 0;
    padding: 18px 0 10px;
  }
  .steps li:hover {
    transform: none;
    box-shadow: none;
  }
  .steps p,
  .step-link {
    margin-left: 44px;
  }
}
</style>
