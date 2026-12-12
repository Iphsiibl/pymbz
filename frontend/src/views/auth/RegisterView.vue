<script setup>
/**
 * 注册页 —— 组长维护。
 *
 * 决策 D-21：学员**自助注册**——手机号 + 口令（6~64 位），后端 bcrypt 落库并
 * 直接签发 JWT（注册即登录）。样式与登录页（LoginView.vue）保持一致。
 *
 * 校验口径：
 * - 手机号：11 位中国大陆手机号（与后端 shared/common/util/string_util 同一正则）；
 * - 口令：6~64 位；「确认密码」只在前端本地比对，接口不收；
 * - 手机号已注册：后端 409 / 70008，提示由 http.js 统一弹出。
 *
 * 说明：当前没有短信验证码服务，注册**不验证手机号归属**（决策 D-21）；
 * 公开部署前是否需要验证码由需求方决定。
 */
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'

import { useAuthStore } from '@/stores/auth'

const router = useRouter()
const auth = useAuthStore()

const form = ref({ mobile: '', password: '', confirmPassword: '' })
const loading = ref(false)

// 与后端 shared/common/util/string_util.CN_MOBILE_PATTERN 同一正则
const MOBILE_RE = /^1[3-9]\d{9}$/

const features = [
  { icon: 'chat', text: '智能答疑 · 随时提问' },
  { icon: 'edit', text: '自主练习 · 自动出题' },
  { icon: 'chart', text: '学情分析 · 掌握度可见' },
]

async function submit() {
  const mobile = form.value.mobile.trim()
  if (!mobile || !form.value.password || !form.value.confirmPassword) {
    ElMessage.warning('请先填写手机号和密码')
    return
  }
  if (!MOBILE_RE.test(mobile)) {
    ElMessage.warning('请输入正确的 11 位手机号')
    return
  }
  if (form.value.password.length < 6 || form.value.password.length > 64) {
    ElMessage.warning('密码长度须为 6~64 位')
    return
  }
  if (form.value.password !== form.value.confirmPassword) {
    ElMessage.warning('两次输入的密码不一致')
    return
  }
  loading.value = true
  try {
    await auth.register(mobile, form.value.password)
    ElMessage.success('注册成功，欢迎加入码帮智')
    router.push('/')
  } catch (error) {
    // 失败提示由 http.js 统一弹出（含「该手机号已注册」），这里只兜底
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="register">
    <!-- 左侧品牌面板（与登录页同款） -->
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
        <h1>加入码帮智</h1>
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

    <!-- 右侧注册卡片（与登录页同款样式） -->
    <section class="form-panel">
      <div class="register-card">
        <h2>注册</h2>
        <p class="register-card__sub">使用手机号创建账号，注册后即可登录学习</p>

        <label class="field">
          <span class="field__label">手机号</span>
          <el-input
            v-model="form.mobile"
            placeholder="请输入 11 位手机号"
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
            placeholder="设置密码（至少 6 位）"
            show-password
            autocomplete="new-password"
            @keyup.enter="submit"
          />
        </label>

        <label class="field">
          <span class="field__label">确认密码</span>
          <el-input
            v-model="form.confirmPassword"
            type="password"
            placeholder="请再次输入密码"
            show-password
            autocomplete="new-password"
            @keyup.enter="submit"
          />
        </label>

        <el-button
          class="submit"
          type="primary"
          :loading="loading"
          @click="submit"
        >
          注 册
        </el-button>

        <p class="register-card__hint">
          注册即表示同意将本手机号用于登录本平台；当前暂未接入短信验证码。
        </p>

        <div class="divider"><span>已有账号？</span></div>

        <div class="to-login">
          <router-link class="to-login__link" to="/login">去登录</router-link>
        </div>
      </div>
    </section>
  </div>
</template>

<style scoped>
.register {
  display: grid;
  grid-template-columns: 40% 60%;
  min-height: 100vh;
  background: var(--mbz-bg);
}

/* ---------------- 左侧品牌面板（与登录页一致） ---------------- */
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

/* ---------------- 右侧注册卡片 ---------------- */
.form-panel {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 48px 32px;
}

.register-card {
  width: 100%;
  max-width: 440px;
  background: var(--mbz-surface);
  border-radius: var(--mbz-radius-lg);
  box-shadow: var(--mbz-shadow-md);
  padding: 48px 44px 36px;
}

.register-card h2 {
  margin: 0 0 10px;
  font-size: 34px;
  font-weight: 700;
  color: var(--mbz-ink);
}

.register-card__sub {
  margin: 0 0 30px;
  color: var(--mbz-muted);
  font-size: 14px;
}

.field {
  display: block;
  margin-bottom: 20px;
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

.submit {
  width: 100%;
  height: 46px;
  margin-top: 6px;
  border-radius: 999px;
  font-size: 16px;
  letter-spacing: 4px;
}

.register-card__hint {
  margin: 14px 0 0;
  font-size: 12px;
  color: var(--mbz-muted);
}

.divider {
  display: flex;
  align-items: center;
  gap: 16px;
  margin: 26px 0 18px;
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

.to-login {
  text-align: center;
}

.to-login__link {
  color: var(--mbz-brand);
  font-size: 14px;
  text-decoration: none;
}

.to-login__link:hover {
  text-decoration: underline;
}

@media (max-width: 900px) {
  .register {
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

  .register-card {
    padding: 36px 24px 28px;
  }
}
</style>
