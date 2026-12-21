<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { categories, findTool, tools } from '../registry'
import type { ToolDefinition } from '../registry'

const props = defineProps<{
  activeId: string
  recentIds: string[]
}>()

const emit = defineEmits<{ select: [tool: ToolDefinition] }>()

interface PickerItem {
  tool: ToolDefinition
  index: number
}

interface PickerSection {
  id: string
  label: string
  items: PickerItem[]
}

const rootRef = ref<HTMLElement | null>(null)
const inputRef = ref<HTMLInputElement | null>(null)
const open = ref(false)
const query = ref('')
const highlighted = ref(0)

function matchesTool(tool: ToolDefinition, needle: string): boolean {
  if (!needle) return true
  return [tool.name, tool.description, ...tool.keywords]
    .some((value) => value.toLowerCase().includes(needle))
}

const sections = computed<PickerSection[]>(() => {
  const needle = query.value.trim().toLowerCase()
  const result: PickerSection[] = []
  let index = 0
  const push = (id: string, label: string, list: ToolDefinition[]): void => {
    if (!list.length) return
    result.push({
      id,
      label,
      items: list.map((tool) => ({ tool, index: index++ }))
    })
  }
  if (!needle) {
    const recent = props.recentIds
      .map((id) => findTool(id))
      .filter((tool): tool is ToolDefinition => tool !== undefined && tool.id !== props.activeId)
      .slice(0, 4)
    push('recent', '最近使用', recent)
  }
  for (const category of categories) {
    const list = tools.filter((tool) => tool.category === category.id && matchesTool(tool, needle))
    push(category.id, category.label, list)
  }
  return result
})

const flatTools = computed(() => sections.value.flatMap((section) => section.items.map((item) => item.tool)))
const uniqueCount = computed(() => new Set(flatTools.value.map((tool) => tool.id)).size)
const activeIndex = computed(() => flatTools.value.findIndex((tool) => tool.id === props.activeId))

function openPicker(): void {
  if (open.value) return
  open.value = true
  query.value = ''
  highlighted.value = activeIndex.value >= 0 ? activeIndex.value : 0
  void nextTick(() => {
    inputRef.value?.focus()
    inputRef.value?.select()
    ensureHighlightedVisible()
  })
}

function ensureHighlightedVisible(): void {
  const list = document.getElementById('toolbox-picker-list')
  const option = document.getElementById(`toolbox-option-${highlighted.value}`)
  if (!list || !option) return
  const listRect = list.getBoundingClientRect()
  const optionRect = option.getBoundingClientRect()
  if (optionRect.top < listRect.top) {
    list.scrollTop -= listRect.top - optionRect.top
  } else if (optionRect.bottom > listRect.bottom) {
    list.scrollTop += optionRect.bottom - listRect.bottom
  }
}

function closePicker(blur = false): void {
  if (!open.value) return
  open.value = false
  query.value = ''
  if (blur) inputRef.value?.blur()
}

function choose(tool: ToolDefinition): void {
  emit('select', tool)
  closePicker(true)
}

function handleFocus(): void {
  if (!open.value) openPicker()
}

function handleInput(): void {
  if (!open.value) open.value = true
  highlighted.value = 0
  void nextTick(ensureHighlightedVisible)
}

function moveHighlight(step: number): void {
  const total = flatTools.value.length
  if (!total) return
  if (!open.value) open.value = true
  highlighted.value = (highlighted.value + step + total) % total
  void nextTick(ensureHighlightedVisible)
}

function handleKeydown(event: KeyboardEvent): void {
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    moveHighlight(1)
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    moveHighlight(-1)
  } else if (event.key === 'Enter') {
    if (!open.value) {
      event.preventDefault()
      openPicker()
      return
    }
    const tool = flatTools.value[highlighted.value]
    if (tool) {
      event.preventDefault()
      choose(tool)
    }
  } else if (event.key === 'Escape' && open.value) {
    event.preventDefault()
    closePicker(true)
  }
}

function isEditableTarget(target: EventTarget | null): boolean {
  const element = target as HTMLElement | null
  if (!element) return false
  return element.tagName === 'INPUT'
    || element.tagName === 'TEXTAREA'
    || element.tagName === 'SELECT'
    || element.isContentEditable
}

function handleWindowKeydown(event: KeyboardEvent): void {
  if (event.key !== '/' || event.ctrlKey || event.metaKey || event.altKey || event.shiftKey) return
  if (open.value || isEditableTarget(event.target)) return
  event.preventDefault()
  openPicker()
}

function handleDocumentPointerDown(event: PointerEvent): void {
  if (!open.value) return
  const root = rootRef.value
  if (root && event.target instanceof Node && !root.contains(event.target)) closePicker()
}

function handleDocumentFocusIn(event: FocusEvent): void {
  if (!open.value) return
  const root = rootRef.value
  if (root && event.target instanceof Node && !root.contains(event.target)) closePicker()
}

onMounted(() => {
  document.addEventListener('pointerdown', handleDocumentPointerDown)
  document.addEventListener('focusin', handleDocumentFocusIn)
  window.addEventListener('keydown', handleWindowKeydown)
})

onBeforeUnmount(() => {
  document.removeEventListener('pointerdown', handleDocumentPointerDown)
  document.removeEventListener('focusin', handleDocumentFocusIn)
  window.removeEventListener('keydown', handleWindowKeydown)
})
</script>

<template>
  <div ref="rootRef" class="relative min-w-0">
    <div class="relative">
      <svg
        class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-black/30 dark:text-white/30"
        viewBox="0 0 16 16"
        fill="none"
        aria-hidden="true"
      >
        <circle cx="7" cy="7" r="4.5" stroke="currentColor" stroke-width="1.5" />
        <path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
      </svg>
      <input
        ref="inputRef"
        v-model="query"
        type="text"
        role="combobox"
        :aria-expanded="open"
        aria-controls="toolbox-picker-list"
        aria-autocomplete="list"
        :aria-activedescendant="open && flatTools.length ? `toolbox-option-${highlighted}` : undefined"
        placeholder="搜索或切换工具"
        aria-label="搜索或切换工具"
        autocomplete="off"
        spellcheck="false"
        class="h-9 w-full rounded-lg border border-black/[0.08] bg-white pl-9 pr-10 text-[13px] text-[#18181b] outline-none transition-[border-color,box-shadow] duration-200 ease-[var(--ws-ease)] placeholder:text-[#18181b]/35 focus:border-black/20 focus:ring-[3px] focus:ring-black/10 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:placeholder:text-[#ededed]/30 dark:focus:border-white/25 dark:focus:ring-white/10"
        @focus="handleFocus"
        @input="handleInput"
        @keydown="handleKeydown"
      >
      <kbd
        v-if="!open"
        class="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 rounded border border-black/[0.08] px-1.5 py-0.5 font-mono text-[10px] leading-none text-[#52525b] dark:border-white/10 dark:text-[#a1a1a1]"
      >/</kbd>
    </div>

    <div
      v-if="open"
      class="absolute left-0 top-full z-50 mt-2 w-[min(600px,calc(100vw-4rem))] overflow-hidden rounded-xl border border-black/[0.08] bg-white shadow-[0_18px_48px_rgba(0,0,0,0.16)] sm:w-[min(600px,calc(100vw-2rem))] dark:border-white/[0.1] dark:bg-[#161616] dark:shadow-[0_18px_48px_rgba(0,0,0,0.55)]"
    >
      <div id="toolbox-picker-list" role="listbox" class="max-h-[min(440px,65vh)] overflow-y-auto p-2">
        <template v-for="section in sections" :key="section.id">
          <p class="px-2 pb-1 pt-2 text-[11px] font-medium tracking-wide text-[#52525b]/80 first:pt-0 dark:text-[#a1a1a1]/80">
            {{ section.label }}
          </p>
          <div class="grid grid-cols-1 gap-1 sm:grid-cols-2">
            <button
              v-for="item in section.items"
              :id="`toolbox-option-${item.index}`"
              :key="`${section.id}-${item.tool.id}`"
              type="button"
              role="option"
              :aria-selected="highlighted === item.index"
              class="flex min-w-0 flex-col items-start gap-0.5 rounded-lg px-2.5 py-2 text-left transition-colors duration-150"
              :class="highlighted === item.index
                ? 'bg-[#e9e9ec] dark:bg-white/[0.12]'
                : 'hover:bg-black/[0.04] dark:hover:bg-white/[0.06]'"
              @mouseenter="highlighted = item.index"
              @mousedown.prevent
              @click="choose(item.tool)"
            >
              <span class="flex w-full items-center gap-2">
                <span class="truncate text-[13px] font-medium text-[#18181b] dark:text-[#ededed]">{{ item.tool.name }}</span>
                <span
                  v-if="item.tool.id === activeId"
                  class="ml-auto shrink-0 text-[10.5px] font-medium text-[#52525b] dark:text-[#a1a1a1]"
                >当前</span>
              </span>
              <span class="line-clamp-1 text-[11.5px] text-[#52525b] dark:text-[#a1a1a1]">{{ item.tool.description }}</span>
            </button>
          </div>
        </template>
        <p v-if="!flatTools.length" class="px-2 py-8 text-center text-[12.5px] text-[#52525b] dark:text-[#a1a1a1]">
          没有匹配的工具
        </p>
      </div>
      <div class="flex items-center justify-between gap-2 border-t border-black/[0.06] px-3 py-2 text-[11px] text-[#52525b] dark:border-white/[0.08] dark:text-[#a1a1a1]">
        <span>↑↓ 选择 · Enter 打开 · Esc 关闭</span>
        <span>{{ query.trim() ? `找到 ${uniqueCount} 个` : `${tools.length} 个工具` }}</span>
      </div>
    </div>
  </div>
</template>
