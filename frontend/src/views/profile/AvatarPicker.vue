<script setup>
import { ref, watch } from 'vue'
import { useAvatarStore } from '@/stores/avatar'
import { avatars, avatarFor } from '@/utils/avatars'
import StudentAvatar from '@/components/StudentAvatar.vue'
import Icon from '@/components/Icon.vue'

const badge = useAvatarStore()
const dialog = ref(null)
const selected = ref('')
const error = ref('')
const saved = ref('')

function open() {
  selected.value = avatarFor(badge.avatar).id
  error.value = saved.value = ''
  dialog.value.showModal()
}
async function submit() {
  error.value = ''
  try {
    if (await badge.save(selected.value)) {
      dialog.value?.close()
      saved.value = '头像已更新'
    }
  } catch {
    error.value = '未能保存头像，请重试'
  }
}
watch(saved, (value, _, onCleanup) => {
  if (!value) return
  const timer = setTimeout(() => { saved.value = '' }, 2200)
  onCleanup(() => clearTimeout(timer))
})
</script>

<template>
  <div class="identity">
    <button type="button" class="picture" aria-label="更换学员头像" aria-haspopup="dialog" @click="open">
      <StudentAvatar large />
    </button>
    <div class="identity-copy">
      <slot />
      <div class="line">
        <button type="button" class="text-link accent edit" aria-haspopup="dialog" @click="open">
          <Icon name="note" :size="15" />更换头像
        </button>
        <small role="status">{{ saved }}</small>
      </div>
    </div>
  </div>
  <dialog ref="dialog" aria-labelledby="picker-title" @cancel="badge.saving && $event.preventDefault()">
    <form @submit.prevent="submit">
      <div class="line spread">
        <h2 id="picker-title">更换头像</h2>
        <button class="close" type="button" aria-label="关闭" :disabled="badge.saving" @click="dialog.close()">
          <Icon name="close" :size="22" />
        </button>
      </div>
      <div class="choices" role="radiogroup" aria-label="学员头像">
        <label v-for="item in avatars" :key="item.id" :class="{ picked: selected === item.id }">
          <input v-model="selected" type="radio" name="avatar" :value="item.id" :disabled="badge.saving" />
          <img :src="'/avatars/' + item.id + '.svg'" alt="" />
          <span v-if="selected === item.id" class="tick"><Icon name="check" :size="14" /></span>
          {{ item.name }}
        </label>
      </div>
      <p v-if="error" class="accent" role="alert">{{ error }}</p>
      <div class="line actions">
        <button type="button" class="action secondary" :disabled="badge.saving" @click="dialog.close()">取消</button>
        <button type="submit" class="action" :disabled="badge.saving || selected === badge.avatar">
          {{ badge.saving ? '保存中…' : '保存头像' }}
        </button>
      </div>
    </form>
  </dialog>
</template>

<style scoped>
.identity { display: flex; gap: 20px; align-items: center; }
.identity-copy { min-width: 0; display: grid; gap: 3px; justify-items: start; }
.picture, .close { border: 0; padding: 0; background: none; border-radius: 50%; display: grid; }
.picture { transition: transform .2s var(--ease-out); }
.picture:hover { transform: translateY(-2px); }
.edit { min-height: 30px; }
small { color: var(--mbz-muted); }
dialog {
  width: min(530px, 94vw);
  border: 0;
  padding: clamp(18px, 4vw, 28px);
  border-radius: var(--mbz-radius-lg);
  color: var(--mbz-ink);
  box-shadow: 0 20px 80px #12162733;
}
dialog::backdrop { background: #151b2e66; backdrop-filter: blur(4px); }
.close { width: 36px; height: 36px; place-items: center; color: var(--mbz-muted); }
.close:hover { background: var(--mbz-bg); }
.choices { display: grid; grid-template-columns: repeat(4, 1fr); gap: 12px; margin: 20px 0 26px; }
label {
  cursor: pointer;
  position: relative;
  display: grid;
  place-items: center;
  gap: 9px;
  padding: 16px 8px 12px;
  border: 1px solid var(--mbz-line);
  border-radius: var(--mbz-radius-md);
  font-size: 14px;
  font-weight: 600;
  transition: background .15s, border-color .15s;
}
input { position: absolute; opacity: 0; width: 100%; height: 100%; margin: 0; cursor: pointer; }
label:has(:focus-visible) { outline: 2px solid var(--mbz-brand-dark); outline-offset: 3px; }
label:hover { border-color: #ffac81; }
.picked {
  color: var(--mbz-brand-dark);
  background: #fff6ef;
  border-color: var(--mbz-brand);
  box-shadow: inset 0 0 0 1px var(--mbz-brand);
}
.tick {
  position: absolute;
  top: 6px;
  right: 6px;
  color: white;
  background: var(--mbz-brand);
  border: 2px solid white;
  border-radius: 50%;
  padding: 2px;
  display: grid;
}
img { width: min(76px,100%); aspect-ratio: 1; border-radius: 50%; }
.actions { justify-content: flex-end; }
@media (max-width: 500px) {
  .choices { grid-template-columns: repeat(2, 1fr); }
  .identity { gap: 14px; }
}
</style>
