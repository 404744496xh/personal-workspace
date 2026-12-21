<script setup lang="ts">
import { computed, onUnmounted, ref } from 'vue'
import Button from '../../../shared/components/ui/Button.vue'
import { copyText } from '../../../shared/utils'

const props = withDefaults(defineProps<{
  text?: string
  label?: string
  variant?: 'primary' | 'secondary' | 'ghost' | 'danger'
  iconOnly?: boolean
}>(), {
  text: '',
  label: '复制',
  variant: 'secondary',
  iconOnly: false
})

const copied = ref<'' | 'ok' | 'fail'>('')
let timer: ReturnType<typeof setTimeout> | undefined

const title = computed(() => {
  if (copied.value === 'ok') return '已复制'
  if (copied.value === 'fail') return '复制失败'
  return props.label
})

async function copy(): Promise<void> {
  if (!props.text) return
  const ok = await copyText(props.text)
  copied.value = ok ? 'ok' : 'fail'
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => {
    copied.value = ''
  }, 1500)
}

onUnmounted(() => {
  if (timer) clearTimeout(timer)
})
</script>

<template>
  <Button
    :variant="variant"
    size="sm"
    :disabled="!text"
    :title="title"
    :aria-label="title"
    :class="iconOnly ? '!px-2.5' : ''"
    @click="copy"
  >
    <svg v-if="copied === 'ok'" class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path d="M3 8.2l3.2 3.2L13 4.8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
    </svg>
    <svg v-else class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <rect x="5.5" y="5.5" width="8" height="8" rx="1.5" stroke="currentColor" stroke-width="1.3" />
      <path d="M10.5 5.5V4A1.5 1.5 0 009 2.5H4A1.5 1.5 0 002.5 4v5A1.5 1.5 0 004 10.5h1.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
    </svg>
    <span v-if="!iconOnly">{{ title }}</span>
  </Button>
</template>
