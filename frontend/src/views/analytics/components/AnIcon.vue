<script setup>
defineProps({
  name: { type: String, required: true },
  size: { type: [Number, String], default: 18 },
  strokeWidth: { type: [Number, String], default: 1.8 },
})

const paths = {
  refresh:
    'M20 11a8 8 0 0 0-14.3-4.7L4 8m0-4v4h4M4 13a8 8 0 0 0 14.3 4.7L20 16m0 4v-4h-4',
  video:
    'M3 6.5A2.5 2.5 0 0 1 5.5 4h7A2.5 2.5 0 0 1 15 6.5v11A2.5 2.5 0 0 1 12.5 20h-7A2.5 2.5 0 0 1 3 17.5v-11ZM15 9.5l6-3.5v12l-6-3.5',
  target:
    'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0ZM13 12a1 1 0 1 1-2 0 1 1 0 0 1 2 0Z',
  score:
    'M14 3H6a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V9l-6-6ZM14 3v6h6M8.5 14l2.5 2.5 4.5-5',
  book: 'M12 6Q8 3 2 5v14q5-2 10 1 5-3 10-1V5q-6-2-10 1v14',
  sparkle: 'M10 4c1 6 2 7 8 8-6 1-7 2-8 8-1-6-2-7-8-8 6-1 7-2 8-8Zm9-2v6m-3-3h6m-3 12v4m-2-2h4',
  trend: 'M3 17l5.5-5.5 4 4L21 7M21 7h-5m5 0v5',
  arrow: 'M4 12h16m-7-7 7 7-7 7',
  'arrow-up-right': 'M7 17 17 7M9 7h8v8',
  'chevron-down': 'm6 9 6 6 6-6',
  close: 'M5 5l14 14M5 19 19 5',
  check: 'm4 12 5 5L20 6',
  search: 'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5',
  info: 'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 11v5m0-8h.01',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3 2',
  alert: 'M12 4 2.8 20h18.4L12 4ZM12 10v4m0 3h.01',
  send: 'M4 12 20 4l-5 16-3.5-7L4 12ZM11.5 13 20 4',
  chat: 'M21 11a9 8 0 0 1-12 7.5L3 21l1.5-5A9 8 0 1 1 21 11ZM8 11h.1m3.9 0h.1m3.9 0h.1',
  play: 'M8 5v14l11-7-11-7Z',
}
</script>

<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    :stroke-width="strokeWidth"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    focusable="false"
  >
    <path :d="paths[name] || ''" />
  </svg>
</template>
