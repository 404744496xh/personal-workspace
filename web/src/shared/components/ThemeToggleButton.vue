<script setup lang="ts">
import { computed } from 'vue'
import { scheme, toggleScheme } from '../theme'

const action = computed(() => scheme.value === 'dark' ? '切换到浅色模式' : '切换到深色模式')
</script>

<template>
  <button
    type="button"
    class="ws-icon-btn ws-theme-toggle"
    :aria-label="action"
    :title="action"
    @click="toggleScheme"
  >
    <svg v-if="scheme === 'dark'" class="h-[18px] w-[18px]" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <circle cx="8" cy="8" r="2.6" stroke="currentColor" stroke-width="1.4" />
      <path
        d="M8 1.3v1.7M8 13v1.7M1.3 8h1.7M13 8h1.7M3.3 3.3l1.2 1.2M11.5 11.5l1.2 1.2M3.3 12.7l1.2-1.2M11.5 4.5l1.2-1.2"
        stroke="currentColor"
        stroke-width="1.4"
        stroke-linecap="round"
      />
    </svg>
    <svg v-else class="h-[18px] w-[18px]" viewBox="0 0 16 16" fill="none" aria-hidden="true">
      <path
        d="M14 8.5A6 6 0 1 1 7.5 2a4.7 4.7 0 0 0 6.5 6.5z"
        stroke="currentColor"
        stroke-width="1.4"
        stroke-linejoin="round"
      />
    </svg>
  </button>
</template>
