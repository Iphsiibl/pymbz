import { defineStore } from 'pinia'
import { ref } from 'vue'

/**
 * 会话与身份（组长维护骨架，各组员可读）。
 *
 * v1.0 学员端不做登录（决策 P-04），studentId 直接用固定值或从 URL 取。
 * conversationId 由前端生成：客服按「打开一次窗口」，助教按「每次打开」
 * （需求书 FR-006 :383、FR-009 :402）。
 */
export const useSessionStore = defineStore('session', () => {
  const studentId = ref('stu_1001')

  function newConversationId(prefix = 'conv') {
    const rand = Math.random().toString(36).slice(2, 8)
    return `${prefix}_${Date.now()}_${rand}`
  }

  return { studentId, newConversationId }
})
