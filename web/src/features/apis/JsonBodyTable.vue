<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import JsonBodyField from './JsonBodyField.vue'
import {
  buildBodySchema,
  isPlainObject,
  nodeFromValue,
  setAtPath
} from './bodySchema'
import type { BodySchemaField } from './bodySchema'
import type { ApiDocField } from './types'

const props = withDefaults(defineProps<{
  modelValue: string
  fields?: ApiDocField[]
  missingPaths?: string[]
}>(), {
  fields: () => [],
  missingPaths: () => []
})

const emit = defineEmits<{
  'update:modelValue': [value: string]
  'view-raw': []
}>()

const draft = ref<Record<string, unknown>>({})
const externalError = ref('')
const newFieldName = ref('')
const newFieldValue = ref('')
let lastEmitted = ''

const schema = computed(() => buildBodySchema(props.fields))
const schemaNames = computed(() => new Set(schema.value.map((node) => node.name)))
const extraNodes = computed<BodySchemaField[]>(() => {
  const known = schemaNames.value
  return Object.keys(draft.value)
    .filter((key) => !known.has(key))
    .map((key) => nodeFromValue(key, draft.value[key]))
})

function sanitize(value: unknown): unknown {
  if (Array.isArray(value)) {
    const result: unknown[] = []
    for (const item of value) {
      const cleaned = sanitize(item)
      if (cleaned === undefined) continue
      if (typeof cleaned === 'string' && cleaned === '') continue
      result.push(cleaned)
    }
    return result
  }
  if (isPlainObject(value)) {
    const out: Record<string, unknown> = {}
    for (const [key, child] of Object.entries(value)) {
      const cleaned = sanitize(child)
      if (cleaned === undefined) continue
      if (typeof cleaned === 'string' && cleaned === '') continue
      out[key] = cleaned
    }
    return out
  }
  if (typeof value === 'string' && value === '') return undefined
  return value
}

function serialize(): string {
  return JSON.stringify(sanitize(draft.value) ?? {}, null, 2)
}

function loadFromModel(text: string): void {
  externalError.value = ''
  newFieldName.value = ''
  newFieldValue.value = ''
  if (!text.trim()) {
    draft.value = {}
    lastEmitted = serialize()
    return
  }
  let parsed: unknown
  try {
    parsed = JSON.parse(text)
  } catch {
    draft.value = {}
    externalError.value = '当前请求体不是合法 JSON，请切回源码修正后再使用表格。'
    return
  }
  if (!isPlainObject(parsed)) {
    draft.value = {}
    externalError.value = '表格视图仅支持 JSON 对象请求体，请切回源码编辑。'
    return
  }
  draft.value = parsed
  lastEmitted = serialize()
}

loadFromModel(props.modelValue)

watch(
  () => props.modelValue,
  (value) => {
    if (value === lastEmitted) return
    loadFromModel(value)
  }
)

watch(
  () => props.fields,
  () => {
    loadFromModel(props.modelValue)
  },
  { deep: true }
)

watch(
  draft,
  () => {
    if (externalError.value) return
    const text = serialize()
    if (text === lastEmitted) return
    lastEmitted = text
    emit('update:modelValue', text)
  },
  { deep: true }
)

function addCustomField(): void {
  const name = newFieldName.value.trim()
  if (!name) return
  const raw = newFieldValue.value
  let value: unknown = raw
  if (raw.trim() !== '') {
    try {
      value = JSON.parse(raw)
    } catch {
      value = raw
    }
  }
  setAtPath(draft.value, [name], value)
  newFieldName.value = ''
  newFieldValue.value = ''
}

function clearValues(): void {
  draft.value = {}
}

defineExpose({ clearValues })
</script>

<template>
  <div class="ws-body-table mt-2 flex min-h-[160px] min-w-0 flex-1 flex-col overflow-hidden rounded-xl border border-black/[0.08] bg-white dark:border-white/10 dark:bg-white/[0.03]">
    <div
      v-if="externalError"
      class="flex flex-1 flex-col items-center justify-center gap-2.5 px-4 py-8 text-center"
    >
      <p class="max-w-[360px] text-[12px] leading-relaxed text-[#dc2626] dark:text-[#f87171]">{{ externalError }}</p>
      <button
        type="button"
        class="h-8 rounded-lg border border-black/[0.08] px-3 text-[12px] font-medium text-[#52525b] transition-colors hover:bg-black/[0.04] hover:text-[#18181b] dark:border-white/10 dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
        @click="emit('view-raw')"
      >切到源码编辑</button>
    </div>
    <template v-else>
      <div class="ws-body-table-head grid shrink-0 grid-cols-[minmax(0,1.05fr)_minmax(0,1.4fr)_28px] items-center gap-1 border-b border-black/[0.06] bg-black/[0.025] px-2 py-1.5 text-[10px] font-medium uppercase tracking-[0.04em] text-[#52525b] dark:border-white/[0.08] dark:bg-white/[0.02] dark:text-[#a1a1a1]">
        <span class="px-1">字段</span>
        <span class="px-1">值</span>
        <span></span>
      </div>
      <div class="min-h-0 flex-1 overflow-y-auto overscroll-contain">
        <JsonBodyField
          v-for="node in schema"
          :key="node.name"
          :root="draft"
          :path="[node.name]"
          :node="node"
          :missing-paths="missingPaths"
        />
        <JsonBodyField
          v-for="node in extraNodes"
          :key="`extra:${node.name}`"
          :root="draft"
          :path="[node.name]"
          :node="node"
          :missing-paths="missingPaths"
        />
        <div class="ws-body-row grid grid-cols-[minmax(0,1.05fr)_minmax(0,1.4fr)_28px] items-start gap-1 px-2 py-1">
          <div class="min-w-0 px-1 py-0.5">
            <input
              v-model="newFieldName"
              class="ws-body-input h-8 w-full min-w-0 rounded-lg border border-transparent bg-transparent px-1.5 font-mono text-[12px] text-[#18181b] outline-none transition-colors placeholder:text-black/25 hover:bg-black/[0.03] focus:border-black/20 focus:bg-white dark:text-[#ededed] dark:placeholder:text-white/25 dark:hover:bg-white/[0.05] dark:focus:border-white/20 dark:focus:bg-white/[0.06]"
              type="text"
              placeholder="添加字段名"
              aria-label="新字段名"
              autocomplete="off"
              spellcheck="false"
              @keydown.enter.prevent="addCustomField"
            />
          </div>
          <div class="min-w-0 px-1 py-0.5">
            <input
              v-model="newFieldValue"
              class="ws-body-value h-8 w-full min-w-0 rounded-lg border border-black/[0.08] bg-white px-2 text-[12px] text-[#18181b] outline-none transition-[border-color,box-shadow] placeholder:text-black/25 focus:border-black/20 focus:ring-[3px] focus:ring-black/10 dark:border-white/10 dark:bg-white/[0.05] dark:text-[#ededed] dark:placeholder:text-white/25"
              type="text"
              placeholder="值（自动识别 JSON），留空不传"
              aria-label="新字段值"
              autocomplete="off"
              spellcheck="false"
              @keydown.enter.prevent="addCustomField"
            />
          </div>
          <button
            type="button"
            class="inline-flex h-7 w-7 items-center justify-center rounded-md text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] disabled:pointer-events-none disabled:opacity-35 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
            :disabled="!newFieldName.trim()"
            aria-label="添加字段"
            title="添加字段"
            @click="addCustomField"
          >
            <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M8 3v10M3 8h10" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
          </button>
        </div>
      </div>
    </template>
  </div>
</template>
