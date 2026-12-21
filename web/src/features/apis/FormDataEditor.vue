<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { ApiDocField, ApiFormField, SelectedFormFile } from './types'

const props = withDefaults(defineProps<{
  modelValue: ApiFormField[]
  fields?: ApiDocField[]
  invalidKeys?: string[]
}>(), {
  fields: () => [],
  invalidKeys: () => []
})

const emit = defineEmits<{
  'update:modelValue': [value: ApiFormField[]]
  'files-change': [files: SelectedFormFile[]]
}>()

const rows = ref<ApiFormField[]>(copy(props.modelValue))
const selected = new Map<number, File>()
const fileInput = ref<HTMLInputElement | null>(null)
let pendingIndex: number | null = null

function copy(items: ApiFormField[]): ApiFormField[] {
  return (items ?? []).map((item) => ({
    key: item.key ?? '',
    value: item.value ?? '',
    enabled: item.enabled !== false,
    kind: item.kind === 'file' ? 'file' : 'text',
    description: item.description ?? ''
  }))
}

function isBlank(row: ApiFormField): boolean {
  return !row.key.trim() && !row.value
}

function docFor(row: ApiFormField): ApiDocField | undefined {
  const key = row.key.trim()
  if (!key) return undefined
  return (props.fields ?? []).find((item) => item.name === key)
}

function isRequired(row: ApiFormField): boolean {
  return Boolean(docFor(row)?.required)
}

function isInvalid(row: ApiFormField): boolean {
  const key = row.key.trim()
  return Boolean(key) && props.invalidKeys.includes(key)
}

function descriptionOf(row: ApiFormField): string {
  return row.description || docFor(row)?.description || ''
}

watch(
  () => props.modelValue,
  (value) => {
    const next = copy(value)
    if (JSON.stringify(next) === JSON.stringify(rows.value)) return
    rows.value = next
    for (const index of [...selected.keys()]) {
      if (index >= next.length) selected.delete(index)
    }
  },
  { deep: true }
)

const displayRows = computed<ApiFormField[]>(() => {
  const list = rows.value
  const last = list[list.length - 1]
  if (!last || !isBlank(last)) {
    return [...list, { key: '', value: '', enabled: false, kind: 'text' }]
  }
  return list
})

function emitFiles(): void {
  emit('files-change', [...selected.entries()].map(([index, file]) => ({ index, file })))
}

function emitRows(next: ApiFormField[]): void {
  rows.value = next
  emit('update:modelValue', next.map((item) => ({ ...item })))
}

function ensureRows(index: number): ApiFormField[] {
  const next = rows.value.map((item) => ({ ...item }))
  while (next.length <= index) {
    next.push({ key: '', value: '', enabled: true, kind: 'text' })
  }
  return next
}

function onField(index: number, field: 'key' | 'value', event: Event): void {
  const value = (event.target as HTMLInputElement).value
  const next = ensureRows(index)
  next[index][field] = value
  if (isBlank(rows.value[index] ?? { key: '', value: '', enabled: false, kind: 'text' })) {
    next[index].enabled = true
  }
  emitRows(next)
}

function onKindToggle(index: number): void {
  const next = ensureRows(index)
  const current = displayRows.value[index]
  const nextKind = current?.kind === 'file' ? 'text' : 'file'
  next[index].kind = nextKind
  if (isBlank(rows.value[index] ?? { key: '', value: '', enabled: false, kind: 'text' })) {
    next[index].enabled = true
  }
  if (nextKind === 'text') {
    selected.delete(index)
    emitFiles()
  }
  emitRows(next)
}

function onToggle(index: number, event: Event): void {
  const row = displayRows.value[index]
  if (!row || isBlank(row)) return
  const next = ensureRows(index)
  next[index].enabled = (event.target as HTMLInputElement).checked
  emitRows(next)
}

function onRemove(index: number): void {
  if (index >= rows.value.length) return
  const next = rows.value
    .filter((_, current) => current !== index)
    .map((item) => ({ ...item }))
  const oldFiles = [...selected.entries()]
  selected.clear()
  for (const [fileIndex, file] of oldFiles) {
    if (fileIndex === index) continue
    selected.set(fileIndex > index ? fileIndex - 1 : fileIndex, file)
  }
  emitRows(next)
  emitFiles()
}

function pickFile(index: number): void {
  pendingIndex = index
  fileInput.value?.click()
}

function onFilePicked(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || pendingIndex === null) return
  const index = pendingIndex
  pendingIndex = null
  const next = ensureRows(index)
  next[index].kind = 'file'
  next[index].value = file.name
  next[index].enabled = true
  selected.set(index, file)
  emitRows(next)
  emitFiles()
}
</script>

<template>
  <div>
    <input ref="fileInput" type="file" class="hidden" @change="onFilePicked" />
    <div class="ws-kv-editor overflow-hidden rounded-xl border border-black/[0.08] bg-white dark:border-white/10 dark:bg-white/[0.03]">
      <div
        class="ws-kv-head grid grid-cols-[24px_54px_minmax(0,0.9fr)_minmax(0,1.3fr)_28px] items-center gap-1 border-b border-black/[0.06] bg-black/[0.025] px-2 py-1.5 text-[10px] font-medium uppercase tracking-[0.04em] text-[#52525b] dark:border-white/[0.08] dark:bg-white/[0.04] dark:text-[#a1a1a1]"
      >
        <span></span>
        <span>类型</span>
        <span class="truncate">字段名</span>
        <span class="truncate">字段值 / 文件</span>
        <span></span>
      </div>
      <div class="ws-kv-rows">
        <div
          v-for="(row, index) in displayRows"
          :key="index"
          class="ws-kv-row border-b border-black/[0.06] last:border-b-0 dark:border-white/[0.06]"
        >
          <div
            class="grid grid-cols-[24px_54px_minmax(0,0.9fr)_minmax(0,1.3fr)_28px] items-center gap-1 px-2"
            :class="[
              !row.enabled && !isBlank(row) ? 'opacity-45' : '',
              isInvalid(row) ? 'bg-[#dc2626]/[0.05]' : ''
            ]"
          >
            <input
              type="checkbox"
              class="ws-kv-check h-3.5 w-3.5 accent-[#18181b] dark:accent-[#ededed]"
              :checked="row.enabled"
              :disabled="isBlank(row)"
              :aria-label="`启用表单字段 ${index + 1}`"
              @change="onToggle(index, $event)"
            />
            <button
              type="button"
              class="h-7 rounded-md bg-black/[0.05] text-[10px] font-medium text-[#52525b] transition-colors hover:bg-black/[0.08] dark:bg-white/[0.08] dark:text-[#a1a1a1] dark:hover:bg-white/[0.12]"
              :title="row.kind === 'file' ? '切换为文本字段' : '切换为文件字段'"
              :aria-label="row.kind === 'file' ? '切换为文本字段' : '切换为文件字段'"
              @click="onKindToggle(index)"
            >{{ row.kind === 'file' ? '文件' : '文本' }}</button>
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
                placeholder="字段名"
                :aria-label="`表单字段名 ${index + 1}`"
                autocomplete="off"
                spellcheck="false"
                @input="onField(index, 'key', $event)"
              />
            </span>
            <template v-if="row.kind === 'file'">
              <div
                class="flex min-w-0 items-center gap-1.5 py-1"
                :class="isInvalid(row) ? 'rounded-lg bg-[#dc2626]/[0.06] px-1 ring-1 ring-inset ring-[#dc2626]/35' : ''"
              >
                <button
                  type="button"
                  class="h-7 shrink-0 rounded-md border border-black/[0.08] bg-white px-2 text-[11px] text-[#18181b] transition-colors hover:bg-black/[0.04] dark:border-white/10 dark:bg-white/[0.05] dark:text-[#ededed] dark:hover:bg-white/[0.09]"
                  @click="pickFile(index)"
                >选择文件</button>
                <span
                  class="min-w-0 flex-1 truncate text-[11px]"
                  :class="selected.get(index) || row.value ? 'text-[#52525b] dark:text-[#a1a1a1]' : 'text-[#a1a1aa] dark:text-[#a1a1a1]'"
                  :title="selected.get(index)?.name || row.value"
                >{{ selected.get(index)?.name || (row.value ? `${row.value}（需重新选择）` : '未选择') }}</span>
              </div>
            </template>
            <template v-else>
              <input
                :value="row.value"
                type="text"
                class="ws-kv-input h-8 min-w-0 border-0 bg-transparent px-1.5 text-[12px] text-[#18181b] outline-none placeholder:text-black/25 dark:text-[#ededed] dark:placeholder:text-white/25"
                :class="isInvalid(row) ? 'rounded-md bg-[#dc2626]/[0.06] ring-1 ring-inset ring-[#dc2626]/35' : ''"
                placeholder="字段值"
                :aria-label="`表单字段值 ${index + 1}`"
                autocomplete="off"
                spellcheck="false"
                @input="onField(index, 'value', $event)"
              />
            </template>
            <button
              type="button"
              class="inline-flex h-7 w-7 items-center justify-center rounded-md text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#dc2626] disabled:pointer-events-none disabled:opacity-0 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
              :disabled="isBlank(row)"
              aria-label="删除表单字段"
              title="删除"
              @click="onRemove(index)"
            >
              <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
              </svg>
            </button>
          </div>
          <p
            v-if="descriptionOf(row)"
            class="ws-kv-desc line-clamp-2 px-2 pb-2 pl-[94px] text-[11px] leading-snug text-[#a1a1aa] dark:text-[#a1a1a1]"
            :title="descriptionOf(row)"
          >{{ descriptionOf(row) }}</p>
        </div>
      </div>
    </div>
  </div>
</template>
