import test from 'node:test'
import assert from 'node:assert/strict'
import { useSalesConversation } from '../src/utils/useSalesConversation.js'

function fixture() {
  let id = 0
  const chats = []
  const leads = []
  const enqueue = (queue) => (payload) =>
    new Promise((resolve, reject) => queue.push({ payload, resolve, reject }))
  const state = useSalesConversation({
    newId: () => String(++id),
    sendSalesChat: enqueue(chats),
    submitSalesLead: enqueue(leads),
    scrollToBottom: () => {},
  })
  return { state, chats, leads }
}

for (const fails of [false, true]) {
  const result = fails ? '失败' : '成功'
  test('重开后旧咨询' + result + '也不能改动新会话或提前解除发送锁', async () => {
    const { state, chats } = fixture()
    const old = state.send('旧问题')
    state.restart()
    const current = state.send('新问题')
    assert.equal(chats[1].payload.conversationId, '2')
    if (fails) chats[0].reject(Error('offline'))
    else chats[0].resolve({ reply: '旧回复', conversationId: '1', needLead: true })
    await old
    assert.equal(state.messages.value.length, 2)
    assert.equal(state.loading.value, true)
    assert.equal(state.needLead.value, false)
    chats[1].resolve({ reply: '新回复' })
    await current
    assert.equal(state.messages.value.at(-1).content, '新回复')
    const next = state.send('追问')
    assert.equal(chats[2].payload.conversationId, '2')
    chats[2].resolve({ reply: '新回复 2' })
    await next
  })
  test('重开后旧留资' + result + '不会清空新表单或干扰保存', async () => {
    const { state, leads } = fixture()
    state.leadForm.value.wechat = 'old'
    const old = state.submitLead()
    state.restart()
    state.leadForm.value.wechat = 'current'
    const current = state.submitLead()
    await state.submitLead()
    assert.equal(leads.length, 2)
    if (fails) leads[0].reject(Error('offline'))
    else leads[0].resolve()
    await old
    assert.equal(state.leadForm.value.wechat, 'current')
    assert.equal(state.leadError.value, '')
    assert.equal(state.submitting.value, true)
    assert.equal(state.submitted.value, false)
    leads[1].resolve()
    await current
    assert.equal(state.submitted.value, true)
  })
}
