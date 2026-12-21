<script setup lang="ts">
import { computed } from 'vue'
import { analyzeJsonSource, jsonTokenClass } from '../toolbox/lib/jsonHighlight'

const props = defineProps<{
  text: string
}>()

const analysis = computed(() => analyzeJsonSource(props.text))
</script>

<template>
  <pre
    class="ws-doc-json m-0 max-w-full overflow-x-auto whitespace-pre-wrap break-words rounded-lg border border-black/[0.07] bg-black/[0.025] px-3 py-2 font-mono text-[11px] leading-[1.65] dark:border-white/[0.08] dark:bg-white/[0.04]"
  ><template v-if="analysis.highlighted"><span
      v-for="(token, index) in analysis.tokens"
      :key="index"
      :class="jsonTokenClass(token)"
    >{{ token.text }}</span></template><template v-else>{{ text }}</template></pre>
</template>
