<script setup lang="ts">
import { computed, ref } from 'vue'
import HistoryButtons from '../components/HistoryButtons.vue'
import CopyButton from '../components/CopyButton.vue'
import JsonCodeEditor from '../components/JsonCodeEditor.vue'
import Button from '../../../shared/components/ui/Button.vue'
import Input from '../../../shared/components/ui/Input.vue'
import { JsonSyntaxError, diffJson, formatJsonPath, parseJson } from '../lib/json'
import type { JsonDiffItem } from '../lib/json'
import { useHistory } from '../lib/history'
import Checkbox from '../../../shared/components/ui/Checkbox.vue'

const DISPLAY_LIMIT = 300
const left = ref('')
const right = ref('')
const ignoreArrayOrder = ref(false)
const ignoreFieldsInput = ref('')

const { canUndo, canRedo, beginEdit, action, undo, redo } = useHistory<{ left: string; right: string }>({
  snapshot: () => ({ left: left.value, right: right.value }),
  restore: (state) => {
    left.value = state.left
    right.value = state.right
  }
})

function handleLeftInput(next: string): void {
  beginEdit()
  left.value = next
}

function handleRightInput(next: string): void {
  beginEdit()
  right.value = next
}

function clearLeft(): void {
  action(() => {
    left.value = ''
  })
}

function clearRight(): void {
  action(() => {
    right.value = ''
  })
}

function describeError(error: unknown, label: string): string {
  if (error instanceof JsonSyntaxError) {
    return `${label} 第 ${error.line} 行第 ${error.column} 列：${error.message}`
  }
  return `${label}：${error instanceof Error ? error.message : '解析失败'}`
}

const state = computed<{ items: JsonDiffItem[] | null; error: string }>(() => {
  const hasLeft = Boolean(left.value.trim())
  const hasRight = Boolean(right.value.trim())
  if (!hasLeft && !hasRight) return { items: null, error: '' }
  if (!hasLeft || !hasRight) return { items: null, error: '请同时填写左右两段 JSON' }
  let leftNode
  let rightNode
  try {
    leftNode = parseJson(left.value)
  } catch (error) {
    return { items: null, error: describeError(error, '原 JSON') }
  }
  try {
    rightNode = parseJson(right.value)
  } catch (error) {
    return { items: null, error: describeError(error, '新 JSON') }
  }
  return {
    items: diffJson(leftNode, rightNode, {
      ignoreArrayOrder: ignoreArrayOrder.value,
      ignoreFields: ignoreFieldsInput.value.split(/[，,\n]+/).map((field) => field.trim()).filter(Boolean)
    }),
    error: ''
  }
})

const stats = computed(() => {
  const items = state.value.items ?? []
  return {
    total: items.length,
    added: items.filter((item) => item.type === 'added').length,
    removed: items.filter((item) => item.type === 'removed').length,
    changed: items.filter((item) => item.type === 'changed').length
  }
})

const visibleItems = computed(() => (state.value.items ?? []).slice(0, DISPLAY_LIMIT))

function swap(): void {
  action(() => {
    const current = left.value
    left.value = right.value
    right.value = current
  })
}

function typeLabel(type: JsonDiffItem['type']): string {
  if (type === 'added') return '新增'
  if (type === 'removed') return '删除'
  return '修改'
}

function badgeClass(type: JsonDiffItem['type']): string {
  if (type === 'added') return 'bg-[#16a34a]/10 text-[#16a34a] dark:bg-[#4ade80]/15 dark:text-[#4ade80]'
  if (type === 'removed') return 'bg-[#dc2626]/10 text-[#dc2626] dark:bg-[#f87171]/15 dark:text-[#f87171]'
  return 'bg-[#d97706]/10 text-[#d97706] dark:bg-[#fbbf24]/15 dark:text-[#fbbf24]'
}

function truncate(text: string | undefined): string {
  if (!text) return ''
  return text.length > 400 ? `${text.slice(0, 400)}…` : text
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center gap-2">
      <Button size="sm" :disabled="!left && !right" @click="swap">左右互换</Button>
      <HistoryButtons :can-undo="canUndo" :can-redo="canRedo" @undo="undo" @redo="redo" />
      <div class="ml-auto flex flex-wrap items-center gap-x-3 gap-y-2">
        <label class="inline-flex items-center gap-1.5 text-[12.5px]">
          <Checkbox v-model="ignoreArrayOrder" class="h-3.5 w-3.5" />
          <span>忽略数组顺序</span>
        </label>
        <label class="inline-flex items-center gap-2 text-[12.5px]">
          <span class="shrink-0 text-[#52525b] dark:text-[#a1a1a1]">忽略字段</span>
          <Input v-model="ignoreFieldsInput" class="w-[190px] font-mono" placeholder="requestId, timestamp" aria-label="忽略字段" />
        </label>
      </div>
    </div>

    <div class="grid gap-4 lg:grid-cols-2">
      <JsonCodeEditor
        :model-value="left"
        label="原 JSON"
        placeholder="粘贴修改前的 JSON"
        height-class="h-[220px]"
        @update:model-value="handleLeftInput"
      >
        <template #actions>
          <Button size="sm" :disabled="!left" @click="clearLeft">清空</Button>
        </template>
      </JsonCodeEditor>
      <JsonCodeEditor
        :model-value="right"
        label="新 JSON"
        placeholder="粘贴修改后的 JSON"
        height-class="h-[220px]"
        @update:model-value="handleRightInput"
      >
        <template #actions>
          <Button size="sm" :disabled="!right" @click="clearRight">清空</Button>
        </template>
      </JsonCodeEditor>
    </div>

    <div v-if="state.error" class="rounded-lg border border-[#dc2626]/25 bg-[#dc2626]/[0.04] px-3 py-2 break-words text-[12.5px] text-[#dc2626] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.06] dark:text-[#f87171]">
      {{ state.error }}
    </div>

    <template v-else-if="state.items">
      <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]">
        <span class="font-medium text-[#18181b] dark:text-[#ededed]">共 {{ stats.total }} 处差异</span>
        <span class="text-[#16a34a] dark:text-[#4ade80]">新增 {{ stats.added }}</span>
        <span class="text-[#dc2626] dark:text-[#f87171]">删除 {{ stats.removed }}</span>
        <span class="text-[#d97706] dark:text-[#fbbf24]">修改 {{ stats.changed }}</span>
        <span class="text-[#52525b] dark:text-[#a1a1a1]">默认忽略对象键顺序；字段按名称忽略，逗号分隔；重复键按最后一个值对比</span>
      </div>

      <p v-if="!state.items.length" class="rounded-lg border border-[#16a34a]/25 bg-[#16a34a]/[0.05] px-3 py-3 text-[12.5px] text-[#16a34a] dark:border-[#4ade80]/25 dark:bg-[#4ade80]/[0.07] dark:text-[#4ade80]">
        两段 JSON 内容一致
      </p>

      <div v-else class="overflow-hidden rounded-lg border border-black/[0.08] dark:border-white/10">
        <div
          v-for="(item, index) in visibleItems"
          :key="index"
          class="border-b border-black/[0.06] px-3 py-2.5 last:border-b-0 dark:border-white/[0.08]"
        >
          <div class="flex flex-wrap items-center gap-2">
            <span class="rounded-md px-1.5 py-0.5 text-[11px]" :class="badgeClass(item.type)">{{ typeLabel(item.type) }}</span>
            <span class="min-w-0 break-all font-mono text-[12px]">{{ formatJsonPath(item.path) }}</span>
            <CopyButton :text="formatJsonPath(item.path)" label="复制路径" icon-only class="ml-auto" />
          </div>
          <div v-if="item.type !== 'added'" class="mt-1.5 grid grid-cols-[32px_minmax(0,1fr)] gap-1.5 text-[12px]">
            <span class="text-[#52525b] dark:text-[#a1a1a1]">旧</span>
            <span class="break-all font-mono text-[#dc2626] line-through decoration-[#dc2626]/40 dark:text-[#f87171]">{{ truncate(item.oldText) }}</span>
          </div>
          <div v-if="item.type !== 'removed'" class="mt-1 grid grid-cols-[32px_minmax(0,1fr)] gap-1.5 text-[12px]">
            <span class="text-[#52525b] dark:text-[#a1a1a1]">新</span>
            <span class="break-all font-mono text-[#16a34a] dark:text-[#4ade80]">{{ truncate(item.newText) }}</span>
          </div>
        </div>
        <p v-if="state.items.length > DISPLAY_LIMIT" class="border-t border-black/[0.06] px-3 py-2 text-[12px] text-[#52525b] dark:border-white/[0.08] dark:text-[#a1a1a1]">
          仅显示前 {{ DISPLAY_LIMIT }} 处差异，共 {{ state.items.length }} 处
        </p>
      </div>
    </template>

    <p v-else class="rounded-lg border border-dashed border-black/[0.12] px-3 py-8 text-center text-[12.5px] text-[#52525b] dark:border-white/10 dark:text-[#a1a1a1]">
      在两侧输入 JSON 后显示差异
    </p>
  </div>
</template>
