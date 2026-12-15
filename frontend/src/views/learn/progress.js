// 服务端使用 +08:00，本地使用 UTC。按同一时间轴比较，不能直接比较字符串。
export function preferServerProgress(server, local) {
  const remoteTime = Date.parse(server?.lastWatchedAt)
  const localTime = Date.parse(local?.lastAt)
  return server?.positionSeconds != null && (!Number.isFinite(localTime) || remoteTime >= localTime)
}

export function resumePosition(server, local) {
  return preferServerProgress(server, local) ? server.positionSeconds : local?.pos
}

// 同一课时串行上报，避免旧请求晚到把进度倒退。失败不阻塞下一次上报。
export function createProgressReporter(send, session) {
  const pending = new Map()
  return (id, payload) => {
    const token = session()
    const previous = pending.get(id) || Promise.resolve()
    const next = previous.catch(() => {}).then(() => {
      if (token && token === session()) return send(id, payload)
    }).finally(() => {
      if (pending.get(id) === next) pending.delete(id)
    })
    pending.set(id, next)
    return next
  }
}
