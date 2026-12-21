<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { analyzeJsonSource, jsonTokenClass } from '../lib/jsonHighlight'
import type { JsonHighlightToken } from '../lib/jsonHighlight'
import { cn } from '../../../shared/lib/utils'

const model = defineModel<string>({ default: '' })

const props = withDefaults(defineProps<{
  label?: string
  placeholder?: string
  heightClass?: string
  ariaLabel?: string
}>(), {
  label: '',
  placeholder: '粘贴 JSON',
  heightClass: 'h-[360px]',
  ariaLabel: 'JSON 代码编辑器'
})

const emit = defineEmits<{
  cursor: [position: { start: number; end: number }]
}>()

const LINE_HEIGHT = 20
const GUTTER_PADDING = 10

const areaRef = ref<HTMLTextAreaElement | null>(null)
const highlightRef = ref<HTMLPreElement | null>(null)
const scrollTop = ref(0)
const viewportHeight = ref(0)
const cursorOffset = ref(0)
const composing = ref(false)
let resizeObserver: ResizeObserver | undefined

const analysis = computed(() => analyzeJsonSource(model.value))

const highlightedBrackets = computed<Set<number>>(() => {
  const text = model.value
  const pairs = analysis.value.pairs
  if (!pairs.size) return new Set()
  const offset = Math.max(0, Math.min(cursorOffset.value, text.length))
  for (const candidate of [offset, offset - 1]) {
    if (candidate < 0 || candidate >= text.length) continue
    const match = pairs.get(candidate)
    if (match !== undefined) return new Set([candidate, match])
  }
  return new Set()
})

function tokenClass(token: JsonHighlightToken): string {
  return jsonTokenClass(token, highlightedBrackets.value.has(token.start))
}

const totalLines = computed(() => Math.max(1, model.value.split('\n').length))

const visibleRange = computed(() => {
  const total = totalLines.value
  const height = viewportHeight.value || 360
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

const wrapperClass = computed(() => cn(
  'flex w-full overflow-hidden rounded-lg border border-black/[0.08] bg-white transition-[border-color,box-shadow] duration-200 ease-[var(--ws-ease)] focus-within:border-black/20 focus-within:ring-[3px] focus-within:ring-black/10 dark:border-white/10 dark:bg-white/[0.04] dark:focus-within:border-white/25 dark:focus-within:ring-white/10',
  props.heightClass
))

function syncOverlayScroll(): void {
  const area = areaRef.value
  if (!area) return
  scrollTop.value = area.scrollTop
  const pre = highlightRef.value
  if (pre) {
    pre.scrollTop = area.scrollTop
    pre.scrollLeft = area.scrollLeft
  }
}

function syncViewport(): void {
  const element = areaRef.value
  if (element) viewportHeight.value = element.clientHeight
}

function syncCursor(): void {
  const element = areaRef.value
  if (!element) return
  const start = element.selectionStart ?? 0
  cursorOffset.value = start
  emit('cursor', { start, end: element.selectionEnd ?? start })
}

function handleScroll(): void {
  syncOverlayScroll()
}

function handleCompositionStart(): void {
  composing.value = true
}

function handleCompositionEnd(): void {
  composing.value = false
  syncCursor()
}

watch(model, () => {
  void nextTick(() => {
    syncViewport()
    syncCursor()
    syncOverlayScroll()
  })
})

onMounted(() => {
  syncViewport()
  syncCursor()
  syncOverlayScroll()
  if (areaRef.value && typeof ResizeObserver !== 'undefined') {
    resizeObserver = new ResizeObserver(() => syncViewport())
    resizeObserver.observe(areaRef.value)
  }
})

onUnmounted(() => {
  resizeObserver?.disconnect()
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
  syncOverlayScroll()
  syncCursor()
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
        aria-hidden="true"
        class="relative w-[46px] shrink-0 select-none overflow-hidden border-r border-black/[0.06] bg-black/[0.02] font-mono text-[11.5px] leading-[20px] text-black/30 dark:border-white/[0.08] dark:bg-white/[0.03] dark:text-white/30"
      >
        <div class="absolute left-0 right-0" :style="{ top: `${gutterOffsetTop}px` }">
          <div v-for="line in visibleLineNumbers" :key="line" class="h-[20px] pr-2 text-right">{{ line }}</div>
        </div>
      </div>
      <div class="relative min-w-0 flex-1">
        <pre
          ref="highlightRef"
          aria-hidden="true"
          class="pointer-events-none absolute inset-0 m-0 overflow-auto whitespace-pre px-3 py-2.5 font-mono text-[12.5px] leading-[20px] [tab-size:2] [scrollbar-width:none] [&::-webkit-scrollbar]:hidden"
          :class="composing ? 'opacity-0' : ''"
        ><span
          v-for="(token, index) in analysis.tokens"
          :key="index"
          :class="tokenClass(token)"
        >{{ token.text }}</span></pre>
        <textarea
          ref="areaRef"
          v-model="model"
          :aria-label="ariaLabel"
          :placeholder="placeholder"
          class="absolute inset-0 h-full w-full resize-none overflow-auto whitespace-pre bg-transparent px-3 py-2.5 font-mono text-[12.5px] leading-[20px] outline-none [tab-size:2] placeholder:text-[#18181b]/35 selection:bg-black/[0.15] dark:placeholder:text-[#ededed]/30 dark:selection:bg-white/[0.22]"
          :class="composing
            ? 'text-[#18181b] dark:text-[#ededed]'
            : 'text-transparent caret-[#18181b] dark:caret-[#ededed]'"
          wrap="off"
          spellcheck="false"
          autocapitalize="off"
          autocomplete="off"
          autocorrect="off"
          @scroll="handleScroll"
          @input="syncCursor"
          @keyup="syncCursor"
          @click="syncCursor"
          @mouseup="syncCursor"
          @select="syncCursor"
          @focus="syncCursor"
          @compositionstart="handleCompositionStart"
          @compositionend="handleCompositionEnd"
        ></textarea>
      </div>
    </div>
  </div>
</template>
