import test from 'node:test'
import assert from 'node:assert/strict'
import { readRecordQuery } from '../src/utils/recordQuery.js'

test('管理端筛选以当前路由为准，清空条件与后退不会继承旧状态', () => {
  const fields = { status: { new: '待跟进' }, vip: { true: true, false: true } }
  const query = { status: 'new', page: '2', vip: 'false' }
  const filter = { status: 'new', page: 2, vip: 'false' }
  assert.deepEqual(readRecordQuery(fields, query), filter)
  assert.deepEqual(readRecordQuery(fields, {}), { page: 1 })
  assert.deepEqual(readRecordQuery(fields, query), filter)
})

test('忽略跨模块、越权、重复和非法参数', () => {
  const query = {
    q: ' Java ',
    status: 'active',
    source: 'teaching',
    end: ['2026-01-01'],
    page: '-1',
  }
  assert.deepEqual(readRecordQuery({ status: { new: true }, source: false, end: true }, query), {
    q: 'Java',
    page: 1,
  })
})
