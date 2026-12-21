<script setup lang="ts">
import { computed, onUnmounted, ref, watch } from 'vue'
import Button from '../../../shared/components/ui/Button.vue'
import Input from '../../../shared/components/ui/Input.vue'
import { copyText } from '../../../shared/utils'
import {
  formatJsonPath,
  nodePreview,
  nodeToCompactJson,
  searchJsonTree
} from '../lib/json'
import type { JsonNode, JsonPathSegment } from '../lib/json'

interface TreeRow {
  path: JsonPathSegment[]
  node: JsonNode
  depth: number
}

const props = defineProps<{ node: JsonNode }>()
const emit = defineEmits<{
  locate: [target: { path: JsonPathSegment[]; start: number; end: number }]
}>()

const search = ref('')
const expandedKeys = ref<Set<string>>(new Set(['$']))
const visibleLimit = ref(300)
const copied = ref('')
let copiedTimer: ReturnType<typeof setTimeout> | undefined

watch(() => props.node, () => {
  expandedKeys.value = new Set(['$'])
  visibleLimit.value = 300
  search.value = ''
})

onUnmounted(() => {
  if (copiedTimer) clearTimeout(copiedTimer)
})

const searchResult = computed(() => {
  const query = search.value.trim()
  if (!query) return null
  return searchJsonTree(props.node, query, 200)
})

function isContainer(node: JsonNode): boolean {
  return node.kind === 'object' || node.kind === 'array'
}

function isExpanded(path: JsonPathSegment[]): boolean {
  return expandedKeys.value.has(formatJsonPath(path))
}

function toggle(path: JsonPathSegment[]): void {
  const key = formatJsonPath(path)
  const next = new Set(expandedKeys.value)
  if (next.has(key)) next.delete(key)
  else next.add(key)
  expandedKeys.value = next
}

function expandRoot(): void {
  expandedKeys.value = new Set(['$'])
}

function collapseAll(): void {
  expandedKeys.value = new Set()
}

const treeData = computed(() => {
  const rows: TreeRow[] = []
  const limit = visibleLimit.value
  let hasMore = false
  const visit = (node: JsonNode, path: JsonPathSegment[], depth: number): void => {
    if (rows.length >= limit) {
      hasMore = true
      return
    }
    rows.push({ path, node, depth })
    if (!isContainer(node) || !expandedKeys.value.has(formatJsonPath(path))) return
    if (node.kind === 'object') {
      for (const entry of node.entries) {
        if (rows.length >= limit) {
          hasMore = true
          break
        }
        visit(entry.value, [...path, entry.key], depth + 1)
      }
    } else if (node.kind === 'array') {
      for (let index = 0; index < node.items.length; index += 1) {
        if (rows.length >= limit) {
          hasMore = true
          break
        }
        visit(node.items[index], [...path, index], depth + 1)
      }
    }
  }
  visit(props.node, [], 0)
  return { rows, hasMore }
})

function labelOf(path: JsonPathSegment[], depth: number): string {
  if (depth === 0) return '$'
  const segment = path[path.length - 1]
  if (typeof segment === 'number') return `[${segment}]`
  return JSON.stringify(segment)
}

function copyId(path: JsonPathSegment[], kind: 'value' | 'path'): string {
  return `${formatJsonPath(path)}|${kind}`
}

function copyNode(path: JsonPathSegment[], node: JsonNode, kind: 'value' | 'path'): Promise<void> {
  return doCopy(path, node, kind)
}

function locateNode(path: JsonPathSegment[], node: JsonNode): void {
  emit('locate', { path, start: node.start, end: node.end })
}

async function doCopy(path: JsonPathSegment[], node: JsonNode, kind: 'value' | 'path'): Promise<void> {
  const text = kind === 'value' ? nodeToCompactJson(node) : formatJsonPath(path)
  const ok = await copyText(text)
  copied.value = ok ? copyId(path, kind) : ''
  if (copiedTimer) clearTimeout(copiedTimer)
  copiedTimer = setTimeout(() => {
    copied.value = ''
  }, 1500)
}

function showMore(): void {
  visibleLimit.value += 500
}

function valueClass(node: JsonNode): string {
  if (node.kind === 'string') return 'text-[#18181b] dark:text-[#ededed]'
  if (node.kind === 'number') return 'text-[#18181b] dark:text-[#ededed]'
  if (node.kind === 'boolean') return 'text-[#18181b] dark:text-[#ededed]'
  if (node.kind === 'null') return 'text-[#52525b] dark:text-[#a1a1a1]'
  return 'text-[#52525b] dark:text-[#a1a1a1]'
}
</script>

<template>
  <div class="flex flex-col gap-3">
    <div class="flex flex-wrap items-center gap-2">
      <div class="relative min-w-[180px] flex-1 sm:max-w-[320px]">
        <svg
          class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-black/30 dark:text-white/30"
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden="true"
        >
          <circle cx="7" cy="7" r="4.5" stroke="currentColor" stroke-width="1.5" />
          <path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
        </svg>
        <Input v-model="search" class="pl-9" placeholder="搜索键、值，或输入 $ 路径" aria-label="搜索 JSON 键、值或路径" />
      </div>
      <Button size="sm" @click="expandRoot">展开根节点</Button>
      <Button size="sm" @click="collapseAll">折叠全部</Button>
    </div>

    <template v-if="searchResult">
      <p class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
        找到 {{ searchResult.total }} 个匹配
        <span v-if="searchResult.total > searchResult.matches.length">，仅显示前 {{ searchResult.matches.length }} 个</span>
      </p>
      <p v-if="!searchResult.matches.length" class="rounded-lg border border-dashed border-black/[0.12] px-3 py-8 text-center text-[12.5px] text-[#52525b] dark:border-white/10 dark:text-[#a1a1a1]">
        没有匹配的键或值
      </p>
      <div v-else class="max-h-[460px] overflow-auto rounded-lg border border-black/[0.08] dark:border-white/10">
        <div
          v-for="(match, index) in searchResult.matches"
          :key="index"
          class="group flex items-start justify-between gap-2 border-b border-black/[0.06] px-3 py-2 last:border-b-0 dark:border-white/[0.08]"
        >
          <div class="min-w-0 flex-1 font-mono text-[12px]">
            <p class="break-all text-[#52525b] dark:text-[#a1a1a1]">{{ formatJsonPath(match.path) }}</p>
            <p class="mt-0.5 break-all" :class="valueClass(match.node)">{{ nodePreview(match.node, 160) }}</p>
          </div>
          <div class="flex shrink-0 items-center gap-1">
            <button
              type="button"
              class="rounded px-1.5 py-0.5 text-[11px] text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
              @click="locateNode(match.path, match.node)"
            >定位</button>
            <button
              type="button"
              class="rounded px-1.5 py-0.5 text-[11px] text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
              @click="copyNode(match.path, match.node, 'value')"
            >{{ copied === copyId(match.path, 'value') ? '已复制' : '复制值' }}</button>
            <button
              type="button"
              class="rounded px-1.5 py-0.5 text-[11px] text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
              @click="copyNode(match.path, match.node, 'path')"
            >{{ copied === copyId(match.path, 'path') ? '已复制' : '复制路径' }}</button>
          </div>
        </div>
      </div>
    </template>

    <template v-else>
      <div class="max-h-[460px] overflow-auto rounded-lg border border-black/[0.08] py-1 dark:border-white/10">
        <div
          v-for="(row, index) in treeData.rows"
          :key="index"
          class="group flex items-start gap-2 px-2 py-0.5 hover:bg-black/[0.03] dark:hover:bg-white/[0.04]"
        >
          <div class="flex min-w-0 flex-1 items-start font-mono text-[12px] leading-relaxed" :style="{ paddingLeft: `${row.depth * 16}px` }">
            <button
              v-if="isContainer(row.node)"
              type="button"
              class="mt-[1px] flex h-4 w-4 shrink-0 items-center justify-center rounded text-[#52525b] transition-colors hover:bg-black/[0.06] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
              :aria-label="isExpanded(row.path) ? '折叠节点' : '展开节点'"
              @click="toggle(row.path)"
            >
              <svg
                class="h-3 w-3 transition-transform duration-150"
                :class="isExpanded(row.path) ? 'rotate-90' : ''"
                viewBox="0 0 16 16"
                fill="none"
                aria-hidden="true"
              >
                <path d="M6 4l4 4-4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
            <span v-else class="h-4 w-4 shrink-0"></span>
            <span class="min-w-0 break-all">
              <span class="text-[#52525b] dark:text-[#a1a1a1]">{{ labelOf(row.path, row.depth) }}</span>
              <span class="text-black/25 dark:text-white/25">: </span>
              <span :class="valueClass(row.node)">{{ nodePreview(row.node, 160) }}</span>
            </span>
          </div>
          <div class="flex shrink-0 items-center gap-1 opacity-100 sm:opacity-0 sm:group-hover:opacity-100 sm:group-focus-within:opacity-100">
            <button
              type="button"
              class="rounded px-1.5 py-0.5 text-[11px] text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
              @click="locateNode(row.path, row.node)"
            >定位</button>
            <button
              type="button"
              class="rounded px-1.5 py-0.5 text-[11px] text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
              @click="copyNode(row.path, row.node, 'value')"
            >{{ copied === copyId(row.path, 'value') ? '已复制' : '值' }}</button>
            <button
              type="button"
              class="rounded px-1.5 py-0.5 text-[11px] text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
              @click="copyNode(row.path, row.node, 'path')"
            >{{ copied === copyId(row.path, 'path') ? '已复制' : '路径' }}</button>
          </div>
        </div>
      </div>
      <div v-if="treeData.hasMore" class="flex flex-wrap items-center gap-2 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
        <span>已显示前 {{ visibleLimit }} 个节点</span>
        <Button size="sm" @click="showMore">显示更多</Button>
      </div>
    </template>
  </div>
</template>
