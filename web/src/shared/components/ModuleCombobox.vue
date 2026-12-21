<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'

const model = defineModel<string>({ default: '' })
const props = defineProps<{
  options: string[]
  placeholder?: string
  ariaLabel?: string
  disabled?: boolean
  allowEmpty?: boolean
  emptyLabel?: string
  customPrefix?: string
  maxlength?: number
}>()

interface Option {
  value: string
  label: string
  custom?: boolean
}

const root = ref<HTMLElement | null>(null)
const input = ref<HTMLInputElement | null>(null)
const menu = ref<HTMLElement | null>(null)
const open = ref(false)
const draft = ref(model.value)
const dirty = ref(false)
const active = ref(0)
let cancelled = false

const baseOptions = computed<Option[]>(() => [
  ...(props.allowEmpty === false
    ? []
    : [{ value: '', label: props.emptyLabel ?? '未分标签' }]),
  ...props.options.map((value) => ({ value, label: value }))
])

const trimmed = computed(() => draft.value.trim())
const exactMatch = computed(() =>
  trimmed.value !== '' && props.options.some((value) => value === trimmed.value))
const customOption = computed<Option | null>(() => {
  if (!trimmed.value || exactMatch.value) return null
  return {
    value: trimmed.value,
    label: `${props.customPrefix ?? '新建标签'}「${trimmed.value}」`,
    custom: true
  }
})

const filtered = computed<Option[]>(() => {
  if (!dirty.value || !trimmed.value) return baseOptions.value
  const needle = trimmed.value.toLowerCase()
  const matched = props.options
    .filter((value) => value.toLowerCase().includes(needle))
    .map((value) => ({ value, label: value }))
    .sort((left, right) =>
      Number(right.value === trimmed.value) - Number(left.value === trimmed.value))
  return customOption.value ? [customOption.value, ...matched] : matched
})

function openList(): void {
  if (props.disabled) return
  open.value = true
  dirty.value = false
  draft.value = model.value
  active.value = Math.max(0, filtered.value.findIndex((item) => item.value === model.value))
  void nextTick(() => input.value?.select())
}

function closeList(): void {
  open.value = false
}

function choose(option: Option): void {
  model.value = option.value
  draft.value = option.value
  dirty.value = false
  closeList()
  input.value?.blur()
}

function commitDraft(): void {
  if (cancelled) return
  const value = draft.value.trim()
  if (value !== model.value) model.value = value
  dirty.value = false
  closeList()
}

function onInput(event: Event): void {
  dirty.value = true
  draft.value = (event.target as HTMLInputElement).value
  open.value = true
  active.value = 0
}

function scrollActiveIntoView(): void {
  void nextTick(() => {
    menu.value?.querySelector<HTMLElement>(`[data-index="${active.value}"]`)
      ?.scrollIntoView({ block: 'nearest' })
  })
}

function move(step: number): void {
  if (!open.value) {
    openList()
    return
  }
  const total = filtered.value.length
  if (!total) return
  active.value = (active.value + step + total) % total
  scrollActiveIntoView()
}

function revert(): void {
  cancelled = true
  draft.value = model.value
  dirty.value = false
  closeList()
  input.value?.blur()
  cancelled = false
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    move(1)
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    move(-1)
  } else if (event.key === 'Enter') {
    if (!open.value) return
    event.preventDefault()
    const option = filtered.value[active.value]
    if (option) choose(option)
    else commitDraft()
  } else if (event.key === 'Escape') {
    if (!open.value) return
    event.preventDefault()
    event.stopPropagation()
    revert()
  } else if (event.key === 'Tab') {
    closeList()
  }
}

function onDocumentMousedown(event: MouseEvent): void {
  if (!root.value?.contains(event.target as Node)) closeList()
}

watch(model, (value) => {
  if (!open.value) draft.value = value
})

onMounted(() => document.addEventListener('mousedown', onDocumentMousedown))
onBeforeUnmount(() => document.removeEventListener('mousedown', onDocumentMousedown))
</script>

<template>
  <div ref="root" class="relative w-full">
    <input
      ref="input"
      v-model="draft"
      type="text"
      role="combobox"
      autocomplete="off"
      :maxlength="maxlength ?? 32"
      :aria-label="ariaLabel"
      :aria-expanded="open"
      aria-autocomplete="list"
      :disabled="disabled"
      :placeholder="placeholder ?? (allowEmpty === false ? '可直接输入或选择' : '未分标签，可直接输入新标签')"
      class="h-9 w-full rounded-lg border border-black/[0.08] bg-white pl-3 pr-8 text-[14px] text-[#18181b] outline-none transition-[border-color,box-shadow,background-color] duration-200 ease-[var(--ws-ease)] placeholder:text-[#18181b]/35 focus:border-black/20 focus:ring-[3px] focus:ring-black/15 disabled:cursor-not-allowed disabled:opacity-40 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:placeholder:text-[#ededed]/30"
      @focus="openList"
      @input="onInput"
      @keydown="onKeydown"
      @blur="commitDraft"
    />
    <button
      type="button"
      tabindex="-1"
      class="absolute right-2 top-1/2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded-full text-black/30 transition-colors hover:bg-black/[0.05] hover:text-black/45 focus-visible:outline-none dark:text-white/30 dark:hover:bg-white/[0.08] dark:hover:text-white/45"
      :disabled="disabled"
      aria-label="展开建议列表"
      @mousedown.prevent="openList"
    >
      <svg class="h-4 w-4" viewBox="0 0 20 20" fill="none" aria-hidden="true">
        <path
          d="M6 8l4 4 4-4"
          stroke="currentColor"
          stroke-width="1.5"
          stroke-linecap="round"
          stroke-linejoin="round"
        />
      </svg>
    </button>
    <div
      v-if="open"
      ref="menu"
      class="ws-module-menu absolute left-0 top-full z-50 mt-1 max-h-56 w-full overflow-y-auto rounded-xl border border-black/[0.08] bg-white py-1 shadow-[0_8px_24px_rgba(0,0,0,0.10)] dark:border-white/[0.12] dark:bg-[#1f1f1f]"
      role="listbox"
      :aria-label="ariaLabel"
    >
      <button
        v-for="(item, index) in filtered"
        :key="item.value || '__none__'"
        type="button"
        role="option"
        :aria-selected="item.value === model"
        :data-index="index"
        class="ws-module-option block w-full truncate px-3 py-2 text-left text-[13px] transition-colors duration-150"
        :class="[
          item.custom ? 'text-[#18181b] dark:text-[#ededed]' : 'text-[#18181b] dark:text-[#ededed]',
          index === active ? 'bg-black/[0.05] dark:bg-white/[0.08]' : ''
        ]"
        @mousedown.prevent="choose(item)"
        @mouseenter="active = index"
      >{{ item.label }}</button>
      <p
        v-if="!filtered.length"
        class="px-3 py-2 text-[12px] text-[#52525b] dark:text-[#a1a1a1]"
      >没有匹配项，可直接输入后保存</p>
    </div>
  </div>
</template>
