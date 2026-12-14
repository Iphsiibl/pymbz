<script setup>
import { computed } from 'vue'
import { avatarFor } from '@/utils/avatars'
import { useAvatarStore } from '@/stores/avatar'

defineProps({ large: Boolean })
const badge = useAvatarStore()
const picture = computed(() => avatarFor(badge.avatar))
</script>

<template>
  <span class="portrait" :class="{ large, member: badge.isVip }">
    <img :src="'/avatars/' + picture.id + '.svg'" :alt="picture.name + '头像'" />
    <span v-if="badge.isVip" class="vip-badge" aria-label="VIP 会员">
      <svg v-if="large" viewBox="0 0 20 16" width="13" height="12" aria-hidden="true">
        <path fill="currentColor" d="M1 3l5 4 4-6 4 6 5-4-2 9H3zm2 10h14v2H3z" />
      </svg>VIP
    </span>
  </span>
</template>

<style scoped>
.portrait {
  --size: 36px;
  position: relative;
  display: inline-flex;
  flex: none;
  width: var(--size);
  height: var(--size);
  background: var(--mbz-brand-soft);
  border-radius: 50%;
}
.large { --size: 80px; }
img { width: 100%; height: 100%; border-radius: inherit; }
.member {
  padding: 2px;
  background: linear-gradient(140deg, #ffd168, #ffe99b 34%, #d88c23 75%, #ffde83);
  box-shadow: 0 0 0 1px #d2963952;
}
.member img { border: 1px solid white; }
.vip-badge {
  position: absolute;
  bottom: -5px;
  left: 50%;
  transform: translateX(-50%);
  display: flex;
  align-items: center;
  gap: 3px;
  padding: 1px 5px;
  border: 1px solid white;
  border-radius: 10px;
  background: linear-gradient(110deg, #ffd77b, #ffecad 40%, #ffb939);
  color: #512c0c;
  font: 900 italic 10px/1.1 Arial, sans-serif;
  box-shadow: 0 1px 3px #80420035;
}
.large.member { padding: 3px; }
.large .vip-badge { padding: 3px 9px; font-size: 12px; letter-spacing: .3px; }
</style>
