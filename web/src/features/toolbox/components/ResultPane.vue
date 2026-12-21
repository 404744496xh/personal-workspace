<script setup lang="ts">
import { computed } from 'vue'
import { cn } from '../../../shared/lib/utils'
import { analyzeJsonSource, jsonTokenClass } from '../lib/jsonHighlight'
import CopyButton from './CopyButton.vue'

const props = withDefaults(defineProps<{
  label?: string
  text?: string
  placeholder?: string
  error?: string
  mono?: boolean
  heightClass?: string
  maxHeightClass?: string
  language?: 'text' | 'json'
}>(), {
  label: '结果',
  text: '',
  placeholder: '结果会显示在这里',
  error: '',
  mono: true,
  heightClass: 'min-h-[160px]',
  maxHeightClass: 'max-h-[480px]',
  language: 'text'
})

const jsonAnalysis = computed(() => (
  props.language === 'json' && props.text ? analyzeJsonSource(props.text) : null
))

const bodyClass = cn(
  'overflow-auto whitespace-pre-wrap break-words rounded-lg border px-3 py-2.5 text-[12.5px] leading-relaxed',
  props.mono ? 'font-mono' : '',
  props.heightClass,
  props.maxHeightClass,
  props.error
    ? 'border-[#dc2626]/25 bg-[#dc2626]/[0.04] text-[#dc2626] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.06] dark:text-[#f87171]'
    : 'border-black/[0.08] bg-black/[0.02] text-[#18181b] dark:border-white/10 dark:bg-white/[0.03] dark:text-[#ededed]'
)
</script>

<template>
  <div class="flex min-w-0 flex-col gap-1.5">
    <div class="flex min-h-6 items-center justify-between gap-2">
      <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">{{ label }}</span>
      <div class="flex flex-wrap items-center justify-end gap-1.5">
        <slot name="actions" />
        <CopyButton :text="error ? '' : text" label="复制" />
      </div>
    </div>
    <div :class="bodyClass" role="status" aria-live="polite">
      <template v-if="error">{{ error }}</template>
      <template v-else-if="text">
        <pre v-if="jsonAnalysis" class="m-0 whitespace-pre-wrap break-words font-mono"><span
          v-for="(token, index) in jsonAnalysis.tokens"
          :key="index"
          :class="jsonTokenClass(token)"
        >{{ token.text }}</span></pre>
        <template v-else>{{ text }}</template>
      </template>
      <span v-else class="text-[#18181b]/35 dark:text-[#ededed]/30">{{ placeholder }}</span>
    </div>
  </div>
</template>
