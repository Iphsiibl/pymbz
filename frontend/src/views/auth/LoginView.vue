<script setup>
/**
 * 登录页 —— 组长维护。
 *
 * 视觉基准：docs/设计稿/login-mockup.jpg（H3 生成的效果图）。
 * 决策 D-19：学员端**正式登录**——手机号 + 口令，后端用 bcrypt 校验并签发 JWT。
 * 演示账号一键填充用的手机号 / 口令是**虚构演示数据**（后端 `/auth/demo-accounts`
 * 返回的手机号是脱敏的，正式上线前该接口要下线）。
 */
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { fetchDemoAccounts } from '@/api/auth'
import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const route = useRoute()
const auth = useAuthStore()

// 演示学员（与 scripts/seed.py 里的种子数据一致）
const DEMO_MOBILE = '13800000000'
const DEMO_PASSWORD = 'stu123'

const form = ref({ mobile: '', password: '' })
const remember = ref(true)
const loading = ref(false)
const demoAccounts = ref([])

const features = [
  { icon: 'chat', text: '智能答疑 · 随时提问' },
  { icon: 'edit', text: '自主练习 · 自动出题' },
  { icon: 'chart', text: '学情分析 · 掌握度可见' },
]

function useAccount(account) {
  // 演示接口返回的手机号是脱敏的（138****0000），一键填充用演示常量
  form.value.mobile = DEMO_MOBILE
  form.value.password = account?.password || DEMO_PASSWORD
}

async function submit() {
  if (!form.value.mobile || !form.value.password) {
    ElMessage.warning('请先填写手机号和密码')
    return
  }
  loading.value = true
  try {
    await auth.login(form.value.mobile.trim(), form.value.password)
    ElMessage.success('登录成功，欢迎回来')
    const redirect = route.query.redirect
    router.push(typeof redirect === 'string' && redirect ? redirect : '/')
  } catch (error) {
    // 失败提示由 http.js 统一弹出，这里只兜底
  } finally {
    loading.value = false
  }
}

onMounted(async () => {
  try {
    demoAccounts.value = await fetchDemoAccounts()
  } catch (error) {
    demoAccounts.value = []
  }
})
</script>

<template>
  <div class="login">
    <!-- 左侧品牌面板 -->
    <aside class="brand-panel">
      <svg class="brand-panel__wave" viewBox="0 0 900 900" preserveAspectRatio="none" aria-hidden="true">
        <path
          d="M0 760 C 240 710 470 660 900 600 L900 900 L0 900 Z"
          fill="#c9a96a"
          opacity="0.85"
        />
        <path
          d="M0 850 C 300 815 520 780 900 745 L900 900 L0 900 Z"
          fill="#0a4340"
          opacity="0.95"
        />
      </svg>

      <div class="brand-panel__content">
        <p class="brand-panel__logo">码帮智</p>
        <h1>欢迎回到码帮智</h1>
        <p class="brand-panel__sub">AI 教育智能体平台</p>

        <ul class="brand-panel__features">
          <li v-for="item in features" :key="item.text">
            <span class="icon" aria-hidden="true">
              <svg v-if="item.icon === 'chat'" viewBox="0 0 24 24" width="20" height="20">
                <path
                  d="M4 5h16v11H9l-5 4V5Z"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linejoin="round"
                />
              </svg>
              <svg v-else-if="item.icon === 'edit'" viewBox="0 0 24 24" width="20" height="20">
                <path
                  d="m5 19 1-4L16 5l3 3L9 18l-4 1Z"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linejoin="round"
                />
              </svg>
              <svg v-else viewBox="0 0 24 24" width="20" height="20">
                <path
                  d="M4 19V9m5 10V5m5 14v-7m5 7V8"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.6"
                  stroke-linecap="round"
                />
              </svg>
            </span>
            {{ item.text }}
          </li>
        </ul>
      </div>
    </aside>

    <!-- 右侧登录卡片 -->
    <section class="form-panel">
      <div class="login-card">
        <h2>登录</h2>
        <p class="login-card__sub">使用手机号登录，体验完整学习流程</p>

        <label class="field">
          <span class="field__label">手机号</span>
          <el-input
            v-model="form.mobile"
            placeholder="请输入手机号"
            maxlength="11"
            autocomplete="username"
            inputmode="numeric"
            @keyup.enter="submit"
          />
        </label>

        <label class="field">
          <span class="field__label">密码</span>
          <el-input
            v-model="form.password"
            type="password"
            placeholder="请输入密码"
            show-password
            autocomplete="current-password"
            @keyup.enter="submit"
          />
        </label>

        <div class="login-card__row">
          <el-checkbox v-model="remember">记住我</el-checkbox>
          <span class="muted-link">忘记密码？</span>
        </div>

        <el-button
          class="submit"
          type="primary"
          :loading="loading"
          @click="submit"
        >
          登 录
        </el-button>

        <p class="to-register">
          还没有账号？
          <router-link class="to-register__link" to="/register">立即注册</router-link>
        </p>

        <div class="divider"><span>或</span></div>

        <div class="demo-accounts">
          <button
            v-for="account in demoAccounts"
            :key="account.studentId"
            class="demo-chip"
            type="button"
            @click="useAccount(account)"
          >
            {{ (account.displayName || '学员').split(' · ')[0] }}
            <span class="demo-chip__id">{{ account.mobileMasked }}</span>
          </button>
        </div>
        <p class="demo-hint">点击下方演示账号可一键填入演示手机号与口令（仅演示环境）。</p>
      </div>
    </section>
  </div>
</template>

<style scoped>
.login {
  display: grid;
  grid-template-columns: 40% 60%;
  min-height: 100vh;
  background: var(--mbz-bg);
}

/* ---------------- 左侧品牌面板 ---------------- */
.brand-panel {
  position: relative;
  overflow: hidden;
  padding: 56px 56px 64px;
  color: #fff;
  background: linear-gradient(160deg, #0e5a54 0%, #0c4a46 45%, #14373a 100%);
  display: flex;
  align-items: center;
}

.brand-panel__wave {
  position: absolute;
  inset: 0;
  width: 100%;
  height: 100%;
  pointer-events: none;
}

.brand-panel__content {
  position: relative;
  z-index: 1;
  max-width: 420px;
}

.brand-panel__logo {
  margin: 0 0 56px;
  font-size: 30px;
  font-weight: 700;
  letter-spacing: 3px;
}

.brand-panel h1 {
  margin: 0 0 14px;
  font-size: 42px;
  line-height: 1.25;
  font-weight: 700;
}

.brand-panel__sub {
  margin: 0 0 46px;
  font-size: 17px;
  color: rgba(255, 255, 255, 0.78);
}

.brand-panel__features {
  list-style: none;
  margin: 0;
  padding: 0;
  display: grid;
  gap: 22px;
}

.brand-panel__features li {
  display: flex;
  align-items: center;
  gap: 14px;
  font-size: 16px;
  color: rgba(255, 255, 255, 0.92);
}

.icon {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  width: 38px;
  height: 38px;
  border-radius: 12px;
  background: rgba(255, 255, 255, 0.12);
}

/* ---------------- 右侧登录卡片 ---------------- */
.form-panel {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 48px 32px;
}

.login-card {
  width: 100%;
  max-width: 440px;
  background: var(--mbz-surface);
  border-radius: var(--mbz-radius-lg);
  box-shadow: var(--mbz-shadow-md);
  padding: 48px 44px 40px;
}

.login-card h2 {
  margin: 0 0 10px;
  font-size: 34px;
  font-weight: 700;
  color: var(--mbz-ink);
}

.login-card__sub {
  margin: 0 0 30px;
  color: var(--mbz-muted);
  font-size: 14px;
}

.field {
  display: block;
  margin-bottom: 22px;
}

.field__label {
  display: block;
  margin-bottom: 8px;
  font-size: 14px;
  color: var(--mbz-ink);
}

.field :deep(.el-input__wrapper) {
  border-radius: var(--mbz-radius-sm);
  box-shadow: 0 0 0 1px var(--mbz-line) inset;
  background: var(--mbz-bg);
}

.field :deep(.el-input__wrapper.is-focus) {
  box-shadow: 0 0 0 1px var(--mbz-brand) inset;
}

.login-card__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin: 6px 0 26px;
}

.muted-link {
  color: var(--mbz-muted);
  font-size: 14px;
  cursor: pointer;
}

.muted-link:hover {
  color: var(--mbz-brand);
}

.submit {
  width: 100%;
  height: 46px;
  border-radius: 999px;
  font-size: 16px;
  letter-spacing: 4px;
}

.to-register {
  margin: 16px 0 0;
  text-align: center;
  font-size: 14px;
  color: var(--mbz-muted);
}

.to-register__link {
  color: var(--mbz-brand);
  text-decoration: none;
}

.to-register__link:hover {
  text-decoration: underline;
}

.divider {
  display: flex;
  align-items: center;
  gap: 16px;
  margin: 28px 0 20px;
  color: var(--mbz-muted);
  font-size: 13px;
}

.divider::before,
.divider::after {
  content: '';
  flex: 1;
  height: 1px;
  background: var(--mbz-line);
}

.demo-accounts {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}

.demo-chip {
  display: inline-flex;
  align-items: center;
  gap: 8px;
  height: 38px;
  padding: 0 16px;
  border-radius: var(--mbz-radius-sm);
  border: 1px solid var(--mbz-line);
  background: var(--mbz-bg);
  color: var(--mbz-ink);
  font-size: 14px;
  cursor: pointer;
  transition: all 0.2s ease;
}

.demo-chip:hover {
  border-color: var(--mbz-brand);
  color: var(--mbz-brand);
  background: var(--mbz-brand-soft);
}

.demo-chip__id {
  color: var(--mbz-muted);
  font-size: 12px;
}

.demo-hint {
  margin: 14px 0 0;
  font-size: 12px;
  color: var(--mbz-muted);
}

@media (max-width: 900px) {
  .login {
    grid-template-columns: minmax(0, 1fr);
  }

  .brand-panel {
    padding: 40px 28px;
  }

  .brand-panel__logo {
    margin-bottom: 28px;
  }

  .brand-panel h1 {
    font-size: 30px;
  }

  .brand-panel__sub {
    margin-bottom: 26px;
  }

  .login-card {
    padding: 36px 24px 30px;
  }
}
</style>
