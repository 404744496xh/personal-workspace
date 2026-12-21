<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { cn } from '../../../shared/lib/utils'
import {
  deleteColumnCharacter,
  extractColumnText,
  normalizeColumnSelection,
  replaceColumnText
} from '../lib/columnSelection'
import type { ColumnEditResult, ColumnSelectionState } from '../lib/columnSelection'

const model = defineModel<string>({ default: '' })

const props = withDefaults(defineProps<{
  label?: string
  placeholder?: string
  mono?: boolean
  readonly?: boolean
  wrap?: boolean
  heightClass?: string
  lineNumbers?: boolean
  columnSelection?: boolean
}>(), {
  label: '',
  placeholder: '',
  mono: true,
  readonly: false,
  wrap: true,
  heightClass: 'min-h-[200px]',
  lineNumbers: false,
  columnSelection: false
})

const emit = defineEmits<{
  cursor: [position: { start: number; end: number }]
}>()

const LINE_HEIGHT = 20
const GUTTER_PADDING = 10

interface LineBoundary {
  index: number
  x: number
}

interface TextLayoutMetrics {
  font: string
  lineHeight: number
  paddingLeft: number
  paddingTop: number
  tabSize: string
}

interface ColumnHighlightRect {
  key: string
  zeroWidth: boolean
  style: { left: string; top: string; width: string; height: string }
}

const areaRef = ref<HTMLTextAreaElement | null>(null)
const scrollTop = ref(0)
const scrollLeft = ref(0)
const viewportHeight = ref(0)
const viewportWidth = ref(0)
const layoutMetrics = ref<TextLayoutMetrics>({
  font: '',
  lineHeight: LINE_HEIGHT,
  paddingLeft: 12,
  paddingTop: 10,
  tabSize: '8'
})
const columnState = ref<ColumnSelectionState | null>(null)
const draggingColumn = ref(false)
let resizeObserver: ResizeObserver | undefined
let measureContext: CanvasRenderingContext2D | null = null
let measuredFont = ''
const charWidthCache = new Map<string, number>()
const boundaryCache = new Map<string, LineBoundary[]>()
let internalEditText: string | null = null
let dragClientX = 0
let dragClientY = 0
let dragFrame: number | null = null

const wrapperClass = computed(() => cn(
  'flex w-full overflow-hidden rounded-lg border border-black/[0.08] bg-white transition-[border-color,box-shadow] duration-200 ease-[var(--ws-ease)] focus-within:border-black/20 focus-within:ring-[3px] focus-within:ring-black/10 dark:border-white/10 dark:bg-white/[0.04] dark:focus-within:border-white/25 dark:focus-within:ring-white/10',
  props.readonly ? 'bg-black/[0.02] dark:bg-white/[0.02]' : ''
))

const textareaClass = cn(
  'block w-full min-w-0 flex-1 resize-y border-0 bg-transparent px-3 py-2.5 text-[13px] leading-[20px] text-[#18181b] outline-none placeholder:text-[#18181b]/30 dark:text-[#ededed] dark:placeholder:text-[#ededed]/25',
  props.mono ? 'font-mono text-[12.5px]' : '',
  props.lineNumbers ? 'pl-2.5' : '',
  props.heightClass
)

const totalLines = computed(() => Math.max(1, model.value.split('\n').length))

const visibleRange = computed(() => {
  if (!props.lineNumbers) return { start: 1, end: 0 }
  const total = totalLines.value
  const height = viewportHeight.value || 320
  const first = Math.max(1, Math.floor((scrollTop.value - GUTTER_PADDING) / LINE_HEIGHT) + 1)
  const count = Math.ceil(height / LINE_HEIGHT) + 2
  return { start: first, end: Math.min(total, first + count - 1) }
})

const visibleLineNumbers = computed(() => {
  const numbers: number[] = []
  for (let line = visibleRange.value.start; line <= visibleRange.value.end; line += 1) numbers.push(line)
  return numbers
})

const gutterOffsetTop = computed(() => (
  GUTTER_PADDING + (visibleRange.value.start - 1) * LINE_HEIGHT - scrollTop.value
))

function measureCharWidth(char: string): number {
  if (!measureContext) {
    const canvas = document.createElement('canvas')
    measureContext = canvas.getContext('2d')
  }
  if (!measureContext) return 7.5
  if (measuredFont !== layoutMetrics.value.font) {
    measureContext.font = layoutMetrics.value.font
    measuredFont = layoutMetrics.value.font
    charWidthCache.clear()
  }
  const cached = charWidthCache.get(char)
  if (cached !== undefined) return cached
  const width = measureContext.measureText(char).width
  charWidthCache.set(char, width)
  return width
}

function lineBoundaries(line: string): LineBoundary[] {
  const cached = boundaryCache.get(line)
  if (cached) return cached
  const metrics = layoutMetrics.value
  const spaceWidth = measureCharWidth(' ') || 1
  const parsedTabSize = Number.parseFloat(metrics.tabSize)
  const tabWidth = metrics.tabSize.endsWith('px')
    ? Math.max(1, parsedTabSize || 8)
    : Math.max(1, (parsedTabSize || 8) * spaceWidth)
  const boundaries: LineBoundary[] = [{ index: 0, x: 0 }]
  let x = 0
  let index = 0
  while (index < line.length) {
    const code = line.codePointAt(index)
    if (code === undefined) break
    const char = String.fromCodePoint(code)
    const size = code > 0xffff ? 2 : 1
    if (char === '\t') x = (Math.floor(x / tabWidth + 1e-6) + 1) * tabWidth
    else x += measureCharWidth(char)
    index += size
    boundaries.push({ index, x })
  }
  if (boundaryCache.size > 1000) boundaryCache.clear()
  boundaryCache.set(line, boundaries)
  return boundaries
}

function xToColumn(boundaries: LineBoundary[], x: number): number {
  if (x <= 0) return 0
  const last = boundaries[boundaries.length - 1]
  if (x >= last.x) return last.index
  let low = 0
  let high = boundaries.length - 1
  while (low < high) {
    const middle = (low + high) >> 1
    if (boundaries[middle].x <= x) low = middle + 1
    else high = middle
  }
  const right = boundaries[low]
  const left = boundaries[low - 1]
  if (!left) return right.index
  return x - left.x < right.x - x ? left.index : right.index
}

function columnToX(boundaries: LineBoundary[], column: number): number {
  let best = boundaries[0]
  for (const boundary of boundaries) {
    if (boundary.index > column) break
    best = boundary
  }
  return best.x
}

function pointToPosition(clientX: number, clientY: number): { line: number; column: number } | null {
  const element = areaRef.value
  if (!element) return null
  const rect = element.getBoundingClientRect()
  const metrics = layoutMetrics.value
  const lines = model.value.split('\n')
  const total = Math.max(1, lines.length)
  const contentX = clientX - rect.left + element.scrollLeft - metrics.paddingLeft
  const contentY = clientY - rect.top + element.scrollTop - metrics.paddingTop
  const line = Math.max(0, Math.min(total - 1, Math.floor(contentY / metrics.lineHeight)))
  const text = lines[line] ?? ''
  return { line, column: xToColumn(lineBoundaries(text), contentX) }
}

function syncLayoutMetrics(): void {
  const element = areaRef.value
  if (!element) return
  const style = getComputedStyle(element)
  const font = style.font || `${style.fontStyle} ${style.fontWeight} ${style.fontSize} ${style.fontFamily}`
  const next: TextLayoutMetrics = {
    font,
    lineHeight: Number.parseFloat(style.lineHeight) || LINE_HEIGHT,
    paddingLeft: Number.parseFloat(style.paddingLeft) || 0,
    paddingTop: Number.parseFloat(style.paddingTop) || 0,
    tabSize: style.tabSize || '8'
  }
  const previous = layoutMetrics.value
  if (
    previous.font === next.font
    && previous.lineHeight === next.lineHeight
    && previous.paddingLeft === next.paddingLeft
    && previous.paddingTop === next.paddingTop
    && previous.tabSize === next.tabSize
  ) return
  if (previous.font !== next.font || previous.tabSize !== next.tabSize) boundaryCache.clear()
  layoutMetrics.value = next
}

function syncViewport(): void {
  const element = areaRef.value
  if (!element) return
  viewportHeight.value = element.clientHeight
  viewportWidth.value = element.clientWidth
  syncLayoutMetrics()
}

const columnRects = computed<ColumnHighlightRect[]>(() => {
  const selection = columnState.value
  if (!selection || !props.columnSelection) return []
  const lines = model.value.split('\n')
  const total = Math.max(1, lines.length)
  const { startLine, endLine, startColumn, endColumn } = normalizeColumnSelection(selection)
  const metrics = layoutMetrics.value
  const height = viewportHeight.value || 320
  const width = viewportWidth.value || 600
  const first = Math.max(0, Math.min(total - 1, Math.floor((scrollTop.value - metrics.paddingTop) / metrics.lineHeight)))
  const last = Math.min(total - 1, Math.floor((scrollTop.value + height - metrics.paddingTop) / metrics.lineHeight) + 1)
  const zeroWidth = startColumn === endColumn
  const markerWidth = Math.max(2, measureCharWidth(' ') * 0.2)
  const rects: ColumnHighlightRect[] = []
  for (let lineIndex = first; lineIndex <= last; lineIndex += 1) {
    const line = lines[lineIndex] ?? ''
    const boundaries = lineBoundaries(line)
    const lineStart = Math.min(startColumn, line.length)
    const lineEnd = Math.max(lineStart, Math.min(endColumn, line.length))
    const leftX = columnToX(boundaries, lineStart)
    const rightX = columnToX(boundaries, lineEnd)
    const rectWidth = zeroWidth ? markerWidth : rightX - leftX
    if (rectWidth <= 0) continue
    const left = metrics.paddingLeft + leftX - scrollLeft.value
    const top = metrics.paddingTop + lineIndex * metrics.lineHeight - scrollTop.value
    if (left > width || left + rectWidth < 0) continue
    rects.push({
      key: `${lineIndex}-${leftX}-${rectWidth}`,
      zeroWidth,
      style: {
        left: `${left}px`,
        top: `${top}px`,
        width: `${rectWidth}px`,
        height: `${metrics.lineHeight}px`
      }
    })
  }
  return rects
})

function lineStartOffset(lines: string[], lineIndex: number): number {
  let offset = 0
  for (let index = 0; index < lineIndex && index < lines.length; index += 1) offset += (lines[index]?.length ?? 0) + 1
  return offset
}

function setNativeCaret(lineIndex: number, column: number): void {
  const element = areaRef.value
  if (!element) return
  const lines = element.value.split('\n')
  const line = Math.max(0, Math.min(lineIndex, lines.length - 1))
  const text = lines[line] ?? ''
  const offset = lineStartOffset(lines, line) + Math.max(0, Math.min(column, text.length))
  element.setSelectionRange(offset, offset)
  emitCursor()
}

function updateNativeCaretForSelection(): void {
  const selection = columnState.value
  if (selection) setNativeCaret(selection.focusLine, selection.focusColumn)
}

function clearColumnSelection(): void {
  if (!columnState.value) return
  columnState.value = null
  draggingColumn.value = false
  detachDragListeners()
}

function applyColumnEdit(result: ColumnEditResult): void {
  internalEditText = result.text
  columnState.value = result.selection
  if (model.value !== result.text) model.value = result.text
  void nextTick(() => {
    internalEditText = null
    syncViewport()
    if (columnState.value) setNativeCaret(columnState.value.focusLine, columnState.value.focusColumn)
    emitCursor()
  })
}

function applyDragPosition(): void {
  const selection = columnState.value
  if (!selection) return
  const position = pointToPosition(dragClientX, dragClientY)
  if (!position) return
  if (selection.focusLine === position.line && selection.focusColumn === position.column) return
  columnState.value = { ...selection, focusLine: position.line, focusColumn: position.column }
  updateNativeCaretForSelection()
}

function edgeScroll(): boolean {
  const element = areaRef.value
  if (!element) return false
  const rect = element.getBoundingClientRect()
  const edge = 12
  const step = 12
  let scrolled = false
  if (dragClientX < rect.left + edge) {
    const next = Math.max(0, element.scrollLeft - step)
    if (next !== element.scrollLeft) { element.scrollLeft = next; scrolled = true }
  } else if (dragClientX > rect.right - edge) {
    const next = Math.min(element.scrollWidth, element.scrollLeft + step)
    if (next !== element.scrollLeft) { element.scrollLeft = next; scrolled = true }
  }
  if (dragClientY < rect.top + edge) {
    const next = Math.max(0, element.scrollTop - step)
    if (next !== element.scrollTop) { element.scrollTop = next; scrolled = true }
  } else if (dragClientY > rect.bottom - edge) {
    const next = Math.min(element.scrollHeight, element.scrollTop + step)
    if (next !== element.scrollTop) { element.scrollTop = next; scrolled = true }
  }
  if (scrolled) {
    scrollLeft.value = element.scrollLeft
    scrollTop.value = element.scrollTop
  }
  return scrolled
}

function dragLoop(): void {
  dragFrame = null
  if (!draggingColumn.value) return
  if (edgeScroll()) applyDragPosition()
  dragFrame = requestAnimationFrame(dragLoop)
}

function handleColumnMouseMove(event: MouseEvent): void {
  if (!draggingColumn.value) return
  event.preventDefault()
  dragClientX = event.clientX
  dragClientY = event.clientY
  edgeScroll()
  applyDragPosition()
}

function detachDragListeners(): void {
  window.removeEventListener('mousemove', handleColumnMouseMove)
  window.removeEventListener('mouseup', handleColumnMouseUp)
  if (dragFrame !== null) {
    cancelAnimationFrame(dragFrame)
    dragFrame = null
  }
}

function handleColumnMouseUp(): void {
  draggingColumn.value = false
  detachDragListeners()
  emitCursor()
}

function handleColumnMouseDown(event: MouseEvent): void {
  if (!props.columnSelection) return
  if (event.button === 0 && event.altKey && event.shiftKey) {
    event.preventDefault()
    const element = areaRef.value
    if (!element) return
    element.focus()
    syncLayoutMetrics()
    const position = pointToPosition(event.clientX, event.clientY)
    if (!position) return
    columnState.value = {
      anchorLine: position.line,
      anchorColumn: position.column,
      focusLine: position.line,
      focusColumn: position.column
    }
    draggingColumn.value = true
    dragClientX = event.clientX
    dragClientY = event.clientY
    updateNativeCaretForSelection()
    window.addEventListener('mousemove', handleColumnMouseMove)
    window.addEventListener('mouseup', handleColumnMouseUp)
    if (dragFrame === null) dragFrame = requestAnimationFrame(dragLoop)
    return
  }
  if (columnState.value) clearColumnSelection()
}

function handleKeyDown(event: KeyboardEvent): void {
  if (!columnState.value) return
  if (event.key === 'Escape') {
    event.preventDefault()
    clearColumnSelection()
    return
  }
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'a') {
    clearColumnSelection()
    return
  }
  if (['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'Home', 'End', 'PageUp', 'PageDown'].includes(event.key)) {
    clearColumnSelection()
  }
}

function handleBeforeInput(event: InputEvent): void {
  const selection = columnState.value
  if (!props.columnSelection || !selection) return
  const type = event.inputType
  if (type === 'insertText') {
    event.preventDefault()
    if (event.data) applyColumnEdit(replaceColumnText(model.value, selection, event.data))
    return
  }
  if (type === 'insertFromPaste' || type === 'insertFromPasteAsQuotation') {
    event.preventDefault()
    const text = event.data ?? event.dataTransfer?.getData('text/plain') ?? ''
    applyColumnEdit(replaceColumnText(model.value, selection, text))
    return
  }
  if (type === 'deleteContentBackward') {
    event.preventDefault()
    applyColumnEdit(deleteColumnCharacter(model.value, selection, 'backward'))
    return
  }
  if (type === 'deleteContentForward') {
    event.preventDefault()
    applyColumnEdit(deleteColumnCharacter(model.value, selection, 'forward'))
    return
  }
  if (type === 'deleteByCut') {
    event.preventDefault()
    return
  }
  if (type === 'insertLineBreak' || type === 'insertParagraph') clearColumnSelection()
}

function handleCopy(event: ClipboardEvent): void {
  const selection = columnState.value
  if (!selection) return
  event.preventDefault()
  event.clipboardData?.setData('text/plain', extractColumnText(model.value, selection))
}

function handleCut(event: ClipboardEvent): void {
  const selection = columnState.value
  if (!selection) return
  event.preventDefault()
  event.clipboardData?.setData('text/plain', extractColumnText(model.value, selection))
  applyColumnEdit(replaceColumnText(model.value, selection, ''))
}

function handlePaste(event: ClipboardEvent): void {
  const selection = columnState.value
  if (!selection) return
  event.preventDefault()
  const text = event.clipboardData?.getData('text/plain') ?? ''
  applyColumnEdit(replaceColumnText(model.value, selection, text))
}

function handleCompositionStart(): void {
  if (columnState.value) clearColumnSelection()
}

function handleSelectStart(event: Event): void {
  if (draggingColumn.value) event.preventDefault()
}

function handleBlur(): void {
  if (!draggingColumn.value) clearColumnSelection()
}

function handleScroll(event: Event): void {
  const element = event.target as HTMLTextAreaElement
  scrollTop.value = element.scrollTop
  scrollLeft.value = element.scrollLeft
  syncViewport()
}

function emitCursor(): void {
  const element = areaRef.value
  if (!element) return
  emit('cursor', { start: element.selectionStart ?? 0, end: element.selectionEnd ?? 0 })
}

watch(model, () => {
  if (columnState.value && internalEditText !== model.value) columnState.value = null
  void nextTick(() => {
    internalEditText = null
    syncViewport()
    emitCursor()
  })
})

onMounted(() => {
  syncViewport()
  emitCursor()
  if (areaRef.value && typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => syncViewport())
    resizeObserver.observe(areaRef.value)
  }
})

onUnmounted(() => {
  resizeObserver?.disconnect()
  detachDragListeners()
})

function focus(): void {
  areaRef.value?.focus()
}

function selectRange(start: number, end = start): void {
  const element = areaRef.value
  if (!element) return
  element.focus()
  const safeStart = Math.max(0, Math.min(start, element.value.length))
  const safeEnd = Math.max(safeStart, Math.min(end, element.value.length))
  element.setSelectionRange(safeStart, safeEnd)
  const before = element.value.slice(0, safeStart)
  const line = before.split('\n').length
  element.scrollTop = Math.max(0, (line - 3) * LINE_HEIGHT)
  scrollTop.value = element.scrollTop
  emitCursor()
}

defineExpose({ focus, selectRange })
</script>

<template>
  <div class="flex min-w-0 flex-col gap-1.5">
    <div v-if="label || $slots.actions" class="flex min-h-6 items-center justify-between gap-2">
      <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">{{ label }}</span>
      <div class="flex flex-wrap items-center justify-end gap-1.5">
        <slot name="actions" />
      </div>
    </div>
    <div :class="wrapperClass">
      <div
        v-if="lineNumbers"
        aria-hidden="true"
        class="relative w-[46px] shrink-0 select-none overflow-hidden border-r border-black/[0.06] bg-black/[0.02] font-mono text-[11.5px] leading-[20px] text-black/30 dark:border-white/[0.08] dark:bg-white/[0.03] dark:text-white/30"
      >
        <div class="absolute left-0 right-0" :style="{ top: `${gutterOffsetTop}px` }">
          <div v-for="line in visibleLineNumbers" :key="line" class="h-[20px] pr-2 text-right">{{ line }}</div>
        </div>
      </div>
      <div class="relative min-w-0 flex-1">
        <textarea
          ref="areaRef"
          v-model="model"
          class="ws-code-area"
          :class="[textareaClass, columnState ? 'caret-transparent' : '']"
          :placeholder="placeholder"
          :readonly="readonly"
          :wrap="wrap ? 'soft' : 'off'"
          spellcheck="false"
          autocapitalize="off"
          autocomplete="off"
          autocorrect="off"
          @scroll="handleScroll"
          @input="emitCursor"
          @keyup="emitCursor"
          @click="emitCursor"
          @mouseup="emitCursor"
          @select="emitCursor"
          @focus="emitCursor"
          @blur="handleBlur"
          @mousedown="handleColumnMouseDown"
          @keydown="handleKeyDown"
          @beforeinput="handleBeforeInput"
          @copy="handleCopy"
          @cut="handleCut"
          @paste="handlePaste"
          @compositionstart="handleCompositionStart"
          @selectstart="handleSelectStart"
        ></textarea>
        <div
          v-if="columnState && props.columnSelection"
          aria-hidden="true"
          class="pointer-events-none absolute left-0 top-0 overflow-hidden"
          :style="{ width: `${viewportWidth}px`, height: `${viewportHeight}px` }"
        >
          <div
            v-for="rect in columnRects"
            :key="rect.key"
            class="absolute"
            :class="rect.zeroWidth
              ? 'rounded-full bg-[#18181b]/60 dark:bg-[#ededed]/70'
              : 'bg-[#18181b]/[0.18] dark:bg-[#ededed]/[0.24]'"
            :style="rect.style"
          ></div>
        </div>
      </div>
    </div>
  </div>
</template>
