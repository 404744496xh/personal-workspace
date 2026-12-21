<script setup lang="ts">
import { computed, nextTick, onActivated, onDeactivated, onMounted, onUnmounted, ref, watch } from 'vue'
import CopyButton from '../components/CopyButton.vue'
import HistoryButtons from '../components/HistoryButtons.vue'
import JsonCodeEditor from '../components/JsonCodeEditor.vue'
import JsonTree from '../components/JsonTree.vue'
import ResultPane from '../components/ResultPane.vue'
import SegmentedTabs from '../components/SegmentedTabs.vue'
import Button from '../../../shared/components/ui/Button.vue'
import Input from '../../../shared/components/ui/Input.vue'
import Modal from '../../../shared/components/ui/Modal.vue'
import Select from '../../../shared/components/ui/Select.vue'
import { copyText } from '../../../shared/utils'
import { applyJsonToApi, clearJsonContext, jsonBridge, requestOpenApiView } from '../../../shared/jsonBridge'
import {
  JSON_PATH_MAX_INPUT_CHARS,
  JSON_TREE_MAX_NODES,
  JsonSyntaxError,
  countJsonNodes,
  findJsonLocationAtOffset,
  formatJsonPath,
  nodeToCompactJson,
  parseJson,
  queryJsonPath,
  stringifyJson
} from '../lib/json'
import type { JsonNode, JsonPathSegment } from '../lib/json'
import {
  buildJsonTable,
  escapeJsonAsString,
  expandNestedJson,
  fixAndExtractJson,
  generateTypeScript,
  generateZodSchema,
  toCsv,
  toEnv,
  toYaml
} from '../lib/jsonTools'
import { downloadText } from '../lib/download'
import { useHistory } from '../lib/history'

const PATH_DISPLAY_LIMIT = 200
const TABLE_ROW_LIMIT = 200
const EXAMPLE_JSON = `{
  "name": "个人工作台",
  "version": 2,
  "bigNumber": 9007199254740993123456789,
  "tags": ["json", "toolbox"],
  "nested": {
    "enabled": true,
    "ratio": 0.75,
    "items": [
      { "id": 1, "title": "格式化" },
      { "id": 2, "title": "树形查看" }
    ],
    "empty": null
  }
}`

interface ParsedState {
  node: JsonNode | null
  error: string
  errorInfo: JsonSyntaxError | null
}

interface ResultModalState {
  title: string
  label: string
  text: string
  fileName: string
  mime: string
}

type ToolAction = 'expand' | 'escape' | 'repair' | 'ts' | 'zod' | 'csv' | 'yaml' | 'env' | 'jsonpath' | 'table'

const source = ref('')
const indent = ref('2')
const view = ref<'edit' | 'tree' | 'table' | 'jsonpath'>('edit')
const viewOptions = [
  { value: 'edit', label: '编辑' },
  { value: 'tree', label: '树视图' },
  { value: 'table', label: '表格' },
  { value: 'jsonpath', label: 'JSONPath' }
]
const actionError = ref('')
const pathExpr = ref('$')
const copied = ref('')
const cursorOffset = ref(0)
const toolsOpen = ref(false)
const toolsMenuRef = ref<HTMLElement | null>(null)
const resultModal = ref<ResultModalState | null>(null)
let copiedTimer: ReturnType<typeof setTimeout> | undefined
let parseTimer: ReturnType<typeof setTimeout> | undefined
const sourceArea = ref<{ selectRange: (start: number, end?: number) => void; focus: () => void } | null>(null)

const {
  canUndo,
  canRedo,
  beginEdit,
  action: historyAction,
  undo: undoHistory,
  redo: redoHistory
} = useHistory<string>({
  snapshot: () => source.value,
  restore: (value) => {
    source.value = value
  },
  equals: (left, right) => left === right
})

const parsed = ref<ParsedState>({ node: null, error: '', errorInfo: null })

function messageOf(error: unknown): string {
  return error instanceof Error ? error.message : '操作失败'
}

function describeError(error: unknown): string {
  if (error instanceof JsonSyntaxError) {
    return `第 ${error.line} 行第 ${error.column} 列：${error.message}`
  }
  return error instanceof Error ? error.message : 'JSON 解析失败'
}

function scheduleParse(): void {
  if (parseTimer) clearTimeout(parseTimer)
  if (!source.value.trim()) {
    parsed.value = { node: null, error: '', errorInfo: null }
    return
  }
  parseTimer = setTimeout(() => {
    try {
      const node = parseJson(source.value)
      parsed.value = { node, error: '', errorInfo: null }
    } catch (error) {
      parsed.value = {
        node: null,
        error: describeError(error),
        errorInfo: error instanceof JsonSyntaxError ? error : null
      }
    }
  }, 180)
}

watch(source, scheduleParse, { immediate: true })

const bridgeContext = computed(() => jsonBridge.context)
const canApplyContext = computed(() => Boolean(jsonBridge.context) && parsed.value.node !== null && !parsed.value.error)

function loadBridgeContext(text: string): void {
  actionError.value = ''
  if (source.value !== text) applyChange(text)
  view.value = 'edit'
}

let loadedBridgeNonce = -1

function syncBridgeContext(): void {
  if (!jsonBridge.context) return
  if (loadedBridgeNonce === jsonBridge.openToolboxNonce) return
  loadedBridgeNonce = jsonBridge.openToolboxNonce
  loadBridgeContext(jsonBridge.context.text)
}

watch(() => jsonBridge.openToolboxNonce, syncBridgeContext, { immediate: true })
onActivated(syncBridgeContext)

function returnToApi(): void {
  clearJsonContext()
  requestOpenApiView()
}

function applyToApi(): void {
  if (!jsonBridge.context) return
  actionError.value = ''
  if (!source.value.trim()) {
    actionError.value = '请输入 JSON 内容'
    return
  }
  try {
    parseJson(source.value)
  } catch (error) {
    actionError.value = `无法写回：${describeError(error)}`
    return
  }
  if (!applyJsonToApi(source.value)) {
    actionError.value = '当前 API 调试页不可用，无法写回'
    return
  }
  clearJsonContext()
  requestOpenApiView()
}

function handleDocumentPointerDown(event: PointerEvent): void {
  if (!toolsOpen.value) return
  const menu = toolsMenuRef.value
  if (menu && event.target instanceof Node && menu.contains(event.target)) return
  toolsOpen.value = false
}

onMounted(() => {
  document.addEventListener('pointerdown', handleDocumentPointerDown)
})

onUnmounted(() => {
  document.removeEventListener('pointerdown', handleDocumentPointerDown)
  if (parseTimer) clearTimeout(parseTimer)
  if (copiedTimer) clearTimeout(copiedTimer)
})

onDeactivated(() => {
  toolsOpen.value = false
})

function indentValue(): string | number {
  return indent.value === 'tab' ? '\t' : Number(indent.value)
}

function handleUserInput(next: string): void {
  actionError.value = ''
  beginEdit()
  source.value = next
}

function handleCursor(position: { start: number; end: number }): void {
  cursorOffset.value = position.start
}

function applyChange(next: string): void {
  if (next === source.value) return
  actionError.value = ''
  historyAction(() => {
    source.value = next
  })
}

function transformSource(mode: 'format' | 'minify' | 'sort'): void {
  actionError.value = ''
  const label = mode === 'format' ? '格式化' : mode === 'minify' ? '压缩' : '键排序'
  if (!source.value.trim()) {
    parsed.value = { node: null, error: '', errorInfo: null }
    actionError.value = '请输入 JSON 内容'
    return
  }
  let node: JsonNode
  try {
    node = parseJson(source.value)
  } catch (error) {
    parsed.value = {
      node: null,
      error: describeError(error),
      errorInfo: error instanceof JsonSyntaxError ? error : null
    }
    actionError.value = `无法${label}：${describeError(error)}`
    return
  }
  const next = stringifyJson(node, {
    indent: mode === 'minify' ? '' : indentValue(),
    sortKeys: mode === 'sort'
  })
  parsed.value = { node, error: '', errorInfo: null }
  applyChange(next)
}

function parseCurrentNode(): JsonNode | null {
  if (!source.value.trim()) {
    actionError.value = '请输入 JSON 内容'
    return null
  }
  try {
    const node = parseJson(source.value)
    parsed.value = { node, error: '', errorInfo: null }
    return node
  } catch (error) {
    parsed.value = {
      node: null,
      error: describeError(error),
      errorInfo: error instanceof JsonSyntaxError ? error : null
    }
    actionError.value = `无法解析 JSON：${describeError(error)}`
    return null
  }
}

function undoEdit(): void {
  actionError.value = ''
  undoHistory()
  view.value = 'edit'
  void nextTick(() => {
    sourceArea.value?.selectRange(source.value.length)
  })
}

function redoEdit(): void {
  actionError.value = ''
  redoHistory()
  view.value = 'edit'
  void nextTick(() => {
    sourceArea.value?.selectRange(source.value.length)
  })
}

function loadExample(): void {
  applyChange(EXAMPLE_JSON)
}

function clearSource(): void {
  applyChange('')
}

function goEdit(): void {
  view.value = 'edit'
}

function locateError(): void {
  const info = parsed.value.errorInfo
  if (!info) {
    view.value = 'edit'
    return
  }
  view.value = 'edit'
  void nextTick(() => {
    sourceArea.value?.selectRange(info.offset, Math.min(source.value.length, info.offset + 1))
  })
}

function handleLocate(target: { path: JsonPathSegment[]; start: number; end: number }): void {
  view.value = 'edit'
  void nextTick(() => {
    const start = Math.max(0, Math.min(target.start, source.value.length))
    const end = Math.max(start, Math.min(target.end, source.value.length, start + 200))
    sourceArea.value?.selectRange(start, end)
  })
}

function openResult(title: string, label: string, text: string, fileName: string, mime: string): void {
  resultModal.value = { title, label, text, fileName, mime }
}

function downloadResult(): void {
  if (!resultModal.value) return
  downloadText(resultModal.value.fileName, resultModal.value.text, resultModal.value.mime)
}

function downloadSource(): void {
  if (!source.value.trim()) return
  downloadText('data.json', source.value, 'application/json;charset=utf-8')
}

function runTool(action: ToolAction): void {
  toolsOpen.value = false
  actionError.value = ''
  if (action === 'jsonpath') {
    view.value = 'jsonpath'
    return
  }
  if (action === 'table') {
    view.value = 'table'
    return
  }
  if (!source.value.trim()) {
    actionError.value = '请输入 JSON 内容'
    return
  }
  if (action === 'repair') {
    try {
      applyChange(fixAndExtractJson(source.value, indentValue()))
    } catch (error) {
      actionError.value = messageOf(error)
    }
    return
  }
  if (action === 'expand') {
    try {
      applyChange(expandNestedJson(source.value, indentValue()))
    } catch (error) {
      actionError.value = messageOf(error)
    }
    return
  }
  if (action === 'escape') {
    applyChange(escapeJsonAsString(source.value))
    return
  }
  const node = parseCurrentNode()
  if (!node) return
  try {
    if (action === 'ts') {
      openResult('生成 TypeScript 类型', 'TypeScript', generateTypeScript(node), 'types.ts', 'text/typescript;charset=utf-8')
    } else if (action === 'zod') {
      openResult('生成 Zod Schema', 'Zod Schema', generateZodSchema(node), 'schema.ts', 'text/typescript;charset=utf-8')
    } else if (action === 'csv') {
      const text = toCsv(node)
      if (!text) {
        actionError.value = '当前 JSON 没有可导出的数据'
        return
      }
      openResult('导出 CSV', 'CSV', text, 'data.csv', 'text/csv;charset=utf-8')
    } else if (action === 'yaml') {
      openResult('导出 YAML', 'YAML', toYaml(node), 'data.yaml', 'text/yaml;charset=utf-8')
    } else if (action === 'env') {
      openResult('导出 .env', '.env', toEnv(node), '.env', 'text/plain;charset=utf-8')
    }
  } catch (error) {
    actionError.value = messageOf(error)
  }
}

function handleKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape' && toolsOpen.value) {
    toolsOpen.value = false
    event.preventDefault()
    return
  }
  if (!(event.ctrlKey || event.metaKey)) return
  const key = event.key.toLowerCase()
  if (event.shiftKey && key === 'f') {
    if (view.value !== 'edit') return
    event.preventDefault()
    transformSource('format')
  } else if (!event.shiftKey && key === 's') {
    event.preventDefault()
    downloadSource()
  }
}

const cursorPosition = computed(() => {
  const offset = Math.max(0, Math.min(cursorOffset.value, source.value.length))
  let line = 1
  let lineStart = 0
  for (let index = 0; index < offset; index += 1) {
    if (source.value.charCodeAt(index) === 10) {
      line += 1
      lineStart = index + 1
    }
  }
  return { line, column: offset - lineStart + 1 }
})

const cursorPathText = computed(() => {
  const node = parsed.value.node
  if (!node) return formatJsonPath([])
  try {
    return formatJsonPath(findJsonLocationAtOffset(node, cursorOffset.value).path)
  } catch {
    return formatJsonPath([])
  }
})

const lineCount = computed(() => Math.max(1, source.value.split('\n').length))
const byteSize = computed(() => new TextEncoder().encode(source.value).length)

const treeState = computed(() => {
  const node = parsed.value.node
  if (!node) return { node: null, count: 0, error: parsed.value.error }
  const count = countJsonNodes(node)
  if (count > JSON_TREE_MAX_NODES) {
    return {
      node: null,
      count,
      error: `节点数 ${count.toLocaleString()} 超过树视图上限 ${JSON_TREE_MAX_NODES.toLocaleString()}，请缩小 JSON`
    }
  }
  return { node, count, error: '' }
})

const tableState = computed(() => {
  const node = parsed.value.node
  if (!node) return { data: null, error: parsed.value.error }
  try {
    return { data: buildJsonTable(node), error: '' }
  } catch (error) {
    return { data: null, error: messageOf(error) }
  }
})

const visibleTableRows = computed(() => tableState.value.data?.rows.slice(0, TABLE_ROW_LIMIT) ?? [])
const totalTableRows = computed(() => tableState.value.data?.rows.length ?? 0)

interface JsonPathState {
  results: { path: JsonPathSegment[]; node: JsonNode }[] | null
  error: string
}

const pathState = computed<JsonPathState>(() => {
  const expression = pathExpr.value.trim()
  if (!expression) return { results: null, error: '请输入 JSONPath 表达式' }
  if (source.value.length > JSON_PATH_MAX_INPUT_CHARS) {
    return { results: null, error: 'JSON 内容超过 JSONPath 查询的 1 MB 上限' }
  }
  if (!parsed.value.node) {
    return { results: null, error: parsed.value.error || '' }
  }
  try {
    return { results: queryJsonPath(parsed.value.node, expression), error: '' }
  } catch (error) {
    return { results: null, error: error instanceof Error ? error.message : 'JSONPath 查询失败' }
  }
})

const visiblePathResults = computed(() => (pathState.value.results ?? []).slice(0, PATH_DISPLAY_LIMIT))

function resultPreview(text: string): string {
  return text.length > 300 ? `${text.slice(0, 300)}…` : text
}

async function copyResult(path: JsonPathSegment[], node: JsonNode, kind: 'value' | 'path'): Promise<void> {
  const text = kind === 'value' ? nodeToCompactJson(node) : formatJsonPath(path)
  const ok = await copyText(text)
  copied.value = ok ? `${formatJsonPath(path)}|${kind}` : ''
  if (copiedTimer) clearTimeout(copiedTimer)
  copiedTimer = setTimeout(() => {
    copied.value = ''
  }, 1500)
}
</script>

<template>
  <div class="flex flex-col gap-4" @keydown="handleKeydown">
    <div
      v-if="bridgeContext"
      class="flex flex-wrap items-center gap-2 rounded-xl border border-black/[0.08] bg-black/[0.025] px-3 py-2.5 dark:border-white/10 dark:bg-white/[0.04]"
    >
      <span class="flex min-w-0 flex-1 items-center gap-2 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
        <svg class="h-3.5 w-3.5 shrink-0" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M5.5 2.8c-1.5 0-2 .7-2 2v1.3c0 .9-.4 1.4-1.2 1.7.8.3 1.2.8 1.2 1.7v1.3c0 1.3.5 2 2 2M10.5 2.8c1.5 0 2 .7 2 2v1.3c0 .9.4 1.4 1.2 1.7-.8.3-1.2.8-1.2 1.7v1.3c0 1.3-.5 2-2 2" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
        </svg>
        <span class="min-w-0 truncate">
          来自 API 调试 · <span class="font-mono text-[#18181b] dark:text-[#ededed]">{{ bridgeContext.method }} {{ bridgeContext.url }}</span> · {{ bridgeContext.source === 'response' ? '响应体' : '请求体' }}
        </span>
      </span>
      <div class="flex shrink-0 items-center gap-1.5">
        <Button class="h-8 min-h-0 px-2.5 text-[12px]" @click="returnToApi">返回 API 调试</Button>
        <Button variant="primary" class="h-8 min-h-0 px-2.5 text-[12px]" :disabled="!canApplyContext" @click="applyToApi">
          {{ bridgeContext.source === 'response' ? '设为请求体' : '写回请求体' }}
        </Button>
      </div>
    </div>

    <div class="flex flex-wrap items-center gap-2">
      <SegmentedTabs v-model="view" :options="viewOptions" label="JSON 工作区视图" />
      <span class="hidden text-[11.5px] text-[#52525b] sm:inline dark:text-[#a1a1a1]">
        原地编辑，所有操作可撤销
      </span>
    </div>

    <template v-if="view === 'edit'">
      <div class="flex flex-wrap items-center gap-2">
        <Select v-model="indent" class="w-[108px]" aria-label="缩进方式">
          <option value="2">2 空格</option>
          <option value="4">4 空格</option>
          <option value="tab">制表符</option>
        </Select>
        <Button variant="primary" title="格式化 (Ctrl+Shift+F)" @click="transformSource('format')">格式化</Button>
        <Button @click="transformSource('minify')">压缩</Button>
        <Button @click="transformSource('sort')">键排序</Button>
        <HistoryButtons :can-undo="canUndo" :can-redo="canRedo" @undo="undoEdit" @redo="redoEdit" />
        <div ref="toolsMenuRef" class="relative">
          <Button :aria-expanded="toolsOpen" aria-haspopup="menu" @click="toolsOpen = !toolsOpen">
            工具
            <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M4 6l4 4 4-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </Button>
          <div
            v-if="toolsOpen"
            role="menu"
            class="absolute left-0 top-full z-50 mt-2 w-[280px] overflow-hidden rounded-xl border border-black/[0.08] bg-white p-1.5 shadow-[0_18px_48px_rgba(0,0,0,0.16)] dark:border-white/[0.1] dark:bg-[#161616] dark:shadow-[0_18px_48px_rgba(0,0,0,0.55)]"
          >
            <button type="button" role="menuitem" class="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] text-[#18181b] transition-colors hover:bg-black/[0.05] dark:text-[#ededed] dark:hover:bg-white/[0.08]" @click="runTool('expand')">
              展开嵌套转义
            </button>
            <button type="button" role="menuitem" class="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] text-[#18181b] transition-colors hover:bg-black/[0.05] dark:text-[#ededed] dark:hover:bg-white/[0.08]" @click="runTool('escape')">
              转义为字符串
            </button>
            <button type="button" role="menuitem" class="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] text-[#18181b] transition-colors hover:bg-black/[0.05] dark:text-[#ededed] dark:hover:bg-white/[0.08]" @click="runTool('repair')">
              修复 / 提取 JSON
            </button>
            <div class="my-1 h-px bg-black/[0.06] dark:bg-white/[0.08]"></div>
            <button type="button" role="menuitem" class="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] text-[#18181b] transition-colors hover:bg-black/[0.05] dark:text-[#ededed] dark:hover:bg-white/[0.08]" @click="runTool('ts')">
              生成 TypeScript 类型
            </button>
            <button type="button" role="menuitem" class="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] text-[#18181b] transition-colors hover:bg-black/[0.05] dark:text-[#ededed] dark:hover:bg-white/[0.08]" @click="runTool('zod')">
              生成 Zod Schema
            </button>
            <button type="button" role="menuitem" class="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] text-[#18181b] transition-colors hover:bg-black/[0.05] dark:text-[#ededed] dark:hover:bg-white/[0.08]" @click="runTool('csv')">
              导出 CSV
            </button>
            <button type="button" role="menuitem" class="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] text-[#18181b] transition-colors hover:bg-black/[0.05] dark:text-[#ededed] dark:hover:bg-white/[0.08]" @click="runTool('yaml')">
              导出 YAML
            </button>
            <button type="button" role="menuitem" class="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] text-[#18181b] transition-colors hover:bg-black/[0.05] dark:text-[#ededed] dark:hover:bg-white/[0.08]" @click="runTool('env')">
              导出 .env
            </button>
            <div class="my-1 h-px bg-black/[0.06] dark:bg-white/[0.08]"></div>
            <button type="button" role="menuitem" class="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] text-[#18181b] transition-colors hover:bg-black/[0.05] dark:text-[#ededed] dark:hover:bg-white/[0.08]" @click="runTool('jsonpath')">
              JSONPath 过滤
            </button>
            <button type="button" role="menuitem" class="flex w-full items-center rounded-lg px-2.5 py-2 text-left text-[12.5px] text-[#18181b] transition-colors hover:bg-black/[0.05] dark:text-[#ededed] dark:hover:bg-white/[0.08]" @click="runTool('table')">
              表格视图
            </button>
          </div>
        </div>
        <div class="flex flex-wrap items-center gap-1.5 sm:ml-auto">
          <Button size="sm" @click="loadExample">示例</Button>
          <Button size="sm" :disabled="!source" @click="clearSource">清空</Button>
        </div>
      </div>

      <div
        v-if="actionError"
        class="rounded-lg border border-[#dc2626]/25 bg-[#dc2626]/[0.04] px-3 py-2 text-[12.5px] text-[#dc2626] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.06] dark:text-[#f87171]"
      >
        {{ actionError }}
      </div>

      <div class="flex flex-col gap-2">
        <JsonCodeEditor
          ref="sourceArea"
          :model-value="source"
          label="JSON"
          placeholder="粘贴 JSON，格式化、压缩、键排序都会直接修改这里的内容"
          height-class="h-[340px]"
          @update:model-value="handleUserInput"
          @cursor="handleCursor"
        />
        <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 text-[11.5px] text-[#52525b] dark:text-[#a1a1a1]">
          <template v-if="!source.trim()">
            <span>待输入</span>
          </template>
          <span v-else-if="parsed.error" class="flex min-w-0 flex-wrap items-center gap-1 text-[#dc2626] dark:text-[#f87171]">
            <span class="break-all">{{ parsed.error }}</span>
            <Button v-if="parsed.errorInfo" size="sm" @click="locateError">定位</Button>
          </span>
          <span v-else-if="parsed.node" class="inline-flex items-center gap-1 text-[#16a34a] dark:text-[#4ade80]">
            <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M3 8.2l3.2 3.2L13 4.8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            校验通过
          </span>
          <span v-else>正在校验…</span>

          <span>· {{ lineCount }} 行</span>
          <span>· {{ byteSize.toLocaleString() }} B</span>
          <span>· 行 {{ cursorPosition.line }}，列 {{ cursorPosition.column }}</span>
          <span class="inline-flex min-w-0 items-center gap-1">
            当前位置
            <code class="max-w-[220px] truncate font-mono text-[#18181b] dark:text-[#ededed]">{{ cursorPathText }}</code>
            <CopyButton :text="cursorPathText" icon-only label="复制路径" />
          </span>
          <span class="ml-auto inline-flex items-center gap-1.5">
            <Button size="sm" :disabled="!source" title="下载 JSON (Ctrl+S)" @click="downloadSource">下载</Button>
            <CopyButton :text="source" label="复制 JSON" />
          </span>
        </div>
      </div>
    </template>

    <div v-else-if="view === 'tree'" class="min-w-0">
      <div v-if="!source.trim()" class="rounded-lg border border-dashed border-black/[0.12] px-3 py-12 text-center text-[12.5px] text-[#52525b] dark:border-white/10 dark:text-[#a1a1a1]">
        输入 JSON 后显示树形结构
        <Button size="sm" class="ml-2" @click="goEdit">去编辑</Button>
      </div>
      <div
        v-else-if="treeState.error"
        class="flex flex-wrap items-center gap-2 rounded-lg border border-[#dc2626]/25 bg-[#dc2626]/[0.04] px-3 py-2 text-[12.5px] text-[#dc2626] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.06] dark:text-[#f87171]"
      >
        <span class="min-w-0 break-all">{{ treeState.error }}</span>
        <Button v-if="parsed.errorInfo" size="sm" @click="locateError">返回编辑并定位</Button>
        <Button v-else size="sm" @click="goEdit">返回编辑</Button>
      </div>
      <template v-else-if="treeState.node">
        <p class="mb-2 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          共 {{ treeState.count.toLocaleString() }} 个节点，树视图只读；支持搜索键、值或输入 $ 路径精准定位
        </p>
        <JsonTree :node="treeState.node" @locate="handleLocate" />
      </template>
      <p v-else class="py-8 text-center text-[12.5px] text-[#52525b] dark:text-[#a1a1a1]">正在解析…</p>
    </div>

    <div v-else-if="view === 'table'" class="min-w-0">
      <div v-if="!source.trim()" class="rounded-lg border border-dashed border-black/[0.12] px-3 py-12 text-center text-[12.5px] text-[#52525b] dark:border-white/10 dark:text-[#a1a1a1]">
        输入 JSON 后显示表格视图
        <Button size="sm" class="ml-2" @click="goEdit">去编辑</Button>
      </div>
      <div
        v-else-if="tableState.error"
        class="flex flex-wrap items-center gap-2 rounded-lg border border-[#dc2626]/25 bg-[#dc2626]/[0.04] px-3 py-2 text-[12.5px] text-[#dc2626] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.06] dark:text-[#f87171]"
      >
        <span class="min-w-0 break-all">{{ tableState.error }}</span>
        <Button v-if="parsed.errorInfo" size="sm" @click="locateError">返回编辑并定位</Button>
        <Button v-else size="sm" @click="goEdit">返回编辑</Button>
      </div>
      <template v-else-if="tableState.data">
        <div v-if="!tableState.data.columns.length || !tableState.data.rows.length" class="rounded-lg border border-dashed border-black/[0.12] px-3 py-10 text-center text-[12.5px] text-[#52525b] dark:border-white/10 dark:text-[#a1a1a1]">
          当前 JSON 没有可显示为表格的数据
        </div>
        <template v-else>
          <p class="mb-2 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
            共 {{ tableState.data.columns.length }} 列、{{ totalTableRows }} 行
            <span v-if="totalTableRows > TABLE_ROW_LIMIT">（仅显示前 {{ TABLE_ROW_LIMIT }} 行）</span>
          </p>
          <div class="max-h-[480px] overflow-auto rounded-lg border border-black/[0.08] dark:border-white/10">
            <table class="min-w-full border-collapse text-left font-mono text-[12px]">
              <thead class="sticky top-0 z-10 bg-[#fafafa] dark:bg-[#181818]">
                <tr>
                  <th
                    v-for="column in tableState.data.columns"
                    :key="column"
                    class="whitespace-nowrap border-b border-r border-black/[0.08] px-2.5 py-2 font-medium text-[#52525b] last:border-r-0 dark:border-white/[0.08] dark:text-[#a1a1a1]"
                  >{{ column }}</th>
                </tr>
              </thead>
              <tbody>
                <tr
                  v-for="(row, rowIndex) in visibleTableRows"
                  :key="rowIndex"
                  class="border-b border-black/[0.06] last:border-b-0 dark:border-white/[0.08]"
                >
                  <td
                    v-for="(cell, cellIndex) in row"
                    :key="cellIndex"
                    class="max-w-[360px] whitespace-pre-wrap break-all border-r border-black/[0.06] px-2.5 py-1.5 align-top last:border-r-0 dark:border-white/[0.08]"
                  >{{ cell }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </template>
      </template>
      <p v-else class="py-8 text-center text-[12.5px] text-[#52525b] dark:text-[#a1a1a1]">正在解析…</p>
    </div>

    <div v-else class="flex min-w-0 flex-col gap-3">
      <label class="flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">JSONPath 表达式</span>
        <Input v-model="pathExpr" class="font-mono" placeholder="$..items[*].name" aria-label="JSONPath 表达式" />
      </label>
      <p class="text-[11.5px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
        支持 $、.key、['key']、[0]、[*]、..key、..* 与逗号并集；不支持过滤表达式 ?()。
      </p>

      <div v-if="!source.trim()" class="rounded-lg border border-dashed border-black/[0.12] px-3 py-10 text-center text-[12.5px] text-[#52525b] dark:border-white/10 dark:text-[#a1a1a1]">
        输入 JSON 后查询
        <Button size="sm" class="ml-2" @click="goEdit">去编辑</Button>
      </div>

      <div
        v-else-if="pathState.error"
        class="flex flex-wrap items-center gap-2 rounded-lg border border-[#dc2626]/25 bg-[#dc2626]/[0.04] px-3 py-2 break-words text-[12.5px] text-[#dc2626] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.06] dark:text-[#f87171]"
      >
        <span class="min-w-0">{{ pathState.error }}</span>
        <Button v-if="parsed.errorInfo" size="sm" @click="locateError">返回编辑并定位</Button>
        <Button v-else size="sm" @click="goEdit">返回编辑</Button>
      </div>

      <template v-else-if="pathState.results">
        <div class="flex flex-wrap items-center justify-between gap-2 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          <span>共 {{ pathState.results.length }} 条结果</span>
          <span v-if="pathState.results.length > PATH_DISPLAY_LIMIT">仅显示前 {{ PATH_DISPLAY_LIMIT }} 条</span>
        </div>
        <p v-if="!pathState.results.length" class="rounded-lg border border-dashed border-black/[0.12] px-3 py-10 text-center text-[12.5px] text-[#52525b] dark:border-white/10 dark:text-[#a1a1a1]">
          没有匹配的节点
        </p>
        <div v-else class="max-h-[430px] overflow-auto rounded-lg border border-black/[0.08] dark:border-white/10">
          <div
            v-for="(item, index) in visiblePathResults"
            :key="index"
            class="flex items-start justify-between gap-2 border-b border-black/[0.06] px-3 py-2 last:border-b-0 dark:border-white/[0.08]"
          >
            <div class="min-w-0 flex-1 font-mono text-[12px]">
              <p class="break-all text-[#52525b] dark:text-[#a1a1a1]">{{ formatJsonPath(item.path) }}</p>
              <p class="mt-0.5 break-all">{{ resultPreview(nodeToCompactJson(item.node)) }}</p>
            </div>
            <div class="flex shrink-0 items-center gap-1">
              <button
                type="button"
                class="rounded px-1.5 py-0.5 text-[11px] text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                @click="copyResult(item.path, item.node, 'value')"
              >{{ copied === `${formatJsonPath(item.path)}|value` ? '已复制' : '复制值' }}</button>
              <CopyButton :text="formatJsonPath(item.path)" label="复制路径" icon-only />
            </div>
          </div>
        </div>
      </template>
      <p v-else class="py-8 text-center text-[12.5px] text-[#52525b] dark:text-[#a1a1a1]">正在解析…</p>
    </div>

    <Modal v-if="resultModal" :title="resultModal.title" size="wide" @close="resultModal = null">
      <ResultPane
        :label="resultModal.label"
        :text="resultModal.text"
        height-class="min-h-[300px]"
        max-height-class="max-h-[55vh]"
      >
        <template #actions>
          <Button size="sm" @click="downloadResult">下载</Button>
        </template>
      </ResultPane>
    </Modal>
  </div>
</template>
