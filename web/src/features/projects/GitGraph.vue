<script setup lang="ts">
import { computed } from 'vue'
import type { GitCommit } from './types'
import {
  GIT_LANE_COLORS,
  collapsedChainStart,
  layoutGitGraph,
  refLabel,
  shortHash
} from './gitHistory'
import { formatDateTime } from '../../shared/utils'

const props = defineProps<{
  commits: GitCommit[]
  selectedHash?: string
  repoNames?: Record<string, string>
}>()
const emit = defineEmits<{ select: [commit: GitCommit] }>()

const ROW_HEIGHT = 46
const LANE_WIDTH = 18
const PAD = 9

const layout = computed(() => layoutGitGraph(props.commits))
const width = computed(() => PAD * 2 + Math.max(1, layout.value.laneCount - 1) * LANE_WIDTH + 8)
const height = computed(() => props.commits.length * ROW_HEIGHT)

function xOf(lane: number): number {
  return PAD + lane * LANE_WIDTH
}

function yOf(row: number): number {
  return row * ROW_HEIGHT + ROW_HEIGHT / 2
}

function repoLabel(commit: GitCommit): string {
  const names = props.repoNames
  if (!names) return ''
  return names[commit.repo ?? ''] ?? ''
}

function colorOf(index: number): string {
  return GIT_LANE_COLORS[index % GIT_LANE_COLORS.length]
}

function edgePath(edge: { fromRow: number; fromLane: number; toRow: number; toLane: number }): string {
  const x1 = xOf(edge.fromLane)
  const y1 = yOf(edge.fromRow)
  const x2 = xOf(edge.toLane)
  const y2 = yOf(edge.toRow)
  const mid = y1 + (y2 - y1) / 2
  return `M ${x1} ${y1} C ${x1} ${mid}, ${x2} ${mid}, ${x2} ${y2}`
}

interface RefBadge {
  label: string
  tag: boolean
}

function isPlaceholder(commit: GitCommit): boolean {
  return collapsedChainStart(commit.hash) !== null
}

function refsOf(commit: GitCommit): RefBadge[] {
  const seen = new Set<string>()
  const result: RefBadge[] = []
  for (const raw of commit.refs) {
    const label = refLabel(raw)
    if (!label || seen.has(label)) continue
    seen.add(label)
    result.push({ label, tag: raw.startsWith('tag:') || /^v\d/.test(label) })
    if (result.length >= 3) break
  }
  return result
}

function dateLabel(commit: GitCommit): string {
  return commit.authoredAt ? formatDateTime(commit.authoredAt) : '时间未知'
}
</script>

<template>
  <div class="relative" :style="{ minHeight: `${height}px` }">
    <svg
      class="pointer-events-none absolute left-0 top-0 overflow-visible"
      :width="width"
      :height="height"
      aria-hidden="true"
    >
      <path
        v-for="(edge, index) in layout.edges"
        :key="`edge-${index}`"
        :d="edgePath(edge)"
        fill="none"
        :stroke="colorOf(edge.color)"
        stroke-width="2"
        stroke-linecap="round"
        opacity="0.72"
      />
      <circle
        v-for="row in layout.rows"
        :key="`dot-${row.commit.hash}`"
        :cx="xOf(row.lane)"
        :cy="yOf(row.row)"
        r="4"
        :fill="colorOf(row.color)"
        class="stroke-white dark:stroke-[#1c1c1e]"
        stroke-width="1.5"
      />
    </svg>
    <ol :style="{ paddingLeft: `${width + 12}px` }">
      <li
        v-for="row in layout.rows"
        :key="row.commit.hash"
        class="flex cursor-pointer items-center rounded-lg px-2 transition-colors hover:bg-black/[0.03] dark:hover:bg-white/[0.04]"
        :class="row.commit.hash === selectedHash ? 'bg-black/[0.05] dark:bg-white/[0.08]' : ''"
        :style="{ height: `${ROW_HEIGHT}px` }"
        @click="emit('select', row.commit)"
      >
        <div class="min-w-0 flex-1">
          <div class="flex min-w-0 items-center gap-1.5">
            <span
              class="truncate text-[13px] text-[#18181b] dark:text-[#ededed]"
              :title="row.commit.subject"
            >{{ row.commit.subject || '（无提交说明）' }}</span>
            <span
              v-if="repoLabel(row.commit)"
              class="shrink-0 rounded-full bg-black/[0.05] px-1.5 py-[1px] text-[10px] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]"
            >{{ repoLabel(row.commit) }}</span>
            <span
              v-for="ref in refsOf(row.commit)"
              :key="`${row.commit.hash}-${ref.label}`"
              class="shrink-0 rounded-full px-1.5 py-[1px] text-[10px] font-medium"
              :class="ref.tag
                ? 'bg-[#d97706]/[0.12] text-[#B25000] dark:bg-[#fbbf24]/[0.18] dark:text-[#f59e0b]'
                : 'bg-black/[0.06] text-[#18181b] dark:bg-white/[0.10] dark:text-[#ededed]'"
            >{{ ref.label }}</span>
          </div>
          <div
            class="mt-0.5 flex items-center gap-2 truncate text-[11px] tabular-nums text-[#a1a1aa] dark:text-[#a1a1a1]"
          >
            <template v-if="isPlaceholder(row.commit)">
              <span class="font-mono">……</span>
              <span>展开后可见中间提交</span>
            </template>
            <template v-else>
              <span class="font-mono">{{ shortHash(row.commit.hash) }}</span>
              <span>{{ row.commit.author || '未知作者' }}</span>
              <span>{{ dateLabel(row.commit) }}</span>
            </template>
          </div>
        </div>
      </li>
    </ol>
  </div>
</template>
