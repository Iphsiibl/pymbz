<script setup>
/**
 * 个人中心 —— 组长维护。
 *
 * 视觉基准：docs/设计稿/profile-mockup.jpg（H3 生成的效果图）。
 * 数据来自 `GET /api/v1/me/profile`（组长新增的平台只读接口）+ 组员 4 的学情接口
 * `GET /api/v1/analytics/student/{studentId}`，**不调用上游课程系统**。
 *
 * 字段口径见 docs/契约/API契约.md §2.15：本地没有学员档案表，
 * 手机号 / 班级 / 学校学号 / VIP / 头像一律为空，页面显示「未绑定 / 未填写」，不编造。
 */
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { fetchMyProfile, fetchStudentAnalytics } from '@/api/me'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

const profile = ref(null)
const analytics = ref(null)
const loading = ref(false)
const errorMsg = ref('')
const verifying = ref(false)
const verifyNotice = ref('')

const displayName = computed(() => profile.value?.displayName || auth.user?.displayName || '码帮智学员')
const avatarText = computed(() => displayName.value.trim().slice(0, 1) || '学')
const learning = computed(() => profile.value?.learning || {})

/**
 * 左侧「功能聚合」菜单。
 *
 * 跳转目标**只取路由表里真实存在的路由**（frontend/src/router/index.js）：
 * - `/profile` 本页 · `/my-courses` 我的课程 · `/practice` 自主练习
 * - `/exam` 章节考试 · `/teaching` 智能助教（组长在路由表加的助教单独入口）
 * - `/analytics` 学情看板
 *
 * 路由表里**没有**对应页面的条目走 `disabled` 分支：渲染成不可点的「暂未开放」，
 * 不做死链、也不新建占位页（要新增页面请先改路由表）。
 */
const MENU_ICONS = {
  user:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><circle cx="12" cy="8" r="3.4"/><path d="M5.5 19.6c1.4-3.2 3.6-4.8 6.5-4.8s5.1 1.6 6.5 4.8"/></svg>',
  monitor:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="4.5" width="18" height="12" rx="2"/><path d="M8.5 20h7M12 16.5V20"/></svg>',
  edit:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20.2h4.1L19.2 9.1a2.1 2.1 0 0 0-3-3L5 17.1v3.1z"/><path d="M14.6 6.4l3 3"/></svg>',
  doc:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3.5h7.4L18 8.1v12.4H6z"/><path d="M13.4 3.5v4.6H18"/><path d="M9 12.8h6M9 16.2h4"/></svg>',
  chat:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M20 12.2c0 3.8-3.6 6.9-8 6.9-1 0-2-.2-2.9-.5l-4.6 1.9 1.3-3.4C4.3 15.5 4 13.9 4 12.2c0-3.8 3.6-6.9 8-6.9s8 3.1 8 6.9z"/><path d="M9.2 11.3h.01M12 11.3h.01M14.8 11.3h.01"/></svg>',
  chart:
    '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="M3.5 4.5h17v11h-17z"/><path d="M12 15.5v4M8.2 19.5h7.6"/><path d="M7.6 12.4l3-3 2.5 2 3.4-4"/></svg>',
}

const menuItems = [
  { key: 'profile', label: '基本信息', to: '/profile', icon: MENU_ICONS.user },
  { key: 'my-courses', label: '我的课程', to: '/my-courses', icon: MENU_ICONS.monitor },
  { key: 'practice', label: '开始练习', to: '/practice', icon: MENU_ICONS.edit },
  { key: 'exam', label: '章节考试', to: '/exam', icon: MENU_ICONS.doc },
  {
    key: 'teaching',
    label: '智能助教',
    to: '/teaching',
    icon: MENU_ICONS.chat,
  },
  { key: 'analytics', label: '学情分析', to: '/analytics', icon: MENU_ICONS.chart },
]

/** 当前页对应的高亮条目；菜单只在本页出现，落在别的路径时兜底高亮「基本信息」。 */
const activeMenuKey = computed(() => {
  const hit = menuItems.find((item) => item.to === route.path)
  return hit ? hit.key : 'profile'
})

const memberLevel = computed(() => (profile.value?.vipLevel > 0 ? `VIP ${profile.value.vipLevel}` : '普通学员'))
const mobileText = computed(() => profile.value?.mobile || '未绑定')
const classText = computed(() => (profile.value?.classId ? `第 ${profile.value.classId} 班` : '未分配'))
const schoolText = computed(() => {
  const parts = [profile.value?.school, profile.value?.sid].filter(Boolean)
  return parts.length ? parts.join(' · ') : '暂未填写'
})

/** 学习时长：库里是秒，页面按分钟展示（与参考站点一致）。 */
function minutes(seconds) {
  if (seconds === null || seconds === undefined) return 0
  return Math.round(seconds / 60)
}

const studyCards = computed(() => {
  const data = learning.value
  const quarter = minutes(data.quarterStudySeconds)
  return [
    { label: '今日学习', value: minutes(data.dayStudySeconds), quarter },
    { label: '本周学习', value: minutes(data.weekStudySeconds), quarter },
    { label: '本月学习', value: minutes(data.monthStudySeconds), quarter },
    { label: '季度学习', value: quarter, quarter },
  ].map((card) => ({
    ...card,
    ratio: card.quarter > 0 ? Math.min(100, Math.round((card.value * 100) / card.quarter)) : 0,
  }))
})

const maskedToken = computed(() => {
  const token = auth.token || ''
  if (!token) return '未登录'
  if (token.length <= 24) return token
  return `${token.slice(0, 12)}...${token.slice(-8)}`
})

const detailRows = computed(() => [
  { label: '学员编号', value: profile.value?.accountId || '-' },
  { label: '昵称', value: profile.value?.displayName || '-' },
  { label: '绑定手机号', value: mobileText.value },
  { label: '会员等级', value: memberLevel.value },
  { label: '所属班级', value: classText.value },
  { label: '学校 / 学号', value: schoolText.value },
  { label: '累计登录次数', value: `${profile.value?.loginTimes ?? 0} 次` },
  { label: '最近登录日期', value: formatTime(profile.value?.lastLoginAt) || '-' },
  { label: '上次活跃时间', value: formatTime(learning.value.lastActiveAt) || '-' },
  { label: '资料更新时间', value: formatTime(profile.value?.updatedAt) || '-' },
])

const analyticsRows = computed(() => {
  const data = analytics.value?.profile
  if (!data) return []
  const accuracy =
    data.overallAccuracy === null || data.overallAccuracy === undefined
      ? '暂无'
      : `${Math.round(data.overallAccuracy * 100)}%`
  return [
    { label: '已学课时', value: `${data.completedVideoCount} / ${data.totalVideoCount} 课时` },
    { label: '综合正确率', value: accuracy },
    {
      label: '主观题均分',
      value:
        data.subjectiveAvgScore === null || data.subjectiveAvgScore === undefined
          ? '暂无'
          : `${data.subjectiveAvgScore}`,
    },
  ]
})

const weakPoint = computed(() => analytics.value?.weakPoints?.[0]?.advice || '')

function formatTime(value) {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return ''
  const pad = (n) => String(n).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} ${pad(
    date.getHours(),
  )}:${pad(date.getMinutes())}`
}

async function loadProfile() {
  loading.value = true
  errorMsg.value = ''
  try {
    profile.value = await fetchMyProfile()
    const studentId = profile.value?.studentId
    if (studentId) {
      try {
        analytics.value = await fetchStudentAnalytics(studentId)
      } catch {
        analytics.value = null
      }
    }
  } catch (error) {
    errorMsg.value = error?.message || '加载个人资料失败，请稍后重试'
  } finally {
    loading.value = false
  }
}

async function handleVerify() {
  verifying.value = true
  verifyNotice.value = ''
  try {
    await fetchMyProfile()
    verifyNotice.value = '账号登录状态正常，安全凭证有效。'
  } catch (error) {
    verifyNotice.value = error?.message || '检测失败，请稍后重试'
  } finally {
    verifying.value = false
  }
}

function logout() {
  auth.logout()
  router.push('/login')
}

onMounted(() => {
  if (auth.isLoggedIn) loadProfile()
})
</script>

<template>
  <div class="profile">
    <div class="wrap">
      <!-- 未登录 -->
      <section v-if="!auth.isLoggedIn" class="state-panel">
        <div class="state-panel__icon">👤</div>
        <h2>登录后进入个人中心</h2>
        <p>登录账号后可查看个人档案、学习时长统计与登录安全状态。</p>
        <div class="state-panel__actions">
          <RouterLink to="/login" class="btn btn--solid">立即登录</RouterLink>
          <RouterLink to="/" class="btn btn--ghost">先逛逛课程</RouterLink>
        </div>
      </section>

      <template v-else>
        <!-- 档案卡 -->
        <section class="profile-card">
          <div class="profile-card__strip" />
          <div class="profile-card__body">
            <div class="identity">
              <div class="identity__avatar">{{ avatarText }}</div>
              <div class="identity__text">
                <div class="identity__row">
                  <h1>{{ displayName }}</h1>
                  <span class="badge badge--sand">{{ memberLevel }}</span>
                  <span class="badge" :class="profile?.disabled ? 'badge--warn' : 'badge--ok'">
                    {{ profile?.disabled ? '账号已停用' : '账号正常' }}
                  </span>
                </div>
                <p class="identity__sign">
                  {{ profile?.sign || '码帮智学院认证学员 · 持续精进 AI 与全栈工程能力' }}
                </p>
                <div class="identity__chips">
                  <span class="chip">📱 手机号 {{ mobileText }}</span>
                  <span class="chip">🎓 {{ classText }}</span>
                  <span class="chip">🕒 加入于 {{ formatTime(profile?.joinedAt) || '暂无记录' }}</span>
                </div>
              </div>
            </div>

            <div class="identity__actions">
              <button class="btn btn--ghost" type="button" :disabled="loading" @click="loadProfile">
                刷新资料
              </button>
              <button class="btn btn--danger" type="button" @click="logout">退出登录</button>
            </div>
          </div>
        </section>

        <!-- 左侧功能聚合菜单 + 右侧主体内容 -->
        <div class="profile-body">
          <aside class="side-menu">
            <p class="side-menu__title">功能聚合</p>
            <nav class="side-menu__list">
              <template v-for="item in menuItems" :key="item.key">
                <span
                  v-if="item.disabled"
                  class="side-menu__item side-menu__item--disabled"
                  :title="item.disabledReason || '暂未开放'"
                >
                  <span class="side-menu__icon" v-html="item.icon" />
                  <span class="side-menu__label">{{ item.label }}</span>
                  <span class="side-menu__tag">暂未开放</span>
                </span>
                <RouterLink
                  v-else
                  :to="item.to"
                  class="side-menu__item"
                  :class="{ 'side-menu__item--active': item.key === activeMenuKey }"
                >
                  <span class="side-menu__icon" v-html="item.icon" />
                  <span class="side-menu__label">{{ item.label }}</span>
                  <span v-if="item.hint" class="side-menu__hint">{{ item.hint }}</span>
                </RouterLink>
              </template>
            </nav>
          </aside>

          <div class="profile-main">
            <!-- 学习时长 -->
            <section class="stats">
              <div v-for="card in studyCards" :key="card.label" class="stat-card">
                <span class="stat-card__label">{{ card.label }}</span>
                <div class="stat-card__value">
                  {{ card.value }} <small>分钟</small>
                </div>
                <div class="stat-card__foot">阶段排名：暂无排名</div>
                <div class="stat-card__bar">
                  <span :style="{ width: `${card.ratio}%` }" />
                </div>
              </div>
            </section>

            <div class="detail-grid">
          <!-- 账户详细信息 -->
          <section class="panel">
            <header class="panel__head">
              <h2>账户详细信息</h2>
              <span class="panel__sub">本地实时数据</span>
            </header>
            <dl class="info-list">
              <div v-for="row in detailRows" :key="row.label" class="info-row">
                <dt class="info-row__key">{{ row.label }}</dt>
                <dd class="info-row__value">{{ row.value }}</dd>
              </div>
            </dl>
          </section>

          <div class="side-stack">
            <!-- 登录安全状态 -->
            <section class="panel">
              <header class="panel__head">
                <h2>登录安全状态</h2>
                <span class="verify-pill">{{ auth.isLoggedIn ? '会话有效' : '待检测' }}</span>
              </header>
              <div class="token-box">
                <div class="token-row">
                  <span>认证状态</span>
                  <strong>已安全登录</strong>
                </div>
                <div class="token-row">
                  <span>安全凭证</span>
                  <code>{{ maskedToken }}</code>
                </div>
                <div class="token-row">
                  <span>最近检测时间</span>
                  <span>{{ formatTime(profile?.lastLoginAt) || '尚未检测' }}</span>
                </div>
              </div>
              <button class="btn btn--solid btn--full" type="button" :disabled="verifying" @click="handleVerify">
                {{ verifying ? '检测中...' : '立即检测登录状态' }}
              </button>
              <p v-if="verifyNotice" class="verify-notice">{{ verifyNotice }}</p>
            </section>

            <!-- 学情摘要（复用组员 4 的学情接口） -->
            <section class="panel">
              <header class="panel__head">
                <h2>学情摘要</h2>
                <RouterLink to="/analytics" class="panel__link">查看学情看板 →</RouterLink>
              </header>
              <dl v-if="analyticsRows.length" class="info-list info-list--compact">
                <div v-for="row in analyticsRows" :key="row.label" class="info-row">
                  <dt class="info-row__key">{{ row.label }}</dt>
                  <dd class="info-row__value">{{ row.value }}</dd>
                </div>
              </dl>
              <p v-else class="panel__empty">暂无学情数据，做几道练习后这里就会有记录。</p>
              <p v-if="weakPoint" class="weak-point">{{ weakPoint }}</p>
            </section>

            <!-- 快捷入口 -->
            <section class="panel">
              <header class="panel__head">
                <h2>快捷学习入口</h2>
              </header>
              <nav class="quick-links">
                <RouterLink to="/my-courses" class="quick-link">
                  <span class="quick-link__icon">📚</span>
                  <span class="quick-link__text">
                    <strong>我的课程</strong>
                    <small>共 {{ learning.learningCourseCount ?? 0 }} 门在学课程</small>
                  </span>
                  <span class="quick-link__arrow">›</span>
                </RouterLink>
                <RouterLink to="/" class="quick-link">
                  <span class="quick-link__icon">🗂️</span>
                  <span class="quick-link__text">
                    <strong>全部课程中心</strong>
                    <small>按技术方向浏览 AI、前端、后端与数据库课程</small>
                  </span>
                  <span class="quick-link__arrow">›</span>
                </RouterLink>
              </nav>
            </section>
          </div>
            </div>
          </div>
        </div>
      </template>
    </div>
  </div>
</template>

<style scoped>
.profile {
  background: var(--mbz-bg);
  min-height: 100%;
}

.wrap {
  max-width: 1360px;
  margin: 0 auto;
  padding: 32px 64px 72px;
}

/* ---------------- 档案卡 ---------------- */
.profile-card {
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  box-shadow: var(--mbz-shadow-sm);
  overflow: hidden;
}

.profile-card__strip {
  height: 6px;
  background: linear-gradient(90deg, var(--mbz-brand) 0%, #7fa8a2 55%, var(--mbz-sand) 100%);
}

.profile-card__body {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 20px;
  padding: 24px 32px 26px;
}

.identity {
  display: flex;
  align-items: center;
  gap: 22px;
}

.identity__avatar {
  width: 88px;
  height: 88px;
  flex-shrink: 0;
  border-radius: 50%;
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: 34px;
  font-weight: 700;
  color: #fff;
  background: var(--mbz-brand);
  box-shadow: 0 10px 22px rgba(14, 90, 84, 0.22);
}

.identity__row {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 10px;
}

.identity__row h1 {
  margin: 0;
  font-size: 30px;
  font-weight: 800;
  color: var(--mbz-ink);
}

.badge {
  font-size: 12.5px;
  font-weight: 600;
  padding: 4px 12px;
  border-radius: 999px;
}

.badge--sand {
  color: #8a6d33;
  background: var(--mbz-sand-soft);
}

.badge--ok {
  color: var(--mbz-brand);
  background: var(--mbz-brand-soft);
}

.badge--warn {
  color: #a2503c;
  background: #f6e3de;
}

.identity__sign {
  margin: 8px 0 12px;
  font-size: 14px;
  color: var(--mbz-muted);
}

.identity__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.chip {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  font-size: 12.5px;
  color: var(--mbz-ink);
  background: var(--mbz-bg);
  border: 1px solid var(--mbz-line);
  border-radius: 999px;
  padding: 6px 14px;
}

.identity__actions {
  display: flex;
  gap: 12px;
}

/* ---------------- 布局：左侧功能聚合菜单 + 右侧内容 ---------------- */
.profile-body {
  display: grid;
  grid-template-columns: 232px minmax(0, 1fr);
  gap: 24px;
  align-items: start;
  margin-top: 26px;
}

.profile-main {
  min-width: 0;
}

/* ---------------- 功能聚合菜单 ---------------- */
.side-menu {
  position: sticky;
  top: 88px;
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  padding: 16px 12px 18px;
  box-shadow: var(--mbz-shadow-sm);
}

.side-menu__title {
  margin: 0 10px 12px;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 3px;
  color: var(--mbz-muted);
}

.side-menu__list {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.side-menu__item {
  display: flex;
  align-items: center;
  gap: 12px;
  width: 100%;
  padding: 11px 14px;
  border-radius: var(--mbz-radius-md);
  color: var(--mbz-muted);
  font-size: 15px;
  transition: background 0.2s ease, color 0.2s ease;
}

.side-menu__item:hover {
  background: var(--mbz-brand-soft);
  color: var(--mbz-brand);
}

/* 当前页高亮：浅墨绿底 + 墨绿加粗（对齐参考站点的浅色胶囊高亮） */
.side-menu__item--active,
.side-menu__item--active:hover {
  background: var(--mbz-brand-soft);
  color: var(--mbz-brand);
  font-weight: 700;
}

.side-menu__icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 20px;
  height: 20px;
  flex-shrink: 0;
}

/* v-html 注入的 svg 不带 scoped 属性，需要 :deep */
.side-menu__icon :deep(svg) {
  width: 100%;
  height: 100%;
  display: block;
}

.side-menu__label {
  flex: 1;
}

.side-menu__hint {
  font-size: 11px;
  color: var(--mbz-muted);
  border: 1px solid var(--mbz-line);
  border-radius: 999px;
  padding: 1px 8px;
  white-space: nowrap;
}

/* 路由表里没有对应页面：不可点，不做死链 */
.side-menu__item--disabled,
.side-menu__item--disabled:hover {
  color: #a8b2b0;
  background: transparent;
  cursor: not-allowed;
}

.side-menu__tag {
  font-size: 11px;
  color: var(--mbz-muted);
  background: var(--mbz-bg);
  border: 1px dashed var(--mbz-line);
  border-radius: 999px;
  padding: 1px 8px;
  white-space: nowrap;
}

/* ---------------- 学习时长 ---------------- */
.stats {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: 22px;
  margin: 0 0 26px;
}

.stat-card {
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  padding: 20px 22px 18px;
  box-shadow: var(--mbz-shadow-sm);
}

.stat-card__label {
  font-size: 14px;
  color: var(--mbz-muted);
}

.stat-card__value {
  margin: 8px 0 6px;
  font-size: 32px;
  font-weight: 800;
  color: var(--mbz-ink);
}

.stat-card__value small {
  font-size: 13px;
  font-weight: 600;
  color: var(--mbz-muted);
}

.stat-card__foot {
  font-size: 12.5px;
  color: var(--mbz-muted);
}

.stat-card__bar {
  margin-top: 12px;
  height: 5px;
  border-radius: 999px;
  background: #eceadf;
  overflow: hidden;
}

.stat-card__bar span {
  display: block;
  height: 100%;
  border-radius: 999px;
  background: var(--mbz-brand);
}

/* ---------------- 详情区 ---------------- */
.detail-grid {
  display: grid;
  grid-template-columns: minmax(0, 1.25fr) minmax(0, 1fr);
  gap: 24px;
  align-items: start;
}

.side-stack {
  display: flex;
  flex-direction: column;
  gap: 24px;
}

.panel {
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  padding: 22px 26px 24px;
  box-shadow: var(--mbz-shadow-sm);
}

.panel__head {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  margin-bottom: 16px;
}

.panel__head h2 {
  margin: 0;
  font-size: 20px;
  font-weight: 700;
  color: var(--mbz-ink);
}

.panel__sub,
.panel__link {
  font-size: 12.5px;
  color: var(--mbz-muted);
}

.panel__link:hover {
  color: var(--mbz-brand);
}

.panel__empty {
  margin: 0;
  font-size: 13.5px;
  color: var(--mbz-muted);
}

.info-list {
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.info-row {
  display: flex;
  align-items: baseline;
  gap: 18px;
  padding: 11px 0;
  border-bottom: 1px dashed var(--mbz-line);
}

.info-row:last-child {
  border-bottom: none;
}

.info-row__key {
  width: 116px;
  flex-shrink: 0;
  font-size: 13.5px;
  color: var(--mbz-muted);
}

.info-row__value {
  margin: 0;
  font-size: 14px;
  color: var(--mbz-ink);
  font-weight: 600;
  word-break: break-all;
}

.info-list--compact .info-row {
  padding: 9px 0;
}

.token-box {
  display: flex;
  flex-direction: column;
  gap: 10px;
  padding: 16px 18px;
  border-radius: var(--mbz-radius-md);
  background: var(--mbz-bg);
  border: 1px solid var(--mbz-line);
  margin-bottom: 16px;
}

.token-row {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 12px;
  font-size: 13.5px;
  color: var(--mbz-muted);
}

.token-row strong {
  color: var(--mbz-brand);
}

.token-row code {
  font-size: 12.5px;
  color: var(--mbz-ink);
  word-break: break-all;
}

.verify-pill {
  font-size: 12.5px;
  font-weight: 600;
  padding: 3px 12px;
  border-radius: 999px;
  color: var(--mbz-brand);
  background: var(--mbz-brand-soft);
}

.verify-notice {
  margin: 12px 0 0;
  font-size: 13px;
  color: var(--mbz-brand);
}

.weak-point {
  margin: 14px 0 0;
  padding: 12px 14px;
  border-radius: var(--mbz-radius-sm);
  background: var(--mbz-sand-soft);
  font-size: 13px;
  line-height: 1.6;
  color: #6f5726;
}

.quick-links {
  display: flex;
  flex-direction: column;
  gap: 10px;
}

.quick-link {
  display: flex;
  align-items: center;
  gap: 14px;
  padding: 14px 16px;
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-md);
  transition: all 0.2s ease;
}

.quick-link:hover {
  border-color: var(--mbz-brand);
  background: var(--mbz-brand-soft);
}

.quick-link__icon {
  font-size: 20px;
}

.quick-link__text {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.quick-link__text strong {
  font-size: 14.5px;
  color: var(--mbz-ink);
}

.quick-link__text small {
  font-size: 12.5px;
  color: var(--mbz-muted);
}

.quick-link__arrow {
  font-size: 20px;
  color: var(--mbz-muted);
}

/* ---------------- 状态 ---------------- */
.state-panel {
  margin: 48px auto;
  max-width: 560px;
  text-align: center;
  background: var(--mbz-surface);
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-lg);
  padding: 44px 32px;
  box-shadow: var(--mbz-shadow-sm);
}

.state-panel__icon {
  font-size: 30px;
}

.state-panel h2 {
  margin: 14px 0 8px;
  font-size: 20px;
  color: var(--mbz-ink);
}

.state-panel p {
  margin: 0 0 22px;
  font-size: 14px;
  line-height: 1.7;
  color: var(--mbz-muted);
}

.state-panel__actions {
  display: flex;
  justify-content: center;
  flex-wrap: wrap;
  gap: 12px;
}

/* ---------------- 按钮 ---------------- */
.btn {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  height: 40px;
  padding: 0 22px;
  border-radius: 999px;
  font-size: 14px;
  cursor: pointer;
  border: 1px solid transparent;
  transition: all 0.2s ease;
  white-space: nowrap;
}

.btn--solid {
  background: var(--mbz-brand);
  color: #fff;
}

.btn--solid:hover {
  background: var(--mbz-brand-dark);
}

.btn--ghost {
  background: var(--mbz-surface);
  border-color: var(--mbz-brand);
  color: var(--mbz-brand);
}

.btn--ghost:hover {
  background: var(--mbz-brand-soft);
}

.btn--danger {
  background: #b4573f;
  color: #fff;
}

.btn--danger:hover {
  background: #9c4632;
}

.btn--full {
  width: 100%;
}

@media (max-width: 1100px) {
  .stats {
    grid-template-columns: repeat(2, minmax(0, 1fr));
  }

  .detail-grid {
    grid-template-columns: minmax(0, 1fr);
  }

  /* 窄屏：菜单移到内容上方，改成横向排布 */
  .profile-body {
    grid-template-columns: minmax(0, 1fr);
  }

  .side-menu {
    position: static;
  }

  .side-menu__list {
    flex-direction: row;
    flex-wrap: wrap;
    gap: 8px;
  }

  .side-menu__item {
    width: auto;
    padding: 9px 14px;
  }
}

@media (max-width: 760px) {
  .wrap {
    padding: 24px 20px 56px;
  }

  .stats {
    grid-template-columns: minmax(0, 1fr);
  }

  .profile-card__body {
    padding: 20px;
  }

  .identity {
    flex-direction: column;
    align-items: flex-start;
    gap: 14px;
  }

  .side-menu__list {
    flex-direction: column;
  }

  .side-menu__item {
    width: 100%;
  }
}
</style>
