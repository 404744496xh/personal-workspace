<script setup lang="ts">
import { computed } from 'vue'
import type { GitCommit } from '../types'
import { GIT_LANE_COLORS, layoutGitGraph, refLabel, shortHash } from '../gitHistory'
import { formatDateTime } from '../utils'

const props = defineProps<{ commits: GitCommit[] }>()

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
        class="flex items-center rounded-lg px-2 transition-colors hover:bg-black/[0.03] dark:hover:bg-white/[0.04]"
        :style="{ height: `${ROW_HEIGHT}px` }"
      >
        <div class="min-w-0 flex-1">
          <div class="flex min-w-0 items-center gap-1.5">
            <span
              class="truncate text-[13px] text-[#1d1d1f] dark:text-[#f5f5f7]"
              :title="row.commit.subject"
            >{{ row.commit.subject || '（无提交说明）' }}</span>
            <span
              v-for="ref in refsOf(row.commit)"
              :key="`${row.commit.hash}-${ref.label}`"
              class="shrink-0 rounded-full px-1.5 py-[1px] text-[10px] font-medium"
              :class="ref.tag
                ? 'bg-[#FF9500]/[0.12] text-[#B25000] dark:bg-[#FF9F0A]/[0.18] dark:text-[#FFB340]'
                : 'bg-[#007AFF]/[0.10] text-[#0062CC] dark:bg-[#0A84FF]/[0.16] dark:text-[#64B5FF]'"
            >{{ ref.label }}</span>
          </div>
          <div
            class="mt-0.5 flex items-center gap-2 truncate text-[11px] tabular-nums text-[#8e8e93] dark:text-[#98989d]"
          >
            <span class="font-mono">{{ shortHash(row.commit.hash) }}</span>
            <span>{{ row.commit.author || '未知作者' }}</span>
            <span>{{ dateLabel(row.commit) }}</span>
          </div>
        </div>
      </li>
    </ol>
  </div>
</template>
