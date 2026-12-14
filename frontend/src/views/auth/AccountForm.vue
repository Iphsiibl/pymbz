<script setup>
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import { fetchDemoAccounts } from '@/api/auth'

const showPassword = ref(false)
const props = defineProps({ registering: Boolean })
const router = useRouter(),
  route = useRoute()
const auth = useAuthStore()
const mobile = ref(''),
  password = ref(''),
  confirmation = ref('')
const error = ref(''),
  busy = ref(false)
function destination() {
  const path = route.query.redirect
  if (typeof path === 'string' && /^\/(?![\/\\])/.test(path)) {
    const target = router.resolve(path)
    if (target.name && target.meta.layout !== 'auth') return target.fullPath
  }
  return '/my-courses'
}
async function submit(demo = false) {
  if (busy.value) return
  error.value = ''
  if (!demo) {
    if (!/^1[3-9]\d{9}$/.test(mobile.value)) return (error.value = '请输入有效的 11 位手机号')
    if (password.value.length < 6 || password.value.length > 64)
      return (error.value = '密码长度应为 6 到 64 位')
    if (props.registering && confirmation.value !== password.value)
      return (error.value = '两次输入的密码不一致')
  }
  busy.value = true
  try {
    if (demo) {
      const account = (await fetchDemoAccounts()).find((a) => a.studentId === 'stu_1001')
      if (!account?.password) return (error.value = '演示账号暂不可用')
      await auth.login('13800000000', account.password)
    } else if (props.registering) await auth.register(mobile.value, password.value)
    else await auth.login(mobile.value, password.value)
    await router.replace(destination())
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <form @submit.prevent="submit()" class="stack" novalidate>
    <div>
      <h1>{{ registering ? '创建账号' : '欢迎回来' }}</h1>
      <p class="muted">
        {{
          registering
            ? '注册后将自动登录，当前不验证手机号归属。'
            : '登录码帮智，继续你的编程学习。'
        }}
      </p>
    </div>
    <label
      >手机号<input
        v-model.trim="mobile"
        type="tel"
        inputmode="numeric"
        autocomplete="username"
        maxlength="11"
        class="field"
        placeholder="请输入手机号"
    /></label>
    <label
      >密码<input
        v-model="password"
        :type="showPassword ? 'text' : 'password'"
        :autocomplete="registering ? 'new-password' : 'current-password'"
        class="field"
        placeholder="请输入 6 至 64 位密码"
        maxlength="64"
    /></label>
    <label v-if="registering"
      >确认密码<input
        v-model="confirmation"
        :type="showPassword ? 'text' : 'password'"
        autocomplete="new-password"
        class="field"
        placeholder="请再次输入密码"
        maxlength="64"
    /></label>
    <label class="reveal"><input v-model="showPassword" type="checkbox" />显示密码</label>
    <div v-if="error" role="alert">{{ error }}</div>
    <button class="action" :disabled="busy">
      {{ busy ? '请稍候…' : registering ? '注册并登录' : '登录' }}
    </button>
    <button
      v-if="!registering"
      type="button"
      class="action secondary"
      :disabled="busy"
      @click="submit(true)"
    >
      使用演示账号体验
    </button>
    <div class="switch muted">
      {{ registering ? '已有账号？' : '还没有账号？'
      }}<RouterLink
        class="accent"
        :to="{ path: registering ? '/login' : '/register', query: route.query }"
        >{{ registering ? '立即登录' : '免费注册' }}</RouterLink
      >
    </div>
    <RouterLink v-if="!registering" class="switch text-link" to="/admin/login">
      工作人员登录
    </RouterLink>
  </form>
</template>
<style scoped>
form {
  padding: clamp(24px, 5vw, 64px);
  gap: 18px;
}
h1 {
  margin: 0;
  font-size: 30px;
}
p {
  margin: 4px 0 8px;
  font-size: 14px;
}
label {
  font-size: 14px;
  font-weight: 600;
}
input {
  margin-top: 6px;
  font-weight: 400;
}
.reveal {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  color: var(--mbz-muted);
  font-weight: 400;
  margin-top: -6px;
}
.reveal input {
  margin: 0;
  accent-color: var(--mbz-action);
  width: 16px;
  height: 16px;
}
[role='alert'] {
  color: #b12b10;
  font-size: 14px;
  overflow-wrap: anywhere;
}
.switch {
  text-align: center;
  font-size: 14px;
}
.action {
  min-height: 46px;
  font-size: 16px;
}
</style>
