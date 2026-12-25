<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { categoryLabel, findTool, tools } from './registry'
import type { ToolDefinition } from './registry'
import { jsonBridge } from '../../shared/jsonBridge'
import ToolPicker from './components/ToolPicker.vue'

const LAST_KEY = 'workspace:toolbox:last'
const RECENT_KEY = 'workspace:toolbox:recent'

function readStorage(key: string): string {
  try {
    return localStorage.getItem(key) ?? ''
  } catch {
    return ''
  }
}

function writeStorage(key: string, value: string): void {
  try {
    localStorage.setItem(key, value)
  } catch {
    // Storage may be unavailable; selection still works in memory.
  }
}

function readRecent(): string[] {
  try {
    const parsed: unknown = JSON.parse(readStorage(RECENT_KEY) || '[]')
    if (!Array.isArray(parsed)) return []
    return parsed.filter((item): item is string => typeof item === 'string' && Boolean(findTool(item))).slice(0, 5)
  } catch {
    return []
  }
}

const recentIds = ref<string[]>(readRecent())
const activeId = ref(findTool(readStorage(LAST_KEY))?.id ?? tools[0].id)
const sectionRef = ref<HTMLElement | null>(null)

const activeTool = computed<ToolDefinition>(() => findTool(activeId.value) ?? tools[0])
const recentTools = computed<ToolDefinition[]>(() => {
  return recentIds.value
    .map((id) => findTool(id))
    .filter((tool): tool is ToolDefinition => tool !== undefined && tool.id !== activeTool.value.id)
    .slice(0, 3)
})

function selectTool(tool: ToolDefinition): void {
  const changed = tool.id !== activeId.value
  activeId.value = tool.id
  writeStorage(LAST_KEY, tool.id)
  recentIds.value = [tool.id, ...recentIds.value.filter((id) => id !== tool.id)].slice(0, 5)
  writeStorage(RECENT_KEY, JSON.stringify(recentIds.value))
  if (changed) {
    void nextTick(() => {
      sectionRef.value?.scrollIntoView({ block: 'start' })
    })
  }
}

watch(
  () => jsonBridge.openToolboxNonce,
  () => {
    if (!jsonBridge.context) return
    const tool = findTool('json-workbench')
    if (tool) selectTool(tool)
  },
  { immediate: true }
)
</script>

<template>
  <div class="ws-view">
    <section ref="sectionRef" class="min-w-0 rounded-xl border border-black/[0.08] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-white/[0.08] dark:bg-[#111111]">
      <div class="sticky top-0 z-30 flex flex-wrap items-center gap-2 rounded-t-xl border-b border-black/[0.06] bg-white px-4 py-3 dark:border-white/[0.08] dark:bg-[#111111]">
        <ToolPicker
          class="min-w-[150px] flex-1 sm:w-[300px] sm:flex-none"
          :active-id="activeTool.id"
          :recent-ids="recentIds"
          @select="selectTool"
        />

        <div v-if="recentTools.length" class="hidden min-w-0 flex-1 items-center gap-1.5 xl:flex">
          <span class="shrink-0 text-[11px] text-[#52525b] dark:text-[#a1a1a1]">最近</span>
          <button
            v-for="tool in recentTools"
            :key="tool.id"
            type="button"
            class="inline-flex h-9 max-w-[150px] shrink-0 items-center rounded-lg border border-black/[0.08] px-2.5 text-[12px] text-[#52525b] transition-colors duration-150 hover:border-black/[0.15] hover:bg-black/[0.04] hover:text-[#18181b] dark:border-white/10 dark:text-[#a1a1a1] dark:hover:border-white/20 dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
            @click="selectTool(tool)"
          >
            <span class="truncate">{{ tool.name }}</span>
          </button>
        </div>

        <span class="ml-auto inline-flex shrink-0 items-center gap-1.5 rounded-md border border-black/[0.08] px-2 py-1 text-[11px] text-[#52525b] dark:border-white/10 dark:text-[#a1a1a1]">
          <svg class="h-3 w-3" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <rect x="3.5" y="7" width="9" height="6.5" rx="1.5" stroke="currentColor" stroke-width="1.3" />
            <path d="M5.5 7V5.2a2.5 2.5 0 015 0V7" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
          </svg>
          <span class="sm:hidden">{{ activeTool.badgeShort ?? '本地处理' }}</span>
          <span class="hidden sm:inline">{{ activeTool.badge ?? '纯浏览器本地处理' }}</span>
        </span>
      </div>

      <header class="border-b border-black/[0.06] px-5 py-4 dark:border-white/[0.08]">
        <div class="flex flex-wrap items-center gap-2">
          <h2 class="text-[17px] font-semibold tracking-tight">{{ activeTool.name }}</h2>
          <span class="rounded-md bg-black/[0.05] px-1.5 py-0.5 text-[11px] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]">
            {{ categoryLabel(activeTool.category) }}
          </span>
        </div>
        <p class="mt-1 text-[12.5px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">{{ activeTool.description }}</p>
      </header>

      <div class="p-5">
        <KeepAlive>
          <component :is="activeTool.component" :key="activeTool.id" />
        </KeepAlive>
      </div>
    </section>
  </div>
</template>
