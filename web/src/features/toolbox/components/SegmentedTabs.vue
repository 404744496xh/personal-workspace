<script setup lang="ts">
const model = defineModel<string>({ required: true })

defineProps<{
  options: { value: string; label: string }[]
  label?: string
}>()
</script>

<template>
  <div
    role="tablist"
    :aria-label="label"
    class="inline-flex min-h-9 max-w-full flex-wrap items-center gap-0.5 rounded-lg border border-black/[0.08] bg-black/[0.03] p-0.5 dark:border-white/10 dark:bg-white/[0.04]"
  >
    <button
      v-for="option in options"
      :key="option.value"
      type="button"
      role="tab"
      :aria-selected="model === option.value"
      class="inline-flex h-[30px] shrink-0 items-center rounded-md px-3 text-[12px] transition-colors duration-150"
      :class="model === option.value
        ? 'bg-white font-medium text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.06)] dark:bg-white/[0.12] dark:text-[#ededed]'
        : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
      @click="model = option.value"
    >
      {{ option.label }}
    </button>
  </div>
</template>
