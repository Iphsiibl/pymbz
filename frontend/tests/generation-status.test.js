import assert from 'node:assert/strict'
import { test } from 'node:test'
import {
  activeGenerations,
  clearActiveGeneration,
  clearGenerationTask,
  generationStorageKey,
  loadGenerationTask,
  saveGenerationTask,
  setActiveGeneration,
} from '../src/utils/generationStatus.js'

function withStorage(run) {
  const store = new Map()
  const previous = globalThis.localStorage
  globalThis.localStorage = {
    getItem: (key) => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key),
  }
  try {
    run(store)
  } finally {
    if (previous === undefined) delete globalThis.localStorage
    else globalThis.localStorage = previous
  }
}

test('生成任务 localStorage 存取与按 practiceId 清理', () => {
  withStorage(() => {
    const task = { practiceId: 'pr_1', courseTitle: '课程', startedAt: 123 }
    assert.equal(generationStorageKey('s1', 'practice'), 'mbz:generation:s1:practice')
    saveGenerationTask('s1', 'practice', task)
    assert.deepEqual(loadGenerationTask('s1', 'practice'), task)
    assert.equal(loadGenerationTask('s2', 'practice'), null)

    // 清理其他 practiceId 不影响当前任务
    clearGenerationTask('s1', 'practice', 'pr_other')
    assert.deepEqual(loadGenerationTask('s1', 'practice'), task)
    clearGenerationTask('s1', 'practice', 'pr_1')
    assert.equal(loadGenerationTask('s1', 'practice'), null)
  })
})

test('损坏的本地任务数据按无任务处理，缺字段不落库', () => {
  withStorage((store) => {
    store.set(generationStorageKey('s1', 'chapter_exam'), '{broken')
    assert.equal(loadGenerationTask('s1', 'chapter_exam'), null)
    saveGenerationTask('s1', 'chapter_exam', {})
    assert.equal(loadGenerationTask('s1', 'chapter_exam'), null)
  })
})

test('activeGenerations 按类型保存当前任务并按 practiceId 清理', () => {
  setActiveGeneration('practice', { practiceId: 'pr_a' })
  setActiveGeneration('chapter_exam', { practiceId: 'pr_b' })
  assert.equal(activeGenerations.practice.practiceId, 'pr_a')
  assert.equal(activeGenerations.chapter_exam.practiceId, 'pr_b')

  clearActiveGeneration('practice', 'pr_other')
  assert.equal(activeGenerations.practice.practiceId, 'pr_a')
  clearActiveGeneration('practice', 'pr_a')
  assert.equal(activeGenerations.practice, null)
  assert.equal(activeGenerations.chapter_exam.practiceId, 'pr_b')

  clearActiveGeneration('chapter_exam')
  assert.equal(activeGenerations.chapter_exam, null)
})
