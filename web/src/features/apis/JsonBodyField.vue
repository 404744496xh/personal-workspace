<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  arrayInnerType,
  deleteAtPath,
  getAtPath,
  isPlainObject,
  setAtPath
} from './bodySchema'
import type { BodyPath, BodySchemaField } from './bodySchema'

defineOptions({ name: 'JsonBodyField' })

const props = withDefaults(defineProps<{
  root: Record<string, unknown>
  path: BodyPath
  node: BodySchemaField
  missingPaths?: string[]
}>(), {
  missingPaths: () => []
})

type FieldKind = 'scalar' | 'select' | 'raw' | 'object' | 'array-object' | 'array-scalar' | 'array-raw'

const currentValue = computed(() => getAtPath(props.root, props.path))
const invalid = computed(() => props.missingPaths.includes(props.path.join('.')))
const lowerType = computed(() => (props.node.type || '').trim().toLowerCase())
const arrayField = computed(() => lowerType.value.startsWith('array'))
const innerType = computed(() => arrayInnerType(props.node.type || ''))
const innerLower = computed(() => innerType.value.trim().toLowerCase())
const innerNumeric = computed(() => (
  innerLower.value.startsWith('integer') || innerLower.value.startsWith('number')
))

const enumOptions = computed(() => {
  if (props.node.enum?.length) return props.node.enum.slice()
  if (lowerType.value.startsWith('boolean')) return ['true', 'false']
  return []
})

const fieldKind = computed<FieldKind>(() => {
  if (arrayField.value) {
    if (props.node.children.length) return 'array-object'
    if (
      innerLower.value.startsWith('object')
      || innerLower.value.startsWith('map')
      || innerLower.value.startsWith('array')
    ) {
      return 'array-raw'
    }
    return 'array-scalar'
  }
  if (props.node.children.length) return 'object'
  if (lowerType.value.startsWith('object') || lowerType.value.startsWith('map')) return 'raw'
  if (enumOptions.value.length) return 'select'
  return 'scalar'
})

const isNumeric = computed(() => (
  lowerType.value.startsWith('integer') || lowerType.value.startsWith('number')
))

const inputValue = ref('')
const rawText = ref('')
const error = ref('')
const expanded = ref(true)
const itemErrors = ref<Record<number, string>>({})

const selectOptions = computed(() => {
  const options = enumOptions.value.slice()
  const value = currentValue.value
  if (value !== undefined && value !== null && String(value) !== '' && !options.includes(String(value))) {
    options.unshift(String(value))
  }
  return options
})

const selectValue = computed(() => {
  const value = currentValue.value
  return value === undefined || value === null ? '' : String(value)
})

const rawRows = computed(() => {
  const lines = rawText.value ? rawText.value.split('\n').length : 0
  return Math.min(10, Math.max(2, lines))
})

const descriptionClampClass = computed(() => {
  if (fieldKind.value === 'raw' || fieldKind.value === 'array-raw') return 'line-clamp-[10]'
  if (fieldKind.value === 'object' || fieldKind.value.startsWith('array')) return 'line-clamp-4'
  return 'line-clamp-2'
})

const items = computed<unknown[]>(() => {
  const value = currentValue.value
  return Array.isArray(value) ? value : []
})

const itemSelectOptions = computed(() => {
  if (props.node.enum?.length) return props.node.enum.slice()
  if (innerLower.value.startsWith('boolean')) return ['true', 'false']
  return []
})

function parseScalarValue(text: string, type: string): { ok: boolean; value?: unknown; error?: string } {
  const lower = (type || '').trim().toLowerCase()
  if (lower.startsWith('boolean')) {
    const normalized = text.trim().toLowerCase()
    if (normalized === 'true') return { ok: true, value: true }
    if (normalized === 'false') return { ok: true, value: false }
    return { ok: false, error: '请填 true 或 false' }
  }
  if (lower.startsWith('integer')) {
    const trimmed = text.trim()
    if (/^[+-]?\d+$/.test(trimmed) && Number.isSafeInteger(Number(trimmed))) {
      return { ok: true, value: Number(trimmed) }
    }
    return { ok: false, error: '请填整数' }
  }
  if (lower.startsWith('number')) {
    const trimmed = text.trim()
    const number = Number(trimmed)
    if (trimmed !== '' && Number.isFinite(number)) return { ok: true, value: number }
    return { ok: false, error: '请填数字' }
  }
  return { ok: true, value: text }
}

function safeParseJson(text: string): { ok: boolean; value?: unknown } {
  const trimmed = text.trim()
  if (!trimmed) return { ok: true, value: undefined }
  try {
    return { ok: true, value: JSON.parse(trimmed) }
  } catch {
    return { ok: false }
  }
}

function syncRaw(value: unknown): void {
  if (value === undefined || value === null) {
    if (rawText.value !== '') rawText.value = ''
    error.value = ''
    return
  }
  const local = safeParseJson(rawText.value)
  if (local.ok && local.value !== undefined) {
    try {
      if (JSON.stringify(local.value) === JSON.stringify(value)) return
    } catch {
      // fall through and resync
    }
  }
  try {
    rawText.value = JSON.stringify(value, null, 2)
  } catch {
    rawText.value = ''
  }
  error.value = ''
}

watch(
  [currentValue, fieldKind],
  ([value, kind]) => {
    if (kind === 'raw' || kind === 'array-raw') {
      syncRaw(value)
      return
    }
    if (kind !== 'scalar') return
    const next = value === undefined || value === null ? '' : String(value)
    if (isNumeric.value && inputValue.value.trim() !== '' && Number(inputValue.value) === value) return
    inputValue.value = next
    error.value = ''
  },
  { immediate: true }
)

function onScalarInput(event: Event): void {
  const raw = (event.target as HTMLInputElement).value
  inputValue.value = raw
  error.value = ''
  if (raw.trim() === '') {
    deleteAtPath(props.root, props.path)
    return
  }
  const parsed = parseScalarValue(raw, props.node.type)
  if (!parsed.ok) {
    error.value = parsed.error || '格式不正确'
    return
  }
  setAtPath(props.root, props.path, parsed.value)
}

function onSelectChange(event: Event): void {
  const raw = (event.target as HTMLSelectElement).value
  error.value = ''
  if (!raw) {
    deleteAtPath(props.root, props.path)
    return
  }
  const parsed = parseScalarValue(raw, props.node.type)
  if (!parsed.ok) {
    error.value = parsed.error || '请选择有效值'
    return
  }
  setAtPath(props.root, props.path, parsed.value)
}

function onRawInput(event: Event): void {
  const raw = (event.target as HTMLTextAreaElement).value
  rawText.value = raw
  error.value = ''
  if (!raw.trim()) {
    deleteAtPath(props.root, props.path)
    return
  }
  try {
    const parsed: unknown = JSON.parse(raw)
    if (fieldKind.value === 'array-raw' && !Array.isArray(parsed)) {
      error.value = '数组需为合法 JSON 数组'
      return
    }
    if (fieldKind.value === 'raw' && !isPlainObject(parsed)) {
      error.value = '对象需为合法 JSON 对象'
      return
    }
    setAtPath(props.root, props.path, parsed)
  } catch {
    error.value = fieldKind.value === 'array-raw' ? '数组需为合法 JSON 数组' : '对象需为合法 JSON 对象'
  }
}

function addItem(): void {
  const existing = Array.isArray(currentValue.value) ? currentValue.value : []
  let item: unknown = ''
  if (fieldKind.value === 'array-object') {
    item = {}
  } else if (innerLower.value.startsWith('boolean')) {
    item = false
  } else if (innerNumeric.value) {
    item = 0
  }
  setAtPath(props.root, props.path, [...existing, item])
}

function removeItem(index: number): void {
  const next = items.value.slice()
  next.splice(index, 1)
  const nextErrors: Record<number, string> = {}
  Object.entries(itemErrors.value).forEach(([key, message]) => {
    const current = Number(key)
    if (current < index) nextErrors[current] = message
    else if (current > index) nextErrors[current - 1] = message
  })
  itemErrors.value = nextErrors
  if (!next.length) {
    deleteAtPath(props.root, props.path)
    return
  }
  setAtPath(props.root, props.path, next)
}

function itemText(index: number): string {
  const item = items.value[index]
  return item === undefined || item === null ? '' : String(item)
}

function itemSelectValue(index: number): string {
  return itemText(index)
}

function onArrayItemInput(index: number, event: Event): void {
  const raw = (event.target as HTMLInputElement | HTMLSelectElement).value
  const next = items.value.slice()
  const type = innerType.value === 'auto' ? 'string' : innerType.value
  const parsed = raw.trim() === ''
    ? { ok: true, value: '' }
    : parseScalarValue(raw, type)
  if (!parsed.ok) {
    itemErrors.value = { ...itemErrors.value, [index]: parsed.error || '格式不正确' }
    return
  }
  const nextErrors = { ...itemErrors.value }
  delete nextErrors[index]
  itemErrors.value = nextErrors
  next[index] = parsed.value
  setAtPath(props.root, props.path, next)
}

function removeField(): void {
  deleteAtPath(props.root, props.path)
}
</script>

<template>
  <div class="ws-body-field">
    <!-- 标量 / 枚举 / 自由 JSON -->
    <div
      v-if="fieldKind === 'scalar' || fieldKind === 'select' || fieldKind === 'raw' || fieldKind === 'array-raw'"
      class="ws-body-row grid grid-cols-[minmax(0,1.05fr)_minmax(0,1.4fr)_28px] items-start gap-1 border-b border-black/[0.06] px-2 py-1 last:border-b-0 dark:border-white/[0.06]"
      :class="invalid ? 'bg-[#dc2626]/[0.05]' : ''"
    >
      <div class="min-w-0 px-1 py-0.5">
        <div class="flex min-w-0 flex-wrap items-center gap-1">
          <span class="break-all font-mono text-[12px] font-medium text-[#18181b] dark:text-[#ededed]">{{ node.name }}</span>
          <span
            v-if="node.type && node.type !== 'auto'"
            class="rounded bg-black/[0.05] px-1 py-0.5 font-mono text-[10px] leading-none text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]"
          >{{ node.type }}</span>
          <span
            v-if="node.required"
            class="rounded bg-[#dc2626]/10 px-1 py-0.5 text-[10px] font-medium leading-none text-[#b91c1c] dark:bg-[#f87171]/15 dark:text-[#fca5a5]"
          >必填</span>
        </div>
        <p
          v-if="node.description"
          class="mt-0.5 whitespace-pre-wrap break-words px-1 text-[11px] leading-snug text-[#52525b] dark:text-[#a1a1a1]"
          :class="descriptionClampClass"
          :title="node.description"
        >{{ node.description }}</p>
      </div>

      <div class="min-w-0 px-1 py-0.5">
        <select
          v-if="fieldKind === 'select'"
          class="ws-body-value h-8 w-full min-w-0 cursor-pointer rounded-lg border border-black/[0.08] bg-white px-2 text-[12px] text-[#18181b] outline-none transition-[border-color,box-shadow] focus:border-black/20 focus:ring-[3px] focus:ring-black/10 dark:border-white/10 dark:bg-white/[0.05] dark:text-[#ededed]"
          :class="invalid ? 'border-[#dc2626]/50 bg-[#dc2626]/[0.05] focus:border-[#dc2626]/60 focus:ring-[#dc2626]/10 dark:border-[#f87171]/50' : ''"
          :value="selectValue"
          :aria-label="`${node.name} 的值`"
          @change="onSelectChange"
        >
          <option value="">不传</option>
          <option v-for="option in selectOptions" :key="option" :value="option">{{ option }}</option>
        </select>
        <textarea
          v-else-if="fieldKind === 'raw' || fieldKind === 'array-raw'"
          class="ws-body-value ws-body-json block w-full min-w-0 resize-y rounded-lg border border-black/[0.08] bg-white px-2 py-1.5 font-mono text-[12px] leading-relaxed text-[#18181b] outline-none transition-[border-color,box-shadow] placeholder:text-black/25 focus:border-black/20 focus:ring-[3px] focus:ring-black/10 dark:border-white/10 dark:bg-white/[0.05] dark:text-[#ededed] dark:placeholder:text-white/25"
          :class="error || invalid
            ? 'border-[#dc2626]/50 focus:border-[#dc2626]/60 focus:ring-[#dc2626]/10 dark:border-[#f87171]/50'
            : ''"
          :rows="rawRows"
          :value="rawText"
          :placeholder="fieldKind === 'array-raw' ? 'JSON 数组' : 'JSON 对象'"
          :aria-label="`${node.name} 的值`"
          autocomplete="off"
          spellcheck="false"
          @input="onRawInput"
        ></textarea>
        <input
          v-else
          class="ws-body-value h-8 w-full min-w-0 rounded-lg border border-black/[0.08] bg-white px-2 text-[12px] text-[#18181b] outline-none transition-[border-color,box-shadow] placeholder:text-black/25 focus:border-black/20 focus:ring-[3px] focus:ring-black/10 dark:border-white/10 dark:bg-white/[0.05] dark:text-[#ededed] dark:placeholder:text-white/25"
          :class="error || invalid
            ? 'border-[#dc2626]/50 focus:border-[#dc2626]/60 focus:ring-[#dc2626]/10 dark:border-[#f87171]/50'
            : ''"
          :type="isNumeric ? 'number' : 'text'"
          :step="lowerType.startsWith('integer') ? '1' : isNumeric ? 'any' : undefined"
          :value="inputValue"
          :placeholder="node.example || node.default || '留空不传'"
          :aria-label="`${node.name} 的值`"
          autocomplete="off"
          spellcheck="false"
          @input="onScalarInput"
        />
        <p
          v-if="error"
          class="mt-0.5 px-1 text-[10px] leading-snug text-[#dc2626] dark:text-[#f87171]"
          role="alert"
        >{{ error }}</p>
      </div>

      <button
        v-if="node.extra"
        type="button"
        class="inline-flex h-7 w-7 items-center justify-center rounded-md text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#dc2626] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
        aria-label="删除字段"
        title="删除字段"
        @click="removeField"
      >
        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
        </svg>
      </button>
      <span v-else></span>
    </div>

    <!-- 对象分组 -->
    <template v-else-if="fieldKind === 'object'">
      <div
        class="ws-body-row grid grid-cols-[minmax(0,1.05fr)_minmax(0,1.4fr)_28px] items-start gap-1 border-b border-black/[0.06] px-2 py-1 dark:border-white/[0.06]"
        :class="invalid ? 'bg-[#dc2626]/[0.05]' : ''"
      >
        <div class="flex min-w-0 items-start gap-1 px-1 py-0.5">
          <button
            type="button"
            class="mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
            :title="expanded ? '收起子字段' : '展开子字段'"
            :aria-expanded="expanded"
            @click="expanded = !expanded"
          >
            <svg class="h-3 w-3 transition-transform" :class="expanded ? '' : '-rotate-90'" viewBox="0 0 12 12" fill="none" aria-hidden="true">
              <path d="M2.5 4.5L6 8l3.5-3.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </button>
          <div class="min-w-0">
            <div class="flex min-w-0 flex-wrap items-center gap-1">
              <span class="break-all font-mono text-[12px] font-medium text-[#18181b] dark:text-[#ededed]">{{ node.name }}</span>
              <span
                v-if="node.type && node.type !== 'auto'"
                class="rounded bg-black/[0.05] px-1 py-0.5 font-mono text-[10px] leading-none text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]"
              >{{ node.type }}</span>
              <span
                v-if="node.required"
                class="rounded bg-[#dc2626]/10 px-1 py-0.5 text-[10px] font-medium leading-none text-[#b91c1c] dark:bg-[#f87171]/15 dark:text-[#fca5a5]"
              >必填</span>
            </div>
            <p
              v-if="node.description"
              class="mt-0.5 whitespace-pre-wrap break-words text-[11px] leading-snug text-[#52525b] dark:text-[#a1a1a1]"
              :class="descriptionClampClass"
              :title="node.description"
            >{{ node.description }}</p>
          </div>
        </div>
        <div class="px-1 py-1 text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
          {{ node.children.length }} 个字段
        </div>
        <button
          v-if="node.extra"
          type="button"
          class="inline-flex h-7 w-7 items-center justify-center rounded-md text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#dc2626] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
          aria-label="删除字段"
          title="删除字段"
          @click="removeField"
        >
          <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
          </svg>
        </button>
        <span v-else></span>
      </div>
      <div
        v-if="expanded"
        class="ml-2.5 border-l border-black/[0.07] pl-2.5 dark:border-white/[0.08]"
      >
        <JsonBodyField
          v-for="child in node.children"
          :key="child.name"
          :root="root"
          :path="[...path, child.name]"
          :node="child"
          :missing-paths="missingPaths"
        />
      </div>
    </template>

    <!-- 数组 -->
    <template v-else>
      <div
        class="ws-body-row grid grid-cols-[minmax(0,1.05fr)_minmax(0,1.4fr)_28px] items-start gap-1 border-b border-black/[0.06] px-2 py-1 dark:border-white/[0.06]"
        :class="invalid ? 'bg-[#dc2626]/[0.05]' : ''"
      >
        <div class="flex min-w-0 items-start gap-1 px-1 py-0.5">
          <button
            type="button"
            class="mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
            :title="expanded ? '收起数组项' : '展开数组项'"
            :aria-expanded="expanded"
            @click="expanded = !expanded"
          >
            <svg class="h-3 w-3 transition-transform" :class="expanded ? '' : '-rotate-90'" viewBox="0 0 12 12" fill="none" aria-hidden="true">
              <path d="M2.5 4.5L6 8l3.5-3.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </button>
          <div class="min-w-0">
            <div class="flex min-w-0 flex-wrap items-center gap-1">
              <span class="break-all font-mono text-[12px] font-medium text-[#18181b] dark:text-[#ededed]">{{ node.name }}</span>
              <span
                v-if="node.type && node.type !== 'auto'"
                class="rounded bg-black/[0.05] px-1 py-0.5 font-mono text-[10px] leading-none text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]"
              >{{ node.type }}</span>
              <span
                v-if="node.required"
                class="rounded bg-[#dc2626]/10 px-1 py-0.5 text-[10px] font-medium leading-none text-[#b91c1c] dark:bg-[#f87171]/15 dark:text-[#fca5a5]"
              >必填</span>
            </div>
            <p
              v-if="node.description"
              class="mt-0.5 whitespace-pre-wrap break-words text-[11px] leading-snug text-[#52525b] dark:text-[#a1a1a1]"
              :class="descriptionClampClass"
              :title="node.description"
            >{{ node.description }}</p>
          </div>
        </div>
        <div class="flex min-w-0 flex-wrap items-center gap-2 px-1 py-1">
          <span class="text-[11px] tabular-nums text-[#a1a1aa] dark:text-[#a1a1a1]">{{ items.length }} 项</span>
          <button
            type="button"
            class="rounded-md border border-black/[0.08] px-2 py-0.5 text-[11px] font-medium text-[#52525b] transition-colors hover:bg-black/[0.04] hover:text-[#18181b] dark:border-white/10 dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
            @click="addItem"
          >+ 添加一项</button>
        </div>
        <button
          v-if="node.extra"
          type="button"
          class="inline-flex h-7 w-7 items-center justify-center rounded-md text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#dc2626] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
          aria-label="删除字段"
          title="删除字段"
          @click="removeField"
        >
          <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
          </svg>
        </button>
        <span v-else></span>
      </div>

      <div
        v-if="expanded"
        class="ml-2.5 border-l border-black/[0.07] pl-2.5 dark:border-white/[0.08]"
      >
        <template v-if="fieldKind === 'array-object'">
          <p
            v-if="!items.length"
            class="px-2 py-2 text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]"
          >暂无数组项，点击「添加一项」开始填写。</p>
          <div
            v-for="(item, index) in items"
            :key="index"
            class="ws-body-array-item my-1 overflow-hidden rounded-lg border border-black/[0.08] dark:border-white/[0.09]"
          >
            <div class="flex items-center gap-2 border-b border-black/[0.06] bg-black/[0.02] px-2 py-1 dark:border-white/[0.07] dark:bg-white/[0.03]">
              <span class="text-[11px] font-medium text-[#52525b] dark:text-[#a1a1a1]">第 {{ index + 1 }} 项</span>
              <button
                type="button"
                class="ml-auto rounded-md px-1.5 py-0.5 text-[11px] text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#dc2626] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
                title="删除这一项"
                @click="removeItem(index)"
              >删除</button>
            </div>
            <JsonBodyField
              v-for="child in node.children"
              :key="child.name"
              :root="root"
              :path="[...path, index, child.name]"
              :node="child"
              :missing-paths="missingPaths"
            />
          </div>
        </template>

        <template v-else>
          <div
            v-for="(item, index) in items"
            :key="index"
            class="ws-body-row grid grid-cols-[minmax(0,1.05fr)_minmax(0,1.4fr)_28px] items-start gap-1 border-b border-black/[0.06] px-2 py-1 last:border-b-0 dark:border-white/[0.06]"
          >
            <div class="px-1 py-1.5 font-mono text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
              #{{ index + 1 }}
            </div>
            <div class="min-w-0 px-1 py-0.5">
              <select
                v-if="itemSelectOptions.length"
                class="ws-body-value h-8 w-full min-w-0 cursor-pointer rounded-lg border border-black/[0.08] bg-white px-2 text-[12px] text-[#18181b] outline-none transition-[border-color,box-shadow] focus:border-black/20 focus:ring-[3px] focus:ring-black/10 dark:border-white/10 dark:bg-white/[0.05] dark:text-[#ededed]"
                :value="itemSelectValue(index)"
                :aria-label="`${node.name} 第 ${index + 1} 项`"
                @change="onArrayItemInput(index, $event)"
              >
                <option value="">未选择</option>
                <option v-for="option in itemSelectOptions" :key="option" :value="option">{{ option }}</option>
              </select>
              <input
                v-else
                class="ws-body-value h-8 w-full min-w-0 rounded-lg border border-black/[0.08] bg-white px-2 text-[12px] text-[#18181b] outline-none transition-[border-color,box-shadow] placeholder:text-black/25 focus:border-black/20 focus:ring-[3px] focus:ring-black/10 dark:border-white/10 dark:bg-white/[0.05] dark:text-[#ededed] dark:placeholder:text-white/25"
                :class="itemErrors[index]
                  ? 'border-[#dc2626]/50 focus:border-[#dc2626]/60 focus:ring-[#dc2626]/10 dark:border-[#f87171]/50'
                  : ''"
                :type="innerNumeric ? 'number' : 'text'"
                :step="innerLower.startsWith('integer') ? '1' : innerNumeric ? 'any' : undefined"
                :value="itemText(index)"
                :placeholder="innerNumeric ? '数字' : '留空不传'"
                :aria-label="`${node.name} 第 ${index + 1} 项`"
                autocomplete="off"
                spellcheck="false"
                @input="onArrayItemInput(index, $event)"
              />
              <p
                v-if="itemErrors[index]"
                class="mt-0.5 px-1 text-[10px] leading-snug text-[#dc2626] dark:text-[#f87171]"
                role="alert"
              >{{ itemErrors[index] }}</p>
            </div>
            <button
              type="button"
              class="inline-flex h-7 w-7 items-center justify-center rounded-md text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#dc2626] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
              aria-label="删除这一项"
              title="删除这一项"
              @click="removeItem(index)"
            >
              <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
              </svg>
            </button>
          </div>
          <p
            v-if="!items.length"
            class="px-2 py-2 text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]"
          >暂无数组项，点击「添加一项」开始填写。</p>
        </template>
      </div>
    </template>
  </div>
</template>
