<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import Button from '../../shared/components/ui/Button.vue'
import { copyText } from '../../shared/utils'
import { findHeader, formatBytes, statusBadgeClass } from './helpers'
import { analyzeJsonSource, jsonTokenClass } from '../toolbox/lib/jsonHighlight'
import ApiDocFields from './ApiDocFields.vue'
import ApiDocMarkdown from './ApiDocMarkdown.vue'
import ApiJsonCode from './ApiJsonCode.vue'
import type { ApiDocResponse, ApiRequestDocs, ApiResponse } from './types'

const props = defineProps<{
  loading: boolean
  error: string
  response: ApiResponse | null
  docs?: ApiRequestDocs | null
  focusExpanded?: boolean
  collapsed?: boolean
}>()

const emit = defineEmits<{
  'toggle-focus': []
  'ai-explain': []
  'toggle-collapse': []
  'open-json': []
}>()

const tab = ref<'body' | 'headers'>('body')
const pretty = ref(true)
const copied = ref(false)
const docsOpen = ref(false)
const docsPinned = ref(false)
const docsPanel = ref<HTMLElement | null>(null)
const docsToggle = ref<HTMLElement | null>(null)
const docsStyle = ref<Record<string, string>>({})
let copiedTimer: ReturnType<typeof setTimeout> | undefined

const findOpen = ref(false)
const findText = ref('')
const findIndex = ref(0)
const findTotal = ref(0)
const findInput = ref<HTMLInputElement | null>(null)
const bodyPre = ref<HTMLElement | null>(null)
const resultScroll = ref<HTMLElement | null>(null)
interface TextNodeRange {
  node: Text
  start: number
  end: number
}
interface MatchRange {
  start: number
  end: number
}
let findNodes: TextNodeRange[] = []
let findMatches: MatchRange[] = []
const FIND_ALL = 'ws-api-find-all'
const FIND_CURRENT = 'ws-api-find-current'

interface HighlightRegistryLike {
  set(name: string, value: unknown): void
  delete(name: string): void
}
interface HighlightCtor {
  new (...ranges: Range[]): unknown
}

function highlightRegistry(): HighlightRegistryLike | null {
  return (window.CSS as unknown as { highlights?: HighlightRegistryLike })?.highlights ?? null
}

function highlightCtor(): HighlightCtor | null {
  return (window as unknown as { Highlight?: HighlightCtor }).Highlight ?? null
}

function clearFindHighlights(): void {
  const registry = highlightRegistry()
  registry?.delete(FIND_ALL)
  registry?.delete(FIND_CURRENT)
}

function closeFind(): void {
  findOpen.value = false
  findText.value = ''
  findIndex.value = 0
  findTotal.value = 0
  findNodes = []
  findMatches = []
  clearFindHighlights()
}

watch(
  () => props.response,
  () => {
    tab.value = 'body'
    pretty.value = true
    copied.value = false
    closeFind()
    if (!docsPinned.value) docsOpen.value = false
    void nextTick(() => {
      if (resultScroll.value) resultScroll.value.scrollTop = 0
    })
  }
)

watch(tab, (value) => {
  if (value === 'headers') closeFind()
  void nextTick(() => {
    if (resultScroll.value) resultScroll.value.scrollTop = 0
  })
})

watch(
  () => props.collapsed,
  (value) => {
    if (value) {
      closeFind()
      docsOpen.value = false
      docsPinned.value = false
    }
  }
)

watch(
  [() => props.response?.body, pretty],
  () => {
    if (!findOpen.value) return
    void nextTick(() => rebuildFind(false))
  }
)

watch(findText, () => {
  if (!findOpen.value) return
  findIndex.value = 0
  void nextTick(() => rebuildFind(true))
})

const contentType = computed(() => {
  if (!props.response) return ''
  return findHeader(props.response.headers, 'content-type')
})

const matchedDocResponse = computed<ApiDocResponse | null>(() => {
  const list = props.docs?.responses ?? []
  if (!list.length || !props.response) return null
  const status = String(props.response.statusCode)
  return list.find((item) => item.status === status)
    ?? list.find((item) => item.status.toLowerCase() === 'default')
    ?? (status.startsWith('2') ? list.find((item) => /^2\d\d$/.test(item.status)) : null)
    ?? (list.length === 1 ? list[0] : null)
    ?? null
})

const hasResponseDocs = computed(() => {
  const doc = matchedDocResponse.value
  return Boolean(doc && (doc.fields.length || doc.description))
})

function toggleDocsPanel(): void {
  if (docsOpen.value) {
    docsOpen.value = false
    return
  }
  const rect = docsToggle.value?.getBoundingClientRect()
  if (rect) {
    docsStyle.value = {
      top: `${Math.max(12, Math.min(window.innerHeight - 140, rect.bottom + 8))}px`,
      right: `${Math.max(12, window.innerWidth - rect.right)}px`,
      maxHeight: `${Math.max(180, Math.min(520, window.innerHeight - rect.bottom - 24))}px`
    }
  } else {
    docsStyle.value = {}
  }
  docsOpen.value = true
}

function onDocsPointerDown(event: PointerEvent): void {
  if (!docsOpen.value || docsPinned.value) return
  const target = event.target as Node | null
  if (!target) return
  if (docsPanel.value?.contains(target) || docsToggle.value?.contains(target)) return
  docsOpen.value = false
}

function onDocsKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && docsOpen.value) docsOpen.value = false
}

onMounted(() => {
  document.addEventListener('pointerdown', onDocsPointerDown)
  document.addEventListener('keydown', onDocsKeydown)
})

const isBinary = computed(() => props.response?.bodyBase64 != null)

const canPretty = computed(() => {
  if (isBinary.value) return false
  const body = props.response?.body?.trim() ?? ''
  if (!body) return false
  try {
    JSON.parse(body)
    return true
  } catch {
    return false
  }
})

const bodyText = computed(() => {
  if (isBinary.value) return ''
  const body = props.response?.body ?? ''
  if (!body) return ''
  if (pretty.value && canPretty.value) {
    try {
      return JSON.stringify(JSON.parse(body), null, 2)
    } catch {
      return body
    }
  }
  return body
})

const bodyAnalysis = computed(() => (
  canPretty.value && bodyText.value ? analyzeJsonSource(bodyText.value) : null
))

const statusLabel = computed(() => {
  const response = props.response
  if (!response) return ''
  const text = response.statusText ? ` ${response.statusText}` : ''
  return `${response.statusCode}${text}`
})

const findCountLabel = computed(() => {
  if (!findText.value) return ''
  if (!findTotal.value) return '无匹配'
  return `${findIndex.value + 1}/${findTotal.value}`
})

const MIME_EXTENSIONS: Record<string, string> = {
  'application/json': 'json',
  'application/problem+json': 'json',
  'application/xml': 'xml',
  'text/xml': 'xml',
  'text/csv': 'csv',
  'text/html': 'html',
  'text/plain': 'txt',
  'text/markdown': 'md',
  'application/pdf': 'pdf',
  'application/zip': 'zip',
  'application/gzip': 'gz',
  'application/x-gzip': 'gz',
  'application/x-tar': 'tar',
  'application/x-7z-compressed': '7z',
  'application/x-rar-compressed': 'rar',
  'application/vnd.rar': 'rar',
  'application/msword': 'doc',
  'application/vnd.ms-excel': 'xls',
  'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet': 'xlsx',
  'application/vnd.ms-powerpoint': 'ppt',
  'application/vnd.openxmlformats-officedocument.presentationml.presentation': 'pptx',
  'application/vnd.openxmlformats-officedocument.wordprocessingml.document': 'docx',
  'application/vnd.oasis.opendocument.spreadsheet': 'ods',
  'application/vnd.oasis.opendocument.text': 'odt',
  'application/vnd.oasis.opendocument.presentation': 'odp',
  'application/rtf': 'rtf',
  'text/rtf': 'rtf',
  'image/png': 'png',
  'image/jpeg': 'jpg',
  'image/gif': 'gif',
  'image/webp': 'webp',
  'image/bmp': 'bmp',
  'image/svg+xml': 'svg',
  'image/x-icon': 'ico',
  'image/tiff': 'tif',
  'audio/mpeg': 'mp3',
  'audio/wav': 'wav',
  'video/mp4': 'mp4',
  'video/webm': 'webm'
}

function safelyDecodeURI(value: string): string {
  try {
    return decodeURIComponent(value)
  } catch {
    return value
  }
}

function dispositionFilename(disposition: string): string {
  if (!disposition) return ''
  const extended = /filename\*\s*=\s*([^;]+)/i.exec(disposition)
  if (extended) {
    const raw = extended[1].trim().replace(/^"|"$/g, '')
    const parts = raw.split("'")
    const encoded = parts.length >= 3 ? parts.slice(2).join("'") : raw
    const decoded = safelyDecodeURI(encoded).trim()
    if (decoded) return decoded
  }
  const plain = /filename\s*=\s*(?:"((?:\\.|[^"])*)"|([^;]+))/i.exec(disposition)
  const raw = (plain?.[1] ?? plain?.[2] ?? '').trim()
  if (!raw) return ''
  return raw.includes('%') ? safelyDecodeURI(raw) : raw
}

const downloadName = computed(() => {
  const response = props.response
  if (!response) return 'response'
  const type = contentType.value.split(';')[0].trim().toLowerCase()
  const ext = MIME_EXTENSIONS[type] ?? (isBinary.value ? 'bin' : 'txt')
  let name = dispositionFilename(findHeader(response.headers, 'content-disposition'))
  if (!name) {
    try {
      const parser = new URL(response.url)
      const segment = parser.pathname.split('/').filter(Boolean).pop()
      if (segment) name = safelyDecodeURI(segment)
    } catch {
      // Keep the default name.
    }
  }
  name = (name || 'response')
    .replace(/[\\/:*?"<>|]/g, '_')
    .replace(/^[\s.]+|[\s.]+$/g, '')
    .slice(0, 120) || 'response'
  if (!/\.[a-z0-9]{1,8}$/i.test(name)) name = `${name}.${ext}`
  return name
})

async function copyBody(): Promise<void> {
  if (!props.response || isBinary.value) return
  const ok = await copyText(props.response.body)
  if (!ok) return
  copied.value = true
  if (copiedTimer) window.clearTimeout(copiedTimer)
  copiedTimer = window.setTimeout(() => { copied.value = false }, 1500)
}

function base64ToBytes(data: string): Uint8Array {
  const binary = atob(data)
  const bytes = new Uint8Array(binary.length)
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index)
  }
  return bytes
}

function downloadResponse(): void {
  const response = props.response
  if (!response) return
  const type = contentType.value || (isBinary.value ? 'application/octet-stream' : 'text/plain;charset=utf-8')
  const blob = response.bodyBase64 != null
    ? new Blob([base64ToBytes(response.bodyBase64)], { type })
    : new Blob([response.body], { type })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = downloadName.value
  anchor.style.display = 'none'
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function collectTextNodes(root: HTMLElement): TextNodeRange[] {
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT)
  const ranges: TextNodeRange[] = []
  let offset = 0
  let node = walker.nextNode()
  while (node) {
    const value = node.nodeValue ?? ''
    if (value) {
      ranges.push({ node: node as Text, start: offset, end: offset + value.length })
      offset += value.length
    }
    node = walker.nextNode()
  }
  return ranges
}

function rangeFor(match: MatchRange): Range | null {
  const startPoint = pointAt(match.start)
  const endPoint = pointAt(match.end)
  if (!startPoint || !endPoint) return null
  const range = document.createRange()
  range.setStart(startPoint.node, startPoint.offset)
  range.setEnd(endPoint.node, endPoint.offset)
  return range
}

function pointAt(offset: number): { node: Text; offset: number } | null {
  for (const item of findNodes) {
    if (offset <= item.end && offset >= item.start) {
      return { node: item.node, offset: Math.min(Math.max(offset - item.start, 0), item.end - item.start) }
    }
  }
  return null
}

function scrollRangeIntoView(range: Range): void {
  const root = bodyPre.value
  if (!root) return
  const scroller = root.closest<HTMLElement>('.overflow-y-auto')
  if (!scroller) return
  const rect = range.getBoundingClientRect()
  if (!rect.width && !rect.height) return
  const box = scroller.getBoundingClientRect()
  if (rect.top < box.top + 24 || rect.bottom > box.bottom - 24) {
    scroller.scrollTop += rect.top - box.top - box.height / 3
  }
}

function paintFind(scroll: boolean): void {
  clearFindHighlights()
  const current = findMatches[findIndex.value]
  if (!current) return
  const currentRange = rangeFor(current)
  const registry = highlightRegistry()
  const Ctor = highlightCtor()
  if (registry && Ctor) {
    const ranges = findMatches
      .map((match) => rangeFor(match))
      .filter((item): item is Range => item !== null)
    if (ranges.length) registry.set(FIND_ALL, new Ctor(...ranges))
    if (currentRange) registry.set(FIND_CURRENT, new Ctor(currentRange))
  }
  if (scroll && currentRange) scrollRangeIntoView(currentRange)
}

function rebuildFind(scroll = true): void {
  clearFindHighlights()
  findNodes = []
  findMatches = []
  const root = bodyPre.value
  const needle = findText.value
  if (!root || !needle) {
    findTotal.value = 0
    findIndex.value = 0
    return
  }
  findNodes = collectTextNodes(root)
  const haystack = findNodes.map((item) => item.node.nodeValue ?? '').join('')
  const lowerHay = haystack.toLowerCase()
  const lower = needle.toLowerCase()
  let from = 0
  while (from <= lowerHay.length) {
    const at = lowerHay.indexOf(lower, from)
    if (at < 0) break
    findMatches.push({ start: at, end: at + needle.length })
    from = at + Math.max(1, needle.length)
  }
  findTotal.value = findMatches.length
  if (findIndex.value >= findTotal.value) findIndex.value = 0
  paintFind(scroll)
}

function stepFind(delta: number): void {
  if (!findTotal.value) rebuildFind()
  if (!findTotal.value) return
  findIndex.value = (findIndex.value + delta + findTotal.value) % findTotal.value
  paintFind(true)
}

function openFind(): void {
  if (!props.response || isBinary.value || !bodyText.value) return
  tab.value = 'body'
  findOpen.value = true
  void nextTick(() => {
    findInput.value?.focus()
    findInput.value?.select()
    rebuildFind(true)
  })
}

defineExpose({ openFind })

onBeforeUnmount(() => {
  if (copiedTimer) window.clearTimeout(copiedTimer)
  document.removeEventListener('pointerdown', onDocsPointerDown)
  document.removeEventListener('keydown', onDocsKeydown)
  clearFindHighlights()
})
</script>

<template>
  <section
    class="ws-api-response flex min-h-0 flex-col overflow-hidden rounded-xl border border-black/[0.08] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-white/[0.08] dark:bg-[#111111]"
    :class="collapsed ? 'ws-api-response-collapsed' : 'flex-1'"
  >
    <header
      class="ws-api-response__head flex min-h-12 shrink-0 flex-wrap items-center gap-2 px-4 py-2"
      :class="collapsed ? '' : 'border-b border-black/[0.06] dark:border-white/[0.08]'"
    >
      <h3 class="text-[13px] font-semibold">响应</h3>
      <template v-if="response">
        <span
          class="ws-api-status rounded-full px-2 py-0.5 text-[12px] font-semibold tabular-nums"
          :class="statusBadgeClass(response.statusCode)"
        >{{ statusLabel }}</span>
        <span class="text-[11px] tabular-nums text-[#52525b] dark:text-[#a1a1a1]">
          {{ response.durationMs }} ms
        </span>
        <span class="text-[11px] tabular-nums text-[#52525b] dark:text-[#a1a1a1]">
          {{ formatBytes(response.sizeBytes) }}
        </span>
        <span
          v-if="response.truncated"
          class="rounded-full bg-[#d97706]/10 px-2 py-0.5 text-[11px] text-[#b45309] dark:bg-[#fbbf24]/15 dark:text-[#fcd34d]"
          title="响应体超过 2MB，已截断"
        >已截断</span>
        <span
          v-if="contentType"
          class="hidden max-w-[220px] truncate text-[11px] text-[#a1a1aa] sm:inline dark:text-[#a1a1a1]"
          :title="contentType"
        >{{ contentType }}</span>
      </template>
      <span v-else-if="loading" class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">发送中…</span>
      <span
        v-else-if="error && collapsed"
        class="min-w-0 flex-1 truncate text-[11px] text-[#dc2626] dark:text-[#f87171]"
        :title="error"
      >请求失败</span>

      <div v-if="!collapsed && response" class="ml-auto flex flex-wrap items-center gap-1.5">
        <div class="flex items-center gap-0.5 rounded-lg bg-black/[0.04] p-0.5 dark:bg-white/[0.06]">
          <button
            type="button"
            class="ws-api-response-tab h-7 rounded-md px-2.5 text-[11px] font-medium transition-colors"
            :class="tab === 'body'
              ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
              : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
            @click="tab = 'body'"
          >Body</button>
          <button
            type="button"
            class="ws-api-response-tab h-7 rounded-md px-2.5 text-[11px] font-medium transition-colors"
            :class="tab === 'headers'
              ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
              : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
            @click="tab = 'headers'"
          >Headers · {{ response.headers.length }}</button>
        </div>
        <Button
          v-if="canPretty"
          variant="ghost"
          size="sm"
          class="h-7 min-h-0 px-2 text-[11px]"
          :title="pretty ? '显示原始内容' : '格式化 JSON'"
          @click="pretty = !pretty"
        >{{ pretty ? '原始' : '美化' }}</Button>
        <Button
          v-if="!isBinary && response.body"
          variant="ghost"
          size="sm"
          class="h-7 min-h-0 px-2 text-[11px] ws-api-find-toggle"
          title="在响应中查找 (Ctrl+F)"
          @click="openFind"
        >查找</Button>
        <Button
          v-if="!isBinary"
          variant="ghost"
          size="sm"
          class="h-7 min-h-0 px-2 text-[11px]"
          :title="copied ? '已复制' : '复制响应体'"
          :disabled="!response.body"
          @click="copyBody"
        >{{ copied ? '已复制' : '复制' }}</Button>
        <Button
          variant="ghost"
          size="sm"
          class="h-7 min-h-0 px-2 text-[11px] ws-api-download"
          title="下载响应体"
          @click="downloadResponse"
        >下载</Button>
        <Button
          v-if="response && !isBinary && response.body"
          variant="secondary"
          size="sm"
          class="h-7 min-h-0 px-2 text-[11px]"
          title="在侧边 JSON 工具中处理响应体"
          @click="emit('open-json')"
        >JSON 工具</Button>
        <span v-if="response && hasResponseDocs" ref="docsToggle" class="inline-flex">
          <Button
            variant="ghost"
            size="sm"
            class="ws-api-response-docs-toggle h-7 min-h-0 px-2 text-[11px]"
            :title="docsOpen ? '关闭响应字段说明' : '查看响应字段说明'"
            :aria-expanded="docsOpen"
            @click="toggleDocsPanel"
          >字段说明</Button>
        </span>
        <Button
          variant="ghost"
          size="sm"
          class="h-7 min-h-0 px-2 text-[11px]"
          title="让 AI 解释当前响应"
          @click="emit('ai-explain')"
        >AI 解释</Button>
        <Button
          variant="ghost"
          size="sm"
          class="ws-api-response-focus hidden h-7 min-h-0 px-2 text-[11px] lg:inline-flex"
          :title="focusExpanded ? '还原双栏' : '放大响应区'"
          @click="emit('toggle-focus')"
        >{{ focusExpanded ? '还原' : '放大' }}</Button>
      </div>
      <button
        v-if="response || error"
        type="button"
        class="ws-api-response-collapse inline-flex h-7 items-center gap-1 rounded-md px-2 text-[11px] font-medium text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
        :class="collapsed ? 'ml-auto' : ''"
        :title="collapsed ? '展开响应' : '收起响应'"
        :aria-label="collapsed ? '展开响应' : '收起响应'"
        :aria-expanded="!collapsed"
        @click="emit('toggle-collapse')"
      >
        <svg
          class="h-3.5 w-3.5 transition-transform"
          :class="collapsed ? 'rotate-180' : ''"
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden="true"
        >
          <path d="M4 10l4-4 4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
        {{ collapsed ? '展开' : '收起' }}
      </button>
    </header>

    <div
      v-if="findOpen && !collapsed"
      class="ws-api-find flex flex-wrap items-center gap-1.5 border-b border-black/[0.06] bg-black/[0.025] px-4 py-2 dark:border-white/[0.08] dark:bg-white/[0.03]"
    >
      <div class="relative min-w-[150px] max-w-[280px] flex-1">
        <input
          ref="findInput"
          v-model="findText"
          type="text"
          class="ws-api-find-input h-8 w-full rounded-lg border border-black/[0.08] bg-white px-2.5 pr-16 text-[12px] text-[#18181b] outline-none placeholder:text-black/25 focus:border-black/20 focus:ring-[3px] focus:ring-black/15 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:placeholder:text-white/25"
          placeholder="在响应中查找"
          aria-label="在响应中查找"
          autocomplete="off"
          @keydown.enter.exact.prevent="stepFind(1)"
          @keydown.shift.enter.exact.prevent="stepFind(-1)"
          @keydown.esc.prevent="closeFind"
        />
        <span
          class="ws-api-find-count pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[11px] tabular-nums text-[#a1a1aa] dark:text-[#a1a1a1]"
        >{{ findCountLabel }}</span>
      </div>
      <button
        type="button"
        class="inline-flex h-8 w-7 items-center justify-center rounded-lg text-[#52525b] transition-colors hover:bg-black/[0.06] disabled:opacity-35 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
        :disabled="!findTotal"
        title="上一个 (Shift+Enter)"
        aria-label="上一个匹配"
        @click="stepFind(-1)"
      >
        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M4 10l4-4 4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </button>
      <button
        type="button"
        class="inline-flex h-8 w-7 items-center justify-center rounded-lg text-[#52525b] transition-colors hover:bg-black/[0.06] disabled:opacity-35 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
        :disabled="!findTotal"
        title="下一个 (Enter)"
        aria-label="下一个匹配"
        @click="stepFind(1)"
      >
        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M4 6l4 4 4-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
      </button>
      <button
        type="button"
        class="inline-flex h-8 w-7 items-center justify-center rounded-lg text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
        title="关闭 (Esc)"
        aria-label="关闭查找"
        @click="closeFind"
      >
        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
        </svg>
      </button>
    </div>

    <div
      v-if="docsOpen"
      ref="docsPanel"
      class="ws-api-response-docs fixed z-[120] flex w-[min(440px,calc(100vw-24px))] flex-col overflow-hidden rounded-xl border border-black/[0.10] bg-white shadow-[0_12px_36px_rgba(0,0,0,0.16)] dark:border-white/[0.12] dark:bg-[#161616]"
      :style="docsStyle"
      role="dialog"
      aria-label="响应字段说明"
    >
      <header class="flex shrink-0 items-center gap-1.5 border-b border-black/[0.06] px-3 py-2 dark:border-white/[0.08]">
        <span class="text-[12px] font-semibold">响应字段说明</span>
        <span
          v-if="matchedDocResponse"
          class="ws-api-status rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums"
          :class="statusBadgeClass(Number(matchedDocResponse.status) || 0)"
        >{{ matchedDocResponse.status }}</span>
        <span class="ml-auto flex items-center gap-1">
          <button
            type="button"
            class="ws-api-response-docs-pin inline-flex h-6 items-center gap-1 rounded-md px-1.5 text-[11px] font-medium transition-colors"
            :class="docsPinned
              ? 'bg-[#18181b] text-white dark:bg-[#ededed] dark:text-[#18181b]'
              : 'text-[#52525b] hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]'"
            :title="docsPinned ? '取消置顶（点击窗口外自动关闭）' : '置顶（点击窗口外不关闭）'"
            :aria-pressed="docsPinned"
            @click="docsPinned = !docsPinned"
          >
            <svg class="h-3 w-3" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M5.5 2.5h5l-.8 3.2 2 2.3v1.2H4.3V8l2-2.3L5.5 2.5z" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round" />
              <path d="M8 9.2v4.3" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" />
            </svg>
            {{ docsPinned ? '已置顶' : '置顶' }}
          </button>
          <button
            type="button"
            class="inline-flex h-6 w-6 items-center justify-center rounded-md text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
            title="关闭"
            aria-label="关闭响应字段说明"
            @click="docsOpen = false"
          >
            <svg class="h-3 w-3" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            </svg>
          </button>
        </span>
      </header>
      <div class="min-h-0 flex-1 overflow-y-auto p-3 text-[12px]">
        <template v-if="matchedDocResponse">
          <div v-if="matchedDocResponse.contentType || matchedDocResponse.description" class="mb-2 grid gap-1">
            <span
              v-if="matchedDocResponse.contentType"
              class="font-mono text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]"
            >{{ matchedDocResponse.contentType }}</span>
            <ApiDocMarkdown v-if="matchedDocResponse.description" :text="matchedDocResponse.description" />
          </div>
          <ApiDocFields v-if="matchedDocResponse.fields.length" :fields="matchedDocResponse.fields" />
          <p v-else class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">文档没有列出该响应的字段。</p>
          <div v-if="matchedDocResponse.example" class="mt-3 grid gap-1">
            <span class="text-[10px] font-semibold uppercase tracking-[0.04em] text-[#a1a1aa] dark:text-[#a1a1a1]">示例</span>
            <ApiJsonCode :text="matchedDocResponse.example" />
          </div>
        </template>
        <p v-else class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">当前响应在导入的 Swagger 文档里没有字段说明。</p>
      </div>
    </div>

    <div v-if="!collapsed" ref="resultScroll" class="relative min-h-0 flex-1 overflow-y-auto">
      <div
        v-if="loading"
        class="ws-api-response__loading flex h-full min-h-[180px] flex-col items-center justify-center gap-3 text-[12px] text-[#52525b] dark:text-[#a1a1a1]"
      >
        <span class="h-5 w-5 animate-spin rounded-full border-2 border-black/15 border-t-[#18181b] dark:border-white/15 dark:border-t-[#ededed]"></span>
        正在发送请求…
      </div>

      <div
        v-else-if="error"
        class="ws-api-response__error m-4 flex items-start gap-2.5 rounded-xl border border-[#dc2626]/20 bg-[#dc2626]/[0.06] px-4 py-3 text-[13px] leading-relaxed text-[#b91c1c] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.08] dark:text-[#fca5a5]"
        role="alert"
      >
        <svg class="mt-0.5 h-4 w-4 shrink-0" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <circle cx="8" cy="8" r="5.8" stroke="currentColor" stroke-width="1.4" />
          <path d="M8 4.8v3.8M8 11.1v.1" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
        </svg>
        <span class="min-w-0 break-words">{{ error }}</span>
      </div>

      <div
        v-else-if="!response"
        class="ws-api-response__empty flex h-full min-h-[180px] flex-col items-center justify-center gap-1.5 px-6 text-center"
      >
        <svg class="h-7 w-7 text-black/15 dark:text-white/20" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <path d="M5 12h14M13 6l6 6-6 6" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
        <p class="text-[13px] font-medium text-[#52525b] dark:text-[#a1a1a1]">发送请求后在这里查看响应</p>
        <p class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">按 Ctrl / ⌘ + Enter 发送</p>
      </div>

      <template v-else>
        <div
          v-if="tab === 'body'"
          class="ws-api-response__body p-4"
        >
          <div
            v-if="isBinary"
            class="ws-api-response__binary flex flex-col items-start gap-3 rounded-xl border border-black/[0.06] bg-black/[0.02] px-4 py-3 text-[12px] text-[#52525b] dark:border-white/[0.08] dark:bg-white/[0.03] dark:text-[#a1a1a1]"
          >
            <p>
              二进制响应（{{ formatBytes(response.sizeBytes) }}）<template v-if="contentType"> · {{ contentType }}</template>，无法文本预览，可下载为 <span class="font-medium text-[#18181b] dark:text-[#ededed]">{{ downloadName }}</span>。
            </p>
            <Button variant="secondary" size="sm" class="h-8 min-h-8" @click="downloadResponse">下载文件</Button>
          </div>
          <p
            v-else-if="!response.body"
            class="text-[12px] text-[#a1a1aa] dark:text-[#a1a1a1]"
          >（空响应体）</p>
          <pre
            v-else
            ref="bodyPre"
            class="ws-api-code m-0 whitespace-pre-wrap break-words font-mono text-[12px] leading-relaxed text-[#18181b] dark:text-[#ededed]"
          ><template v-if="bodyAnalysis"><span
              v-for="(token, index) in bodyAnalysis.tokens"
              :key="index"
              :class="jsonTokenClass(token)"
            >{{ token.text }}</span></template><template v-else>{{ bodyText }}</template></pre>
          <p
            v-if="response.truncated"
            class="mt-3 rounded-lg bg-[#d97706]/[0.08] px-3 py-2 text-[11px] text-[#b45309] dark:bg-[#fbbf24]/[0.10] dark:text-[#fcd34d]"
          >{{ isBinary ? '响应体超过 2MB，已截断，下载文件可能无法正常打开。' : '响应体超过 2MB，仅展示前 2MB 内容。' }}</p>
        </div>

        <div v-else class="ws-api-response__headers p-2">
          <div
            v-for="(header, index) in response.headers"
            :key="`${header.key}-${index}`"
            class="grid grid-cols-[minmax(120px,0.7fr)_minmax(0,1.5fr)] gap-3 rounded-lg px-2.5 py-1.5 text-[12px] hover:bg-black/[0.03] dark:hover:bg-white/[0.04]"
          >
            <span class="break-all font-mono font-medium text-[#52525b] dark:text-[#a1a1a1]">{{ header.key }}</span>
            <span class="break-all font-mono text-[#18181b] dark:text-[#ededed]">{{ header.value }}</span>
          </div>
        </div>
      </template>
    </div>
  </section>
</template>
