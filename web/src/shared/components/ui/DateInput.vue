<script setup lang="ts">
import { computed } from 'vue'
import { cn } from '../../lib/utils'

defineOptions({ inheritAttrs: false })

const model = defineModel<string>({ default: '' })
const props = defineProps<{ class?: string }>()

const classes = computed(() => cn(
  'relative inline-flex h-9 min-w-0 items-center rounded-lg border border-black/[0.08] bg-white/80 pl-3 pr-9 text-[13px] text-[#18181b] transition-[border-color,box-shadow,background-color] duration-200 ease-[var(--ws-ease)] focus-within:border-black/20 focus-within:ring-[3px] focus-within:ring-black/15 hover:border-black/[0.14] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:hover:border-white/20',
  props.class
))
</script>

<template>
  <span :class="classes">
    <input
      v-model="model"
      v-bind="$attrs"
      type="date"
      class="ws-picker-input relative h-full w-full min-w-0 border-0 bg-transparent p-0 text-inherit outline-none disabled:opacity-40"
    />
    <svg
      class="pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 text-black/30 dark:text-white/30"
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
    >
      <rect x="2.5" y="3.5" width="11" height="10" rx="2" stroke="currentColor" stroke-width="1.3" />
      <path d="M2.5 6.5h11M5.5 2.5v2M10.5 2.5v2" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
    </svg>
  </span>
</template>
