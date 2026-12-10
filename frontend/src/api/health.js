import http from './http'

/** 健康检查（组长维护，真实调用示例）。 */
export function fetchHealth() {
  return http.get('/health')
}
