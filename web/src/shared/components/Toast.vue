<script setup lang="ts">
defineProps<{ message: string; actionLabel?: string }>()
defineEmits<{ action: [] }>()
</script>

<template>
  <div
    v-if="message"
    class="ws-toast fixed bottom-6 left-1/2 z-[1100] flex -translate-x-1/2 items-center gap-2 rounded-full border border-black/[0.08] bg-[#18181b]/85 py-2 pl-4 pr-2 text-[12px] font-medium text-white shadow-[0_8px_32px_rgba(0,0,0,0.24)] dark:bg-white/90 dark:text-[#18181b]"
    role="status"
  >
    <span>{{ message }}</span>
    <button
      v-if="actionLabel"
      type="button"
      class="ws-toast-action shrink-0 rounded-full px-2.5 py-1 text-[12px] font-semibold text-[#ededed] transition-colors duration-150 hover:bg-white/10 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#ededed]/40 dark:text-[#18181b] dark:hover:bg-black/[0.06]"
      @click="$emit('action')"
    >{{ actionLabel }}</button>
  </div>
</template>
