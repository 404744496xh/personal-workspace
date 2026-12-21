<script setup lang="ts">
import { computed } from 'vue'
import { cn } from '../../lib/utils'

defineOptions({ inheritAttrs: false })

const model = defineModel<string>({ default: '' })
const props = defineProps<{ class?: string; active?: boolean }>()

const classes = computed(() => cn(
  'h-9 w-full appearance-none rounded-lg border pl-3 pr-8 text-[13px] outline-none transition-[border-color,box-shadow,background-color] duration-200 ease-[var(--ws-ease)] focus:border-black/20 focus:ring-[3px] focus:ring-black/15 disabled:opacity-40',
  props.active
    ? 'border-[#18181b]/45 bg-black/[0.05] text-[#18181b] dark:border-[#ededed]/45 dark:bg-white/[0.08] dark:text-[#ededed]'
    : 'border-black/[0.08] bg-white/80 text-[#18181b] hover:border-black/[0.14] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:hover:border-white/20'
))

const chevronClasses = computed(() => cn(
  'pointer-events-none absolute right-3 top-1/2 h-4 w-4 -translate-y-1/2',
  props.active ? 'text-current opacity-70' : 'text-black/30 dark:text-white/30'
))
</script>

<template>
  <span :class="cn('relative inline-flex', props.class)">
    <select v-model="model" v-bind="$attrs" :class="classes">
      <slot />
    </select>
    <svg
      :class="chevronClasses"
      viewBox="0 0 20 20"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M6 8l4 4 4-4"
        stroke="currentColor"
        stroke-width="1.5"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
    </svg>
  </span>
</template>
