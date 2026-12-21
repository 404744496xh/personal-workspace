<script setup lang="ts">
import { computed, ref } from 'vue'
import ApiDocMarkdown from './ApiDocMarkdown.vue'
import type { BodySchemaField } from './bodySchema'

defineOptions({ name: 'ApiDocFieldNode' })

const props = withDefaults(defineProps<{
  node: BodySchemaField
  depth?: number
}>(), {
  depth: 0
})

const expanded = ref(true)
const hasChildren = computed(() => props.node.children.length > 0)
const fieldType = computed(() => (
  props.node.type || (hasChildren.value ? 'object' : '')
))
</script>

<template>
  <div class="ws-doc-field min-w-0">
    <div class="grid grid-cols-[minmax(108px,180px)_minmax(0,1fr)] items-start gap-x-3 py-2">
      <div class="flex min-w-0 items-start gap-1">
        <button
          v-if="hasChildren"
          type="button"
          class="-ml-0.5 mt-0.5 inline-flex h-4 w-4 shrink-0 items-center justify-center rounded text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
          :aria-expanded="expanded"
          :title="expanded ? '收起子字段' : '展开子字段'"
          :aria-label="expanded ? '收起子字段' : '展开子字段'"
          @click="expanded = !expanded"
        >
          <svg
            class="h-3 w-3 transition-transform"
            :class="expanded ? '' : '-rotate-90'"
            viewBox="0 0 12 12"
            fill="none"
            aria-hidden="true"
          >
            <path d="M2.5 4.5L6 8l3.5-3.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </button>
        <span v-else class="inline-block h-4 w-4 shrink-0"></span>
        <div class="min-w-0">
          <span class="break-all font-mono text-[12px] font-semibold leading-5 text-[#18181b] dark:text-[#ededed]">
            {{ node.name }}
          </span>
          <span
            v-if="node.required"
            class="ml-0.5 text-[13px] font-semibold leading-none text-[#dc2626] dark:text-[#f87171]"
            title="必填"
            aria-label="必填"
          >*</span>
        </div>
      </div>

      <div class="min-w-0 space-y-1.5 text-[11px] leading-relaxed">
        <div v-if="fieldType && fieldType !== 'auto'" class="flex flex-wrap items-center gap-1.5">
          <span class="rounded bg-[#2563eb]/[0.07] px-1.5 py-0.5 font-mono text-[10.5px] font-medium text-[#1d4ed8] dark:bg-[#60a5fa]/15 dark:text-[#93c5fd]">
            {{ fieldType }}
          </span>
        </div>
        <ApiDocMarkdown v-if="node.description" :text="node.description" />
        <div v-if="node.enum.length" class="flex flex-wrap items-center gap-1">
          <span class="text-[10px] font-semibold uppercase tracking-[0.04em] text-[#a1a1aa] dark:text-[#a1a1a1]">Enum</span>
          <code
            v-for="option in node.enum"
            :key="option"
            class="rounded-md border border-black/[0.08] bg-black/[0.025] px-1.5 py-0.5 font-mono text-[10.5px] text-[#18181b] dark:border-white/10 dark:bg-white/[0.05] dark:text-[#ededed]"
          >{{ option }}</code>
        </div>
        <div
          v-if="node.default || node.example"
          class="flex flex-wrap items-center gap-x-3 gap-y-1 text-[10.5px] text-[#71717a] dark:text-[#a1a1a1]"
        >
          <span v-if="node.default">
            默认值：<span class="font-mono text-[#18181b] dark:text-[#ededed]">{{ node.default }}</span>
          </span>
          <span v-if="node.example" class="min-w-0 break-all">
            示例：<span class="font-mono text-[#18181b] dark:text-[#ededed]">{{ node.example }}</span>
          </span>
        </div>
        <span
          v-if="hasChildren && !expanded"
          class="inline-block text-[10.5px] text-[#a1a1aa] dark:text-[#a1a1a1]"
        >{{ node.children.length }} 个字段</span>
      </div>
    </div>

    <div
      v-if="hasChildren && expanded"
      class="mb-1 ml-1.5 border-l border-black/[0.08] pl-2.5 dark:border-white/[0.1]"
    >
      <ApiDocFieldNode
        v-for="child in node.children"
        :key="child.name"
        :node="child"
        :depth="depth + 1"
      />
    </div>
  </div>
</template>
