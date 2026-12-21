<script setup lang="ts">
import { computed, ref } from 'vue'
import CopyButton from '../components/CopyButton.vue'
import Input from '../../../shared/components/ui/Input.vue'
import { convertNaming } from '../lib/text'

const input = ref('')
const conversions = computed(() => convertNaming(input.value))

const rows = computed(() => {
  const value = conversions.value
  return [
    { label: 'camelCase', value: value.camelCase },
    { label: 'PascalCase', value: value.pascalCase },
    { label: 'snake_case', value: value.snakeCase },
    { label: 'kebab-case', value: value.kebabCase },
    { label: 'CONSTANT_CASE', value: value.constantCase },
    { label: 'dot.case', value: value.dotCase },
    { label: 'Space Case', value: value.spaceCase }
  ]
})
</script>

<template>
  <div class="flex flex-col gap-4">
    <label class="flex flex-col gap-1.5">
      <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">输入任意命名</span>
      <Input v-model="input" class="font-mono" placeholder="例如 userProfile、my-var-name、XMLHttpRequest" aria-label="输入命名" />
    </label>

    <div class="overflow-hidden rounded-lg border border-black/[0.08] dark:border-white/10">
      <div
        v-for="row in rows"
        :key="row.label"
        class="grid grid-cols-[minmax(0,1fr)_auto] items-center gap-x-2 gap-y-1 border-b border-black/[0.06] px-3 py-2 last:border-b-0 sm:grid-cols-[150px_minmax(0,1fr)_auto] dark:border-white/[0.08]"
      >
        <span class="text-[12px] font-medium text-[#52525b] sm:order-1 dark:text-[#a1a1a1]">{{ row.label }}</span>
        <span
          class="order-3 col-span-2 font-mono text-[12.5px] break-all sm:order-2 sm:col-span-1"
          :class="row.value ? 'text-[#18181b] dark:text-[#ededed]' : 'text-[#18181b]/30 dark:text-[#ededed]/25'"
        >{{ row.value || '—' }}</span>
        <CopyButton :text="row.value" icon-only class="order-2 justify-self-end sm:order-3" />
      </div>
    </div>
  </div>
</template>
