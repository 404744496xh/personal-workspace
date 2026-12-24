<script setup lang="ts">
import type { ApiDocParam, ApiKeyValue } from './types'
import Select from '../../shared/components/ui/Select.vue'

const props = withDefaults(defineProps<{
  modelValue: ApiKeyValue[]
  parameters?: ApiDocParam[]
  invalidKeys?: string[]
}>(), {
  parameters: () => [],
  invalidKeys: () => []
})

const emit = defineEmits<{
  'update:modelValue': [value: ApiKeyValue[]]
}>()

function docFor(row: ApiKeyValue): ApiDocParam | undefined {
  const name = row.key.trim()
  if (!name) return undefined
  return (props.parameters ?? []).find((item) => (
    item.location.toLowerCase() === 'path' && item.name === name
  ))
}

function descriptionOf(row: ApiKeyValue): string {
  return row.description || docFor(row)?.description || ''
}

function isInvalid(row: ApiKeyValue): boolean {
  return props.invalidKeys.includes(row.key.trim())
}

function enumOptions(row: ApiKeyValue): string[] {
  const doc = docFor(row)
  if (!doc?.enum?.length) return []
  const options = doc.enum.slice()
  if (row.value && !options.includes(row.value)) options.unshift(row.value)
  return options
}

function setValue(index: number, value: string): void {
  const next = props.modelValue.map((item, current) => (
    current === index ? { ...item, value, enabled: true, location: 'path' as const } : { ...item }
  ))
  emit('update:modelValue', next)
}

function onValue(index: number, event: Event): void {
  setValue(index, (event.target as HTMLInputElement).value)
}

function onValueSelect(index: number, value: string | number): void {
  setValue(index, String(value))
}
</script>

<template>
  <div class="ws-kv-editor overflow-hidden rounded-xl border border-black/[0.08] bg-white dark:border-white/10 dark:bg-white/[0.03]">
    <div
      class="ws-kv-head grid grid-cols-[minmax(0,0.9fr)_minmax(0,1.3fr)] items-center gap-1 border-b border-black/[0.06] bg-black/[0.025] px-2 py-1.5 text-[10px] font-medium uppercase tracking-[0.04em] text-[#52525b] dark:border-white/[0.08] dark:bg-white/[0.04] dark:text-[#a1a1a1]"
    >
      <span class="truncate">路径参数名</span>
      <span class="truncate">路径参数值</span>
    </div>
    <div class="ws-kv-rows">
      <div
        v-for="(row, index) in modelValue"
        :key="row.key"
        class="ws-kv-row border-b border-black/[0.06] last:border-b-0 dark:border-white/[0.06]"
      >
        <div
          class="grid grid-cols-[minmax(0,0.9fr)_minmax(0,1.3fr)] items-center gap-1 px-2"
          :class="isInvalid(row) ? 'bg-[#dc2626]/[0.05]' : ''"
        >
          <span class="flex min-w-0 items-center gap-0.5 pl-1.5">
            <span
              class="shrink-0 text-[13px] font-semibold leading-none text-[#dc2626] dark:text-[#f87171]"
              title="必填参数"
              aria-label="必填"
            >*</span>
            <span class="truncate font-mono text-[12px] text-[#18181b] dark:text-[#ededed]" :title="row.key">{{ row.key }}</span>
          </span>
          <Select
            v-if="enumOptions(row).length"
            class="ws-kv-select h-8 w-full min-w-0 rounded-md border-0 bg-transparent pl-1.5 pr-7 text-[12px] dark:bg-transparent"
            :class="isInvalid(row) ? 'bg-[#dc2626]/[0.06] ring-1 ring-inset ring-[#dc2626]/35' : ''"
            :model-value="row.value"
            :aria-label="`路径参数值 ${row.key}`"
            @update:model-value="onValueSelect(index, $event)"
          >
            <option value="">请选择</option>
            <option v-for="option in enumOptions(row)" :key="option" :value="option">{{ option }}</option>
          </Select>
          <input
            v-else
            :value="row.value"
            type="text"
            class="ws-kv-input h-8 min-w-0 border-0 bg-transparent px-1.5 text-[12px] text-[#18181b] outline-none placeholder:text-black/25 dark:text-[#ededed] dark:placeholder:text-white/25"
            :class="isInvalid(row) ? 'rounded-md bg-[#dc2626]/[0.06] ring-1 ring-inset ring-[#dc2626]/35' : ''"
            :placeholder="`请输入 ${row.key}`"
            :aria-label="`路径参数值 ${row.key}`"
            autocomplete="off"
            spellcheck="false"
            @input="onValue(index, $event)"
          />
        </div>
        <p
          v-if="descriptionOf(row)"
          class="ws-kv-desc line-clamp-2 px-2 pb-2 pl-2 text-[11px] leading-snug text-[#a1a1aa] dark:text-[#a1a1a1]"
          :title="descriptionOf(row)"
        >{{ descriptionOf(row) }}</p>
      </div>
    </div>
  </div>
</template>
