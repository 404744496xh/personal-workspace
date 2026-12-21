<script setup lang="ts">
import { computed, ref } from 'vue'
import CodeArea from '../components/CodeArea.vue'
import HistoryButtons from '../components/HistoryButtons.vue'
import ResultPane from '../components/ResultPane.vue'
import Button from '../../../shared/components/ui/Button.vue'
import Select from '../../../shared/components/ui/Select.vue'
import { textStats, tidyText } from '../lib/text'
import type { TextStats, TidyOptions } from '../lib/text'
import { useHistory } from '../lib/history'

const input = ref('')
const trimLines = ref(false)
const removeEmptyLines = ref(false)
const dedupe = ref(false)
const sort = ref<TidyOptions['sort']>('none')
const reverse = ref(false)

const { canUndo, canRedo, beginEdit, action, undo, redo } = useHistory<string>({
  snapshot: () => input.value,
  restore: (value) => {
    input.value = value
  },
  equals: (left, right) => left === right
})

const options = computed<TidyOptions>(() => ({
  trimLines: trimLines.value,
  removeEmptyLines: removeEmptyLines.value,
  dedupe: dedupe.value,
  sort: sort.value,
  reverse: reverse.value
}))

const output = computed(() => (input.value ? tidyText(input.value, options.value) : ''))
const inputStats = computed(() => textStats(input.value))
const outputStats = computed(() => textStats(output.value))

function formatStats(stats: TextStats): string {
  return `${stats.lines} 行 · ${stats.characters} 字符 · ${stats.utf8Bytes} 字节`
}

function handleInput(next: string): void {
  beginEdit()
  input.value = next
}

function clearInput(): void {
  action(() => {
    input.value = ''
  })
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center gap-x-4 gap-y-2">
      <label class="inline-flex items-center gap-1.5 text-[12.5px]">
        <input v-model="trimLines" type="checkbox" class="h-3.5 w-3.5 accent-[#18181b] dark:accent-[#ededed]">去除行首尾空白
      </label>
      <label class="inline-flex items-center gap-1.5 text-[12.5px]">
        <input v-model="removeEmptyLines" type="checkbox" class="h-3.5 w-3.5 accent-[#18181b] dark:accent-[#ededed]">删除空行
      </label>
      <label class="inline-flex items-center gap-1.5 text-[12.5px]">
        <input v-model="dedupe" type="checkbox" class="h-3.5 w-3.5 accent-[#18181b] dark:accent-[#ededed]">去重（保留首次出现）
      </label>
      <Select v-model="sort" class="w-[140px]" aria-label="排序方式">
        <option value="none">不排序</option>
        <option value="asc">升序排序</option>
        <option value="desc">降序排序</option>
      </Select>
      <label class="inline-flex items-center gap-1.5 text-[12.5px]">
        <input v-model="reverse" type="checkbox" class="h-3.5 w-3.5 accent-[#18181b] dark:accent-[#ededed]">反转行顺序
      </label>
    </div>

    <div class="grid gap-4 lg:grid-cols-2">
      <CodeArea
        :model-value="input"
        label="原文本"
        placeholder="每行一条内容，例如日志、ID 列表或待整理文本"
        height-class="min-h-[280px]"
        :wrap="false"
        column-selection
        @update:model-value="handleInput"
      >
        <template #actions>
          <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">{{ formatStats(inputStats) }}</span>
          <HistoryButtons :can-undo="canUndo" :can-redo="canRedo" @undo="undo" @redo="redo" />
          <Button size="sm" :disabled="!input" @click="clearInput">清空</Button>
        </template>
      </CodeArea>
      <ResultPane
        label="整理结果"
        :text="output"
        placeholder="整理结果会实时显示在这里"
        height-class="min-h-[280px]"
      >
        <template #actions>
          <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">{{ formatStats(outputStats) }}</span>
        </template>
      </ResultPane>
    </div>

    <p class="text-[11.5px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
      提示：在原文本中按住 <kbd class="rounded border border-black/10 px-1 py-px font-mono text-[10.5px] dark:border-white/15">Alt</kbd> + <kbd class="rounded border border-black/10 px-1 py-px font-mono text-[10.5px] dark:border-white/15">Shift</kbd> 拖动鼠标可按列选择，选中后可复制、剪切、删除或直接输入替换。
    </p>
  </div>
</template>
