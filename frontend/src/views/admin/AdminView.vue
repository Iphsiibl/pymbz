<script setup>
import { computed, ref, onMounted, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import BrandMark from '@/components/BrandMark.vue'
import Icon from '@/components/Icon.vue'
import { profile, roles, login, restore, modules, logout } from './admin'
import Overview from './Overview.vue'
import Records from './Records.vue'
import './console.css'
const route = useRoute(),
  router = useRouter()
const username = ref(''),
  password = ref(''),
  error = ref(''),
  busy = ref(false),
  ready = ref(false)
const area = computed(() => route.params.section || '')
const allowed = computed(() => profile.value?.modules.includes(area.value))
const title = computed(() => modules[area.value]?.[0] || '工作台')
const target = ref('')
onMounted(async () => {
  try {
    await restore()
  } catch (e) {
    error.value = e.message
  } finally {
    ready.value = true
  }
})
watch(
  [ready, profile, area],
  () => {
    if (!ready.value || route.name !== 'admin') return
    if (!profile.value && area.value !== 'login') {
      target.value = area.value
      router.replace('/admin/login')
    } else if (profile.value && area.value === 'login') {
      const next = profile.value.modules.includes(target.value)
        ? '/admin/' + target.value
        : '/admin'
      target.value = ''
      router.replace(next)
    }
  },
  { flush: 'post' },
)
async function submit() {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await login(username.value.trim(), password.value)
  } catch (e) {
    error.value = e.message
  } finally {
    busy.value = false
    password.value = ''
  }
}
function signOut() {
  target.value = ''
  username.value = ''
  error.value = ''
  router.replace('/admin/login')
  logout()
}
</script>
<template>
  <div class="console">
    <div v-if="!ready" class="center" role="status">正在核验管理身份…</div>
    <div v-else-if="!profile" class="gate">
      <form class="panel stack" @submit.prevent="submit">
        <BrandMark />
        <div>
          <h1>管理端登录</h1>
          <p class="muted">请使用独立的工作人员账号</p>
        </div>
        <label
          >管理账号<input
            class="field"
            required
            maxlength="64"
            autocomplete="username"
            v-model="username"
            placeholder="请输入账号"
        /></label>
        <label
          >密码<input
            class="field"
            required
            autocomplete="current-password"
            type="password"
            v-model="password"
            placeholder="请输入密码"
        /></label>
        <div v-if="error" class="notice" role="alert">{{ error }}</div>
        <button class="action" :disabled="busy">
          {{ busy ? '验证中…' : '进入工作台' }}<Icon name="arrow" />
        </button>
        <RouterLink class="text-link" to="/">返回学员端</RouterLink>
      </form>
    </div>
    <div v-else class="workspace">
      <aside class="rail">
        <RouterLink to="/admin"><BrandMark /></RouterLink>
        <nav aria-label="管理菜单">
          <RouterLink to="/admin" :class="{ selected: !area }"
            ><Icon name="chart" />工作台</RouterLink
          >
          <RouterLink
            v-for="name in profile.modules"
            :key="name"
            :to="'/admin/' + name"
            :class="{ selected: area === name }"
          >
            <Icon :name="modules[name][1]" />{{ modules[name][0] }}
          </RouterLink>
        </nav>
        <RouterLink class="back" to="/"><Icon name="back" />学员端</RouterLink>
      </aside>
      <main>
        <header class="line spread">
          <span class="trail">运营管理 <Icon name="next" :size="14" /> {{ title }}</span>
          <div class="line">
            <span class="avatar">{{ profile.username[0].toUpperCase() }}</span>
            <strong>{{ profile.username }}</strong><small>{{ roles[profile.role] }}</small>
            <button class="text-link" @click="signOut">退出登录</button>
          </div>
        </header>
        <div class="work-body">
          <Overview v-if="!area" />
          <Records v-else-if="allowed" :key="area" :area="area" />
          <section v-else class="panel stack">
            <h1>无访问权限</h1>
            <RouterLink to="/admin">返回工作台</RouterLink>
          </section>
        </div>
      </main>
    </div>
  </div>
</template>
