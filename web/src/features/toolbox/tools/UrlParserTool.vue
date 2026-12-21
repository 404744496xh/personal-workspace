<script setup lang="ts">
import { computed, ref } from 'vue'
import CodeArea from '../components/CodeArea.vue'
import HistoryButtons from '../components/HistoryButtons.vue'
import ResultPane from '../components/ResultPane.vue'
import Button from '../../../shared/components/ui/Button.vue'
import Input from '../../../shared/components/ui/Input.vue'
import { buildUrlWithParams, parseUrlForTool } from '../lib/web'
import type { ParsedUrlParts, UrlQueryParam } from '../lib/web'
import { useHistory } from '../lib/history'

const input = ref('')
const parsed = ref<ParsedUrlParts | null>(null)
const params = ref<UrlQueryParam[]>([])
const parseError = ref('')

function parseValue(value: string, syncParams: boolean): void {
  if (!value.trim()) {
    parsed.value = null
    parseError.value = ''
    if (syncParams) params.value = []
    return
  }
  try {
    const result = parseUrlForTool(value)
    parsed.value = result
    if (syncParams) params.value = result.params.map((param) => ({ ...param }))
    parseError.value = ''
  } catch (error) {
    parsed.value = null
    parseError.value = error instanceof Error ? error.message : 'URL 解析失败'
    if (syncParams) params.value = []
  }
}

parseValue(input.value, true)

interface UrlParserSnapshot {
  input: string
  params: UrlQueryParam[]
}

const { canUndo, canRedo, beginEdit, action, undo, redo } = useHistory<UrlParserSnapshot>({
  snapshot: () => ({ input: input.value, params: params.value.map((param) => ({ ...param })) }),
  restore: (state) => {
    input.value = state.input
    parseValue(state.input, false)
    params.value = state.params.map((param) => ({ ...param }))
  },
  equals: (leftState, rightState) => leftState.input === rightState.input
    && JSON.stringify(leftState.params) === JSON.stringify(rightState.params)
})

const rebuilt = computed<{ text: string; error: string }>(() => {
  if (!parsed.value) return { text: '', error: '' }
  try {
    return { text: buildUrlWithParams(input.value, params.value), error: '' }
  } catch (error) {
    return { text: '', error: error instanceof Error ? error.message : '无法重组 URL' }
  }
})

const componentRows = computed(() => {
  const data = parsed.value
  if (!data) return []
  const rows = [
    { label: '协议', value: data.protocol },
    { label: '用户名', value: data.username },
    { label: '密码', value: data.password },
    { label: '主机名', value: data.hostname },
    { label: '端口', value: data.port },
    { label: 'Origin', value: data.origin },
    { label: '路径', value: data.pathname },
    { label: 'Hash', value: data.hash }
  ]
  return rows.filter((row) => row.value !== '')
})

function handleUrlInput(next: string): void {
  beginEdit()
  input.value = next
  parseValue(next, true)
}

function clearInput(): void {
  action(() => {
    input.value = ''
    parseValue('', true)
  })
}

function addParam(): void {
  action(() => {
    params.value = [...params.value, { key: '', value: '' }]
  })
}

function removeParam(index: number): void {
  action(() => {
    params.value = params.value.filter((_, current) => current !== index)
  })
}

function updateParam(index: number, field: 'key' | 'value', value: string): void {
  beginEdit()
  params.value = params.value.map((param, current) => (
    current === index ? { ...param, [field]: value } : param
  ))
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <CodeArea
      :model-value="input"
      label="URL"
      placeholder="粘贴完整 URL，例如 https://example.com/path?name=value&tag=a&tag=b#section"
      height-class="min-h-[84px]"
      :wrap="false"
      @update:model-value="handleUrlInput"
    >
      <template #actions>
        <HistoryButtons :can-undo="canUndo" :can-redo="canRedo" @undo="undo" @redo="redo" />
        <Button size="sm" :disabled="!input" @click="clearInput">清空</Button>
      </template>
    </CodeArea>

    <div v-if="parseError" class="rounded-lg border border-[#dc2626]/25 bg-[#dc2626]/[0.04] px-3 py-2 text-[12.5px] text-[#dc2626] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.06] dark:text-[#f87171]">
      {{ parseError }}
    </div>

    <template v-else-if="parsed">
      <div class="grid gap-4 xl:grid-cols-2">
        <section class="overflow-hidden rounded-lg border border-black/[0.08] dark:border-white/10">
          <h3 class="border-b border-black/[0.06] px-3 py-2 text-[12px] font-medium text-[#52525b] dark:border-white/[0.08] dark:text-[#a1a1a1]">
            组成部分
          </h3>
          <div
            v-for="row in componentRows"
            :key="row.label"
            class="grid grid-cols-[72px_minmax(0,1fr)] gap-2 border-b border-black/[0.06] px-3 py-2 text-[12px] last:border-b-0 dark:border-white/[0.08]"
          >
            <span class="text-[#52525b] dark:text-[#a1a1a1]">{{ row.label }}</span>
            <span class="font-mono break-all">{{ row.value }}</span>
          </div>
        </section>

        <section class="flex flex-col gap-2 rounded-lg border border-black/[0.08] p-3 dark:border-white/10">
          <div class="flex items-center justify-between gap-2">
            <h3 class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">查询参数（{{ params.length }}）</h3>
            <Button size="sm" @click="addParam">添加参数</Button>
          </div>
          <p v-if="!params.length" class="py-4 text-center text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
            该 URL 没有查询参数
          </p>
          <div v-else class="flex flex-col gap-2">
            <div v-for="(param, index) in params" :key="index" class="grid grid-cols-[minmax(0,1fr)_minmax(0,1fr)_auto] items-center gap-1.5">
              <Input
                :model-value="param.key"
                class="font-mono"
                placeholder="参数名"
                aria-label="参数名"
                @update:model-value="updateParam(index, 'key', $event)"
              />
              <Input
                :model-value="param.value"
                class="font-mono"
                placeholder="参数值"
                aria-label="参数值"
                @update:model-value="updateParam(index, 'value', $event)"
              />
              <Button
                variant="ghost"
                size="icon"
                title="删除参数"
                aria-label="删除参数"
                @click="removeParam(index)"
              >
                <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                  <path d="M3.5 4.5h9M6.5 4.5V3h3v1.5M5 4.5l.5 8h5l.5-8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
                </svg>
              </Button>
            </div>
          </div>
        </section>
      </div>

      <ResultPane
        label="重组后的 URL"
        :text="rebuilt.text"
        :error="rebuilt.error"
        height-class="min-h-[60px]"
        max-height-class="max-h-none"
      />
    </template>

    <p v-else class="rounded-lg border border-dashed border-black/[0.12] px-3 py-8 text-center text-[12.5px] text-[#52525b] dark:border-white/10 dark:text-[#a1a1a1]">
      输入 URL 后拆解各组成部分与查询参数
    </p>
  </div>
</template>
