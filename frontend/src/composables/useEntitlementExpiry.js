import { watch, onScopeDispose } from 'vue'

// 按服务端时间计算剩余时长，长周期分段设定定时器，避免浏览器 32 位上限。
export function useEntitlementExpiry(source, refresh) {
  watch(source, (vip, _, onCleanup) => {
    if (!vip?.active || !vip.expiresAt) return
    const remaining = Date.parse(vip.expiresAt) - Date.parse(vip.serverTime)
    if (!Number.isFinite(remaining)) return
    const end = Date.now() + remaining
    let timer
    function check() {
      const delay = end - Date.now()
      if (delay <= 0) refresh()
      else timer = setTimeout(check, Math.min(delay, 86400000))
    }
    check()
    onCleanup(() => clearTimeout(timer))
  }, { immediate: true })
  if (typeof window === 'undefined') return
  const changed = event => {
    if (event.key === 'mbz:access-changed') refresh()
  }
  window.addEventListener('storage', changed)
  onScopeDispose(() => window.removeEventListener('storage', changed))
}

export function notifyAccessChanged() {
  try {
    localStorage.setItem('mbz:access-changed', String(Date.now()))
  } catch {
    // 禁用存储时仍由服务器在每次学习和出题时复核权限。
  }
}
