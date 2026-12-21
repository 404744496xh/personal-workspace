<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{ name: string }>()

const ICONS: Record<string, string[]> = {
  home: [
    'M2.5 8.2 8 3l5.5 5.2V12.5a.8.8 0 0 1-.8.8H9.8V9.9H6.2v3.4H3.3a.8.8 0 0 1-.8-.8z'
  ],
  todos: [
    'M3.5 2.5h9a1 1 0 0 1 1 1v9a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1v-9a1 1 0 0 1 1-1z',
    'M5.3 6.2l1.3 1.3 2.4-2.6',
    'M5.3 10.3h5.4'
  ],
  projects: [
    'M2.5 4.2a1 1 0 0 1 1-1h3l1.3 1.5h4.7a1 1 0 0 1 1 1V12a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1z',
    'M2.5 6.7h11'
  ],
  commands: [
    'M2.5 3.5h11a1 1 0 0 1 1 1v7a1 1 0 0 1-1 1h-11a1 1 0 0 1-1-1v-7a1 1 0 0 1 1-1z',
    'M4.8 6.2 6.6 8l-1.8 1.8',
    'M8.4 9.8h2.8'
  ],
  apis: [
    'M5.8 2.5c-1 0-1.5.5-1.5 1.5v2c0 .8-.5 1.4-1.3 1.6v.8c.8.2 1.3.8 1.3 1.6v2c0 1 .5 1.5 1.5 1.5',
    'M10.2 2.5c1 0 1.5.5 1.5 1.5v2c0 .8.5 1.4 1.3 1.6v.8c-.8.2-1.3.8-1.3 1.6v2c0 1-.5 1.5-1.5 1.5'
  ],
  toolbox: [
    'M2.5 5.5h11v7a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1z',
    'M2.5 5.5 8 2.5l5.5 3',
    'M8 8v5.5'
  ],
  notebook: [
    'M2.5 3.2c1.8-.5 3.6-.3 5.5.8 1.9-1.1 3.7-1.3 5.5-.8v9.1c-1.8-.5-3.6-.3-5.5.8-1.9-1.1-3.7-1.3-5.5-.8z',
    'M8 4v9.1'
  ],
  notes: [
    'M4 2.5h4.8L12 5.6v7.9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-10a1 1 0 0 1 1-1z',
    'M8.8 2.5v3.1H12',
    'M5.5 8.2h5',
    'M5.5 10.7h5'
  ],
  skills: [
    'M8 2.5l1.4 3.4 3.4 1.4-3.4 1.4L8 12.1l-1.4-3.4L3.2 7.3l3.4-1.4z'
  ],
  reports: [
    'M3 13.5V9.5',
    'M6.3 13.5V5.5',
    'M9.7 13.5V8',
    'M13 13.5V3'
  ],
  search: [
    'M7 11.5a4.5 4.5 0 1 0 0-9 4.5 4.5 0 0 0 0 9z',
    'M10.5 10.5 14 14'
  ],
  settings: [
    'M3 4.5h10',
    'M3 8h10',
    'M3 11.5h10',
    'M5.5 3.3a1.2 1.2 0 1 0 0 2.4 1.2 1.2 0 0 0 0-2.4',
    'M10.5 6.8a1.2 1.2 0 1 0 0 2.4 1.2 1.2 0 0 0 0-2.4',
    'M6.5 10.3a1.2 1.2 0 1 0 0 2.4 1.2 1.2 0 0 0 0-2.4'
  ]
}

const paths = computed(() => ICONS[props.name] ?? [])
</script>

<template>
  <svg viewBox="0 0 16 16" fill="none" aria-hidden="true">
    <path
      v-for="(d, index) in paths"
      :key="index"
      :d="d"
      stroke="currentColor"
      stroke-width="1.4"
      stroke-linecap="round"
      stroke-linejoin="round"
    />
  </svg>
</template>
