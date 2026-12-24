<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { ApiDocParam, ApiKeyValue } from './types'
import Select from '../../shared/components/ui/Select.vue'
import Checkbox from '../../shared/components/ui/Checkbox.vue'

const props = withDefaults(defineProps<{
  modelValue: ApiKeyValue[]
  kind: 'params' | 'headers'
  parameters?: ApiDocParam[]
  invalidKeys?: string[]
}>(), {
  parameters: () => [],
  invalidKeys: () => []
})

const emit = defineEmits<{
  'update:modelValue': [value: ApiKeyValue[]]
}>()

const labels = computed(() => props.kind === 'headers'
  ? { key: 'Header 名', value: 'Header 值' }
  : { key: '参数名', value: '参数值' })

function copy(items: ApiKeyValue[]): ApiKeyValue[] {
  return (items ?? []).map((item) => ({
    key: item.key ?? '',
    value: item.value ?? '',
    enabled: item.enabled !== false,
    description: item.description ?? '',
    ...(item.location === 'path' ? { location: 'path' as const } : {})
  }))
}

const rows = ref<ApiKeyValue[]>(copy(props.modelValue))

watch(
  () => props.modelValue,
  (value) => {
    const next = copy(value)
    if (JSON.stringify(next) === JSON.stringify(rows.value)) return
    rows.value = next
  },
  { deep: true }
)

const displayRows = computed<ApiKeyValue[]>(() => {
  const list = rows.value
  const last = list[list.length - 1]
  if (!last || last.key.trim() || last.value.trim()) {
    return [...list, { key: '', value: '', enabled: false }]
  }
  return list
})

function isBlank(row: ApiKeyValue): boolean {
  return !row.key.trim() && !row.value
}

function emitRows(next: ApiKeyValue[]): void {
  rows.value = next
  emit('update:modelValue', next.map((item) => ({ ...item })))
}

function docFor(row: ApiKeyValue): ApiDocParam | undefined {
  const key = row.key.trim()
  if (!key) return undefined
  const location = props.kind === 'headers' ? 'header' : 'query'
  return (props.parameters ?? []).find((item) => (
    item.location.toLowerCase() === location
    && (props.kind === 'headers'
      ? item.name.toLowerCase() === key.toLowerCase()
      : item.name === key)
  ))
}

function isRequired(row: ApiKeyValue): boolean {
  return Boolean(docFor(row)?.required)
}

function isInvalid(row: ApiKeyValue): boolean {
  const key = row.key.trim()
  return Boolean(key) && props.invalidKeys.includes(key)
}

function enumOptions(row: ApiKeyValue): string[] {
  const doc = docFor(row)
  if (!doc?.enum?.length) return []
  const options = doc.enum.slice()
  if (row.value && !options.includes(row.value)) options.unshift(row.value)
  return options
}

function setField(index: number, field: 'key' | 'value', value: string): void {
  const next = rows.value.map((item) => ({ ...item }))
  while (next.length <= index) {
    next.push({ key: '', value: '', enabled: true })
  }
  next[index][field] = value
  emitRows(next)
}

function onField(index: number, field: 'key' | 'value', event: Event): void {
  setField(index, field, (event.target as HTMLInputElement).value)
}

function onFieldSelect(index: number, value: string | number): void {
  setField(index, 'value', String(value))
}

function onToggle(index: number, event: Event): void {
  const row = displayRows.value[index]
  if (!row || isBlank(row)) return
  const enabled = (event.target as HTMLInputElement).checked
  const next = rows.value.map((item) => ({ ...item }))
  while (next.length <= index) {
    next.push({ key: '', value: '', enabled: true })
  }
  next[index].enabled = enabled
  emitRows(next)
}

function onRemove(index: number): void {
  if (index >= rows.value.length) return
  const next = rows.value.filter((_, current) => current !== index).map((item) => ({ ...item }))
  emitRows(next)
}
</script>

<template>
  <div class="ws-kv-editor overflow-hidden rounded-xl border border-black/[0.08] bg-white dark:border-white/10 dark:bg-white/[0.03]">
    <div
      class="ws-kv-head grid grid-cols-[24px_minmax(0,0.9fr)_minmax(0,1.3fr)_28px] items-center gap-1 border-b border-black/[0.06] bg-black/[0.025] px-2 py-1.5 text-[10px] font-medium uppercase tracking-[0.04em] text-[#52525b] dark:border-white/[0.08] dark:bg-white/[0.04] dark:text-[#a1a1a1]"
    >
      <span></span>
      <span class="truncate">{{ labels.key }}</span>
      <span class="truncate">{{ labels.value }}</span>
      <span></span>
    </div>
    <div class="ws-kv-rows">
      <div
        v-for="(row, index) in displayRows"
        :key="index"
        class="ws-kv-row border-b border-black/[0.06] last:border-b-0 dark:border-white/[0.06]"
      >
        <div
          class="grid grid-cols-[24px_minmax(0,0.9fr)_minmax(0,1.3fr)_28px] items-center gap-1 px-2"
          :class="[
            !row.enabled && !isBlank(row) ? 'opacity-45' : '',
            isInvalid(row) ? 'bg-[#dc2626]/[0.05]' : ''
          ]"
        >
          <Checkbox
            class="ws-kv-check h-3.5 w-3.5"
            :checked="row.enabled"
            :disabled="isBlank(row)"
            :aria-label="`启用${labels.key}`"
            @change="onToggle(index, $event)"
          />
          <span class="flex min-w-0 items-center">
            <span
              v-if="isRequired(row)"
              class="shrink-0 pl-1.5 text-[13px] font-semibold leading-none text-[#dc2626] dark:text-[#f87171]"
              title="必填参数"
              aria-label="必填"
            >*</span>
            <input
              :value="row.key"
              type="text"
              class="ws-kv-input h-8 min-w-0 border-0 bg-transparent px-1.5 text-[12px] text-[#18181b] outline-none placeholder:text-black/25 dark:text-[#ededed] dark:placeholder:text-white/25"
              :placeholder="labels.key"
              :aria-label="`${labels.key} ${index + 1}`"
              autocomplete="off"
              spellcheck="false"
              @input="onField(index, 'key', $event)"
            />
          </span>
          <Select
            v-if="enumOptions(row).length"
            class="ws-kv-select h-8 w-full min-w-0 rounded-md border-0 bg-transparent pl-1.5 pr-7 text-[12px] dark:bg-transparent"
            :class="isInvalid(row) ? 'bg-[#dc2626]/[0.06] ring-1 ring-inset ring-[#dc2626]/35' : ''"
            :model-value="row.value"
            :aria-label="`${labels.value} ${index + 1}`"
            @update:model-value="onFieldSelect(index, $event)"
          >
            <option value="">不传</option>
            <option v-for="option in enumOptions(row)" :key="option" :value="option">{{ option }}</option>
          </Select>
          <input
            v-else
            :value="row.value"
            type="text"
            class="ws-kv-input h-8 min-w-0 border-0 bg-transparent px-1.5 text-[12px] text-[#18181b] outline-none placeholder:text-black/25 dark:text-[#ededed] dark:placeholder:text-white/25"
            :class="isInvalid(row) ? 'rounded-md bg-[#dc2626]/[0.06] ring-1 ring-inset ring-[#dc2626]/35' : ''"
            :placeholder="labels.value"
            :aria-label="`${labels.value} ${index + 1}`"
            autocomplete="off"
            spellcheck="false"
            @input="onField(index, 'value', $event)"
          />
          <button
            type="button"
            class="inline-flex h-7 w-7 items-center justify-center rounded-md text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#dc2626] disabled:pointer-events-none disabled:opacity-0 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
            :disabled="isBlank(row)"
            :aria-label="`删除${labels.key}`"
            title="删除"
            @click="onRemove(index)"
          >
            <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            </svg>
          </button>
        </div>
        <p
          v-if="row.description"
          class="ws-kv-desc line-clamp-2 px-2 pb-2 pl-9 text-[11px] leading-snug text-[#a1a1aa] dark:text-[#a1a1a1]"
          :title="row.description"
        >{{ row.description }}</p>
      </div>
    </div>
  </div>
</template>
