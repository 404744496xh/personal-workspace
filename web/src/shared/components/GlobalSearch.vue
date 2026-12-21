<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { ApiError, searchWorkspace } from '../api'
import type { SearchHit, SearchType } from '../types'
import { messageOf } from '../utils'

const emit = defineEmits<{
  select: [type: SearchType, title: string, name: string, purpose?: 'work' | 'study' | null]
  unauthorized: []
}>()

const TYPE_GROUPS: { label: string; types: SearchType[] }[] = [
  { label: '待办', types: ['todo'] },
  { label: '项目', types: ['project'] },
  { label: '命令', types: ['command'] },
  { label: '文档', types: ['note', 'diagram'] },
  { label: 'API', types: ['api'] }
]

const shortcutHint = document.getElementById('workspace-app')?.dataset.searchShortcut?.trim() || 's+s'
const keyword = ref('')
const open = ref(false)
const loading = ref(false)
const error = ref('')
const hits = ref<SearchHit[]>([])
const activeIndex = ref(0)
const root = ref<HTMLElement | null>(null)
const listEl = ref<HTMLElement | null>(null)
let timer: ReturnType<typeof setTimeout> | undefined
let requestSeq = 0

const flatHits = computed(() => {
  const entries: { hit: SearchHit; group: string; groupStart: boolean; index: number }[] = []
  for (const group of TYPE_GROUPS) {
    const items = hits.value.filter((hit) => group.types.includes(hit.type))
    items.forEach((hit, index) => {
      entries.push({ hit, group: group.label, groupStart: index === 0, index: entries.length })
    })
  }
  return entries
})

const highlightRegex = computed(() => {
  const terms = keyword.value.trim().split(/\s+/).filter(Boolean)
  if (!terms.length) return null
  const escaped = terms.map((term) => term.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'))
  return new RegExp(`(${escaped.join('|')})`, 'ig')
})

function highlightParts(text: string): { text: string; match: boolean }[] {
  const regex = highlightRegex.value
  if (!regex) return [{ text, match: false }]
  return text
    .split(regex)
    .map((part, index) => ({ text: part, match: index % 2 === 1 }))
    .filter((part) => part.text !== '')
}

async function run(): Promise<void> {
  const value = keyword.value.trim()
  if (!value) {
    hits.value = []
    open.value = false
    activeIndex.value = 0
    return
  }
  const seq = ++requestSeq
  loading.value = true
  error.value = ''
  try {
    const response = await searchWorkspace(value)
    if (seq !== requestSeq) return
    hits.value = response.hits
    activeIndex.value = 0
    open.value = true
  } catch (err) {
    if (seq !== requestSeq) return
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    error.value = messageOf(err)
    open.value = true
  } finally {
    if (seq === requestSeq) loading.value = false
  }
}

watch(keyword, () => {
  activeIndex.value = 0
  if (timer) window.clearTimeout(timer)
  timer = window.setTimeout(run, 250)
})

function choose(hit: SearchHit): void {
  emit('select', hit.type, hit.title, hit.name, hit.purpose ?? null)
  keyword.value = ''
  hits.value = []
  open.value = false
  activeIndex.value = 0
}

function scrollActiveIntoView(): void {
  void nextTick(() => {
    listEl.value?.querySelector<HTMLElement>('[data-active="true"]')?.scrollIntoView({ block: 'nearest' })
  })
}

function moveActive(step: number): void {
  const total = flatHits.value.length
  if (!total) return
  activeIndex.value = (activeIndex.value + step + total) % total
  scrollActiveIntoView()
}

function onInputKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') {
    if (open.value) open.value = false
    else {
      keyword.value = ''
      hits.value = []
      activeIndex.value = 0
    }
    return
  }
  if (event.key === 'ArrowDown') {
    event.preventDefault()
    if (!open.value && flatHits.value.length) open.value = true
    moveActive(1)
    return
  }
  if (event.key === 'ArrowUp') {
    event.preventDefault()
    if (!open.value && flatHits.value.length) open.value = true
    moveActive(-1)
    return
  }
  if (event.key === 'Enter') {
    const entry = flatHits.value[activeIndex.value]
    if (entry && open.value) {
      event.preventDefault()
      choose(entry.hit)
    }
  }
}

function onDocumentMouseDown(event: MouseEvent): void {
  if (root.value && !root.value.contains(event.target as Node)) {
    open.value = false
  }
}

function focusInput(): void {
  const input = root.value?.querySelector('input')
  if (!(input instanceof HTMLElement) || input.offsetParent === null) return
  input.focus()
  input.select()
}

onMounted(() => {
  document.addEventListener('mousedown', onDocumentMouseDown)
  window.addEventListener('workspace:focus-search', focusInput)
})
onUnmounted(() => {
  document.removeEventListener('mousedown', onDocumentMouseDown)
  window.removeEventListener('workspace:focus-search', focusInput)
  if (timer) window.clearTimeout(timer)
})
</script>

<template>
  <div ref="root" class="ws-global-search relative w-full">
    <svg
      class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-black/30 dark:text-white/30"
      viewBox="0 0 16 16"
      fill="none"
      aria-hidden="true"
    >
      <circle cx="7" cy="7" r="4.5" stroke="currentColor" stroke-width="1.5" />
      <path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
    </svg>
    <input
      v-model="keyword"
      class="h-9 w-full rounded-lg border border-black/[0.08] bg-white pl-9 pr-14 text-[13px] text-[#18181b] outline-none transition-[border-color,box-shadow,background-color] duration-200 ease-[var(--ws-ease)] placeholder:text-[#18181b]/35 focus:border-black/20 focus:ring-[3px] focus:ring-black/15 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:placeholder:text-[#ededed]/30"
      type="search"
      placeholder="全局搜索"
      aria-label="全局搜索"
      :title="`全局搜索（${shortcutHint} 或 Ctrl/Cmd+K）`"
      autocomplete="off"
      @focus="open = hits.length > 0; activeIndex = 0"
      @keydown="onInputKeydown"
    />
    <kbd
      class="pointer-events-none absolute right-2 top-1/2 hidden -translate-y-1/2 rounded border border-black/[0.08] bg-black/[0.03] px-1.5 py-0.5 text-[10px] font-medium leading-none text-[#52525b] sm:inline-block dark:border-white/10 dark:bg-white/[0.06] dark:text-[#a1a1a1]"
    >{{ shortcutHint }}</kbd>

    <div
      v-if="open"
      ref="listEl"
      class="ws-search-panel absolute right-0 top-full z-[900] mt-2 max-h-[420px] w-[min(360px,90vw)] overflow-y-auto rounded-xl border border-black/[0.08] bg-white p-2 shadow-[0_16px_48px_rgba(0,0,0,0.12)] dark:border-white/10 dark:bg-[#111111]/[0.92]"
    >
      <p v-if="loading" class="px-3 py-2 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">搜索中…</p>
      <p v-else-if="error" class="px-3 py-2 text-[12px] text-[#dc2626]">{{ error }}</p>
      <p
        v-else-if="!flatHits.length"
        class="px-3 py-2 text-[12px] text-[#52525b] dark:text-[#a1a1a1]"
      >没有匹配结果</p>
      <template v-else>
        <template v-for="entry in flatHits" :key="`${entry.hit.type}-${entry.hit.name}`">
          <p
            v-if="entry.groupStart"
            class="px-3 pb-1 pt-2 text-[10px] font-semibold uppercase tracking-[0.08em] text-[#52525b]/80 dark:text-[#a1a1a1]/80"
          >{{ entry.group }}</p>
          <button
            type="button"
            class="flex min-h-11 w-full items-center justify-between gap-3 rounded-xl px-3 text-left transition-colors duration-150 ease-[var(--ws-ease)]"
            :class="entry.index === activeIndex
              ? 'bg-black/[0.06] dark:bg-white/[0.08]'
              : 'hover:bg-black/[0.05] dark:hover:bg-white/[0.08]'"
            :data-active="entry.index === activeIndex ? 'true' : undefined"
            @mouseenter="activeIndex = entry.index"
            @click="choose(entry.hit)"
          >
            <span class="truncate text-[13px]">
              <template v-for="(part, index) in highlightParts(entry.hit.title)" :key="index">
                <mark
                  v-if="part.match"
                  class="rounded-sm bg-[#18181b]/[0.10] px-0.5 text-inherit dark:bg-[#ededed]/[0.20]"
                >{{ part.text }}</mark>
                <template v-else>{{ part.text }}</template>
              </template>
            </span>
            <span class="shrink-0 truncate text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
              <template v-for="(part, index) in highlightParts(entry.hit.meta)" :key="index">
                <mark
                  v-if="part.match"
                  class="rounded-sm bg-[#18181b]/[0.10] px-0.5 text-inherit dark:bg-[#ededed]/[0.20]"
                >{{ part.text }}</mark>
                <template v-else>{{ part.text }}</template>
              </template>
            </span>
          </button>
        </template>
      </template>
    </div>
  </div>
</template>
