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

function streamFixture(typeIntervalMs = 1) {
  let id = 0
  let handlers = null
  let release = null
  const gate = new Promise((resolve) => {
    release = resolve
  })
  const state = useSalesConversation({
    newId: () => String(++id),
    sendSalesChat: () => {
      throw new Error('流式路径不应走一次性接口')
    },
    streamSalesChat: async (_payload, h) => {
      handlers = h
      await gate
    },
    submitSalesLead: async () => {},
    scrollToBottom: () => {},
    typeIntervalMs,
  })
  return { state, handlers: () => handlers, release: () => release() }
}
const tick = (ms = 0) => new Promise((resolve) => setTimeout(resolve, ms))
async function waitUntil(predicate, timeoutMs = 1000) {
  const deadline = Date.now() + timeoutMs
  while (!predicate()) {
    if (Date.now() > deadline) throw new Error('等待状态超时')
    await tick(5)
  }
}

test('流式 delta 先入队再匀速显示，排空后才更新课程与留资', async () => {
  const { state, handlers, release } = streamFixture()
  const sending = state.send('算法')
  await tick()
  const h = handlers()

  h.onDelta('人工')
  h.onDelta('智能方向')
  const bubble = state.messages.value.at(-1)
  assert.equal(bubble.content, '', 'delta 不应立刻整段塞进气泡')
  h.onDone({
    reply: '人工智能方向',
    courses: [{ courseId: 'c1' }],
    needLead: true,
    intent: { level1: '人工智能' },
  })
  release()
  await sending
  assert.equal(state.loading.value, true, '文本还没打完不能解除发送锁')
  assert.equal(state.needLead.value, false, '留资入口等打完再弹')

  await waitUntil(() => !state.loading.value)
  assert.equal(bubble.content, '人工智能方向')
  assert.equal(bubble.courses.length, 1)
  assert.equal(state.needLead.value, true)
  assert.equal(state.loading.value, false)
})

test('replace 后重新显示合规话术，重开会话不再写旧气泡', async () => {
  const { state, handlers, release } = streamFixture()
  const sending = state.send('学费')
  await tick()
  const h = handlers()
  h.onDelta('学费12800元')
  h.onReplace('费用请咨询老师')
  h.onDone({ reply: '费用请咨询老师', courses: [], needLead: false })
  release()
  await sending

  state.restart()
  await tick(20)
  assert.equal(state.messages.value.length, 1, '旧流不能往新会话写字')
  assert.equal(state.loading.value, false)
})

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
