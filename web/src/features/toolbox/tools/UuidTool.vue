<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import ResultPane from '../components/ResultPane.vue'
import Button from '../../../shared/components/ui/Button.vue'
import Input from '../../../shared/components/ui/Input.vue'
import { generateUuids } from '../lib/random'
import Checkbox from '../../../shared/components/ui/Checkbox.vue'

const count = ref('5')
const uppercase = ref(false)
const uuids = ref<string[]>([])

function regenerate(): void {
  const parsed = Math.trunc(Number(count.value))
  const safeCount = Number.isFinite(parsed) ? Math.max(1, Math.min(200, parsed)) : 1
  uuids.value = generateUuids(safeCount, uppercase.value)
}

watch([count, uppercase], regenerate, { immediate: true })

const output = computed(() => uuids.value.join('\n'))
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-end gap-3">
      <label class="flex w-[120px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">数量（1-200）</span>
        <Input v-model="count" type="number" min="1" max="200" aria-label="生成数量" />
      </label>
      <label class="inline-flex h-9 items-center gap-2 rounded-lg border border-black/[0.08] px-3 dark:border-white/10">
        <Checkbox v-model="uppercase" class="h-3.5 w-3.5" />
        <span class="text-[13px]">大写</span>
      </label>
      <Button variant="primary" @click="regenerate">重新生成</Button>
    </div>

    <ResultPane
      label="UUID v4"
      :text="output"
      height-class="min-h-[260px]"
    />
  </div>
</template>
