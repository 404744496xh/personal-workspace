<script setup lang="ts">
import { computed, ref } from 'vue'
import CodeArea from '../components/CodeArea.vue'
import HistoryButtons from '../components/HistoryButtons.vue'
import Button from '../../../shared/components/ui/Button.vue'
import { diffLines } from '../lib/text'
import type { DiffSegment, TextDiffResult } from '../lib/text'
import { useHistory } from '../lib/history'

const DISPLAY_LIMIT = 1200

const left = ref('')
const right = ref('')

const { canUndo, canRedo, beginEdit, action, undo, redo } = useHistory<{ left: string; right: string }>({
  snapshot: () => ({ left: left.value, right: right.value }),
  restore: (state) => {
    left.value = state.left
    right.value = state.right
  }
})

const result = computed<{ data: TextDiffResult | null; error: string }>(() => {
  if (!left.value && !right.value) return { data: null, error: '' }
  try {
    return { data: diffLines(left.value, right.value), error: '' }
  } catch (error) {
    return { data: null, error: error instanceof Error ? error.message : '对比失败' }
  }
})

const visibleLines = computed(() => result.value.data?.lines.slice(0, DISPLAY_LIMIT) ?? [])
const hiddenCount = computed(() => Math.max(0, (result.value.data?.lines.length ?? 0) - DISPLAY_LIMIT))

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

function swap(): void {
  action(() => {
    const current = left.value
    left.value = right.value
    right.value = current
  })
}

function lineClass(type: string): string {
  if (type === 'added') return 'bg-[#16a34a]/[0.07] dark:bg-[#4ade80]/[0.08]'
  if (type === 'removed') return 'bg-[#dc2626]/[0.06] dark:bg-[#f87171]/[0.08]'
  return ''
}

function sign(type: string): string {
  if (type === 'added') return '+'
  if (type === 'removed') return '-'
  return ' '
}

function signClass(type: string): string {
  if (type === 'added') return 'text-[#16a34a] dark:text-[#4ade80]'
  if (type === 'removed') return 'text-[#dc2626] dark:text-[#f87171]'
  return 'text-transparent'
}

function segmentClass(type: string, segment: DiffSegment): string {
  if (!segment.changed) return ''
  if (type === 'added') {
    return 'rounded-[3px] bg-[#16a34a]/20 text-[#14532d] dark:bg-[#4ade80]/25 dark:text-[#bbf7d0]'
  }
  if (type === 'removed') {
    return 'rounded-[3px] bg-[#dc2626]/20 text-[#7f1d1d] dark:bg-[#f87171]/25 dark:text-[#fecaca]'
  }
  return ''
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center gap-2">
      <Button size="sm" :disabled="!left && !right" @click="swap">左右互换</Button>
      <HistoryButtons :can-undo="canUndo" :can-redo="canRedo" @undo="undo" @redo="redo" />
    </div>

    <div class="grid gap-4 lg:grid-cols-2">
      <CodeArea
        :model-value="left"
        label="原文本"
        placeholder="粘贴修改前的文本"
        height-class="min-h-[180px]"
        @update:model-value="handleLeftInput"
      >
        <template #actions>
          <Button size="sm" :disabled="!left" @click="clearLeft">清空</Button>
        </template>
      </CodeArea>
      <CodeArea
        :model-value="right"
        label="新文本"
        placeholder="粘贴修改后的文本"
        height-class="min-h-[180px]"
        @update:model-value="handleRightInput"
      >
        <template #actions>
          <Button size="sm" :disabled="!right" @click="clearRight">清空</Button>
        </template>
      </CodeArea>
    </div>

    <div v-if="result.error" class="rounded-lg border border-[#dc2626]/25 bg-[#dc2626]/[0.04] px-3 py-2 text-[12.5px] text-[#dc2626] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.06] dark:text-[#f87171]">
      {{ result.error }}
    </div>

    <div v-else-if="result.data" class="flex flex-col gap-2">
      <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px]">
        <span class="font-medium text-[#16a34a] dark:text-[#4ade80]">+{{ result.data.additions }} 新增</span>
        <span class="font-medium text-[#dc2626] dark:text-[#f87171]">-{{ result.data.deletions }} 删除</span>
        <span class="text-[#52525b] dark:text-[#a1a1a1]">共 {{ result.data.lines.length }} 行</span>
        <span v-if="result.data.approximate" class="text-[#d97706]">差异较大，中间部分按整块替换显示</span>
      </div>
      <div class="max-h-[520px] overflow-auto rounded-lg border border-black/[0.08] font-mono text-[12px] leading-relaxed dark:border-white/10">
        <div
          v-for="(line, index) in visibleLines"
          :key="index"
          class="grid grid-cols-[34px_34px_16px_minmax(0,1fr)] items-start gap-1 px-2 py-0.5"
          :class="lineClass(line.type)"
        >
          <span class="select-none text-right text-[11px] text-black/35 dark:text-white/35">{{ line.oldNo ?? '' }}</span>
          <span class="select-none text-right text-[11px] text-black/35 dark:text-white/35">{{ line.newNo ?? '' }}</span>
          <span class="select-none text-center font-semibold" :class="signClass(line.type)">{{ sign(line.type) }}</span>
          <span class="whitespace-pre-wrap break-all"><template v-if="line.segments?.length"><span
            v-for="(segment, segmentIndex) in line.segments"
            :key="segmentIndex"
            :class="segmentClass(line.type, segment)"
          >{{ segment.text }}</span></template><template v-else>{{ line.text || ' ' }}</template></span>
        </div>
      </div>
      <p v-if="hiddenCount" class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
        仅显示前 {{ DISPLAY_LIMIT }} 行差异，其余 {{ hiddenCount }} 行未展示。
      </p>
    </div>

    <p v-else class="rounded-lg border border-dashed border-black/[0.12] px-3 py-8 text-center text-[12.5px] text-[#52525b] dark:border-white/10 dark:text-[#a1a1a1]">
      在两侧输入文本后显示按行差异
    </p>
  </div>
</template>
