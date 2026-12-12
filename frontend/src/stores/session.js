import { defineStore } from 'pinia'
import { computed } from 'vue'

import { useAuthStore } from '@/stores/auth'

/**
 * 会话与身份（组长维护骨架，各组员可读）。
 *
 * 决策 D-19：学员端有正式登录了，studentId **取登录态**（令牌里的学员 id）；
 * 没登录时留空——受保护接口由后端鉴权，前端不自己编一个 id。
 * conversationId 由前端生成：客服按「打开一次窗口」，助教按「每次打开」
 * （需求书 FR-006 :383、FR-009 :402）。
 */
export const useSessionStore = defineStore('session', () => {
  const auth = useAuthStore()
  const studentId = computed(() => auth.studentId || null)

  function newConversationId(prefix = 'conv') {
    const rand = Math.random().toString(36).slice(2, 8)
    return `${prefix}_${Date.now()}_${rand}`
  }

  return { studentId, newConversationId }
})
