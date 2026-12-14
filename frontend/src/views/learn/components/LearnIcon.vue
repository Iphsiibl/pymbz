<script setup>
defineProps({
  name: { type: String, required: true },
  size: { type: Number, default: 18 },
})
const paths = {
  back: 'm15 5-7 7 7 7',
  next: 'm9 5 7 7-7 7',
  chevron: 'm6 9 6 6 6-6',
  check: 'm4 12 5 5L20 6',
  clock: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l3 2',
  play: 'M8 5.5 19 12 8 18.5Z',
  circle: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0',
  book: 'M12 6Q8 3 2 5v14q5-2 10 1 5-3 10-1V5q-6-2-10 1v14',
  sparkle: 'M10 4c1 6 2 7 8 8-6 1-7 2-8 8-1-6-2-7-8-8 6-1 7-2 8-8Zm9-2v6m-3-3h6m-3 12v4m-2-2h4',
  note: 'M19 12v9H3V5h9m-4 8L18 3l3 3-10 10-4 1Z',
  code: 'm7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16',
  exam: 'M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8Zm0 0v6h6M8 13h8m-8 4h5',
  menu: 'M3 6h18M3 12h18M3 18h18',
  close: 'M5 5l14 14M5 19 19 5',
  theater: 'M3 6h18v12H3Zm5 0v12m8-12v12',
  layout: 'M3 5h18v14H3Zm12 0v14',
  send: 'M22 2 11 13M22 2l-7 20-4-9-9-4Z',
  arrow: 'M4 12h16m-7-7 7 7-7 7',
  refresh: 'M20 12a8 8 0 1 1-2.3-5.7M20 4v5h-5',
  info: 'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 11v6m0-9h.01',
  focus: 'M4 9V5h4m12 4V5h-4M4 15v4h4m12-4v4h-4',
  link: 'M10 13a5 5 0 0 0 7.5.5l3-3a5 5 0 0 0-7-7l-1.7 1.7M14 11a5 5 0 0 0-7.5-.5l-3 3a5 5 0 0 0 7 7l1.7-1.7',
  chart: 'M4 20V10m8 10V4m8 16v-7',
}
</script>
<template>
  <svg
    :width="size"
    :height="size"
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    stroke-width="1.8"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
  >
    <path :d="paths[name] || paths.circle" />
  </svg>
</template>
