<script setup lang="ts">
import { ref, watch } from 'vue'
import CodeArea from '../components/CodeArea.vue'
import HistoryButtons from '../components/HistoryButtons.vue'
import ResultPane from '../components/ResultPane.vue'
import Button from '../../../shared/components/ui/Button.vue'
import Input from '../../../shared/components/ui/Input.vue'
import Select from '../../../shared/components/ui/Select.vue'
import { hashText, hmacText } from '../lib/crypto'
import type { DigestFormat, HashAlgorithm } from '../lib/crypto'
import { useHistory } from '../lib/history'
import Checkbox from '../../../shared/components/ui/Checkbox.vue'

const input = ref('')
const algorithm = ref<HashAlgorithm>('SHA-256')
const format = ref<DigestFormat>('hex')
const hmacEnabled = ref(false)
const hmacKey = ref('')
const result = ref('')
const error = ref('')
let requestId = 0

const { canUndo, canRedo, beginEdit, action, undo, redo } = useHistory<string>({
  snapshot: () => input.value,
  restore: (value) => {
    input.value = value
  },
  equals: (left, right) => left === right
})

async function compute(): Promise<void> {
  const current = ++requestId
  if (!input.value) {
    result.value = ''
    error.value = ''
    return
  }
  try {
    const output = hmacEnabled.value
      ? await hmacText(input.value, hmacKey.value, algorithm.value, format.value)
      : await hashText(input.value, algorithm.value, format.value)
    if (current !== requestId) return
    result.value = output
    error.value = ''
  } catch (err) {
    if (current !== requestId) return
    result.value = ''
    error.value = err instanceof Error ? err.message : '计算失败'
  }
}

watch([input, algorithm, format, hmacEnabled, hmacKey], () => {
  void compute()
}, { immediate: true })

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
    <div class="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <label class="flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">算法</span>
        <Select v-model="algorithm" aria-label="哈希算法">
          <option value="SHA-256">SHA-256</option>
          <option value="SHA-1">SHA-1</option>
          <option value="SHA-384">SHA-384</option>
          <option value="SHA-512">SHA-512</option>
        </Select>
      </label>
      <label class="flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">输出格式</span>
        <Select v-model="format" aria-label="输出格式">
          <option value="hex">十六进制（hex）</option>
          <option value="base64">Base64</option>
        </Select>
      </label>
      <label class="flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">模式</span>
        <span class="inline-flex h-9 items-center gap-2 rounded-lg border border-black/[0.08] px-3 dark:border-white/10">
          <Checkbox v-model="hmacEnabled" class="h-3.5 w-3.5" />
          <span class="text-[13px]">使用 HMAC 密钥</span>
        </span>
      </label>
      <label class="flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">HMAC 密钥</span>
        <Input v-model="hmacKey" :disabled="!hmacEnabled" placeholder="输入密钥文本" aria-label="HMAC 密钥" />
      </label>
    </div>

    <CodeArea
      :model-value="input"
      label="输入文本"
      placeholder="输入需要计算摘要的文本，结果会随输入实时更新"
      height-class="min-h-[160px]"
      @update:model-value="handleInput"
    >
      <template #actions>
        <HistoryButtons :can-undo="canUndo" :can-redo="canRedo" @undo="undo" @redo="redo" />
        <Button size="sm" :disabled="!input" @click="clearInput">清空</Button>
      </template>
    </CodeArea>

    <ResultPane
      :label="hmacEnabled ? `HMAC-${algorithm} 结果` : `${algorithm} 摘要`"
      :text="result"
      :error="error"
      placeholder="输入文本后显示摘要"
      height-class="min-h-[80px]"
      max-height-class="max-h-none"
    />
  </div>
</template>
