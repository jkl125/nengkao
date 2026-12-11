<script setup lang="ts">
defineProps<{ name: string; size?: number }>()
const paths: Record<string, string> = {
  companion: 'M4 5h16v12h-6l-4 4v-4H4zM8 10h.1M15 10h.1',
  bubbles: 'M14 8a5 5 0 1 1-10 0 5 5 0 0 1 10 0M21 16a4 4 0 1 1-8 0 4 4 0 0 1 8 0M19 4h.1',
  chevron: 'M9 5l7 7-7 7',
  play: 'm9 5 10 7-10 7z',
  search: 'M21 21l-5-5M18 10a8 8 0 1 1-16 0 8 8 0 0 1 16 0',
  plus: 'M12 4v16M4 12h16',
  today: 'M4 7h16v13H4zM8 3v4M16 3v4M4 11h16',
  records: 'M5 5h14M5 12h14M5 19h9',
  focus: 'M12 4a8 8 0 1 0 8 8M12 8v4l3 2M9 3h6',
  map: 'M9 4 4 6v14l5-2 6 2 5-2V4l-5 2-6-2zM9 4v14M15 6v14',
  materials: 'M7 3h7l4 4v14H7zM14 3v5h5M10 13h5M10 17h5',
  courses: 'M4 6.5A2.5 2.5 0 0 1 6.5 4H20v16H6.5A2.5 2.5 0 0 1 4 17.5zM4 17.5A2.5 2.5 0 0 1 6.5 15H20',
  practice: 'M4 20l4-1 10-10-3-3L5 16zM13 6l3 3M4 20h5',
  mock: 'M6 4h12v16H6zM9 8h6M9 12h6M9 16h4',
  account: 'M12 12a4 4 0 1 0 0-8 4 4 0 0 0 0 8zM5 20a7 7 0 0 1 14 0',
  clock: 'M12 7v5l3 2 M21 12a9 9 0 1 1-9-9 9 9 0 0 1 9 9Z',
  notes: 'M6 3h9l4 4v14H6zM15 3v5h5M9 12h7M9 16h5',
  alert: 'M12 4 3 20h18zM12 10v4M12 17h.01',
}
</script>

<template>
  <svg :width="size || 20" :height="size || 20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true" focusable="false">
    <path :d="paths[name] || paths.today" />
  </svg>
</template>

<style scoped>
svg { display: block; flex: 0 0 auto; }
</style>