<script setup lang="ts">
import { computed, ref } from 'vue'
import CodeArea from '../components/CodeArea.vue'
import HistoryButtons from '../components/HistoryButtons.vue'
import ResultPane from '../components/ResultPane.vue'
import SegmentedTabs from '../components/SegmentedTabs.vue'
import Button from '../../../shared/components/ui/Button.vue'
import { decodeBase64Text, encodeBase64Text } from '../lib/encoding'
import type { Base64Variant } from '../lib/encoding'
import { useHistory } from '../lib/history'

const mode = ref<'encode' | 'decode'>('encode')
const variant = ref<Base64Variant>('standard')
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
const variantOptions = [
  { value: 'standard', label: '标准 Base64' },
  { value: 'url', label: 'Base64URL' }
]

const result = computed(() => {
  if (!input.value) return { text: '', error: '' }
  try {
    const text = mode.value === 'encode'
      ? encodeBase64Text(input.value, variant.value)
      : decodeBase64Text(input.value, variant.value)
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
      <SegmentedTabs v-model="variant" :options="variantOptions" label="Base64 变体" />
      <div class="ml-auto flex flex-wrap items-center gap-1.5">
        <HistoryButtons :can-undo="canUndo" :can-redo="canRedo" @undo="undo" @redo="redo" />
        <Button :disabled="!result.text" @click="swap">反向转换</Button>
      </div>
    </div>

    <div class="grid gap-4 lg:grid-cols-2">
      <CodeArea
        :model-value="input"
        :label="mode === 'encode' ? '原始文本' : 'Base64 内容'"
        :placeholder="mode === 'encode' ? '输入任意文本，支持中文与 emoji' : '粘贴 Base64 或 Base64URL 内容'"
        height-class="min-h-[260px]"
        @update:model-value="handleInput"
      >
        <template #actions>
          <Button size="sm" :disabled="!input" @click="clearInput">清空</Button>
        </template>
      </CodeArea>
      <ResultPane
        :label="mode === 'encode' ? 'Base64 结果' : '解码结果'"
        :text="result.text"
        :error="result.error"
        :placeholder="mode === 'encode' ? '编码结果会实时显示在这里' : '解码结果会实时显示在这里'"
        height-class="min-h-[260px]"
      />
    </div>
  </div>
</template>
