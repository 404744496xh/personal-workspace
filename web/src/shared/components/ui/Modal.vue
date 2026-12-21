<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref } from 'vue'
import { lockBodyScroll, unlockBodyScroll } from '../../lib/dialog'
import { cn } from '../../lib/utils'
import Button from './Button.vue'

const props = withDefaults(defineProps<{
  title: string
  size?: 'default' | 'wide'
  class?: string
}>(), {
  size: 'default'
})

const emit = defineEmits<{ close: [] }>()

const width = computed(() => props.size === 'wide' ? 'max-w-[820px]' : 'max-w-[520px]')
const panel = ref<HTMLElement | null>(null)
let previousFocus: HTMLElement | null = null

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') emit('close')
}

onMounted(() => {
  previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null
  lockBodyScroll()
  document.addEventListener('keydown', onKeydown)
  void nextTick(() => {
    if (panel.value && !panel.value.contains(document.activeElement)) panel.value.focus()
  })
})
onUnmounted(() => {
  document.removeEventListener('keydown', onKeydown)
  unlockBodyScroll()
  if (previousFocus?.isConnected) previousFocus.focus()
})
</script>

<template>
  <div
    class="ws-modal-overlay fixed inset-0 z-[1000] flex items-center justify-center bg-black/40 p-4 sm:p-6"
    @mousedown.self="emit('close')"
  >
    <div
      ref="panel"
      tabindex="-1"
      :class="cn(
        'ws-modal max-h-[calc(100dvh-2rem)] w-full overflow-y-auto rounded-xl border border-black/[0.10] bg-white p-5 shadow-[0_16px_48px_rgba(0,0,0,0.12)] outline-none dark:border-white/10 dark:bg-[#111111]',
        width,
        props.class
      )"
      role="dialog"
      aria-modal="true"
      :aria-label="title"
    >
      <header class="ws-modal-header mb-5 flex items-center justify-between">
        <h2 class="text-[17px] font-semibold tracking-[-0.01em]">{{ title }}</h2>
        <slot name="actions">
          <Button variant="ghost" size="sm" @click="emit('close')">关闭</Button>
        </slot>
      </header>
      <slot />
    </div>
  </div>
</template>
