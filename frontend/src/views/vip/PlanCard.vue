<script setup>
import Icon from '@/components/Icon.vue'
import { computed } from 'vue'

const props = defineProps({
  plan: { type: Object, required: true },
  monthly: Number,
  active: String,
  busy: String,
  selected: Boolean,
  loggedIn: Boolean,
})
defineEmits(['choose'])
const symbols = {
  month: 'M5 7h22v20H5zM5 13h22M11 4v6M21 4v6M10 19h4m4 0h4',
  quarter: 'M16 3 30 10 16 17 2 10Z M3 16l13 7 13-7M3 22l13 7 13-7',
  year: 'M3 8l7 6 6-10 6 10 7-6-4 15H7zM8 27h16',
  continuous: 'M16 16C11 9 10 9 8 9a7 7 0 0 0 0 14c6 0 10-14 16-14a7 7 0 0 1 0 14c-2 0-3 0-8-7Z',
}
const money = (fen) => Number((fen / 100).toFixed(2))
const saved = computed(() => props.monthly * props.plan.months - props.plan.priceFen)
const current = computed(() => props.active === props.plan.code)
const label = computed(() => {
  if (current.value) return '当前方案'
  if (props.active) return '到期后可选'
  if (props.busy === props.plan.code) return '开通中…'
  return props.loggedIn ? '一键开通' : '登录后开通'
})
</script>

<template>
  <article :class="{ featured: plan.code === 'year', current, selected: selected && !active }">
    <div class="line spread">
      <svg
        viewBox="0 0 32 32"
        width="32"
        height="32"
        aria-hidden="true"
        fill="none"
        stroke="currentColor"
        stroke-width="2"
        stroke-linejoin="round"
        stroke-linecap="round"
      >
        <path :d="symbols[plan.code] || symbols.month" />
      </svg>
      <span v-if="current || plan.code === 'year' || plan.recurring" class="badge">{{
        current ? '已开通' : plan.recurring ? '灵活续订' : '推荐'
      }}</span>
    </div>
    <h3>{{ plan.name }}</h3>
    <div class="price">
      <b>¥</b>{{ money(plan.priceFen)
      }}<small>/ {{ plan.months === 12 ? '年' : plan.months === 3 ? '季' : '月' }}</small>
    </div>
    <div class="average">
      {{
        plan.months > 1
          ? '约 ¥' + money(plan.priceFen / plan.months) + ' / 月'
          : plan.recurring
            ? '按月自动延续'
            : '一次开通，体验一个月'
      }}
      <strong v-if="saved > 0">省 ¥{{ money(saved) }}</strong>
    </div>
    <ul>
      <li><Icon name="check" :size="16" />全站已发布课程畅学</li>
      <li>
        <Icon name="check" :size="16" />{{
          plan.recurring ? '随时取消，下期生效' : plan.months + ' 个月有效，到期不续订'
        }}
      </li>
    </ul>
    <button :disabled="!!active || !!busy" :aria-label="label + plan.name" @click="$emit('choose')">
      {{ label }} <Icon v-if="!active" name="arrow" :size="17" />
    </button>
  </article>
</template>

<style scoped>
article {
  --accent: #ffcb91;
  --sub: #b8b9c7;
  --line: #ffffff20;
  border-radius: 22px;
  padding: clamp(18px, 2vw, 28px);
  border: 1px solid var(--line);
  background: linear-gradient(145deg, #292934 0%, #1b1c26 52%, #20212c);
  box-shadow: 0 12px 28px #0002;
  transition:
    transform 0.25s,
    border-color 0.25s;
}
.featured {
  --accent: #87401a;
  --sub: #654530;
  --line: #8f522d46;
  color: #311d12;
  background:
    radial-gradient(ellipse at 90% 0, #fff6df, transparent 57%),
    linear-gradient(135deg, #ffdfa9, #ffbe7c);
  box-shadow:
    0 14px 48px #ee8a3f22,
    inset 0 1px #fff8;
}
.current,
.selected {
  outline: 2px solid #ffcd91;
  outline-offset: 4px;
}
article > .line,
li svg,
strong {
  color: var(--accent);
}
.badge {
  font-size: 12px;
  border-radius: 20px;
  padding: 3px 11px;
  background: #f6be7f18;
  font-weight: 600;
}
.featured .badge {
  background: #3d271b;
  color: #ffe0af;
}
h3 {
  margin: 18px 0 10px;
  font-size: 21px;
}
.price {
  display: flex;
  align-items: baseline;
  font-size: clamp(42px, 3.7vw, 56px);
  font-weight: 700;
  letter-spacing: -0.04em;
  line-height: 1.2;
}
b {
  font-size: 23px;
  margin-right: 5px;
}
small {
  font-weight: 400;
  letter-spacing: 0;
  margin-left: 9px;
  font-size: 15px;
  color: var(--sub);
}
.average {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
  margin-top: 6px;
  color: var(--sub);
  font-size: 14px;
}
ul {
  list-style: none;
  border-top: 1px solid var(--line);
  padding: 20px 0 0;
  margin: 22px 0 25px;
  color: var(--sub);
  font-size: 14px;
}
li,
button {
  display: flex;
  align-items: center;
  gap: 9px;
}
li + li {
  margin-top: 10px;
}
button {
  width: 100%;
  justify-content: center;
  border: 1px solid #ffffff30;
  background: #ffffff0c;
  min-height: 46px;
  border-radius: 12px;
  font-weight: 600;
  transition:
    background 0.2s,
    color 0.2s;
}
.featured button {
  background: #281b18;
  color: #ffe1bb;
}
.current button {
  opacity: 1;
}
@media (hover: hover) {
  article:has(button:enabled):hover {
    transform: translateY(-5px);
    border-color: #ffcb9180;
  }
  button:enabled:hover {
    background: #ffdbad;
    color: #261714;
  }
  .featured button:enabled:hover {
    background: #533321;
    color: white;
  }
}
@media (max-width: 560px) {
  article {
    padding: 21px;
    position: relative;
  }
  h3 {
    position: absolute;
    left: 68px;
    top: 20px;
    margin: 0;
  }
  .price {
    margin-top: 14px;
  }
  ul {
    margin: 16px 0;
    padding-top: 14px;
  }
}
@media (prefers-reduced-motion: reduce) {
  article,
  button {
    transition: none;
  }
}
</style>
