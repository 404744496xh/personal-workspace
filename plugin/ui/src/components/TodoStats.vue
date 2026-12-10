<script setup lang="ts">
import { computed, ref } from 'vue'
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

interface DayCount {
  created: number
  completed: number
  dismissed: number
}

// 新增 / 完成 / 不用处理按发生日期统一归集，KPI、趋势与项目分布共用
const countByDay = computed(() => {
  const counts = new Map<string, DayCount>()
  const bump = (day: string | null, field: keyof DayCount): void => {
    if (!day) return
    const entry = counts.get(day) ?? { created: 0, completed: 0, dismissed: 0 }
    entry[field] += 1
    counts.set(day, entry)
  }
  for (const todo of props.todos) {
    if (todo.createdAt) bump(formatDate(todo.createdAt), 'created')
    if (todo.completedAt) bump(formatDate(todo.completedAt), 'completed')
    if (todo.dismissed) bump(formatDate(todo.dismissedAt || todo.createdAt), 'dismissed')
  }
  return counts
})

const totals = computed(() => {
  let created = 0
  let completed = 0
  let dismissed = 0
  for (const counts of countByDay.value.values()) {
    created += counts.created
    completed += counts.completed
    dismissed += counts.dismissed
  }
  return { created, completed, dismissed }
})

const openTotal = computed(() =>
  props.todos.filter((todo) => !todo.completed && !todo.dismissed).length)
const todayNew = computed(() => countByDay.value.get(todayString())?.created ?? 0)

const yearPrefix = `${new Date().getFullYear()}-`
const monthPrefix = todayString().slice(0, 7)

function sumRange(field: keyof DayCount, match: (day: string) => boolean): number {
  let total = 0
  for (const [day, counts] of countByDay.value) {
    if (match(day)) total += counts[field]
  }
  return total
}

const yearCounts = computed(() => ({
  created: sumRange('created', (day) => day.startsWith(yearPrefix)),
  completed: sumRange('completed', (day) => day.startsWith(yearPrefix)),
  dismissed: sumRange('dismissed', (day) => day.startsWith(yearPrefix))
}))
const monthCounts = computed(() => ({
  created: sumRange('created', (day) => day.startsWith(monthPrefix)),
  completed: sumRange('completed', (day) => day.startsWith(monthPrefix)),
  dismissed: sumRange('dismissed', (day) => day.startsWith(monthPrefix))
}))

const completedDays = computed(() => {
  const days = new Set<string>()
  for (const [day, counts] of countByDay.value) {
    if (counts.completed) days.add(day)
  }
  return days
})
const activeDays = computed(() => completedDays.value.size)
const bestDay = computed(() => {
  let best = 0
  for (const counts of countByDay.value.values()) best = Math.max(best, counts.completed)
  return best
})
// 今天还没完成时从昨天往前算，早上打开不会显示 0
const streak = computed(() => {
  if (!completedDays.value.size) return 0
  const today = todayString()
  let cursor = completedDays.value.has(today) ? today : addDays(today, -1)
  let days = 0
  while (completedDays.value.has(cursor)) {
    days += 1
    cursor = addDays(cursor, -1)
  }
  return days
})
const completionRate = computed(() => totals.value.created
  ? Math.round((totals.value.completed / totals.value.created) * 100)
  : 0)

const agentCompleted = computed(() =>
  props.todos.filter((todo) => todo.completed && todo.source === 'AGENT').length)
const userCompleted = computed(() => totals.value.completed - agentCompleted.value)

interface KpiTile {
  key: string
  label: string
  total: number
  sub: string
  dot: string
  onClick: () => void
}

const kpiTiles = computed<KpiTile[]>(() => [
  {
    key: 'created',
    label: '新增',
    total: totals.value.created,
    sub: `今年 ${yearCounts.value.created} · 本月 ${monthCounts.value.created}`,
    dot: 'bg-[#007AFF] dark:bg-[#64B5FF]',
    onClick: () => emit('openTodos', { status: 'ALL', showFinished: true })
  },
  {
    key: 'completed',
    label: '完成',
    total: totals.value.completed,
    sub: `今年 ${yearCounts.value.completed} · 本月 ${monthCounts.value.completed}`,
    dot: 'bg-[#34C759] dark:bg-[#30D158]',
    onClick: () => emit('openTodos', { status: 'DONE', showFinished: true })
  },
  {
    key: 'dismissed',
    label: '不用处理',
    total: totals.value.dismissed,
    sub: `今年 ${yearCounts.value.dismissed} · 本月 ${monthCounts.value.dismissed}`,
    dot: 'bg-[#8e8e93] dark:bg-[#98989d]',
    onClick: () => emit('openTodos', { status: 'DISMISSED', showFinished: true })
  },
  {
    key: 'open',
    label: '未完成',
    total: openTotal.value,
    sub: `今日 +${todayNew.value}`,
    dot: 'bg-[#FF9500] dark:bg-[#FF9F0A]',
    onClick: () => emit('openTodos', { status: 'OPEN', showFinished: true })
  }
])

type SeriesKey = 'created' | 'completed' | 'dismissed'

interface SeriesMeta {
  key: SeriesKey
  label: string
  bar: string
  dot: string
}

const SERIES: SeriesMeta[] = [
  {
    key: 'created',
    label: '新增',
    bar: 'bg-[#007AFF] dark:bg-[#64B5FF]',
    dot: 'bg-[#007AFF] dark:bg-[#64B5FF]'
  },
  {
    key: 'completed',
    label: '完成',
    bar: 'bg-[#34C759] dark:bg-[#30D158]',
    dot: 'bg-[#34C759] dark:bg-[#30D158]'
  },
  {
    key: 'dismissed',
    label: '不用处理',
    bar: 'bg-[#8e8e93] dark:bg-[#98989d]',
    dot: 'bg-[#8e8e93] dark:bg-[#98989d]'
  }
]
const visibleSeries = ref<Record<SeriesKey, boolean>>({
  created: true,
  completed: true,
  dismissed: true
})

function toggleSeries(key: SeriesKey): void {
  // 至少保留一个系列，避免整张图变空看不出原因
  if (visibleSeries.value[key]
    && SERIES.filter((series) => visibleSeries.value[series.key]).length === 1) return
  visibleSeries.value[key] = !visibleSeries.value[key]
}

interface MonthStat {
  key: string
  label: string
  created: number
  completed: number
  dismissed: number
  isCurrent: boolean
}

const monthTrend = computed<MonthStat[]>(() => {
  const now = new Date()
  const monthly = new Map<string, DayCount>()
  for (const [day, counts] of countByDay.value) {
    const key = day.slice(0, 7)
    const entry = monthly.get(key) ?? { created: 0, completed: 0, dismissed: 0 }
    entry.created += counts.created
    entry.completed += counts.completed
    entry.dismissed += counts.dismissed
    monthly.set(key, entry)
  }
  return Array.from({ length: 12 }, (_, index) => {
    const date = new Date(now.getFullYear(), now.getMonth() - 11 + index, 1)
    const key = `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, '0')}`
    const counts = monthly.get(key) ?? { created: 0, completed: 0, dismissed: 0 }
    return {
      key,
      label: String(date.getMonth() + 1),
      isCurrent: index === 11,
      ...counts
    }
  })
})
const trendMax = computed(() => Math.max(1,
  ...monthTrend.value.flatMap((month) => SERIES
    .filter((series) => visibleSeries.value[series.key])
    .map((series) => month[series.key]))))

function barHeight(value: number): string {
  return value > 0 ? `${Math.max(6, (value / trendMax.value) * 100)}%` : '0px'
}

const hoverMonth = ref<string | null>(null)
const captionMonth = computed(() =>
  monthTrend.value.find((month) => month.key === hoverMonth.value)
  ?? monthTrend.value[monthTrend.value.length - 1])
const captionText = computed(() => {
  const month = captionMonth.value
  if (!month) return ''
  const [year, value] = month.key.split('-').map(Number)
  return `${year} 年 ${value} 月 · 新增 ${month.created} · 完成 ${month.completed} · 不用处理 ${month.dismissed}`
})

function openMonthSeries(month: MonthStat, series: SeriesKey): void {
  const [year, value] = month.key.split('-').map(Number)
  const lastDay = new Date(year, value, 0).getDate()
  const start = `${month.key}-01`
  const end = `${month.key}-${String(lastDay).padStart(2, '0')}`
  if (series === 'created') {
    emit('openTodos', {
      status: 'ALL',
      showFinished: true,
      createdFrom: start,
      createdTo: end
    })
    return
  }
  if (series === 'completed') {
    emit('openTodos', {
      status: 'DONE',
      showFinished: true,
      completedFrom: start,
      completedTo: end
    })
    return
  }
  emit('openTodos', {
    status: 'DISMISSED',
    showFinished: true,
    dismissedFrom: start,
    dismissedTo: end
  })
}

interface ProjectStat {
  key: string
  title: string
  status: ProjectStatus | null
  created: number
  completed: number
  dismissed: number
  rate: number
  dot: string
}

const projectStats = computed<ProjectStat[]>(() => {
  const counts = new Map<string, { created: number; completed: number; dismissed: number }>()
  for (const todo of props.todos) {
    const key = todo.project ?? ''
    const entry = counts.get(key) ?? { created: 0, completed: 0, dismissed: 0 }
    if (todo.createdAt) entry.created += 1
    if (todo.completed) entry.completed += 1
    if (todo.dismissed) entry.dismissed += 1
    counts.set(key, entry)
  }
  return [...counts.entries()]
    .map(([key, entry]) => {
      const project = key ? props.projects.find((item) => item.name === key) : undefined
      const status = project ? projectStatusOf(project) : null
      return {
        key,
        title: project?.title ?? '未分类',
        status,
        ...entry,
        rate: entry.created ? Math.round((entry.completed / entry.created) * 100) : 0,
        dot: status
          ? projectStatusMeta(status).dot
          : 'bg-[#8e8e93] dark:bg-[#98989d]'
      }
    })
    .sort((a, b) => b.completed - a.completed
      || b.created - a.created
      || a.title.localeCompare(b.title))
})
const projectCount = computed(() => projectStats.value.filter((stat) => stat.key).length)

function openAll(): void {
  emit('openTodos', { status: 'ALL', showFinished: true })
}

function openSource(source: 'USER' | 'AGENT'): void {
  emit('openTodos', { status: 'ALL', source, showFinished: true })
}

function openProject(stat: ProjectStat, status: 'ALL' | 'DONE' | 'DISMISSED'): void {
  emit('openTodos', { status, project: stat.key, showFinished: true })
}
</script>

<template>
  <section
    class="ws-stats flex flex-col gap-3 rounded-[18px] border border-white/20 bg-white/[0.72] p-4 shadow-[0_4px_24px_rgba(0,0,0,0.08)] backdrop-blur-xl saturate-[180%] dark:border-white/[0.08] dark:bg-[#1c1c1e]/70"
    aria-label="待办统计"
  >
    <header class="flex flex-wrap items-center gap-2">
      <h2 class="text-[15px] font-semibold tracking-[-0.01em]">待办统计</h2>
      <span class="text-[11px] text-[#6e6e73] dark:text-[#98989d]">新增 / 完成 / 不用处理 · 含已归档项目 · 按发生时间统计</span>
      <span
        v-if="truncated"
        class="text-[11px] text-[#FF9500]"
        :title="`当前只加载了最近的 ${todos.length} 条待办，更早的记录未计入统计`"
      >仅统计最近 {{ todos.length }} 条</span>
      <Button variant="ghost" size="sm" class="ml-auto" @click="openAll">查看全部待办</Button>
    </header>

    <div class="grid grid-cols-2 gap-2 xl:grid-cols-4">
      <button
        v-for="tile in kpiTiles"
        :key="tile.key"
        type="button"
        class="ws-stats-kpi group flex flex-col items-start rounded-xl border border-black/[0.05] bg-black/[0.02] px-3 py-2.5 text-left transition-[background-color,transform] duration-200 hover:-translate-y-0.5 hover:bg-black/[0.05] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:border-white/[0.06] dark:bg-white/[0.04] dark:hover:bg-white/[0.07]"
        :aria-label="`查看${tile.label}的待办`"
        :title="`查看${tile.label}的待办`"
        @click="tile.onClick()"
      >
        <span class="flex w-full items-center gap-1.5 text-[11px] text-[#6e6e73] dark:text-[#98989d]">
          <i class="h-1.5 w-1.5 rounded-full" :class="tile.dot" aria-hidden="true"></i>
          {{ tile.label }}
          <svg
            class="ml-auto h-3.5 w-3.5 opacity-0 transition-opacity duration-150 group-hover:opacity-60"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
          >
            <path d="M6.5 4l4 4-4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
        </span>
        <span class="mt-1 text-[26px] font-semibold leading-none tabular-nums">{{ tile.total }}</span>
        <span class="mt-1.5 text-[10px] tabular-nums text-[#6e6e73] dark:text-[#98989d]">{{ tile.sub }}</span>
      </button>
    </div>

    <div class="flex flex-wrap items-center gap-x-4 gap-y-1 text-[10px] text-[#6e6e73] dark:text-[#98989d]">
      <span class="flex items-center gap-1" title="按已完成待办的记录来源统计">
        来源
        <button
          type="button"
          class="rounded px-1 py-0.5 tabular-nums transition-colors hover:bg-black/[0.05] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:hover:bg-white/[0.08]"
          title="查看人工记录的待办"
          @click="openSource('USER')"
        >人工 <b class="font-semibold text-[#1d1d1f] dark:text-[#f5f5f7]">{{ userCompleted }}</b></button>
        <span class="opacity-40">·</span>
        <button
          type="button"
          class="rounded px-1 py-0.5 tabular-nums text-[#8944AB] transition-colors hover:bg-[#AF52DE]/[0.10] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#AF52DE]/25 dark:text-[#BF5AF2] dark:hover:bg-[#BF5AF2]/[0.14]"
          title="查看 Agent 记录的待办"
          @click="openSource('AGENT')"
        >Agent <b class="font-semibold">{{ agentCompleted }}</b></button>
      </span>
      <span title="从今天（今天未完成则从昨天）往前，连续每天至少完成 1 条的天数">
        连续 <b class="font-semibold text-[#1d1d1f] dark:text-[#f5f5f7]">{{ streak }}</b> 天
      </span>
      <span title="有完成记录的日期数">
        活跃 <b class="font-semibold text-[#1d1d1f] dark:text-[#f5f5f7]">{{ activeDays }}</b> 天
      </span>
      <span title="单天完成条数的最高值">
        单日最高 <b class="font-semibold text-[#1d1d1f] dark:text-[#f5f5f7]">{{ bestDay }}</b> 条
      </span>
      <span title="完成数占新增数的比例">
        完成率 <b class="font-semibold text-[#1d1d1f] dark:text-[#f5f5f7]">{{ completionRate }}%</b>
      </span>
    </div>

    <div class="grid items-start gap-x-6 gap-y-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.1fr)]">
      <div class="ws-stats-trend min-w-0">
        <div class="flex flex-wrap items-center gap-2">
          <p class="text-[11px] font-medium text-[#1d1d1f] dark:text-[#f5f5f7]">近 12 个月</p>
          <div class="ml-auto flex items-center gap-1">
            <button
              v-for="series in SERIES"
              :key="series.key"
              type="button"
              class="inline-flex items-center gap-1 rounded-full px-1.5 py-0.5 text-[10px] transition-[background-color,opacity] duration-150 hover:bg-black/[0.05] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:hover:bg-white/[0.08]"
              :class="visibleSeries[series.key] ? '' : 'opacity-35'"
              :aria-pressed="visibleSeries[series.key]"
              :title="`${visibleSeries[series.key] ? '隐藏' : '显示'}${series.label}`"
              @click="toggleSeries(series.key)"
            >
              <i class="h-1.5 w-1.5 rounded-full" :class="series.dot" aria-hidden="true"></i>
              {{ series.label }}
            </button>
          </div>
        </div>
        <p class="mt-1 text-[10px] tabular-nums text-[#6e6e73] dark:text-[#98989d]">{{ captionText }}</p>
        <div class="mt-2 flex h-[88px] items-end gap-1" @mouseleave="hoverMonth = null">
          <div
            v-for="month in monthTrend"
            :key="month.key"
            class="ws-stats-month flex h-full flex-1 flex-col items-center justify-end rounded-md px-0.5 transition-colors duration-150"
            :class="hoverMonth === month.key ? 'bg-black/[0.04] dark:bg-white/[0.06]' : ''"
            @mouseenter="hoverMonth = month.key"
          >
            <div class="flex h-full w-full items-end justify-center gap-[2px]">
              <button
                v-for="series in SERIES"
                v-show="visibleSeries[series.key]"
                :key="series.key"
                type="button"
                class="w-2 shrink-0 cursor-pointer rounded-t-[2px] transition-[height,filter] duration-300 hover:brightness-110 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#007AFF]/30"
                :class="series.bar"
                :style="{ height: barHeight(month[series.key]) }"
                :aria-label="`查看 ${month.key} 的${series.label}`"
                :title="`${month.key}：${series.label} ${month[series.key]}`"
                @click="openMonthSeries(month, series.key)"
              ></button>
            </div>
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

      <div class="ws-stats-projects min-w-0">
        <div class="flex items-baseline gap-2">
          <p class="text-[11px] font-medium text-[#1d1d1f] dark:text-[#f5f5f7]">按项目</p>
          <p class="ml-auto text-[10px] text-[#6e6e73] dark:text-[#98989d]">{{ projectCount }} 个项目</p>
        </div>
        <ul v-if="projectStats.length" class="mt-1 flex flex-col">
          <li
            v-for="stat in projectStats"
            :key="stat.key || '__none__'"
            class="ws-stats-project group rounded-lg px-1.5 py-1.5 transition-colors hover:bg-black/[0.03] dark:hover:bg-white/[0.05]"
          >
            <div class="flex items-center gap-1.5 text-[11px]">
              <i class="h-1.5 w-1.5 shrink-0 rounded-full" :class="stat.dot" aria-hidden="true"></i>
              <button
                type="button"
                class="min-w-0 truncate rounded text-left transition-colors hover:text-[#007AFF] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:hover:text-[#64B5FF]"
                :title="`查看「${stat.title}」的全部待办`"
                @click="openProject(stat, 'ALL')"
              >{{ stat.title }}</button>
              <span class="ml-auto flex shrink-0 items-center gap-0.5 text-[10px] tabular-nums">
                <button
                  type="button"
                  class="rounded px-1 py-0.5 text-[#007AFF] transition-colors hover:bg-[#007AFF]/[0.08] focus-visible:outline-none focus-visible:ring-[2px] focus-visible:ring-[#007AFF]/25 dark:text-[#64B5FF] dark:hover:bg-[#0A84FF]/[0.14]"
                  :title="`查看「${stat.title}」新增的 ${stat.created} 条待办`"
                  @click="openProject(stat, 'ALL')"
                >新增 <b class="font-semibold">{{ stat.created }}</b></button>
                <button
                  type="button"
                  class="rounded px-1 py-0.5 text-[#248A3D] transition-colors hover:bg-[#34C759]/[0.10] focus-visible:outline-none focus-visible:ring-[2px] focus-visible:ring-[#34C759]/25 dark:text-[#30D158] dark:hover:bg-[#30D158]/[0.14]"
                  :title="`查看「${stat.title}」已完成的 ${stat.completed} 条待办`"
                  @click="openProject(stat, 'DONE')"
                >完成 <b class="font-semibold">{{ stat.completed }}</b></button>
                <button
                  type="button"
                  class="rounded px-1 py-0.5 text-[#6e6e73] transition-colors hover:bg-black/[0.05] focus-visible:outline-none focus-visible:ring-[2px] focus-visible:ring-[#8e8e93]/25 dark:text-[#98989d] dark:hover:bg-white/[0.08]"
                  :title="`查看「${stat.title}」不用处理的 ${stat.dismissed} 条待办`"
                  @click="openProject(stat, 'DISMISSED')"
                >不用 <b class="font-semibold">{{ stat.dismissed }}</b></button>
              </span>
            </div>
            <div class="mt-1 flex items-center gap-2">
              <span class="h-1 flex-1 overflow-hidden rounded-full bg-black/[0.05] dark:bg-white/[0.08]">
                <span
                  class="block h-full rounded-full bg-[#34C759] transition-[width] duration-300 dark:bg-[#30D158]"
                  :style="{ width: `${stat.rate}%` }"
                ></span>
              </span>
              <span class="w-8 shrink-0 text-right text-[10px] tabular-nums text-[#6e6e73] dark:text-[#98989d]">{{ stat.rate }}%</span>
            </div>
          </li>
        </ul>
        <p v-else class="mt-2 text-[11px] text-[#6e6e73] dark:text-[#98989d]">还没有待办</p>
      </div>
    </div>
  </section>
</template>
