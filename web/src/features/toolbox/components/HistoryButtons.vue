<script setup lang="ts">
import Button from '../../../shared/components/ui/Button.vue'

defineProps<{
  canUndo: boolean
  canRedo: boolean
}>()

defineEmits<{
  undo: []
  redo: []
}>()
</script>

<template>
  <span class="inline-flex items-center gap-1.5">
    <Button size="sm" :disabled="!canUndo" title="撤销" aria-label="撤销" @click="$emit('undo')">
      <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <path d="M5.5 3.5L2.5 6.5l3 3" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
        <path d="M2.5 6.5h7a3.5 3.5 0 010 7H7" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
      </svg>
      撤销
    </Button>
    <Button size="sm" :disabled="!canRedo" title="重做" aria-label="重做" @click="$emit('redo')">
      <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
        <path d="M10.5 3.5l3 3-3 3" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
        <path d="M13.5 6.5h-7a3.5 3.5 0 000 7H9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
      </svg>
      重做
    </Button>
  </span>
</template>
