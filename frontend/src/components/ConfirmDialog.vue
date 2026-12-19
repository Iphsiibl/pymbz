<script setup>
/**
 * 统一确认弹窗（提交确认 / 再次练习确认等）。
 *
 * 使用 Teleport 挂到 body，避免被页面容器裁剪；支持 Esc 关闭、点击遮罩关闭、
 * 焦点循环与打开时锁定页面滚动。
 */
import { nextTick, onBeforeUnmount, ref, watch } from 'vue'

const props = defineProps({
  modelValue: { type: Boolean, default: false },
  title: { type: String, default: '确认操作' },
  eyebrow: { type: String, default: '' },
  confirmText: { type: String, default: '确认' },
  cancelText: { type: String, default: '取消' },
  /** warning：橙色警示图标；brand：品牌色刷新图标 */
  tone: { type: String, default: 'warning' },
  loading: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue', 'confirm', 'cancel'])

const cardRef = ref(null)
const cancelRef = ref(null)
const confirmRef = ref(null)
const titleId = `mbz-confirm-title-${Math.random().toString(36).slice(2)}`

let previousFocus = null
let previousOverflow = ''

function lockBody(locked) {
  if (typeof document === 'undefined') return
  if (locked) {
    previousOverflow = document.body.style.overflow
    document.body.style.overflow = 'hidden'
    return
  }
  document.body.style.overflow = previousOverflow
}

function restoreFocus() {
  if (previousFocus && typeof previousFocus.focus === 'function') {
    previousFocus.focus()
  }
  previousFocus = null
}

watch(
  () => props.modelValue,
  async (open) => {
    if (open) {
      previousFocus = typeof document !== 'undefined' ? document.activeElement : null
      lockBody(true)
      await nextTick()
      cancelRef.value?.focus()
      return
    }
    lockBody(false)
    restoreFocus()
  },
)

watch(
  () => props.loading,
  async (loading) => {
    if (loading && props.modelValue) {
      await nextTick()
      confirmRef.value?.focus()
    }
  },
)

onBeforeUnmount(() => {
  try {
    lockBody(false)
    restoreFocus()
  } catch {
    // 组件销毁时页面可能已卸载，忽略恢复失败
  }
})

function cancel() {
  if (props.loading) return
  emit('update:modelValue', false)
  emit('cancel')
}

function confirm() {
  if (props.loading) return
  emit('confirm')
}

function onKeydown(event) {
  if (event.key === 'Escape') {
    event.stopPropagation()
    cancel()
    return
  }
  if (event.key !== 'Tab') return
  const focusables = Array.from(
    cardRef.value?.querySelectorAll(
      'button:not([disabled]), [href], input:not([disabled]), textarea:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])',
    ) || [],
  ).filter((element) => element.offsetParent !== null)
  if (!focusables.length) return
  const first = focusables[0]
  const last = focusables[focusables.length - 1]
  if (event.shiftKey && document.activeElement === first) {
    event.preventDefault()
    last.focus()
  } else if (!event.shiftKey && document.activeElement === last) {
    event.preventDefault()
    first.focus()
  }
}

const eyebrowText = () =>
  props.eyebrow || (props.tone === 'warning' ? '提交前确认' : '操作确认')
</script>

<template>
  <Teleport to="body">
    <Transition name="mbz-confirm">
      <div
        v-if="modelValue"
        class="confirm-mask"
        @click.self="cancel"
        @keydown="onKeydown"
      >
        <section
          ref="cardRef"
          class="confirm-card"
          role="dialog"
          aria-modal="true"
          :aria-labelledby="titleId"
        >
          <header class="confirm-head">
            <span class="confirm-icon" :class="`confirm-icon--${tone}`" aria-hidden="true">
              <svg
                v-if="tone === 'warning'"
                viewBox="0 0 24 24"
                width="24"
                height="24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path d="M12 4 3.5 19h17L12 4Z" />
                <path d="M12 10v4" />
                <circle cx="12" cy="16.8" r=".8" fill="currentColor" stroke="none" />
              </svg>
              <svg
                v-else
                viewBox="0 0 24 24"
                width="24"
                height="24"
                fill="none"
                stroke="currentColor"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path d="M20 11a8 8 0 0 0-14.9-3" />
                <path d="M4 4v4h4" />
                <path d="M4 13a8 8 0 0 0 14.9 3" />
                <path d="M20 20v-4h-4" />
              </svg>
            </span>
            <div class="confirm-heading">
              <p class="confirm-eyebrow">{{ eyebrowText() }}</p>
              <h3 :id="titleId" class="confirm-title">{{ title }}</h3>
            </div>
          </header>

          <div class="confirm-body">
            <slot />
          </div>

          <footer class="confirm-footer">
            <button
              ref="cancelRef"
              class="confirm-btn confirm-btn--ghost"
              type="button"
              :disabled="loading"
              @click="cancel"
            >
              {{ cancelText }}
            </button>
            <button
              ref="confirmRef"
              class="confirm-btn confirm-btn--primary"
              type="button"
              :disabled="loading"
              @click="confirm"
            >
              <span v-if="loading" class="confirm-spinner" aria-hidden="true"></span>
              {{ loading ? '处理中…' : confirmText }}
            </button>
          </footer>
        </section>
      </div>
    </Transition>
  </Teleport>
</template>

<style scoped>
.confirm-mask {
  position: fixed;
  inset: 0;
  z-index: 4000;
  display: grid;
  place-items: center;
  padding: 20px;
  background: rgb(17 23 35 / 46%);
  backdrop-filter: blur(6px);
  -webkit-backdrop-filter: blur(6px);
}

.confirm-card {
  position: relative;
  width: min(470px, calc(100vw - 32px));
  padding: 26px 26px 22px;
  border: 1px solid rgb(255 255 255 / 72%);
  border-radius: 24px;
  background: var(--mbz-surface, #fff);
  box-shadow:
    0 28px 70px rgb(16 24 40 / 24%),
    0 6px 18px rgb(16 24 40 / 10%);
  overflow: hidden;
}

.confirm-card::before {
  content: '';
  position: absolute;
  inset: 0 0 auto;
  height: 5px;
  background: linear-gradient(90deg, var(--mbz-brand, #fa611c), #ff9b5f);
}

.confirm-head {
  display: flex;
  align-items: center;
  gap: 14px;
}

.confirm-icon {
  flex: none;
  width: 48px;
  height: 48px;
  display: inline-flex;
  align-items: center;
  justify-content: center;
  border-radius: 16px;
}

.confirm-icon--warning {
  background: #fff3e7;
  color: var(--mbz-brand, #fa611c);
  box-shadow: inset 0 0 0 1px #ffd9bf;
}

.confirm-icon--brand {
  background: var(--mbz-brand-soft, #fff0e6);
  color: var(--mbz-brand-dark, #c34109);
  box-shadow: inset 0 0 0 1px #ffd2b8;
}

.confirm-heading {
  min-width: 0;
}

.confirm-eyebrow {
  margin: 0 0 3px;
  color: var(--mbz-brand, #fa611c);
  font-size: 12px;
  font-weight: 700;
  letter-spacing: 0.08em;
}

.confirm-title {
  margin: 0;
  color: var(--mbz-ink, #1c202c);
  font-size: 20px;
  font-weight: 800;
  line-height: 1.35;
}

.confirm-body {
  margin-top: 18px;
  color: var(--mbz-muted, #606779);
  font-size: 14px;
  line-height: 1.7;
}

.confirm-footer {
  display: flex;
  justify-content: flex-end;
  gap: 10px;
  margin-top: 24px;
}

.confirm-btn {
  min-height: 44px;
  padding: 0 22px;
  border-radius: 12px;
  font-size: 14px;
  font-weight: 700;
  cursor: pointer;
  transition:
    transform 0.15s ease,
    background 0.15s ease,
    box-shadow 0.15s ease,
    filter 0.15s ease;
}

.confirm-btn:disabled {
  opacity: 0.65;
  cursor: not-allowed;
  transform: none;
}

.confirm-btn--ghost {
  border: 1px solid var(--mbz-line, #e7e9ef);
  background: var(--mbz-surface, #fff);
  color: var(--mbz-ink, #1c202c);
}

.confirm-btn--ghost:hover:not(:disabled) {
  border-color: #cfd5e2;
  background: #f7f8fb;
}

.confirm-btn--primary {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  gap: 8px;
  border: none;
  background: linear-gradient(135deg, #ff7f38, var(--mbz-brand, #fa611c));
  color: #fff;
  box-shadow: 0 8px 20px rgb(250 97 28 / 26%);
}

.confirm-btn--primary:hover:not(:disabled) {
  transform: translateY(-1px);
  filter: brightness(1.04);
  box-shadow: 0 10px 24px rgb(250 97 28 / 32%);
}

.confirm-btn--primary:active:not(:disabled) {
  transform: translateY(0);
}

.confirm-btn:focus-visible {
  outline: 3px solid color-mix(in srgb, var(--mbz-brand, #fa611c) 38%, transparent);
  outline-offset: 2px;
}

.confirm-spinner {
  width: 14px;
  height: 14px;
  border: 2px solid rgb(255 255 255 / 45%);
  border-top-color: #fff;
  border-radius: 50%;
  animation: confirm-spin 0.7s linear infinite;
}

@keyframes confirm-spin {
  to {
    transform: rotate(360deg);
  }
}

.mbz-confirm-enter-active,
.mbz-confirm-leave-active {
  transition: opacity 0.18s ease;
}

.mbz-confirm-enter-active .confirm-card,
.mbz-confirm-leave-active .confirm-card {
  transition:
    transform 0.22s var(--ease-out, cubic-bezier(0.22, 1, 0.36, 1)),
    opacity 0.2s ease;
}

.mbz-confirm-enter-from,
.mbz-confirm-leave-to {
  opacity: 0;
}

.mbz-confirm-enter-from .confirm-card,
.mbz-confirm-leave-to .confirm-card {
  opacity: 0;
  transform: translateY(10px) scale(0.97);
}

@media (max-width: 480px) {
  .confirm-card {
    padding: 22px 18px 18px;
    border-radius: 20px;
  }

  .confirm-footer {
    flex-direction: column-reverse;
  }

  .confirm-btn {
    width: 100%;
  }
}

@media (prefers-reduced-motion: reduce) {
  .confirm-mask,
  .confirm-card,
  .confirm-btn {
    transition: none !important;
  }
}
</style>

<style>
/* 复用旧卷确认弹窗的公共内容样式（插槽内容由父页面渲染，需全局类名） */
.mbz-retry-lead {
  margin: 0;
  color: var(--mbz-ink, #1c202c);
  font-size: 14px;
  line-height: 1.75;
}

.mbz-retry-facts {
  display: grid;
  gap: 8px;
  margin-top: 16px;
}

.mbz-retry-facts > div {
  display: flex;
  align-items: flex-start;
  gap: 10px;
  padding: 10px 12px;
  border: 1px solid var(--mbz-line, #e7e9ef);
  border-radius: 12px;
  background: #fafbfd;
}

.mbz-retry-facts strong {
  flex: none;
  min-width: 68px;
  color: var(--mbz-ink, #1c202c);
  font-size: 13px;
  font-weight: 750;
}

.mbz-retry-facts span {
  color: var(--mbz-muted, #606779);
  font-size: 13px;
  line-height: 1.6;
}
</style>
