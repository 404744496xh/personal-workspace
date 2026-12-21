<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import Button from '../../shared/components/ui/Button.vue'
import { copyText } from '../../shared/utils'
import { isContextMenuOpen } from '../../shared/contextMenu'
import JsonCodeEditor from '../toolbox/components/JsonCodeEditor.vue'
import JsonTree from '../toolbox/components/JsonTree.vue'
import { JsonSyntaxError, parseJson, stringifyJson } from '../toolbox/lib/json'
import type { JsonPathSegment } from '../toolbox/lib/json'

const props = defineProps<{
  source: 'request' | 'response'
  method: string
  url: string
  text: string
}>()

const emit = defineEmits<{
  close: []
  apply: [text: string]
  'open-toolbox': [text: string]
}>()

const draft = ref(props.text)
const view = ref<'edit' | 'tree'>('edit')
const editorRef = ref<InstanceType<typeof JsonCodeEditor> | null>(null)
const copied = ref(false)
let copiedTimer: ReturnType<typeof setTimeout> | undefined

const sourceLabel = computed(() => (props.source === 'response' ? '响应体' : '请求体'))
const applyLabel = computed(() => (props.source === 'response' ? '设为请求体' : '写回请求体'))

const status = computed<{ valid: boolean; node: ReturnType<typeof parseJson> | null; message: string }>(() => {
  if (!draft.value.trim()) return { valid: false, node: null, message: '请输入 JSON 内容' }
  try {
    const node = parseJson(draft.value)
    return { valid: true, node, message: '' }
  } catch (error) {
    if (error instanceof JsonSyntaxError) {
      return { valid: false, node: null, message: `第 ${error.line} 行第 ${error.column} 列：${error.message}` }
    }
    return { valid: false, node: null, message: error instanceof Error ? error.message : 'JSON 语法错误' }
  }
})
const canApply = computed(() => status.value.valid && status.value.node !== null)
const byteSize = computed(() => new TextEncoder().encode(draft.value).length)

function formatDraft(mode: 'format' | 'minify'): void {
  if (!status.value.valid || !status.value.node) return
  draft.value = stringifyJson(status.value.node, { indent: mode === 'format' ? 2 : '' })
}

function handleLocate(target: { path: JsonPathSegment[]; start: number; end: number }): void {
  view.value = 'edit'
  void nextTick(() => editorRef.value?.selectRange(target.start, target.end))
}

async function copyDraft(): Promise<void> {
  const ok = await copyText(draft.value)
  if (!ok) return
  copied.value = true
  if (copiedTimer) window.clearTimeout(copiedTimer)
  copiedTimer = window.setTimeout(() => { copied.value = false }, 1500)
}

function applyDraft(): void {
  if (!canApply.value) return
  emit('apply', draft.value)
}

function openToolbox(): void {
  if (!canApply.value) return
  emit('open-toolbox', draft.value)
}

function onKeydown(event: KeyboardEvent): void {
  if (event.key !== 'Escape' || isContextMenuOpen()) return
  event.preventDefault()
  event.stopPropagation()
  emit('close')
}

onMounted(() => {
  window.addEventListener('keydown', onKeydown, true)
  void nextTick(() => editorRef.value?.focus())
})

onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown, true)
  if (copiedTimer) window.clearTimeout(copiedTimer)
})
</script>

<template>
  <aside
    class="ws-api-json-dock flex flex-col overflow-hidden rounded-xl border border-black/[0.08] bg-white shadow-[0_16px_40px_rgba(0,0,0,0.16)] dark:border-white/[0.08] dark:bg-[#111111] dark:shadow-[0_16px_40px_rgba(0,0,0,0.5)]"
    aria-label="JSON 工具"
  >
    <header class="flex min-h-12 shrink-0 items-center gap-2 border-b border-black/[0.06] px-4 py-2 dark:border-white/[0.08]">
      <svg class="h-4 w-4 shrink-0" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <path d="M5.5 2.8c-1.5 0-2 .7-2 2v1.3c0 .9-.4 1.4-1.2 1.7.8.3 1.2.8 1.2 1.7v1.3c0 1.3.5 2 2 2M10.5 2.8c1.5 0 2 .7 2 2v1.3c0 .9.4 1.4 1.2 1.7-.8.3-1.2.8-1.2 1.7v1.3c0 1.3-.5 2-2 2" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
      </svg>
      <h3 class="text-[13px] font-semibold">JSON 工具</h3>
      <span class="rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]">{{ sourceLabel }}</span>
      <Button
        variant="ghost"
        size="icon"
        class="ml-auto h-8 w-8 min-h-0"
        title="关闭 JSON 工具"
        aria-label="关闭 JSON 工具"
        @click="emit('close')"
      >
        <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
        </svg>
      </Button>
    </header>

    <div class="flex min-w-0 shrink-0 items-center gap-2 border-b border-black/[0.06] bg-black/[0.025] px-4 py-2 text-[11px] dark:border-white/[0.08] dark:bg-white/[0.03]">
      <span class="shrink-0 font-mono font-semibold" :class="'text-[#18181b] dark:text-[#ededed]'">{{ method }}</span>
      <span class="min-w-0 truncate font-mono text-[#52525b] dark:text-[#a1a1a1]" :title="url">{{ url }}</span>
    </div>

    <div class="flex shrink-0 flex-wrap items-center gap-1.5 border-b border-black/[0.06] px-3 py-2 dark:border-white/[0.08]">
      <Button
        variant="ghost"
        size="sm"
        class="h-7 min-h-0 px-2 text-[11px]"
        title="格式化 JSON"
        :disabled="!canApply"
        @click="formatDraft('format')"
      >格式化</Button>
      <Button
        variant="ghost"
        size="sm"
        class="h-7 min-h-0 px-2 text-[11px]"
        title="压缩为单行 JSON"
        :disabled="!canApply"
        @click="formatDraft('minify')"
      >压缩</Button>
      <div class="flex items-center gap-0.5 rounded-lg bg-black/[0.04] p-0.5 dark:bg-white/[0.06]">
        <button
          type="button"
          class="h-6 rounded-md px-2 text-[11px] font-medium transition-colors"
          :class="view === 'edit'
            ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
            : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
          :aria-pressed="view === 'edit'"
          @click="view = 'edit'"
        >编辑</button>
        <button
          type="button"
          class="h-6 rounded-md px-2 text-[11px] font-medium transition-colors"
          :class="view === 'tree'
            ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
            : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
          :aria-pressed="view === 'tree'"
          @click="view = 'tree'"
        >树视图</button>
      </div>
      <Button
        variant="ghost"
        size="sm"
        class="ml-auto h-7 min-h-0 px-2 text-[11px]"
        :disabled="!draft"
        @click="copyDraft"
      >{{ copied ? '已复制' : '复制' }}</Button>
    </div>

    <div class="flex min-h-0 flex-1 flex-col p-3">
      <div v-if="view === 'edit'" class="min-h-0 flex-1">
        <JsonCodeEditor
          ref="editorRef"
          v-model="draft"
          class="h-full"
          height-class="min-h-[220px] flex-1"
          placeholder="{ }"
          aria-label="JSON 工具编辑内容"
        />
      </div>
      <div v-else class="min-h-0 flex-1 overflow-y-auto">
        <div v-if="!canApply" class="rounded-lg border border-[#dc2626]/25 bg-[#dc2626]/[0.04] px-3 py-2 text-[12px] text-[#dc2626] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.06] dark:text-[#f87171]">
          {{ status.message }}
        </div>
        <JsonTree v-else-if="status.node" :node="status.node" @locate="handleLocate" />
      </div>
    </div>

    <footer class="flex shrink-0 flex-wrap items-center gap-2 border-t border-black/[0.06] px-3 py-2.5 dark:border-white/[0.08]">
      <span
        class="flex min-w-0 flex-1 items-center gap-1.5 text-[11px]"
        :class="canApply ? 'text-[#16a34a] dark:text-[#4ade80]' : 'text-[#dc2626] dark:text-[#f87171]'"
        :title="canApply ? '' : status.message"
      >
        <span class="h-1.5 w-1.5 shrink-0 rounded-full bg-current"></span>
        <span class="min-w-0 truncate">{{ canApply ? '校验通过' : status.message }} · {{ byteSize }} B</span>
      </span>
      <Button
        variant="secondary"
        size="sm"
        class="h-8 min-h-8 px-2.5 text-[12px]"
        title="在工具箱 JSON 工作台中打开"
        :disabled="!canApply"
        @click="openToolbox"
      >在工具箱打开</Button>
      <Button
        variant="primary"
        size="sm"
        class="h-8 min-h-8 px-2.5 text-[12px]"
        :disabled="!canApply"
        @click="applyDraft"
      >{{ applyLabel }}</Button>
    </footer>
  </aside>
</template>
