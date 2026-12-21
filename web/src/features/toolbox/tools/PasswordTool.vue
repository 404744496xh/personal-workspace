<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import ResultPane from '../components/ResultPane.vue'
import Button from '../../../shared/components/ui/Button.vue'
import Input from '../../../shared/components/ui/Input.vue'
import { generatePassword, PASSWORD_CHARSETS } from '../lib/random'
import type { PasswordOptions } from '../lib/random'

const length = ref('20')
const uppercase = ref(true)
const lowercase = ref(true)
const digits = ref(true)
const symbols = ref(true)
const excludeAmbiguous = ref(false)
const password = ref('')
const error = ref('')

function regenerate(): void {
  const parsedLength = Math.trunc(Number(length.value))
  const options: PasswordOptions = {
    length: Number.isFinite(parsedLength) ? Math.max(4, Math.min(128, parsedLength)) : 20,
    uppercase: uppercase.value,
    lowercase: lowercase.value,
    digits: digits.value,
    symbols: symbols.value,
    excludeAmbiguous: excludeAmbiguous.value
  }
  try {
    password.value = generatePassword(options)
    error.value = ''
  } catch (err) {
    password.value = ''
    error.value = err instanceof Error ? err.message : '生成失败'
  }
}

watch([length, uppercase, lowercase, digits, symbols, excludeAmbiguous], regenerate, { immediate: true })

const strength = computed(() => {
  if (!password.value) return { label: '' }
  const pool = (uppercase.value ? PASSWORD_CHARSETS.uppercase.length : 0)
    + (lowercase.value ? PASSWORD_CHARSETS.lowercase.length : 0)
    + (digits.value ? PASSWORD_CHARSETS.digits.length : 0)
    + (symbols.value ? PASSWORD_CHARSETS.symbols.length : 0)
  const bits = Math.round(password.value.length * Math.log2(Math.max(pool, 2)))
  if (bits < 50) return { label: `约 ${bits} bit 熵 · 较弱` }
  if (bits < 80) return { label: `约 ${bits} bit 熵 · 中等` }
  return { label: `约 ${bits} bit 熵 · 较强` }
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-end gap-3">
      <label class="flex w-[120px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">长度（4-128）</span>
        <Input v-model="length" type="number" min="4" max="128" aria-label="密码长度" />
      </label>
      <div class="flex flex-wrap items-center gap-x-4 gap-y-2 pb-1.5">
        <label class="inline-flex items-center gap-1.5 text-[12.5px]">
          <input v-model="uppercase" type="checkbox" class="h-3.5 w-3.5 accent-[#18181b] dark:accent-[#ededed]">大写字母
        </label>
        <label class="inline-flex items-center gap-1.5 text-[12.5px]">
          <input v-model="lowercase" type="checkbox" class="h-3.5 w-3.5 accent-[#18181b] dark:accent-[#ededed]">小写字母
        </label>
        <label class="inline-flex items-center gap-1.5 text-[12.5px]">
          <input v-model="digits" type="checkbox" class="h-3.5 w-3.5 accent-[#18181b] dark:accent-[#ededed]">数字
        </label>
        <label class="inline-flex items-center gap-1.5 text-[12.5px]">
          <input v-model="symbols" type="checkbox" class="h-3.5 w-3.5 accent-[#18181b] dark:accent-[#ededed]">符号
        </label>
        <label class="inline-flex items-center gap-1.5 text-[12.5px]">
          <input v-model="excludeAmbiguous" type="checkbox" class="h-3.5 w-3.5 accent-[#18181b] dark:accent-[#ededed]">排除易混淆字符
        </label>
      </div>
      <Button variant="primary" class="sm:ml-auto" @click="regenerate">重新生成</Button>
    </div>

    <ResultPane
      label="随机密码"
      :text="password"
      :error="error"
      placeholder="在浏览器本地使用 crypto.getRandomValues 生成"
      height-class="min-h-[96px]"
      max-height-class="max-h-none"
    >
      <template #actions>
        <span v-if="strength.label" class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">{{ strength.label }}</span>
      </template>
    </ResultPane>
  </div>
</template>
