import { computed, onScopeDispose, ref, watch } from 'vue'
import { defineStore } from 'pinia'
import http from '@/api/http'
import { useAuthStore } from './auth'
import { useEntitlementExpiry } from '@/composables/useEntitlementExpiry'

export const useAvatarStore = defineStore('avatar', () => {
  const auth = useAuthStore()
  const updatedAt = ref(null)
  const vip = ref(null)
  const saving = ref(false)
  const avatar = computed(() => auth.user?.avatar)
  const isVip = computed(() => vip.value?.active === true)
  let requestId = 0
  let revision = 0

  async function refresh() {
    const id = ++requestId
    const version = revision
    if (!auth.isLoggedIn) return
    try {
      const data = await http.get('/me/avatar')
      if (id !== requestId || data.studentId !== auth.studentId) return
      vip.value = data.vip
      if (version === revision) {
        updatedAt.value = data.updatedAt
        auth.syncAvatar(data.avatar)
      }
    } catch {
      if (id === requestId) vip.value = null
    }
  }

  // 订阅页的成功响应可以立即更新角标，旧请求不得覆盖新权益。
  function syncMembership({ current, serverTime }) {
    requestId++
    vip.value = current?.active
      ? { active: true, serverTime, expiresAt: current.autoRenew ? null : current.periodEnd }
      : null
  }

  async function save(selection) {
    if (saving.value || !auth.isLoggedIn) return false
    const token = auth.token
    if (token !== localStorage.getItem('mbz_token')) {
      window.location.reload()
      return false
    }
    saving.value = true
    try {
      const data = await http.put('/me/avatar', { avatar: selection })
      if (token !== auth.token || data.studentId !== auth.studentId) return false
      revision++
      updatedAt.value = data.updatedAt
      try {
        auth.syncAvatar(data.avatar)
        localStorage.setItem('mbz:avatar-changed', String(Date.now()))
      } catch { /* 禁用浏览器存储时仍可从服务端恢复 */ }
      return true
    } finally {
      if (token === auth.token) saving.value = false
    }
  }

  watch(() => auth.token, () => {
    updatedAt.value = null
    vip.value = null
    saving.value = false
    refresh()
  }, { immediate: true, flush: 'sync' })

  useEntitlementExpiry(vip, () => {
    // 到期即移除标识，即使此时离线也不能沿用登录时的 vipLevel。
    vip.value = null
    refresh()
  })
  const onVisible = () => {
    if (document.visibilityState === 'visible') refresh()
  }
  const onStorage = event => {
    if (event.key === 'mbz:avatar-changed') refresh()
  }
  document.addEventListener('visibilitychange', onVisible)
  window.addEventListener('storage', onStorage)
  onScopeDispose(() => {
    document.removeEventListener('visibilitychange', onVisible)
    window.removeEventListener('storage', onStorage)
  })
  return { avatar, isVip, updatedAt, saving, save, refresh, syncMembership }
})
