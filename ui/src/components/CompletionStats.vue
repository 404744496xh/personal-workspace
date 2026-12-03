<script setup lang="ts">
import { computed } from 'vue'
import type { Project, Todo } from '../types'
import type { TodosTarget } from '../searchTarget'
import { projectStatusMeta, projectStatusOf } from '../projectStatus'
import type { ProjectStatus } from '../projectStatus'
import { addDays, formatDate, todayString } from '../utils'
import Button from './ui/Button.vue'

const props = defineProps<{
  todos: Todo[]
  projects: Project[]
  truncated?: boolean
}>()

const emit = defineEmits<{ openTodos: [target: TodosTarget] }>()

const completedTodos = computed(() => props.todos.filter((todo) => todo.completed))

// 日期统计与项目分布共用同一份按完成日归集的数据
const completionByDay = computed(() => {
  const counts = new Map<string, number>()
  for (const todo of completedTodos.value) {
    if (!todo.completedAt) continue
    const day = formatDate(todo.completedAt)
    counts.set(day, (counts.get(day) ?? 0) + 1)
  }
  return counts
})

const totalCompleted = computed(() => completedTodos.value.length)
const agentCompleted = computed(() =>
  completedTodos.value.filter((todo) => todo.source === 'AGENT').length)
const userCompleted = computed(() => totalCompleted.value - agentCompleted.value)
const activeDays = computed(() => completionByDay.value.size)
const bestDay = computed(() => Math.max(0, ...completionByDay.value.values()))

const yearPrefix = `${new Date().getFullYear()}-`
const monthPrefix = todayString().slice(0, 7)

function sumDays(match: (day: string) => boolean): number {
  let total = 0
  for (const [day, count] of completionByDay.value) {
    if (match(day)) total += count
  }
  return total
}

const yearCompleted = computed(() => sumDays((day) => day.startsWith(yearPrefix)))
const monthCompleted = computed(() => sumDays((day) => day.startsWith(monthPrefix)))

// 连续完成天数：今天还没完成时从昨天往前算，早上打开不会显示 0
const streak = computed(() => {
  if (!completionByDay.value.size) return 0
  const today = todayString()
  let cursor = completionByDay.value.has(today) ? today : addDays(today, -1)
  let days = 0
  while (completionByDay.value.has(cursor)) {
    days += 1
    cursor = addDays(cursor, -1)
  }
  return days
})

interface MonthStat {
  key: string
  label: string
  count: number
  isCurrent: boolean
}

const monthTrend = computed<MonthStat[]>(() => {
  const now = new Date()
  const monthly = new Map<string, number>()
  for (const [day, count] of completionByDay.value) {
    const key = day.slice(0, 7)
    monthly.set(key, (monthly.get(key) ?? 0) + count)
  }
  return Array.from({ length: 12 }, (_, index) => {
    const date = new Date(now.getFullYear(), now.getMonth() - 11 + index, 1)
    const key = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`
    return {
      key,
      label: String(date.getMonth() + 1),
      count: monthly.get(key) ?? 0,
      isCurrent: index === 11
    }
  })
})
const monthTrendMax = computed(() =>
  Math.max(1, ...monthTrend.value.map((month) => month.count)))
const monthTrendTotal = computed(() =>
  monthTrend.value.reduce((sum, month) => sum + month.count, 0))
const monthTrendRange = computed(() => {
  const first = monthTrend.value[0]
  const last = monthTrend.value[monthTrend.value.length - 1]
  if (!first || !last) return ''
  return `${first.key.slice(0, 4)}/${Number(first.key.slice(5, 7))} – ${last.key.slice(0, 4)}/${Number(last.key.slice(5, 7))}`
})

interface ProjectStat {
  key: string
  title: string
  count: number
  status: ProjectStatus | null
}

const projectStats = computed<ProjectStat[]>(() => {
  const counts = new Map<string, number>()
  for (const todo of completedTodos.value) {
    const key = todo.project ?? ''
    counts.set(key, (counts.get(key) ?? 0) + 1)
  }
  return [...counts.entries()]
    .map(([key, count]) => {
      const project = key ? props.projects.find((item) => item.name === key) : undefined
      return {
        key,
        title: project?.title ?? '未分类',
        count,
        status: project ? projectStatusOf(project) : null
      }
    })
    .sort((a, b) => b.count - a.count || a.title.localeCompare(b.title))
})
const classifiedProjects = computed(() =>
  projectStats.value.filter((stat) => stat.key).length)

function shareOf(stat: ProjectStat): number {
  return totalCompleted.value
    ? Math.round((stat.count / totalCompleted.value) * 100)
    : 0
}

function openCompleted(): void {
  emit('openTodos', { status: 'DONE', showFinished: true })
}

function openSource(source: 'USER' | 'AGENT'): void {
  emit('openTodos', { status: 'ALL', source, showFinished: true })
}

function openProject(stat: ProjectStat): void {
  emit('openTodos', {
    status: 'DONE',
    project: stat.key,
    showFinished: stat.status === 'ACCEPTED'
  })
}
</script>

<template>
  <section
    class="ws-completion grid grid-cols-1 items-start gap-x-6 gap-y-4 rounded-[18px] border border-white/20 bg-white/[0.72] p-4 shadow-[0_4px_24px_rgba(0,0,0,0.08)] backdrop-blur-xl saturate-[180%] dark:border-white/[0.08] dark:bg-[#1c1c1e]/70 lg:grid-cols-[176px_minmax(0,1fr)_minmax(0,1.1fr)]"
    aria-label="完成统计"
  >
    <header class="col-span-full flex flex-wrap items-center gap-2">
      <h2 class="text-[15px] font-semibold tracking-[-0.01em]">完成统计</h2>
      <span class="text-[11px] text-[#6e6e73] dark:text-[#98989d]">全部已完成待办 · 按完成时间统计</span>
      <span
        v-if="truncated"
        class="text-[11px] text-[#FF9500]"
        :title="`当前只加载了最近的 ${todos.length} 条待办，更早的记录未计入统计`"
      >仅统计最近 {{ todos.length }} 条</span>
      <Button variant="ghost" size="sm" class="ml-auto" @click="openCompleted">查看全部完成</Button>
    </header>

    <div class="ws-completion-total min-w-0">
      <button
        type="button"
        class="ws-completion-total-button block w-full rounded-lg text-left transition-opacity duration-150 hover:opacity-75 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25"
        aria-label="查看全部已完成待办"
        title="查看全部已完成待办"
        @click="openCompleted"
      >
        <p class="text-[12px] text-[#6e6e73] dark:text-[#98989d]">累计完成</p>
        <p class="mt-0.5 text-[34px] font-semibold leading-none tabular-nums">{{ totalCompleted }}</p>
        <p class="mt-2 flex items-baseline gap-3 text-[11px] tabular-nums text-[#6e6e73] dark:text-[#98989d]">
          <span>今年 <b class="font-semibold text-[#1d1d1f] dark:text-[#f5f5f7]">{{ yearCompleted }}</b></span>
          <span>本月 <b class="font-semibold text-[#1d1d1f] dark:text-[#f5f5f7]">{{ monthCompleted }}</b></span>
        </p>
      </button>
      <p class="mt-2 flex flex-wrap items-center gap-1 text-[10px] text-[#6e6e73] dark:text-[#98989d]">
        <span>来源</span>
        <button
          type="button"
          class="rounded-full px-1.5 py-0.5 tabular-nums transition-colors hover:bg-black/[0.05] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:hover:bg-white/[0.08]"
          title="查看人工记录的待办"
          aria-label="查看人工记录的待办"
          @click="openSource('USER')"
        >人工 <b class="font-semibold text-[#1d1d1f] dark:text-[#f5f5f7]">{{ userCompleted }}</b></button>
        <button
          type="button"
          class="rounded-full px-1.5 py-0.5 tabular-nums text-[#8944AB] transition-colors hover:bg-[#AF52DE]/[0.10] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#AF52DE]/25 dark:text-[#BF5AF2] dark:hover:bg-[#BF5AF2]/[0.14]"
          title="查看 Agent 记录的待办"
          aria-label="查看 Agent 记录的待办"
          @click="openSource('AGENT')"
        >Agent <b class="font-semibold">{{ agentCompleted }}</b></button>
      </p>
      <dl class="mt-3 grid grid-cols-3 gap-1 border-t border-black/[0.06] pt-2 dark:border-white/[0.08]">
        <div title="从今天（今天未完成则从昨天）往前，连续每天至少完成 1 条的天数">
          <dt class="text-[10px] text-[#6e6e73] dark:text-[#98989d]">连续</dt>
          <dd class="text-[13px] font-semibold tabular-nums">{{ streak }}<span class="ml-0.5 text-[10px] font-normal text-[#6e6e73] dark:text-[#98989d]">天</span></dd>
        </div>
        <div title="有完成记录的日期数">
          <dt class="text-[10px] text-[#6e6e73] dark:text-[#98989d]">活跃</dt>
          <dd class="text-[13px] font-semibold tabular-nums">{{ activeDays }}<span class="ml-0.5 text-[10px] font-normal text-[#6e6e73] dark:text-[#98989d]">天</span></dd>
        </div>
        <div title="单天完成条数的最高值">
          <dt class="text-[10px] text-[#6e6e73] dark:text-[#98989d]">单日最高</dt>
          <dd class="text-[13px] font-semibold tabular-nums">{{ bestDay }}<span class="ml-0.5 text-[10px] font-normal text-[#6e6e73] dark:text-[#98989d]">条</span></dd>
        </div>
      </dl>
    </div>

    <div class="ws-completion-trend min-w-0">
      <div class="flex items-baseline gap-2">
        <p class="text-[11px] font-medium text-[#1d1d1f] dark:text-[#f5f5f7]">近 12 个月完成</p>
        <p class="ml-auto text-[10px] tabular-nums text-[#6e6e73] dark:text-[#98989d]">
          {{ monthTrendRange }} · {{ monthTrendTotal }} 条
        </p>
      </div>
      <div class="mt-2 flex h-[84px] items-end gap-1">
        <div
          v-for="month in monthTrend"
          :key="month.key"
          class="group flex h-full flex-1 flex-col items-center justify-end gap-1"
          :title="`${month.key.slice(0, 4)} 年 ${Number(month.key.slice(5, 7))} 月：完成 ${month.count} 条`"
        >
          <span
            class="text-[9px] leading-none tabular-nums text-[#6e6e73] dark:text-[#98989d]"
            :class="month.count ? '' : 'invisible'"
          >{{ month.count }}</span>
          <span
            class="w-full rounded-t-[3px] transition-[background-color,height] duration-300"
            :class="month.count
              ? 'bg-[#34C759]/70 group-hover:bg-[#34C759] dark:bg-[#30D158]/75 dark:group-hover:bg-[#30D158]'
              : 'bg-black/[0.06] dark:bg-white/[0.08]'"
            :style="{ height: month.count ? `${Math.max(6, (month.count / monthTrendMax) * 100)}%` : '3px' }"
          ></span>
        </div>
      </div>
      <div class="mt-1 flex gap-1 text-[9px] tabular-nums text-[#6e6e73] dark:text-[#98989d]">
        <span
          v-for="month in monthTrend"
          :key="month.key"
          class="flex-1 text-center"
          :class="month.isCurrent ? 'font-semibold text-[#1d1d1f] dark:text-[#f5f5f7]' : ''"
        >{{ month.label }}</span>
      </div>
    </div>

    <div class="ws-completion-projects min-w-0">
      <div class="flex items-baseline gap-2">
        <p class="text-[11px] font-medium text-[#1d1d1f] dark:text-[#f5f5f7]">按项目</p>
        <p class="ml-auto text-[10px] text-[#6e6e73] dark:text-[#98989d]">{{ classifiedProjects }} 个项目</p>
      </div>
      <ul v-if="projectStats.length" class="mt-2 flex flex-col gap-2">
        <li v-for="stat in projectStats" :key="stat.key || '__none__'">
          <button
            type="button"
            class="ws-completion-project group w-full rounded-lg text-left transition-opacity duration-150 hover:opacity-80 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25"
            :aria-label="`查看「${stat.title}」已完成的 ${stat.count} 条待办`"
            :title="`查看「${stat.title}」已完成的 ${stat.count} 条待办`"
            @click="openProject(stat)"
          >
            <span class="flex items-center gap-1.5 text-[11px]">
              <i
                class="h-1.5 w-1.5 shrink-0 rounded-full"
                :class="stat.status
                  ? projectStatusMeta(stat.status).dot
                  : 'bg-[#8e8e93] dark:bg-[#98989d]'"
                aria-hidden="true"
              ></i>
              <span class="truncate text-[#1d1d1f]/85 dark:text-[#f5f5f7]/80">{{ stat.title }}</span>
              <span class="ml-auto font-medium tabular-nums">{{ stat.count }}</span>
              <span class="w-7 shrink-0 text-right text-[10px] tabular-nums text-[#6e6e73] dark:text-[#98989d]">{{ shareOf(stat) }}%</span>
            </span>
            <span class="mt-1 block h-1 overflow-hidden rounded-full bg-black/[0.05] dark:bg-white/[0.08]">
              <span
                class="block h-full rounded-full bg-[#34C759] transition-[width] duration-300 dark:bg-[#30D158]"
                :style="{ width: `${shareOf(stat)}%` }"
              ></span>
            </span>
          </button>
        </li>
      </ul>
      <p v-else class="mt-2 text-[11px] text-[#6e6e73] dark:text-[#98989d]">还没有完成的待办</p>
    </div>
  </section>
</template>
