<script setup lang="ts">
import { computed } from 'vue'
import { cn } from '../../lib/utils'

defineOptions({ inheritAttrs: false })

const model = defineModel<string | number | boolean>()
const props = withDefaults(defineProps<{
  class?: string
  value?: string | number | boolean
  disabled?: boolean
}>(), {
  disabled: false
})

const checked = computed(() => model.value === props.value)

function onChange(event: Event): void {
  if ((event.target as HTMLInputElement).checked) model.value = props.value
}
</script>

<template>
  <span :class="cn('relative inline-flex h-4 w-4 shrink-0 items-center justify-center align-middle', props.class)">
    <input
      v-bind="$attrs"
      type="radio"
      class="peer absolute inset-0 z-10 m-0 h-full w-full cursor-pointer appearance-none opacity-0 disabled:cursor-not-allowed"
      :checked="checked"
      :disabled="disabled"
      @change="onChange"
    />
    <span
      class="pointer-events-none absolute inset-0 rounded-full border transition-[background-color,border-color,box-shadow] duration-150 ease-[var(--ws-ease)] peer-hover:border-black/40 peer-focus-visible:ring-[3px] peer-focus-visible:ring-black/20 peer-disabled:opacity-40 dark:peer-hover:border-white/40 dark:peer-focus-visible:ring-white/25"
      :class="checked
        ? 'border-[#18181b] bg-[#18181b] dark:border-[#ededed] dark:bg-[#ededed]'
        : 'border-black/20 bg-white dark:border-white/20 dark:bg-white/[0.04]'"
    ></span>
    <span
      v-if="checked"
      class="pointer-events-none relative h-1/2 w-1/2 rounded-full bg-white dark:bg-[#111111]"
    ></span>
  </span>
</template>
