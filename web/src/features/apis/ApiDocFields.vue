<script setup lang="ts">
import { computed } from 'vue'
import ApiDocFieldNode from './ApiDocFieldNode.vue'
import { buildBodySchema } from './bodySchema'
import type { ApiDocField } from './types'

const props = defineProps<{
  fields: ApiDocField[]
}>()

const tree = computed(() => buildBodySchema(props.fields))
</script>

<template>
  <div
    v-if="tree.length"
    class="overflow-hidden rounded-xl border border-black/[0.08] bg-white px-3 dark:border-white/10 dark:bg-white/[0.02]"
  >
    <ApiDocFieldNode
      v-for="node in tree"
      :key="node.name"
      :node="node"
      :depth="0"
    />
  </div>
</template>
