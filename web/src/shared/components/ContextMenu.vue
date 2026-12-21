<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { ContextMenuIcon, ContextMenuItem } from '../contextMenu'
import { nextContextMenuId, normalizeContextMenuItems } from '../contextMenu'

const props = defineProps<{
  x: number
  y: number
  items: ContextMenuItem[]
}>()

const emit = defineEmits<{ close: [] }>()

const MENU_MAX_WIDTH = 320
const EDGE_GAP = 8

const ICONS: Record<ContextMenuIcon, string[]> = {
  edit: ['M10.8 2.6a1.4 1.4 0 012 2L5 12.4l-2.6.6.6-2.6 7.8-7.8z'],
  check: ['M3.2 8.6l2.6 2.6 6.9-7'],
  restore: ['M3.5 7a4.5 4.5 0 1 1 1.4 4.3', 'M3.5 3.5V7H7'],
  dismiss: ['M3.5 8h9'],
  note: ['M4 2.5h6l2.5 2.5v8.5H4z', 'M10 2.5V5h2.5', 'M6 8h4M6 10.5h4'],
  copy: ['M5.5 5.5h8v8h-8z', 'M10.5 5.5v-1a1 1 0 00-1-1h-6a1 1 0 00-1 1v6a1 1 0 001 1h1'],
  title: ['M3.5 4h9', 'M8 4v8'],
  move: ['M2.5 5.5h4l1.2 1.5h5.8v5.5h-11z', 'M8 8.5h4', 'M10.2 6.7L12 8.5l-1.8 1.8'],
  trash: ['M2.5 4.5h11', 'M6.5 4.5V3h3v1.5', 'M4 4.5l.6 8.5h6.8l.6-8.5'],
  plus: ['M8 3v10', 'M3 8h10'],
  rename: ['M3 12.5l.6-2.4 6.8-6.8a1.2 1.2 0 011.7 1.7L5.3 11.9z'],
  expand: ['M4 6l4 4 4-4'],
  collapse: ['M4 10l4-4 4 4'],
  filter: ['M2.5 3.5h11l-4.2 5v4.2l-2.6-1.4V8.5z'],
  folder: ['M2.5 4.5h4l1.2 1.5h5.8v6.5h-11z'],
  module: ['M3 3h4v4H3z', 'M9 3h4v4H9z', 'M3 9h4v4H3z', 'M9 9h4v4H9z'],
  open: ['M6 3.5h6.5V10', 'M12.5 3.5L7 9'],
  calendar: ['M3.5 4h9v9h-9z', 'M3.5 6.5h9', 'M6 2.5v3M10 2.5v3'],
  checklist: ['M3 4.5h10', 'M3 8h10', 'M3 11.5h6'],
  home: ['M3 7.5L8 3l5 4.5V13H3z'],
  refresh: ['M12.5 6.5A4.5 4.5 0 109 12.5', 'M12.5 3.5v3h-3'],
  top: ['M8 12.5v-9', 'M4.5 7L8 3.5 11.5 7', 'M3.5 13.5h9'],
  search: ['M7 3.5a3.5 3.5 0 100 7 3.5 3.5 0 000-7z', 'M9.8 9.8l3.2 3.2'],
  link: ['M6.5 9.5l3-3', 'M7.5 4.5l1-1a2.1 2.1 0 013 3l-1 1', 'M8.5 11.5l-1 1a2.1 2.1 0 01-3-3l1-1'],
  sun: ['M8 5.5a2.5 2.5 0 100 5 2.5 2.5 0 000-5z', 'M8 2v1.5M8 12.5V14M2 8h1.5M12.5 8H14M3.8 3.8l1 1M11.2 11.2l1 1M3.8 12.2l1-1M11.2 4.8l1-1'],
  moon: ['M13.2 9.8a5.6 5.6 0 01-7-7 5.8 5.8 0 107 7z'],
  text: ['M3.5 3.5h9', 'M8 3.5v9', 'M5.5 12.5h5'],
  close: ['M4 4l8 8M12 4l-8 8'],
  paste: ['M5.5 3.5h5V5h-5z', 'M4 5.5H2.5v8h11v-8H12', 'M6 8h4M6 10.5h4'],
  archive: ['M2.5 3.5h11v2.5h-11z', 'M4 6v7.5h8V6', 'M6.5 8.5h3'],
  clock: ['M8 2.5a5.5 5.5 0 100 11 5.5 5.5 0 000-11z', 'M8 5v3.2l2.2 1.3'],
  redo: ['M12.5 6.5A4.5 4.5 0 113.5 9', 'M12.5 3.5v3h-3'],
  cut: ['M5.5 3.5l5 9', 'M10.5 3.5l-5 9', 'M4 13a1.6 1.6 0 100-3.2A1.6 1.6 0 004 13z', 'M12 13a1.6 1.6 0 100-3.2A1.6 1.6 0 0012 13z'],
  select: ['M3 3.5h2M7 3.5h2M11 3.5h2M3 7.5v2M13 7.5v2M3 11.5h2M7 12.5h2M11 12.5h2', 'M3 3.5v2M13 3.5v2M13 11.5v2M3 11.5v2'],
  pin: ['M8 2.5l1.7 3.4 3.8.6-2.7 2.6.6 3.7L8 11.1l-3.4 1.7.6-3.7L2.5 6.5l3.8-.6z'],
  download: ['M8 2.5v7', 'M4.5 6.5L8 10l3.5-3.5', 'M3 12.5h10'],
  sparkle: ['M8 2l1.2 3.8L13 7l-3.8 1.2L8 12l-1.2-3.8L3 7l3.8-1.2z', 'M12.5 11.5v3M11 13h3'],
  bold: ['M5 3h3.2a2.3 2.3 0 010 4.6H5z', 'M5 7.6h3.8a2.4 2.4 0 010 4.8H5z'],
  italic: ['M6.5 3.5h4', 'M5.5 12.5h4', 'M9.2 3.5L6.8 12.5'],
  strike: ['M3.5 8h9', 'M5.2 5.4A2.5 2.5 0 017.6 3.5h1.2a2.2 2.2 0 012 1.1', 'M10.8 10.6a2.5 2.5 0 01-2.4 1.9H7.2a2.2 2.2 0 01-2-1.1'],
  code: ['M6 5L3.5 8 6 11', 'M10 5l2.5 3L10 11'],
  quote: ['M3.5 5.5h2.5v2.5H3.5z', 'M3.5 8c0 1.6.8 2.5 2 3', 'M9.5 5.5H12v2.5H9.5z', 'M9.5 8c0 1.6.8 2.5 2 3'],
  table: ['M2.5 3.5h11v9h-11z', 'M2.5 6.5h11M2.5 9.5h11', 'M6 3.5v9M10 3.5v9'],
  list: ['M3 4.5h2M7 4.5h6', 'M3 8h2M7 8h6', 'M3 11.5h2M7 11.5h6'],
  'ordered-list': ['M3 3.5h1.2v3', 'M2.8 6.5h1.6', 'M3 9.5c.2-.6.8-1 1.4-.8.8.1 1.2.9.9 1.6L2.8 12.5h2.4', 'M7 4.5h6', 'M7 8h6', 'M7 11.5h6'],
  diagram: ['M2.5 3.5h5v4h-5z', 'M8.5 8.5h5v4.5h-5z', 'M7.5 5.5h2.5v3'],
  api: ['M13.6 2.6L2.6 7.4l4.2 1.8 1.8 4.2 5-10.8z', 'M6.8 9.2l3.6-3.5'],
  git: ['M4.6 4.2a1.5 1.5 0 100 3 1.5 1.5 0 000-3z', 'M4.6 7.2v5.3', 'M11.4 4.2a1.5 1.5 0 100 3 1.5 1.5 0 000-3z', 'M11.4 7.2c0 2.4-1.5 3.2-3.6 3.2H7.2'],
  wiki: ['M2.8 3.5h3.5c1 0 1.7.7 1.7 1.7v8c0-.7-.6-1.2-1.4-1.2H2.8z', 'M13.2 3.5H9.7c-1 0-1.7.7-1.7 1.7v8c0-.7.6-1.2 1.4-1.2h3.8z'],
  skill: ['M8 2.4l5.1 2.7L8 7.8 2.9 5.1z', 'M2.9 8L8 10.7 13.1 8', 'M2.9 10.9L8 13.6l5.1-2.7'],
  'priority-high': ['M4 8.2l4-4 4 4', 'M4 12.2l4-4 4 4'],
  'priority-medium': ['M4 6.2h8', 'M4 9.8h8'],
  'priority-low': ['M4 3.8l4 4 4-4', 'M4 7.8l4 4 4-4']
}

interface MenuPlacement {
  left: number
  top: number
  width: number
  maxHeight: number
  originX: string
  originY: string
}

const root = ref<HTMLElement | null>(null)
const items = computed(() => normalizeContextMenuItems(props.items))
const active = ref(-1)
const ready = ref(false)
const placement = ref<MenuPlacement>({
  left: 0,
  top: 0,
  width: MENU_MAX_WIDTH,
  maxHeight: 0,
  originX: '0%',
  originY: '0%'
})
const menuId = nextContextMenuId()
let openedAt = 0
let previousFocus: HTMLElement | null = null
let typeahead = ''
let typeaheadTimer: number | undefined

const menuStyle = computed<Record<string, string>>((): Record<string, string> => {
  const maxWidth = `min(${MENU_MAX_WIDTH}px, calc(100vw - ${EDGE_GAP * 2}px))`
  const maxHeight = `calc(100dvh - ${EDGE_GAP * 2}px)`
  if (!ready.value) {
    return { left: '0px', top: '0px', maxWidth, maxHeight }
  }
  return {
    left: `${placement.value.left}px`,
    top: `${placement.value.top}px`,
    width: `${placement.value.width}px`,
    maxWidth,
    maxHeight: `${placement.value.maxHeight}px`,
    '--ws-context-menu-origin-x': placement.value.originX,
    '--ws-context-menu-origin-y': placement.value.originY
  }
})

function actionable(item: ContextMenuItem | undefined): item is ContextMenuItem {
  return Boolean(item && !item.divider && !item.disabled)
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(Math.max(value, min), Math.max(min, max))
}

function firstActionable(): number {
  return items.value.findIndex((item) => actionable(item))
}

function lastActionable(): number {
  for (let index = items.value.length - 1; index >= 0; index -= 1) {
    if (actionable(items.value[index])) return index
  }
  return -1
}

function setActive(index: number): void {
  active.value = index
  void nextTick(() => {
    root.value
      ?.querySelector<HTMLElement>(`[data-menu-index="${index}"]`)
      ?.scrollIntoView({ block: 'nearest' })
  })
}

function moveActive(delta: number): void {
  const list = items.value
  if (!list.some((item) => actionable(item))) return
  let next = active.value
  for (let step = 0; step < list.length; step += 1) {
    if (next < 0) next = delta > 0 ? 0 : list.length - 1
    else next = (next + delta + list.length) % list.length
    if (actionable(list[next])) {
      setActive(next)
      return
    }
  }
}

function onItemHover(index: number, item: ContextMenuItem): void {
  if (!actionable(item)) {
    if (active.value !== -1) active.value = -1
    return
  }
  if (active.value !== index) active.value = index
}

function typeaheadMatch(char: string): void {
  if (typeaheadTimer) window.clearTimeout(typeaheadTimer)
  typeahead = `${typeahead}${char}`.toLowerCase()
  typeaheadTimer = window.setTimeout(() => { typeahead = '' }, 650)
  const list = items.value
  const start = active.value >= 0 && typeahead.length === 1 ? active.value + 1 : Math.max(active.value, 0)
  for (let offset = 0; offset < list.length; offset += 1) {
    const index = (start + offset) % list.length
    const item = list[index]
    if (!actionable(item)) continue
    if (item.label.replace(/\s+/g, '').toLowerCase().startsWith(typeahead)) {
      setActive(index)
      return
    }
  }
}

function choose(item: ContextMenuItem): void {
  if (!actionable(item)) return
  emit('close')
  item.onSelect?.()
}

function onKeydown(event: KeyboardEvent): void {
  if (event.isComposing) return
  switch (event.key) {
    case 'Escape':
      event.preventDefault()
      emit('close')
      return
    case 'ArrowDown':
      event.preventDefault()
      moveActive(1)
      return
    case 'ArrowUp':
      event.preventDefault()
      moveActive(-1)
      return
    case 'Home': {
      event.preventDefault()
      const index = firstActionable()
      if (index >= 0) setActive(index)
      return
    }
    case 'End': {
      event.preventDefault()
      const index = lastActionable()
      if (index >= 0) setActive(index)
      return
    }
    case 'Enter':
    case ' ': {
      const item = items.value[active.value]
      if (actionable(item)) {
        event.preventDefault()
        choose(item)
      }
      return
    }
    case 'Tab':
      event.preventDefault()
      emit('close')
      return
  }
  if (!event.ctrlKey && !event.metaKey && !event.altKey && event.key.length === 1) {
    typeaheadMatch(event.key)
  }
}

function rememberFocus(): void {
  const current = document.activeElement
  const inMenu = Boolean(root.value && current instanceof Node && root.value.contains(current))
  previousFocus = current instanceof HTMLElement && !inMenu
    && current !== document.body && current !== document.documentElement
    ? current
    : null
}

function restoreFocus(): void {
  const target = previousFocus
  previousFocus = null
  if (!target || !target.isConnected || typeof target.focus !== 'function') return
  const current = document.activeElement
  const inMenu = Boolean(root.value && current instanceof Node && root.value.contains(current))
  const focusLost = !current || current === document.body
    || current === document.documentElement || inMenu
  if (!focusLost) return
  target.focus({ preventScroll: true })
}

function measureAndPosition(): void {
  const element = root.value
  if (!element) return
  const rect = element.getBoundingClientRect()
  const viewportWidth = document.documentElement.clientWidth || window.innerWidth
  const viewportHeight = document.documentElement.clientHeight || window.innerHeight
  const width = Math.min(rect.width, MENU_MAX_WIDTH, viewportWidth - EDGE_GAP * 2)
  const height = Math.min(rect.height, viewportHeight - EDGE_GAP * 2)
  const spaceRight = viewportWidth - props.x - EDGE_GAP
  const spaceLeft = props.x - EDGE_GAP
  const flipX = width > spaceRight && spaceLeft > spaceRight
  const left = clamp(flipX ? props.x - width : props.x, EDGE_GAP, viewportWidth - width - EDGE_GAP)
  const spaceBelow = viewportHeight - props.y - EDGE_GAP
  const spaceAbove = props.y - EDGE_GAP
  const flipY = height > spaceBelow && spaceAbove > spaceBelow
  const top = clamp(flipY ? props.y - height : props.y, EDGE_GAP, viewportHeight - height - EDGE_GAP)
  placement.value = {
    left: Math.round(left),
    top: Math.round(top),
    width: Math.round(width),
    maxHeight: Math.max(0, viewportHeight - EDGE_GAP * 2),
    originX: flipX ? '100%' : '0%',
    originY: flipY ? '100%' : '0%'
  }
  ready.value = true
  void nextTick(() => root.value?.focus({ preventScroll: true }))
}

function onScroll(event: Event): void {
  if (event.target instanceof Node && root.value?.contains(event.target)) return
  // 右键时浏览器可能先把目标行滚入视口，忽略刚打开这一瞬间的滚动。
  if (performance.now() - openedAt < 120) return
  emit('close')
}

function onWheel(event: WheelEvent): void {
  if (event.target instanceof Node && root.value?.contains(event.target)) return
  emit('close')
}

function onResize(): void {
  emit('close')
}

function onWindowBlur(): void {
  emit('close')
}

function elementUnderPoint(x: number, y: number): Element | null {
  for (const element of document.elementsFromPoint(x, y)) {
    if (element.classList.contains('ws-context-menu-backdrop')) continue
    if (element.closest('.ws-context-menu')) continue
    return element
  }
  return null
}

function onBackdropContextMenu(event: MouseEvent): void {
  event.preventDefault()
  event.stopPropagation()
  const target = elementUnderPoint(event.clientX, event.clientY)
  const { clientX, clientY } = event
  emit('close')
  if (!target) return
  // 关闭当前菜单后把这次右键转交给下层元素，一次右键即可直接打开另一个菜单
  void nextTick(() => {
    if (!target.isConnected) return
    target.dispatchEvent(new MouseEvent('contextmenu', {
      bubbles: true,
      cancelable: true,
      composed: true,
      view: window,
      button: 2,
      buttons: 2,
      clientX,
      clientY
    }))
  })
}

watch(
  [() => props.x, () => props.y, () => props.items],
  () => {
    if (!ready.value) return
    active.value = -1
    ready.value = false
    void nextTick(measureAndPosition)
  }
)

onMounted(() => {
  openedAt = performance.now()
  rememberFocus()
  measureAndPosition()
  window.addEventListener('scroll', onScroll, true)
  window.addEventListener('wheel', onWheel, { capture: true, passive: true })
  window.addEventListener('resize', onResize)
  window.addEventListener('blur', onWindowBlur)
})

onBeforeUnmount(() => {
  if (typeaheadTimer) window.clearTimeout(typeaheadTimer)
  window.removeEventListener('scroll', onScroll, true)
  window.removeEventListener('wheel', onWheel, { capture: true } as EventListenerOptions)
  window.removeEventListener('resize', onResize)
  window.removeEventListener('blur', onWindowBlur)
  restoreFocus()
})
</script>

<template>
  <Teleport to="#workspace-app">
    <div
      class="ws-context-menu-backdrop fixed inset-0 z-[1190]"
      aria-hidden="true"
      @pointerdown="emit('close')"
      @contextmenu="onBackdropContextMenu"
    ></div>
    <div
      ref="root"
      class="ws-context-menu fixed z-[1200]"
      :class="{ 'is-ready': ready }"
      :style="menuStyle"
      role="menu"
      aria-label="操作菜单"
      aria-orientation="vertical"
      :aria-activedescendant="active >= 0 ? `${menuId}-${active}` : undefined"
      tabindex="-1"
      @contextmenu.prevent.stop
      @keydown.stop="onKeydown"
    >
      <template v-for="(item, index) in items" :key="index">
        <div
          v-if="item.divider"
          class="ws-context-menu__divider"
          role="separator"
        ></div>
        <button
          v-else
          :id="`${menuId}-${index}`"
          type="button"
          :role="item.checked !== undefined ? 'menuitemcheckbox' : 'menuitem'"
          :aria-checked="item.checked !== undefined ? item.checked : undefined"
          :aria-disabled="item.disabled ? 'true' : undefined"
          :data-menu-index="index"
          class="ws-context-menu__item"
          :class="{
            'is-active': active === index,
            'is-danger': item.danger,
            'is-disabled': item.disabled
          }"
          tabindex="-1"
          @mouseenter="onItemHover(index, item)"
          @mousemove="onItemHover(index, item)"
          @mousedown.prevent
          @click="choose(item)"
        >
          <span class="ws-context-menu__icon" aria-hidden="true">
            <svg viewBox="0 0 16 16" fill="none">
              <path
                v-for="(path, pathIndex) in ICONS[item.icon ?? 'note']"
                :key="pathIndex"
                :d="path"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </span>
          <span class="ws-context-menu__label" :title="item.label">{{ item.label }}</span>
          <span v-if="item.hint" class="ws-context-menu__hint">{{ item.hint }}</span>
          <svg
            v-if="item.checked"
            class="ws-context-menu__check"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
          >
            <path
              d="M3.5 8.4l2.8 2.8 6.2-6.6"
              stroke="currentColor"
              stroke-width="1.6"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>
      </template>
    </div>
  </Teleport>
</template>
