<script setup>
defineProps({ name: { type: String, required: true }, size: { type: Number, default: 18 } })
const paths = {
  search: 'M18 10.5a7.5 7.5 0 1 1-15 0 7.5 7.5 0 0 1 15 0ZM16 16l5 5',
  arrow: 'M4 12h16m-7-7 7 7-7 7',
  next: 'm9 5 7 7-7 7',
  back: 'm15 5-7 7 7 7',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3 2',
  lesson: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM10 8.5l5.5 3.5-5.5 3.5Z',
  sparkle: 'M10 4c1 6 2 7 8 8-6 1-7 2-8 8-1-6-2-7-8-8 6-1 7-2 8-8Zm9-2v6m-3-3h6m-3 12v4m-2-2h4',
  menu: 'M3 6h18M3 12h18M3 18h18',
  close: 'M5 5l14 14M5 19 19 5',
  book: 'M12 6Q8 3 2 5v14q5-2 10 1 5-3 10-1V5q-6-2-10 1v14',
  check: 'm4 12 5 5L20 6',
  user: 'M16 8a4 4 0 1 1-8 0 4 4 0 1 1 8 0Zm-12 13c1-8 15-8 16 0',
  code: 'm7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
  note: 'M19 12v9H3V5h9m-4 8L18 3l3 3-10 10-4 1Z',
  chart: 'M4 20V10m8 10V4m8 16v-7',
  chat: 'M21 11a9 8 0 0 1-12 7.5L3 21l1.5-5A9 8 0 1 1 21 11ZM8 11h.1m3.9 0h.1m3.9 0h.1',
}
</script>
<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.9"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <path :d="paths[name]" />
  </svg>
</template>
