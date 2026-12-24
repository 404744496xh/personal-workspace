<script setup lang="ts">
import { useAttrs } from 'vue'
import { cn } from '../../lib/utils'

defineOptions({ inheritAttrs: false })

const model = defineModel<boolean>({ default: false })
const props = withDefaults(defineProps<{
  class?: string
  indeterminate?: boolean
}>(), {
  indeterminate: false
})
const attrs = useAttrs()

function onChange(event: Event): void {
  // 兼容 :checked + @change 的受控写法，此时由父组件自己更新值
  if ('checked' in attrs) return
  model.value = (event.target as HTMLInputElement).checked
}
</script>

<template>
  <span :class="cn('relative inline-flex h-4 w-4 shrink-0 items-center justify-center align-middle', props.class)">
    <input
      v-bind="attrs"
      type="checkbox"
      class="peer absolute inset-0 z-10 m-0 h-full w-full cursor-pointer appearance-none opacity-0 disabled:cursor-not-allowed"
      :checked="'checked' in attrs ? Boolean(attrs.checked) : model"
      :indeterminate.prop="indeterminate"
      @change="onChange"
    />
    <span
      class="pointer-events-none absolute inset-0 rounded-[5px] border border-black/20 bg-white transition-[background-color,border-color,color,box-shadow] duration-150 ease-[var(--ws-ease)] peer-hover:border-black/40 peer-checked:border-[#18181b] peer-checked:bg-[#18181b] peer-focus-visible:ring-[3px] peer-focus-visible:ring-black/20 peer-disabled:opacity-40 dark:border-white/20 dark:bg-white/[0.04] dark:peer-hover:border-white/40 dark:peer-checked:border-[#ededed] dark:peer-checked:bg-[#ededed] dark:peer-focus-visible:ring-white/25"
      :class="indeterminate
        ? 'border-[#18181b] bg-[#18181b] dark:border-[#ededed] dark:bg-[#ededed]'
        : ''"
    ></span>
    <svg
      v-if="!indeterminate"
      class="pointer-events-none relative h-[70%] w-[70%] text-white opacity-0 transition-opacity duration-100 peer-checked:opacity-100 dark:text-[#111111]"
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
    >
      <path d="M3.5 8.5l2.8 2.8 6.2-6.6" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" />
    </svg>
    <svg
      v-else
      class="pointer-events-none relative h-[70%] w-[70%] text-white dark:text-[#111111]"
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
    >
      <path d="M3.5 8h9" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
    </svg>
  </span>
</template>
