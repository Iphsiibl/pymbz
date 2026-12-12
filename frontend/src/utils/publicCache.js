// 只用于公开目录。同一请求共享结果，失败后允许立即重试，限制搜索缓存数量。
export function createPublicCache(ttl = 60000, capacity = 24) {
  const entries = new Map()
  return (key, load) => {
    const cached = entries.get(key)
    if (cached && cached.until > Date.now()) return cached.promise
    const promise = Promise.resolve()
      .then(load)
      .catch((error) => {
        if (entries.get(key)?.promise === promise) entries.delete(key)
        throw error
      })
    if (entries.size >= capacity && !cached) entries.delete(entries.keys().next().value)
    entries.set(key, { promise, until: Date.now() + ttl })
    return promise
  }
}
