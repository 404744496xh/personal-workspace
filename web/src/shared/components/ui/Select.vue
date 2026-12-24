<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, useAttrs, useSlots, Fragment, type VNode } from 'vue'
import { cn } from '../../lib/utils'

defineOptions({ inheritAttrs: false })

interface SelectOption {
  value: string | number
  label: string
}

const model = defineModel<string | number>({ default: '' })
const props = withDefaults(defineProps<{
  class?: string
  active?: boolean
  disabled?: boolean
  placeholder?: string
}>(), {
  placeholder: ''
})

const attrs = useAttrs()
const slots = useSlots()

const root = ref<HTMLElement | null>(null)
const list = ref<HTMLElement | null>(null)
const open = ref(false)
const activeIndex = ref(0)
const menuStyle = ref<Record<string, string>>({})

function textOf(children: unknown): string {
  if (typeof children === 'string' || typeof children === 'number') return String(children)
  if (Array.isArray(children)) return children.map(textOf).join('')
  if (children && typeof children === 'object') {
    const childrenOfVNode = (children as VNode).children
    return typeof childrenOfVNode === 'string' ? childrenOfVNode : textOf(childrenOfVNode)
  }
  return ''
}

// 沿用原生 <option> 插槽写法，解析成自定义弹层的选项数据
function parseOptions(nodes: unknown): SelectOption[] {
  const result: SelectOption[] = []
  const visit = (node: unknown): void => {
    if (node == null || typeof node === 'boolean') return
    if (Array.isArray(node)) {
      node.forEach(visit)
      return
    }
    if (typeof node !== 'object') return
    const vnode = node as VNode
    if (vnode.type === Fragment) {
      visit(vnode.children)
      return
    }
    if (vnode.type !== 'option') return
    const rawValue = (vnode.props as { value?: unknown } | null)?.value
    const label = textOf(vnode.children).replace(/\s+/g, ' ').trim()
    const value = rawValue === undefined || rawValue === null ? label : rawValue as string | number
    result.push({ value, label })
  }
  visit(nodes)
  return result
}

const options = computed(() => parseOptions(slots.default?.() ?? []))
const selected = computed(() => options.value.find((item) => String(item.value) === String(model.value ?? '')))
const selectedLabel = computed(() => {
  if (selected.value) return selected.value.label
  if (model.value === '' || model.value === null || model.value === undefined) return props.placeholder
  return String(model.value)
})

const rootClasses = computed(() => cn(
  'relative inline-flex h-9 min-w-0 cursor-pointer select-none items-center rounded-lg border px-3 pr-8 text-[13px] outline-none transition-[border-color,box-shadow,background-color] duration-200 ease-[var(--ws-ease)] focus-within:border-black/20 focus-within:ring-[3px] focus-within:ring-black/15',
  props.active
    ? 'border-[#18181b]/45 bg-black/[0.05] text-[#18181b] dark:border-[#ededed]/45 dark:bg-white/[0.08] dark:text-[#ededed]'
    : 'border-black/[0.08] bg-white/80 text-[#18181b] hover:border-black/[0.14] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:hover:border-white/20',
  open.value && 'border-black/20 ring-[3px] ring-black/15 dark:border-white/20 dark:ring-white/15',
  props.disabled && 'cursor-default opacity-40',
  props.class
))

const chevronClasses = computed(() => cn(
  'pointer-events-none absolute right-2.5 top-1/2 h-4 w-4 -translate-y-1/2 transition-transform duration-200 ease-[var(--ws-ease)]',
  open.value ? 'rotate-180' : '',
  props.active ? 'text-current opacity-70' : 'text-black/30 dark:text-white/30'
))

function isSelected(option: SelectOption): boolean {
  return String(option.value) === String(model.value ?? '')
}

function scrollActiveIntoView(): void {
  void nextTick(() => {
    list.value?.querySelector<HTMLElement>(`[data-index="${activeIndex.value}"]`)
      ?.scrollIntoView({ block: 'nearest' })
  })
}

// 弹层挂到 #workspace-app 下用 fixed 定位，避免被表格 overflow-hidden / 弹窗滚动区裁剪
function updateMenuStyle(): void {
  const el = root.value
  if (!el) return
  const rect = el.getBoundingClientRect()
  const viewportHeight = window.innerHeight
  const gap = 6
  const spaceBelow = viewportHeight - rect.bottom - gap - 8
  const spaceAbove = rect.top - gap - 8
  const openUp = spaceBelow < 220 && spaceAbove > spaceBelow
  const left = Math.max(8, Math.min(rect.left, window.innerWidth - rect.width - 8))
  menuStyle.value = {
    position: 'fixed',
    left: `${left}px`,
    ...(openUp
      ? { bottom: `${viewportHeight - rect.top + gap}px` }
      : { top: `${rect.bottom + gap}px` }),
    minWidth: `${rect.width}px`,
    maxWidth: `${Math.max(rect.width, Math.min(320, window.innerWidth - left - 8))}px`,
    maxHeight: `${Math.max(120, Math.min(256, openUp ? spaceAbove : spaceBelow))}px`
  }
}

function onViewportChange(): void {
  if (open.value) updateMenuStyle()
}

function openList(): void {
  if (props.disabled) return
  open.value = true
  const index = options.value.findIndex(isSelected)
  activeIndex.value = index >= 0 ? index : 0
  updateMenuStyle()
  scrollActiveIntoView()
}

function closeList(): void {
  open.value = false
}

function toggle(): void {
  if (open.value) closeList()
  else openList()
}

function choose(option: SelectOption): void {
  if (String(option.value) !== String(model.value ?? '')) model.value = option.value
  closeList()
}

function move(step: number): void {
  if (!open.value) {
    openList()
    return
  }
  const total = options.value.length
  if (!total) return
  activeIndex.value = (activeIndex.value + step + total) % total
  scrollActiveIntoView()
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    move(1)
  } else if (event.key === 'ArrowUp') {
    event.preventDefault()
    move(-1)
  } else if (event.key === 'Home' && open.value) {
    event.preventDefault()
    activeIndex.value = 0
    scrollActiveIntoView()
  } else if (event.key === 'End' && open.value) {
    event.preventDefault()
    activeIndex.value = Math.max(0, options.value.length - 1)
    scrollActiveIntoView()
  } else if (event.key === 'Enter' || event.key === ' ') {
    event.preventDefault()
    if (!open.value) {
      openList()
      return
    }
    const option = options.value[activeIndex.value]
    if (option) choose(option)
  } else if (event.key === 'Escape') {
    if (!open.value) return
    event.preventDefault()
    event.stopPropagation()
    closeList()
  } else if (event.key === 'Tab') {
    closeList()
  }
}

function onDocumentMousedown(event: MouseEvent): void {
  const target = event.target as Node
  if (root.value?.contains(target) || list.value?.contains(target)) return
  closeList()
}

onMounted(() => {
  document.addEventListener('mousedown', onDocumentMousedown)
  window.addEventListener('resize', onViewportChange)
  window.addEventListener('scroll', onViewportChange, true)
})
onBeforeUnmount(() => {
  document.removeEventListener('mousedown', onDocumentMousedown)
  window.removeEventListener('resize', onViewportChange)
  window.removeEventListener('scroll', onViewportChange, true)
})
</script>

<template>
  <span ref="root" :class="rootClasses">
    <button
      v-bind="attrs"
      type="button"
      role="combobox"
      aria-haspopup="listbox"
      :aria-expanded="open"
      :disabled="disabled"
      class="flex h-full min-w-0 flex-1 items-center bg-transparent text-left text-inherit outline-none"
      @click="toggle"
      @keydown="onKeydown"
    >
      <span class="min-w-0 flex-1 truncate">{{ selectedLabel }}</span>
    </button>
    <svg :class="chevronClasses" viewBox="0 0 20 20" fill="none" aria-hidden="true">
      <path
        d="M6 8l4 4 4-4"
        stroke="currentColor"
        stroke-width="1.5"
        stroke-linecap="round"
        stroke-linejoin="round"
      />
    </svg>
    <Teleport to="#workspace-app">
      <div
        v-if="open"
        ref="list"
        role="listbox"
        :style="menuStyle"
        class="z-[1200] w-max overflow-y-auto rounded-xl border border-black/[0.08] bg-white p-1 shadow-[0_10px_30px_rgba(0,0,0,0.12)] dark:border-white/[0.12] dark:bg-[#1f1f1f]"
      >
        <button
          v-for="(option, index) in options"
          :key="index"
          type="button"
          role="option"
          :aria-selected="isSelected(option)"
          :data-index="index"
          class="flex w-full min-w-0 items-center gap-2 rounded-lg px-2.5 py-1.5 text-left text-[12px] transition-colors duration-100"
          :class="index === activeIndex
            ? 'bg-black/[0.06] text-[#18181b] dark:bg-white/[0.1] dark:text-[#ededed]'
            : isSelected(option)
              ? 'font-medium text-[#18181b] dark:text-[#ededed]'
              : 'text-[#52525b] dark:text-[#a1a1a1]'"
          @mousedown.prevent
          @mouseenter="activeIndex = index"
          @click="choose(option)"
        >
          <span class="min-w-0 flex-1 truncate">{{ option.label }}</span>
          <svg
            v-if="isSelected(option)"
            class="h-3.5 w-3.5 shrink-0"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
          >
            <path d="M3.2 8.6l2.6 2.6 6.9-7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </button>
        <p v-if="!options.length" class="px-2.5 py-2 text-[12px] text-[#a1a1aa] dark:text-[#a1a1a1]">无可选项</p>
      </div>
    </Teleport>
  </span>
</template>
