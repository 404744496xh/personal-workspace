<script setup lang="ts">
import { computed } from 'vue'
import { cn } from '../../lib/utils'

defineOptions({ inheritAttrs: false })

const model = defineModel<string>({ default: '' })
const props = defineProps<{ class?: string }>()

const classes = computed(() => cn(
  'w-full resize-y rounded-xl border border-black/[0.08] bg-white/80 px-3.5 py-3 text-[14px] leading-relaxed text-[#18181b] outline-none transition-[border-color,box-shadow,background-color] duration-200 ease-[var(--ws-ease)] placeholder:text-[#18181b]/35 focus:border-black/20 focus:ring-[3px] focus:ring-black/15 disabled:opacity-40 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:placeholder:text-[#ededed]/30',
  props.class
))
</script>

<template>
  <textarea v-model="model" v-bind="$attrs" :class="classes"></textarea>
</template>
