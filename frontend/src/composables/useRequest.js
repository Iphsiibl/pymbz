import { ref, watch } from 'vue'

// 快速换页、改筛选或离开页面时，旧请求不能覆盖当前结果。
export function useRequest(source, request) {
  const data = ref(null),
    loading = ref(true),
    error = ref(null),
    attempt = ref(0)
  watch(
    [source, attempt],
    async ([params], _, onCleanup) => {
      let active = true
      onCleanup(() => (active = false))
      loading.value = true
      data.value = null
      error.value = null
      try {
        const result = await request(params)
        if (active) data.value = result
      } catch (e) {
        if (active) error.value = e
      } finally {
        if (active) loading.value = false
      }
    },
    { immediate: true },
  )
  return { data, loading, error, retry: () => attempt.value++ }
}
