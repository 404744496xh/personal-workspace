<script setup lang="ts">
import { computed, ref } from 'vue'
import CodeArea from '../components/CodeArea.vue'
import HistoryButtons from '../components/HistoryButtons.vue'
import ResultPane from '../components/ResultPane.vue'
import SegmentedTabs from '../components/SegmentedTabs.vue'
import Button from '../../../shared/components/ui/Button.vue'
import Select from '../../../shared/components/ui/Select.vue'
import { decodeUrlText, encodeUrlText } from '../lib/encoding'
import type { UrlEncodeMode } from '../lib/encoding'
import { useHistory } from '../lib/history'

const mode = ref<'encode' | 'decode'>('encode')
const rule = ref<UrlEncodeMode>('component')
const input = ref('')

const { canUndo, canRedo, beginEdit, action, undo, redo } = useHistory<{ input: string; mode: 'encode' | 'decode' }>({
  snapshot: () => ({ input: input.value, mode: mode.value }),
  restore: (state) => {
    input.value = state.input
    mode.value = state.mode
  }
})

const modeOptions = [
  { value: 'encode', label: '编码' },
  { value: 'decode', label: '解码' }
]

const ruleHint = computed(() => {
  if (rule.value === 'component') return 'encodeURIComponent 规则：编码 / ? : @ & = + 等分隔符，适合单个参数值'
  if (rule.value === 'uri') return 'encodeURI 规则：保留 : / ? # & = 等 URL 结构字符，适合整段 URL'
  return '表单规则：与组件类似，但空格编码为 +，适合 application/x-www-form-urlencoded'
})

const result = computed(() => {
  if (!input.value) return { text: '', error: '' }
  try {
    const text = mode.value === 'encode'
      ? encodeUrlText(input.value, rule.value)
      : decodeUrlText(input.value, rule.value)
    return { text, error: '' }
  } catch (error) {
    return { text: '', error: error instanceof Error ? error.message : '转换失败' }
  }
})

function handleInput(next: string): void {
  beginEdit()
  input.value = next
}

function clearInput(): void {
  action(() => {
    input.value = ''
  })
}

function swap(): void {
  const next = result.value.text
  if (!next) return
  action(() => {
    input.value = next
    mode.value = mode.value === 'encode' ? 'decode' : 'encode'
  })
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center gap-2">
      <SegmentedTabs v-model="mode" :options="modeOptions" label="转换方向" />
      <Select v-model="rule" class="w-[152px]" aria-label="编码规则">
        <option value="component">URL 组件</option>
        <option value="uri">完整 URL</option>
        <option value="form">表单值</option>
      </Select>
      <div class="ml-auto flex flex-wrap items-center gap-1.5">
        <HistoryButtons :can-undo="canUndo" :can-redo="canRedo" @undo="undo" @redo="redo" />
        <Button :disabled="!result.text" @click="swap">反向转换</Button>
      </div>
    </div>
    <p class="text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">{{ ruleHint }}</p>

    <div class="grid gap-4 lg:grid-cols-2">
      <CodeArea
        :model-value="input"
        :label="mode === 'encode' ? '原始文本' : '已编码内容'"
        :placeholder="mode === 'encode' ? '输入需要编码的文本或 URL' : '粘贴包含 %XX 或 + 的内容'"
        height-class="min-h-[240px]"
        @update:model-value="handleInput"
      >
        <template #actions>
          <Button size="sm" :disabled="!input" @click="clearInput">清空</Button>
        </template>
      </CodeArea>
      <ResultPane
        :label="mode === 'encode' ? '编码结果' : '解码结果'"
        :text="result.text"
        :error="result.error"
        height-class="min-h-[240px]"
      />
    </div>
  </div>
</template>
