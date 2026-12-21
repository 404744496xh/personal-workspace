<script setup lang="ts">
import { computed } from 'vue'

const props = withDefaults(defineProps<{
  name: string
  size?: number
}>(), {
  size: 16
})

const ICONS: Record<string, string> = {
  book: '<path d="M2.5 3.2c1.8-.5 3.6-.3 5.5.8 1.9-1.1 3.7-1.3 5.5-.8v9.1c-1.8-.5-3.6-.3-5.5.8-1.9-1.1-3.7-1.3-5.5-.8z"/><path d="M8 4v9.1"/>',
  folder: '<path d="M2.5 4.2a1 1 0 0 1 1-1h3l1.3 1.5h4.7a1 1 0 0 1 1 1V12a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1z"/>',
  'folder-open': '<path d="M2.5 4.2a1 1 0 0 1 1-1h3l1.3 1.5h4.7a1 1 0 0 1 1 1V12a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1z"/>',
  file: '<path d="M4 2.5h4.8L12 5.6v7.9a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1v-10a1 1 0 0 1 1-1z"/><path d="M8.8 2.5v3.1H12"/><path d="M5.5 8.2h5M5.5 10.7h5"/>',
  diagram: '<rect x="2.5" y="3.2" width="4.6" height="4" rx="1"/><path d="M7.1 5.2h2.3a1.2 1.2 0 0 1 1.2 1.2v2.4"/><rect x="8.9" y="8.8" width="4.6" height="4" rx="1"/>',
  'chevron-right': '<path d="M6 3.5 10.5 8 6 12.5"/>',
  plus: '<path d="M8 3v10M3 8h10"/>',
  search: '<circle cx="7" cy="7" r="4.5"/><path d="M10.5 10.5L14 14"/>',
  x: '<path d="M4 4l8 8M12 4l-8 8"/>',
  more: '<circle cx="3.5" cy="8" r="1.15" fill="currentColor" stroke="none"/><circle cx="8" cy="8" r="1.15" fill="currentColor" stroke="none"/><circle cx="12.5" cy="8" r="1.15" fill="currentColor" stroke="none"/>',
  'panel-left': '<rect x="2.5" y="3" width="11" height="10" rx="1.4"/><path d="M6 3v10"/>',
  'chevron-down': '<path d="M3.5 6 8 10.5 12.5 6"/>',
  transfer: '<path d="M3 5.5h9M9.2 2.7 12 5.5l-2.8 2.8"/><path d="M13 10.5H4M6.8 7.7 4 10.5l2.8 2.8"/>'
}

const markup = computed(() => ICONS[props.name] ?? '')
</script>

<template>
  <svg
    :width="size"
    :height="size"
    class="shrink-0"
    viewBox="0 0 16 16"
    fill="none"
    stroke="currentColor"
    stroke-width="1.4"
    stroke-linecap="round"
    stroke-linejoin="round"
    aria-hidden="true"
    v-html="markup"
  ></svg>
</template>
