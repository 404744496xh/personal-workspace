<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { Project, Todo } from '../types'
import { PROJECT_STATUSES, projectStatusMeta, projectStatusOf } from '../projectStatus'
import type { NotesTarget, TodosTarget } from '../searchTarget'
import { copyText, formatDate, messageOf, todayString } from '../utils'
import { isUrgent } from '../urgency'
import { createNote, generateReport, getNote, listNotes, updateNote } from '../api'
import { useToast } from '../lib/toast'
import { useContextMenu } from '../contextMenu'
import ContextMenu from './ContextMenu.vue'
import Button from './ui/Button.vue'
import Modal from './ui/Modal.vue'
import Toast from './Toast.vue'

const props = defineProps<{
  todos: Todo[]
  projects: Project[]
  allProjects?: Project[]
  selectedProjects?: string[] | null
}>()
const emit = defineEmits<{
  openTodos: [target: TodosTarget]
  openProjects: [title?: string]
  openNotes: [target: NotesTarget]
  openReports: [noteName: string]
  todoContextmenu: [event: MouseEvent, todo: Todo]
  projectContextmenu: [event: MouseEvent, project: Project]
  filterProjects: [value: string[] | null]
}>()

const WEEKDAYS = ['一', '二', '三', '四', '五', '六', '日']
const today = todayString()
type ViewMode = 'month' | 'week' | 'year'

const view = ref<ViewMode>('month')
// 月/周/年共用同一个锚点日期：切视图时周期不跳，翻页按当前粒度移动
const anchor = ref(startOfDay(new Date()))
const cardEl = ref<HTMLElement | null>(null)
const hoverKey = ref<string | null>(null)
const tipLeft = ref(0)
const tipTop = ref(0)
const detailKey = ref<string | null>(null)

interface DayCount {
  created: number
  completed: number
  dismissed: number
}

interface DayCell {
  key: string
  day: number
  created: number
  completed: number
  dismissed: number
  isToday: boolean
}

function startOfDay(date: Date): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate())
}

function startOfWeek(date: Date): Date {
  const start = startOfDay(date)
  start.setDate(start.getDate() - ((start.getDay() + 6) % 7))
  return start
}

function shiftDays(date: Date, days: number): Date {
  return new Date(date.getFullYear(), date.getMonth(), date.getDate() + days)
}

// 跨月翻页保留“几号”，目标月没有该日时收敛到月末，避免 1/31 + 1 月滚到 3 月
function shiftMonths(date: Date, months: number): Date {
  const year = date.getFullYear()
  const month = date.getMonth() + months
  const lastDay = new Date(year, month + 1, 0).getDate()
  return new Date(year, month, Math.min(date.getDate(), lastDay))
}

function pad(value: number): string {
  return String(value).padStart(2, '0')
}

function keyOf(date: Date): string {
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}`
}

function shiftPeriod(delta: number): void {
  if (view.value === 'year') {
    anchor.value = shiftMonths(anchor.value, delta * 12)
  } else if (view.value === 'month') {
    anchor.value = shiftMonths(anchor.value, delta)
  } else {
    anchor.value = shiftDays(anchor.value, delta * 7)
  }
}

function resetPeriod(): void {
  anchor.value = startOfDay(new Date())
}

const monthLabel = computed(() =>
  `${anchor.value.getFullYear()} 年 ${anchor.value.getMonth() + 1} 月`)

const yearLabel = computed(() => `${anchor.value.getFullYear()} 年`)

const weekLabel = computed(() => {
  const start = startOfWeek(anchor.value)
  const end = shiftDays(start, 6)
  const tail = end.getFullYear() === start.getFullYear()
    ? `${end.getMonth() + 1} 月 ${end.getDate()} 日`
    : `${end.getFullYear()} 年 ${end.getMonth() + 1} 月 ${end.getDate()} 日`
  return `${start.getFullYear()} 年 ${start.getMonth() + 1} 月 ${start.getDate()} 日 – ${tail}`
})

const periodTitle = computed(() =>
  view.value === 'year' ? yearLabel.value : (view.value === 'month' ? monthLabel.value : weekLabel.value))
const reportWord = computed(() =>
  view.value === 'year' ? '年终总结' : (view.value === 'month' ? '月报' : '周报'))
const currentPeriodWord = computed(() =>
  view.value === 'year' ? '本年' : (view.value === 'month' ? '本月' : '本周'))
const previousPeriodWord = computed(() =>
  view.value === 'year' ? '去年' : (view.value === 'month' ? '上月' : '上周'))

const dayCounts = computed(() => {
  const counts = new Map<string, DayCount>()
  const bump = (key: string, field: keyof DayCount): void => {
    const entry = counts.get(key) ?? { created: 0, completed: 0, dismissed: 0 }
    entry[field] += 1
    counts.set(key, entry)
  }
  for (const todo of props.todos) {
    if (todo.createdAt) bump(formatDate(todo.createdAt), 'created')
    if (todo.completedAt) bump(formatDate(todo.completedAt), 'completed')
    const dismissedAt = todo.dismissed ? (todo.dismissedAt || todo.createdAt) : null
    if (dismissedAt) bump(formatDate(dismissedAt), 'dismissed')
  }
  return counts
})

function cellOf(date: Date): DayCell {
  const key = keyOf(date)
  const counts = dayCounts.value.get(key) ?? { created: 0, completed: 0, dismissed: 0 }
  return { key, day: date.getDate(), ...counts, isToday: key === today }
}

function cellsOf(year: number, month: number): (DayCell | null)[] {
  const offset = (new Date(year, month, 1).getDay() + 6) % 7
  const days = new Date(year, month + 1, 0).getDate()
  const list: (DayCell | null)[] = []
  for (let index = 0; index < offset; index += 1) list.push(null)
  for (let day = 1; day <= days; day += 1) {
    list.push(cellOf(new Date(year, month, day)))
  }
  while (list.length % 7 !== 0) list.push(null)
  return list
}

const cells = computed<(DayCell | null)[]>(() =>
  cellsOf(anchor.value.getFullYear(), anchor.value.getMonth()))

interface YearMonth {
  month: number
  label: string
  key: string
  created: number
  completed: number
  dismissed: number
  isCurrent: boolean
}

// 年视图按月汇总：不再铺 12 个日级月历，只保留每月的完成 / 新增 / 不用处理统计
const yearMonths = computed<YearMonth[]>(() => {
  const year = anchor.value.getFullYear()
  const currentMonth = today.slice(0, 7)
  const months = Array.from({ length: 12 }, (_, month): YearMonth => ({
    month,
    label: `${month + 1} 月`,
    key: `${year}-${pad(month + 1)}`,
    created: 0,
    completed: 0,
    dismissed: 0,
    isCurrent: `${year}-${pad(month + 1)}` === currentMonth
  }))
  for (const [key, count] of dayCounts.value) {
    if (!key.startsWith(`${year}-`)) continue
    const index = Number(key.slice(5, 7)) - 1
    if (index < 0 || index > 11) continue
    months[index].created += count.created
    months[index].completed += count.completed
    months[index].dismissed += count.dismissed
  }
  return months
})
const yearMonthMax = computed(() =>
  Math.max(1, ...yearMonths.value.map((month) => month.completed)))

function monthBarWidth(month: YearMonth): number {
  return Math.round((month.completed / yearMonthMax.value) * 100)
}

const weekDays = computed<DayCell[]>(() => {
  const start = startOfWeek(anchor.value)
  return Array.from({ length: 7 }, (_, index) => cellOf(shiftDays(start, index)))
})

function sumOf(days: (DayCell | null)[]): DayCount {
  let created = 0
  let completed = 0
  let dismissed = 0
  for (const day of days) {
    if (!day) continue
    created += day.created
    completed += day.completed
    dismissed += day.dismissed
  }
  return { created, completed, dismissed }
}

const summary = computed(() => {
  if (view.value === 'year') {
    return yearMonths.value.reduce<DayCount>((total, month) => ({
      created: total.created + month.created,
      completed: total.completed + month.completed,
      dismissed: total.dismissed + month.dismissed
    }), { created: 0, completed: 0, dismissed: 0 })
  }
  return view.value === 'month' ? sumOf(cells.value) : sumOf(weekDays.value)
})
const summaryLabel = computed(() => (view.value === 'year'
  ? '本年'
  : (view.value === 'month' ? '本月' : '本周')))

const openCount = computed(() =>
  props.todos.filter((todo) => !todo.completed && !todo.dismissed).length)
const dismissedCount = computed(() =>
  props.todos.filter((todo) => todo.dismissed).length)
const todayNew = computed(() =>
  props.todos.filter((todo) => !todo.completed && !todo.dismissed
    && todo.createdAt && formatDate(todo.createdAt) === today).length)
const urgentCount = computed(() =>
  props.todos.filter((todo) => isUrgent(todo, today)).length)

const filterProjects = computed(() => props.allProjects ?? props.projects)
const allSelected = computed(() => props.selectedProjects == null)

function isFilterSelected(name: string): boolean {
  return props.selectedProjects == null || props.selectedProjects.includes(name)
}

function toggleFilter(name: string): void {
  const universe = [...filterProjects.value.map((project) => project.name), '__none__']
  const current = props.selectedProjects == null ? universe : [...props.selectedProjects]
  const next = current.includes(name)
    ? current.filter((item) => item !== name)
    : [...current, name]
  emit('filterProjects', next)
}

const activeProjects = computed(() =>
  props.projects.filter((project) => projectStatusOf(project) !== 'ARCHIVED'))
const doneProjects = computed(() =>
  props.projects.filter((project) => projectStatusOf(project) === 'ARCHIVED'))
const statusRank = (project: Project): number =>
  PROJECT_STATUSES.findIndex((item) => item.value === projectStatusOf(project))
const projectRows = computed(() =>
  [...filterProjects.value].sort((a, b) => statusRank(b) - statusRank(a)))

interface TrendPoint {
  key: string
  day: number
  created: number
  completed: number
  dismissed: number
}

const trendPoints = computed<TrendPoint[]>(() => {
  if (view.value === 'year') {
    const year = anchor.value.getFullYear()
    const totals = Array.from({ length: 12 }, () => ({ created: 0, completed: 0, dismissed: 0 }))
    for (const [key, count] of dayCounts.value) {
      if (!key.startsWith(`${year}-`)) continue
      const month = Number(key.slice(5, 7)) - 1
      if (month < 0 || month > 11) continue
      totals[month].created += count.created
      totals[month].completed += count.completed
      totals[month].dismissed += count.dismissed
    }
    return totals.map((count, month) => ({
      key: `${year}-${pad(month + 1)}`,
      day: month + 1,
      ...count
    }))
  }
  const days = view.value === 'month'
    ? cells.value.filter((cell): cell is DayCell => cell !== null)
    : weekDays.value
  return days.map((day) => ({
    key: day.key,
    day: day.day,
    created: day.created,
    completed: day.completed,
    dismissed: day.dismissed
  }))
})
const trendMax = computed(() => Math.max(1,
  ...trendPoints.value.flatMap((day) => [day.created, day.completed, day.dismissed])))

function pointX(index: number): number {
  const last = trendPoints.value.length - 1
  return last <= 0 ? 50 : 4 + (index / last) * 92
}

function pointY(value: number): number {
  return 92 - (value / trendMax.value) * 84
}

function linePoints(field: 'created' | 'completed' | 'dismissed'): string {
  return trendPoints.value
    .map((day, index) => `${pointX(index).toFixed(2)},${pointY(day[field]).toFixed(2)}`)
    .join(' ')
}

function trendLabel(day: TrendPoint, index: number): string {
  if (view.value === 'year') return `${day.day}月`
  if (view.value === 'week') {
    const date = new Date(`${day.key}T00:00:00`)
    return `${date.getMonth() + 1}/${date.getDate()}`
  }
  if (index === 0 || index === trendPoints.value.length - 1 || day.day % 5 === 0) {
    return String(day.day)
  }
  return ''
}

interface HoverInfo {
  title: string
  created: number
  completed: number
  dismissed: number
}

const hoverInfo = computed<HoverInfo | null>(() => {
  const key = hoverKey.value
  if (!key) return null
  // 年视图的趋势点是月份（YYYY-MM），悬停时直接取月度合计
  if (view.value === 'year' && key.length === 7) {
    const point = trendPoints.value.find((item) => item.key === key)
    if (!point) return null
    return {
      title: `${key.slice(0, 4)} 年 ${Number(key.slice(5, 7))} 月`,
      created: point.created,
      completed: point.completed,
      dismissed: point.dismissed
    }
  }
  const date = new Date(`${key}T00:00:00`)
  if (Number.isNaN(date.getTime())) return null
  const counts = dayCounts.value.get(key)
  const weekday = WEEKDAYS[(date.getDay() + 6) % 7]
  return {
    title: `${date.getMonth() + 1} 月 ${date.getDate()} 日 · 周${weekday}`,
    created: counts?.created ?? 0,
    completed: counts?.completed ?? 0,
    dismissed: counts?.dismissed ?? 0
  }
})
const hoverIndex = computed(() =>
  trendPoints.value.findIndex((day) => day.key === hoverKey.value))

function showTip(key: string, event: MouseEvent): void {
  const target = event.currentTarget as HTMLElement | null
  const host = cardEl.value?.getBoundingClientRect()
  if (!target || !host) return
  const rect = target.getBoundingClientRect()
  hoverKey.value = key
  tipLeft.value = Math.min(
    Math.max(8, rect.left - host.left + rect.width / 2 - 100),
    Math.max(8, host.width - 208)
  )
  tipTop.value = rect.top - host.top + rect.height + 6
}

function clearTip(): void {
  hoverKey.value = null
}

watch([view, anchor], () => {
  clearTip()
  detailKey.value = null
})

const detailDay = computed(() => {
  if (!detailKey.value) return null
  const key = detailKey.value
  const created = props.todos.filter((todo) =>
    Boolean(todo.createdAt && formatDate(todo.createdAt) === key))
  const completed = props.todos.filter((todo) =>
    Boolean(todo.completedAt && formatDate(todo.completedAt) === key))
  const dismissed = props.todos.filter((todo) => {
    if (!todo.dismissed) return false
    const at = todo.dismissedAt || todo.createdAt
    return Boolean(at && formatDate(at) === key)
  })
  return { key, created, completed, dismissed }
})

const detailLabel = computed(() => {
  if (!detailDay.value) return ''
  const date = new Date(`${detailDay.value.key}T00:00:00`)
  const weekday = WEEKDAYS[(date.getDay() + 6) % 7]
  return `${date.getMonth() + 1} 月 ${date.getDate()} 日 · 周${weekday}`
})

type DayGroupKey = 'created' | 'completed' | 'dismissed'

interface DayDetailGroup {
  key: DayGroupKey
  label: string
  dot: string
  items: Todo[]
}

const detailGroups = computed<DayDetailGroup[]>(() => {
  const day = detailDay.value
  if (!day) return []
  return [
    { key: 'created', label: '新增', dot: 'bg-[#007AFF] dark:bg-[#64B5FF]', items: day.created },
    { key: 'completed', label: '完成', dot: 'bg-[#34C759] dark:bg-[#30D158]', items: day.completed },
    { key: 'dismissed', label: '不用处理', dot: 'bg-[#8e8e93] dark:bg-[#98989d]', items: day.dismissed }
  ]
})

const detailEmpty = computed(() =>
  detailGroups.value.every((group) => group.items.length === 0))

const { toast, show } = useToast()
const reporting = ref(false)
const { menu: contextMenu, open: openContextMenu } = useContextMenu()

function copyCount(value: number, label: string): void {
  void copyText(String(value)).then((ok) => show(ok ? `已复制「${label}」数量` : '复制失败'))
}

function openDayMenu(event: MouseEvent, day: string): void {
  openContextMenu(event, [
    { label: '查看当天记录', icon: 'calendar', onSelect: () => { detailKey.value = day } },
    {
      label: '复制日期',
      icon: 'copy',
      onSelect: () => {
        void copyText(day).then((ok) => show(ok ? '已复制日期' : '复制失败'))
      }
    }
  ])
}

// 年视图点月份标题或在月度趋势上点一下：切回该月的月视图，保留锚点里的“几号”
function openMonth(month: number): void {
  const year = anchor.value.getFullYear()
  const lastDay = new Date(year, month + 1, 0).getDate()
  const day = Math.min(anchor.value.getDate(), lastDay)
  anchor.value = new Date(year, month, day)
  view.value = 'month'
}

function openMonthKey(key: string): void {
  const [year, month] = key.split('-').map(Number)
  if (!year || !month) return
  const lastDay = new Date(year, month, 0).getDate()
  const day = Math.min(anchor.value.getDate(), lastDay)
  anchor.value = new Date(year, month - 1, day)
  view.value = 'month'
}

function openTrendPoint(key: string): void {
  if (view.value === 'year') openMonthKey(key)
  else detailKey.value = key
}

function openTrendMenu(event: MouseEvent, key: string): void {
  if (view.value !== 'year') {
    openDayMenu(event, key)
    return
  }
  openContextMenu(event, [
    { label: '查看该月', icon: 'calendar', onSelect: () => openMonthKey(key) },
    {
      label: '复制年月',
      icon: 'copy',
      onSelect: () => {
        void copyText(key).then((ok) => show(ok ? '已复制年月' : '复制失败'))
      }
    }
  ])
}

function openYearMonthMenu(event: MouseEvent, month: YearMonth): void {
  openContextMenu(event, [
    { label: '查看该月', icon: 'calendar', onSelect: () => openMonth(month.month) },
    {
      label: '复制统计',
      icon: 'copy',
      onSelect: () => {
        const text = `${month.label}：新增 ${month.created}，完成 ${month.completed}，不用处理 ${month.dismissed}`
        void copyText(text).then((ok) => show(ok ? '已复制月度统计' : '复制失败'))
      }
    }
  ])
}

function openStatMenu(event: MouseEvent, stat: 'open' | 'urgent' | 'dismissed'): void {
  if (stat === 'open') {
    openContextMenu(event, [
      { label: '查看未完成待办', icon: 'checklist', onSelect: () => emit('openTodos', { status: 'OPEN' }) },
      { label: '复制数量', icon: 'copy', onSelect: () => copyCount(openCount.value, '未完成') }
    ])
    return
  }
  if (stat === 'urgent') {
    openContextMenu(event, [
      { label: '查看快逾期待办', icon: 'clock', onSelect: () => emit('openTodos', { status: 'OPEN', urgent: true }) },
      { label: '复制数量', icon: 'copy', onSelect: () => copyCount(urgentCount.value, '快逾期') }
    ])
    return
  }
  openContextMenu(event, [
    { label: '查看不用处理待办', icon: 'archive', onSelect: () => emit('openTodos', { status: 'DISMISSED' }) },
    { label: '复制数量', icon: 'copy', onSelect: () => copyCount(dismissedCount.value, '不用处理') }
  ])
}

function openDayGroup(group: DayDetailGroup): void {
  const day = detailDay.value
  if (!day || group.items.length === 0) return
  const key = day.key
  const showFinished = group.items.some((todo) => props.projects.some((project) =>
    project.name === todo.project && projectStatusOf(project) === 'ARCHIVED')) || undefined
  if (group.key === 'created') {
    emit('openTodos', { status: 'ALL', anyStatus: true, createdOn: key, showFinished })
    return
  }
  if (group.key === 'completed') {
    emit('openTodos', { status: 'DONE', completedOn: key, showFinished })
    return
  }
  emit('openTodos', { status: 'DISMISSED', dismissedOn: key, showFinished })
}

function backfillTodo(): void {
  const day = detailDay.value
  if (!day) return
  const [year, month, date] = day.key.split('-').map(Number)
  const at = new Date(year, month - 1, date, 9, 0)
  emit('openTodos', { create: true, createdAt: at.toISOString() })
}

// 周报默认：周五到周日写本周，周一到周四写上周；月报和年终总结在周期末最后 3 天写当期
function computeReportRange(): { start: string; end: string } {
  if (view.value === 'year') {
    const year = anchor.value.getFullYear()
    return { start: `${year}-01-01`, end: `${year}-12-31` }
  }
  if (view.value === 'month') {
    const year = anchor.value.getFullYear()
    const month = anchor.value.getMonth()
    return {
      start: keyOf(new Date(year, month, 1)),
      end: keyOf(new Date(year, month + 1, 0))
    }
  }
  let start = startOfWeek(anchor.value)
  const currentStart = startOfWeek(new Date())
  if (keyOf(start) === keyOf(currentStart)) {
    const weekday = new Date().getDay()
    if (weekday !== 0 && weekday !== 5 && weekday !== 6) {
      start = shiftDays(start, -7)
    }
  }
  return { start: keyOf(start), end: keyOf(shiftDays(start, 6)) }
}

function currentPeriodRange(): { start: string; end: string } {
  const now = new Date()
  if (view.value === 'year') {
    return { start: `${now.getFullYear()}-01-01`, end: `${now.getFullYear()}-12-31` }
  }
  if (view.value === 'month') {
    return {
      start: keyOf(new Date(now.getFullYear(), now.getMonth(), 1)),
      end: keyOf(new Date(now.getFullYear(), now.getMonth() + 1, 0))
    }
  }
  const start = startOfWeek(now)
  return { start: keyOf(start), end: keyOf(shiftDays(start, 6)) }
}

function previousPeriodRange(): { start: string; end: string } {
  const now = new Date()
  if (view.value === 'year') {
    const year = now.getFullYear() - 1
    return { start: `${year}-01-01`, end: `${year}-12-31` }
  }
  if (view.value === 'month') {
    const start = new Date(now.getFullYear(), now.getMonth() - 1, 1)
    return {
      start: keyOf(start),
      end: keyOf(new Date(start.getFullYear(), start.getMonth() + 1, 0))
    }
  }
  const start = shiftDays(startOfWeek(now), -7)
  return { start: keyOf(start), end: keyOf(shiftDays(start, 6)) }
}

const reportRange = computed(computeReportRange)
const reportRangeLabel = computed(() => {
  const range = reportRange.value
  const start = new Date(`${range.start}T00:00:00`)
  const end = new Date(`${range.end}T00:00:00`)
  if (view.value === 'year') return `${start.getFullYear()} 年`
  if (view.value === 'month') return `${start.getFullYear()} 年 ${start.getMonth() + 1} 月`
  return `${start.getMonth() + 1} 月 ${start.getDate()} 日 – ${end.getMonth() + 1} 月 ${end.getDate()} 日`
})

const reportDialogOpen = ref(false)
const reportStart = ref('')
const reportEnd = ref('')
const reportRangeValid = computed(() =>
  Boolean(reportStart.value && reportEnd.value && reportStart.value <= reportEnd.value))

function openReportDialog(): void {
  const range = reportRange.value
  reportStart.value = range.start
  reportEnd.value = range.end
  reportDialogOpen.value = true
}

function setQuickReportRange(kind: 'current' | 'previous'): void {
  const range = kind === 'current' ? currentPeriodRange() : previousPeriodRange()
  reportStart.value = range.start
  reportEnd.value = range.end
}

async function generateCustomReport(): Promise<void> {
  if (!reportRangeValid.value) {
    show('请选择有效的开始和结束日期')
    return
  }
  const ok = await saveReport({ start: reportStart.value, end: reportEnd.value })
  if (ok) reportDialogOpen.value = false
}

async function saveReport(range = reportRange.value): Promise<boolean> {
  if (reporting.value) return false
  reporting.value = true
  try {
    const report = await generateReport({ view: view.value, start: range.start, end: range.end })
    // 同名报告已存在时直接更新，避免同一周期重复生成多篇
    const summaries = await listNotes()
    const existing = summaries.find((item) => item.title.trim() === report.title.trim())
    if (existing) {
      const current = await getNote(existing.name)
      const todos = [...current.todos]
      if (report.todo && !todos.includes(report.todo)) todos.push(report.todo)
      await updateNote(existing.name, {
        title: report.title,
        content: report.content,
        summary: current.summary,
        tags: current.tags,
        project: current.project,
        module: current.module,
        todos
      })
      emit('openReports', existing.name)
    } else {
      const note = await createNote({
        title: report.title,
        content: report.content,
        todos: report.todo ? [report.todo] : []
      })
      emit('openReports', note.name)
    }
    return true
  } catch (error) {
    show(messageOf(error))
    return false
  } finally {
    reporting.value = false
  }
}

interface DetailProject {
  title: string
  module: string
  dot: string
  statusLabel: string
}

function detailProject(todo: Todo): DetailProject {
  const project = props.projects.find((item) => item.name === todo.project)
  if (!project) {
    return {
      title: '未分类',
      module: '',
      dot: 'bg-[#8e8e93] dark:bg-[#98989d]',
      statusLabel: '未分类'
    }
  }
  const meta = projectStatusMeta(projectStatusOf(project))
  return {
    title: project.title,
    module: todo.module && project.modules.includes(todo.module) ? todo.module : '',
    dot: meta.dot,
    statusLabel: meta.label
  }
}

function heatClass(completed: number): string {
  if (completed <= 0) return ''
  if (completed === 1) return 'bg-[#34C759]/[0.07]'
  if (completed === 2) return 'bg-[#34C759]/[0.13]'
  if (completed <= 4) return 'bg-[#34C759]/[0.20]'
  return 'bg-[#34C759]/[0.28]'
}

function openUrgentTodos(): void {
  emit('openTodos', { status: 'OPEN', urgent: true })
}

function openTodoDetail(todo: Todo): void {
  emit('openTodos', { todo: todo.name })
}
</script>

<template>
  <div class="ws-overview mb-4 flex flex-col gap-3">
    <div class="grid items-start gap-3 lg:grid-cols-[minmax(0,1fr)_260px]">
      <div
        ref="cardEl"
        class="ws-calendar relative flex flex-col rounded-[18px] border border-white/20 bg-white/[0.72] p-4 shadow-[0_4px_24px_rgba(0,0,0,0.08)] backdrop-blur-xl saturate-[180%] dark:border-white/[0.08] dark:bg-[#1c1c1e]/70"
      >
        <header class="mb-2 flex flex-wrap items-center gap-1">
          <h2 class="text-[13px] font-semibold tracking-[-0.01em]">
            {{ periodTitle }}
          </h2>
          <div class="ml-auto flex items-center gap-1">
            <div class="flex rounded-full bg-black/[0.04] p-0.5 dark:bg-white/[0.08]">
              <button
                type="button"
                class="min-h-8 rounded-full px-2.5 text-[11px] font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25"
                :class="view === 'month'
                  ? 'bg-white text-[#1d1d1f] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#f5f5f7]'
                  : 'text-[#6e6e73] hover:text-[#1d1d1f] dark:text-[#98989d] dark:hover:text-[#f5f5f7]'"
                aria-label="按月查看"
                @click="view = 'month'"
              >月</button>
              <button
                type="button"
                class="min-h-8 rounded-full px-2.5 text-[11px] font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25"
                :class="view === 'week'
                  ? 'bg-white text-[#1d1d1f] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#f5f5f7]'
                  : 'text-[#6e6e73] hover:text-[#1d1d1f] dark:text-[#98989d] dark:hover:text-[#f5f5f7]'"
                aria-label="按周查看"
                @click="view = 'week'"
              >周</button>
              <button
                type="button"
                class="min-h-8 rounded-full px-2.5 text-[11px] font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25"
                :class="view === 'year'
                  ? 'bg-white text-[#1d1d1f] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#f5f5f7]'
                  : 'text-[#6e6e73] hover:text-[#1d1d1f] dark:text-[#98989d] dark:hover:text-[#f5f5f7]'"
                aria-label="按年查看"
                @click="view = 'year'"
              >年</button>
            </div>
            <Button variant="ghost" size="icon" aria-label="上一页" title="上一页" @click="shiftPeriod(-1)">
              <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M9.5 4L5.5 8l4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </Button>
            <Button variant="ghost" size="sm" class="px-2" @click="resetPeriod">今天</Button>
            <Button variant="ghost" size="icon" aria-label="下一页" title="下一页" @click="shiftPeriod(1)">
              <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M6.5 4l4 4-4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </Button>
            <Button
              variant="ghost"
              size="sm"
              class="ws-report-save px-2"
              :disabled="reporting"
              :title="`用 AI 将${reportRangeLabel}的待办、项目与文档汇总成报告文档`"
              :aria-label="`用 AI 生成${reportWord}`"
              @click="saveReport()"
            >{{ reporting ? 'AI 生成中…' : `AI ${reportWord}` }}</Button>
            <Button
              variant="ghost"
              size="icon"
              class="ws-report-period"
              :disabled="reporting"
              aria-label="选择报告周期"
              title="选择报告周期"
              @click="openReportDialog"
            >
              <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M4 6.5l4 4 4-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </Button>
          </div>
        </header>

        <div
          v-if="view !== 'year'"
          class="grid grid-cols-7 gap-1 text-center text-[10px] text-[#8e8e93] dark:text-[#98989d]"
        >
          <span v-for="weekday in WEEKDAYS" :key="weekday" class="py-0.5">{{ weekday }}</span>
        </div>

        <div v-if="view === 'month'" class="mt-1 grid grid-cols-7 gap-1">
          <template v-for="(cell, index) in cells" :key="cell?.key ?? `blank-${index}`">
            <div v-if="!cell" class="h-7 rounded-md"></div>
            <div
              v-else
              class="ws-calendar-day flex h-7 cursor-pointer flex-col items-center justify-start rounded-md px-1 pt-1 text-[9px] leading-none tabular-nums text-[#6e6e73] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#98989d] dark:hover:bg-white/[0.07]"
              :class="[
                heatClass(cell.completed),
                cell.isToday
                  ? 'ring-1 ring-[#007AFF]/45 dark:ring-[#64B5FF]/45'
                  : (hoverKey === cell.key ? 'ring-1 ring-black/[0.12] dark:ring-white/[0.18]' : '')
              ]"
              role="button"
              tabindex="0"
              :aria-label="`查看 ${cell.key} 的记录`"
              @mouseenter="showTip(cell.key, $event)"
              @mouseleave="clearTip"
              @click="detailKey = cell.key"
              @contextmenu.prevent.stop="openDayMenu($event, cell.key)"
              @keydown.enter.prevent="detailKey = cell.key"
              @keydown.space.prevent="detailKey = cell.key"
              :data-date="cell.key"
              :data-created="cell.created"
              :data-completed="cell.completed"
              :data-dismissed="cell.dismissed"
            >
              <span
                class="text-[10px] font-medium"
                :class="cell.isToday ? 'text-[#007AFF] dark:text-[#64B5FF]' : 'text-[#1d1d1f]/70 dark:text-[#f5f5f7]/60'"
              >{{ cell.day }}</span>
              <span class="mt-0.5 flex items-center gap-1">
                <span v-if="cell.created" class="text-[#007AFF] dark:text-[#64B5FF]">+{{ cell.created }}</span>
                <span v-if="cell.completed" class="text-[#34C759] dark:text-[#30D158]">✓{{ cell.completed }}</span>
                <span v-if="cell.dismissed" class="text-[#8e8e93] dark:text-[#98989d]">−{{ cell.dismissed }}</span>
              </span>
            </div>
          </template>
        </div>

        <div v-else-if="view === 'week'" class="ws-week mt-1 grid grid-cols-7 gap-1">
          <div
            v-for="cell in weekDays"
            :key="cell.key"
            class="ws-calendar-day flex h-32 cursor-pointer flex-col items-center justify-start rounded-lg px-1 pt-3 text-center leading-none tabular-nums transition-colors duration-150 hover:bg-black/[0.04] dark:hover:bg-white/[0.07]"
            :class="[
              heatClass(cell.completed),
              cell.isToday
                ? 'ring-1 ring-[#007AFF]/45 dark:ring-[#64B5FF]/45'
                : (hoverKey === cell.key ? 'ring-1 ring-black/[0.12] dark:ring-white/[0.18]' : '')
            ]"
            :data-date="cell.key"
            :data-created="cell.created"
            :data-completed="cell.completed"
            :data-dismissed="cell.dismissed"
            role="button"
            tabindex="0"
            :aria-label="`查看 ${cell.key} 的记录`"
            @mouseenter="showTip(cell.key, $event)"
            @mouseleave="clearTip"
            @click="detailKey = cell.key"
            @contextmenu.prevent.stop="openDayMenu($event, cell.key)"
            @keydown.enter.prevent="detailKey = cell.key"
            @keydown.space.prevent="detailKey = cell.key"
          >
            <span
              class="text-[20px] font-semibold"
              :class="cell.isToday ? 'text-[#007AFF] dark:text-[#64B5FF]' : 'text-[#1d1d1f]/80 dark:text-[#f5f5f7]/70'"
            >{{ cell.day }}</span>
            <span class="mt-2 flex h-12 flex-col items-center justify-center gap-0.5 text-[12px]">
              <span v-if="cell.created" class="text-[#007AFF] dark:text-[#64B5FF]">+{{ cell.created }}</span>
              <span v-if="cell.completed" class="text-[#34C759] dark:text-[#30D158]">✓{{ cell.completed }}</span>
              <span v-if="cell.dismissed" class="text-[#8e8e93] dark:text-[#98989d]">−{{ cell.dismissed }}</span>
            </span>
          </div>
        </div>

        <div
          v-else
          class="ws-year mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3 xl:grid-cols-4"
        >
          <button
            v-for="month in yearMonths"
            :key="month.key"
            type="button"
            class="ws-year-month group flex flex-col rounded-xl border border-black/[0.05] bg-black/[0.02] px-3 py-2.5 text-left transition-colors duration-150 hover:bg-black/[0.05] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:border-white/[0.06] dark:bg-white/[0.04] dark:hover:bg-white/[0.07]"
            :class="month.isCurrent ? 'border-[#007AFF]/35 dark:border-[#64B5FF]/35' : ''"
            :aria-label="`查看 ${month.label}的月视图`"
            :title="`${month.label}：新增 ${month.created}，完成 ${month.completed}，不用处理 ${month.dismissed}`"
            @click="openMonth(month.month)"
            @contextmenu.prevent.stop="openYearMonthMenu($event, month)"
          >
            <span class="flex items-baseline gap-1.5">
              <span class="text-[12px] font-medium">{{ month.label }}</span>
              <span
                v-if="month.isCurrent"
                class="rounded-full bg-[#007AFF]/[0.10] px-1.5 py-px text-[9px] font-medium text-[#007AFF] dark:bg-[#0A84FF]/[0.18] dark:text-[#64B5FF]"
              >本月</span>
              <span class="ml-auto text-[10px] text-[#6e6e73] dark:text-[#98989d]">完成</span>
            </span>
            <span class="mt-1 flex items-baseline gap-1">
              <b
                class="text-[24px] font-semibold leading-none tabular-nums"
                :class="month.completed ? '' : 'text-[#8e8e93] dark:text-[#98989d]'"
              >{{ month.completed }}</b>
              <span class="text-[10px] text-[#6e6e73] dark:text-[#98989d]">条</span>
            </span>
            <span class="mt-1.5 flex items-center gap-2 text-[10px] tabular-nums text-[#6e6e73] dark:text-[#98989d]">
              <span class="text-[#007AFF] dark:text-[#64B5FF]">+{{ month.created }}</span>
              <span class="text-[#8e8e93] dark:text-[#98989d]">−{{ month.dismissed }}</span>
            </span>
            <span class="mt-2 block h-1 overflow-hidden rounded-full bg-black/[0.05] dark:bg-white/[0.08]">
              <span
                class="block h-full rounded-full bg-[#34C759] transition-[width] duration-300 dark:bg-[#30D158]"
                :style="{ width: `${monthBarWidth(month)}%` }"
              ></span>
            </span>
          </button>
        </div>

        <div class="ws-trend mt-3 border-t border-black/[0.06] pt-3 dark:border-white/[0.08]">
          <div class="flex items-center gap-2">
            <span class="text-[11px] text-[#6e6e73] dark:text-[#98989d]">{{ view === 'year' ? '月度趋势' : '每日趋势' }}</span>
            <div class="ml-auto flex items-center gap-3 text-[10px] text-[#6e6e73] dark:text-[#98989d]">
              <span class="flex items-center gap-1">
                <i class="h-1.5 w-1.5 rounded-full bg-[#007AFF] dark:bg-[#64B5FF]" aria-hidden="true"></i>新增
              </span>
              <span class="flex items-center gap-1">
                <i class="h-1.5 w-1.5 rounded-full bg-[#34C759] dark:bg-[#30D158]" aria-hidden="true"></i>完成
              </span>
              <span class="flex items-center gap-1">
                <i class="h-1.5 w-1.5 rounded-full bg-[#8e8e93] dark:bg-[#98989d]" aria-hidden="true"></i>不用处理
              </span>
            </div>
          </div>
          <div class="ws-trend-chart relative mt-2 h-24">
            <svg
              class="absolute inset-0 h-full w-full"
              viewBox="0 0 100 100"
              preserveAspectRatio="none"
              aria-hidden="true"
            >
              <polyline
                :points="linePoints('created')"
                fill="none"
                stroke="#007AFF"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
                vector-effect="non-scaling-stroke"
              />
              <polyline
                :points="linePoints('completed')"
                fill="none"
                stroke="#34C759"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
                vector-effect="non-scaling-stroke"
              />
              <polyline
                :points="linePoints('dismissed')"
                fill="none"
                stroke="#8e8e93"
                stroke-width="2"
                stroke-linecap="round"
                stroke-linejoin="round"
                vector-effect="non-scaling-stroke"
              />
            </svg>
            <span
              v-for="(day, index) in trendPoints"
              :key="day.key"
              class="ws-trend-day absolute inset-y-0"
              :style="{ left: `${pointX(index)}%` }"
              :data-date="day.key"
              :data-created="day.created"
              :data-completed="day.completed"
              :data-dismissed="day.dismissed"
            >
              <span
                v-if="day.created"
                class="absolute left-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-[#007AFF] ring-2 ring-white dark:bg-[#64B5FF] dark:ring-[#1c1c1e]"
                :style="{ top: `${pointY(day.created)}%` }"
              ></span>
              <span
                v-if="day.completed"
                class="absolute left-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-[#34C759] ring-2 ring-white dark:bg-[#30D158] dark:ring-[#1c1c1e]"
                :style="{ top: `${pointY(day.completed)}%` }"
              ></span>
              <span
                v-if="day.dismissed"
                class="absolute left-1/2 h-2 w-2 -translate-x-1/2 -translate-y-1/2 rounded-full bg-[#8e8e93] ring-2 ring-white dark:bg-[#98989d] dark:ring-[#1c1c1e]"
                :style="{ top: `${pointY(day.dismissed)}%` }"
              ></span>
            </span>
            <span
              v-if="hoverIndex >= 0"
              class="ws-trend-guide pointer-events-none absolute inset-y-0 border-l border-[#007AFF]/25 dark:border-[#64B5FF]/25"
              :style="{ left: `${pointX(hoverIndex)}%` }"
            ></span>
            <span
              v-for="(day, index) in trendPoints"
              :key="`hit-${day.key}`"
              class="ws-trend-hit absolute inset-y-0 -translate-x-1/2 cursor-pointer"
              :style="{ left: `${pointX(index)}%`, width: `${92 / Math.max(1, trendPoints.length - 1)}%` }"
              @mouseenter="showTip(day.key, $event)"
              @mouseleave="clearTip"
              @click="openTrendPoint(day.key)"
              @contextmenu.prevent.stop="openTrendMenu($event, day.key)"
            ></span>
          </div>
          <div class="mt-1 flex items-center justify-between text-[9px] tabular-nums text-[#8e8e93] dark:text-[#98989d]">
            <span v-for="(day, index) in trendPoints" :key="day.key" class="flex-1 text-center">{{ trendLabel(day, index) }}</span>
          </div>
        </div>

        <footer class="mt-2 flex items-center gap-3 text-[11px] tabular-nums text-[#6e6e73] dark:text-[#98989d]">
          <span>{{ summaryLabel }}新增 <b class="font-semibold text-[#007AFF] dark:text-[#64B5FF]">{{ summary.created }}</b></span>
          <span>完成 <b class="font-semibold text-[#34C759] dark:text-[#30D158]">{{ summary.completed }}</b></span>
          <span>不用处理 <b class="font-semibold text-[#8e8e93] dark:text-[#98989d]">{{ summary.dismissed }}</b></span>
          <span class="ml-auto">净 <b class="font-semibold">{{ summary.completed + summary.dismissed - summary.created }}</b></span>
        </footer>

        <div
          v-if="hoverInfo"
          class="ws-calendar-tip pointer-events-none absolute z-20 w-[200px] rounded-xl border border-black/[0.06] bg-white/95 px-3 py-2 text-[11px] shadow-[0_8px_24px_rgba(0,0,0,0.12)] backdrop-blur dark:border-white/[0.10] dark:bg-[#2c2c2e]/95"
          :style="{ left: `${tipLeft}px`, top: `${tipTop}px` }"
        >
          <p class="font-semibold text-[#1d1d1f] dark:text-[#f5f5f7]">{{ hoverInfo.title }}</p>
          <p class="mt-1 flex items-center gap-3 tabular-nums">
            <span class="text-[#007AFF] dark:text-[#64B5FF]">新增 {{ hoverInfo.created }}</span>
            <span class="text-[#34C759] dark:text-[#30D158]">完成 {{ hoverInfo.completed }}</span>
            <span class="text-[#8e8e93] dark:text-[#98989d]">不用处理 {{ hoverInfo.dismissed }}</span>
          </p>
        </div>
      </div>

      <div class="grid grid-cols-2 gap-3 lg:grid-cols-1">
        <button
          type="button"
          class="ws-overview-stat ws-overview-open flex flex-col justify-center rounded-[18px] border border-white/20 bg-white/[0.72] px-4 py-3 text-left shadow-[0_4px_24px_rgba(0,0,0,0.08)] backdrop-blur-xl saturate-[180%] transition-colors duration-150 hover:bg-white/[0.92] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:border-white/[0.08] dark:bg-[#1c1c1e]/70 dark:hover:bg-[#232325]/80"
          aria-label="查看未完成待办"
          title="查看未完成待办"
          @contextmenu.prevent.stop="openStatMenu($event, 'open')"
          @click="emit('openTodos', { status: 'OPEN' })"
        >
          <p class="text-[12px] text-[#6e6e73] dark:text-[#98989d]">未完成</p>
          <p class="mt-0.5 text-[28px] font-semibold leading-none tabular-nums">{{ openCount }}</p>
          <p class="mt-1 text-[11px] tabular-nums text-[#6e6e73] dark:text-[#98989d]">
            今日 <span class="text-[#007AFF] dark:text-[#64B5FF]">+{{ todayNew }}</span>
          </p>
        </button>
        <button
          type="button"
          class="ws-overview-stat ws-overview-stale-card flex flex-col justify-center rounded-[18px] border border-white/20 bg-white/[0.72] px-4 py-3 text-left shadow-[0_4px_24px_rgba(0,0,0,0.08)] backdrop-blur-xl saturate-[180%] transition-colors duration-150 hover:bg-white/[0.92] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:border-white/[0.08] dark:bg-[#1c1c1e]/70 dark:hover:bg-[#232325]/80"
          aria-label="查看快逾期待办：无截止日期创建超过 7 天，有截止日期在 3 天内（含逾期）"
          title="查看快逾期待办：无截止日期创建超过 7 天，有截止日期在 3 天内（含逾期）"
          @contextmenu.prevent.stop="openStatMenu($event, 'urgent')"
          @click="openUrgentTodos"
        >
          <p class="text-[12px] text-[#6e6e73] dark:text-[#98989d]">快逾期</p>
          <p class="ws-overview-stale mt-0.5 text-[28px] font-semibold leading-none tabular-nums"
            :class="urgentCount > 0 ? 'text-[#FF9500]' : ''"
          >{{ urgentCount }}</p>
        </button>
        <button
          type="button"
          class="ws-overview-stat ws-overview-dismissed-card col-span-2 flex flex-col justify-center rounded-[18px] border border-white/20 bg-white/[0.72] px-4 py-3 text-left shadow-[0_4px_24px_rgba(0,0,0,0.08)] backdrop-blur-xl saturate-[180%] transition-colors duration-150 hover:bg-white/[0.92] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:border-white/[0.08] dark:bg-[#1c1c1e]/70 dark:hover:bg-[#232325]/80 lg:col-span-1"
          aria-label="查看不用处理待办"
          title="查看不用处理待办"
          @contextmenu.prevent.stop="openStatMenu($event, 'dismissed')"
          @click="emit('openTodos', { status: 'DISMISSED' })"
        >
          <p class="text-[12px] text-[#6e6e73] dark:text-[#98989d]">不用处理</p>
          <p class="ws-overview-dismissed mt-0.5 text-[28px] font-semibold leading-none tabular-nums">{{ dismissedCount }}</p>
          <p class="mt-1 text-[11px] text-[#6e6e73] dark:text-[#98989d]">已标记</p>
        </button>
        <div
          class="ws-overview-projects col-span-2 rounded-[18px] border border-white/20 bg-white/[0.72] px-4 py-3 shadow-[0_4px_24px_rgba(0,0,0,0.08)] backdrop-blur-xl saturate-[180%] dark:border-white/[0.08] dark:bg-[#1c1c1e]/70 lg:col-span-1"
        >
          <div class="flex items-center gap-1.5">
            <p class="text-[12px] text-[#6e6e73] dark:text-[#98989d]">项目</p>
            <p class="ml-auto text-[11px] tabular-nums text-[#6e6e73] dark:text-[#98989d]">
              进行中 {{ filterProjects.filter((project) => projectStatusOf(project) !== 'ARCHIVED').length }} · 已归档 {{ filterProjects.filter((project) => projectStatusOf(project) === 'ARCHIVED').length }}
            </p>
            <button
              v-if="!allSelected"
              type="button"
              class="rounded-full px-1.5 py-0.5 text-[11px] font-medium text-[#007AFF] hover:bg-[#007AFF]/[0.08] dark:text-[#64B5FF]"
              @click="emit('filterProjects', null)"
            >全选</button>
          </div>

          <ul v-if="projectRows.length" class="mt-2 flex max-h-[190px] flex-col gap-1 overflow-y-auto pr-1">
            <li v-for="project in projectRows" :key="project.name">
              <div class="group flex items-center gap-1 rounded-md px-1 transition-colors hover:bg-black/[0.04] dark:hover:bg-white/[0.06]">
                <button
                  type="button"
                  class="ws-overview-project min-w-0 flex-1 py-1 text-left focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25"
                  :aria-label="isFilterSelected(project.name) ? `从概览中取消 ${project.title}` : `把 ${project.title} 加回概览`"
                  :title="isFilterSelected(project.name) ? '点击取消选择' : '点击重新选择'"
                  @contextmenu.prevent.stop="emit('projectContextmenu', $event, project)"
                  @click="toggleFilter(project.name)"
                >
                  <span class="flex items-center gap-2 text-[11px]">
                    <span
                      class="inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-[3px] border transition-colors"
                      :class="isFilterSelected(project.name)
                        ? 'border-[#007AFF] bg-[#007AFF] text-white'
                        : 'border-black/20 dark:border-white/25'"
                      aria-hidden="true"
                    >
                      <svg v-if="isFilterSelected(project.name)" class="h-2.5 w-2.5" viewBox="0 0 10 10" fill="none">
                        <path d="M2 5.2l2 2 4-4.4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
                      </svg>
                    </span>
                    <span
                      class="truncate"
                      :class="isFilterSelected(project.name)
                        ? 'text-[#1d1d1f]/80 dark:text-[#f5f5f7]/70'
                        : 'text-[#8e8e93] dark:text-[#8e8e93]'"
                    >{{ project.title }}</span>
                    <span
                      class="ml-auto inline-flex shrink-0 items-center gap-1"
                      :class="projectStatusMeta(projectStatusOf(project)).text"
                    >
                      <i
                        class="h-1.5 w-1.5 rounded-full"
                        :class="projectStatusMeta(projectStatusOf(project)).dot"
                        aria-hidden="true"
                      ></i>
                      {{ projectStatusMeta(projectStatusOf(project)).label }}
                    </span>
                  </span>
                </button>
                <button
                  type="button"
                  class="inline-flex h-6 w-6 shrink-0 items-center justify-center rounded text-[#8e8e93] opacity-0 transition-opacity hover:bg-black/[0.05] hover:text-[#1d1d1f] focus-visible:opacity-100 group-hover:opacity-100 dark:hover:bg-white/[0.08] dark:hover:text-[#f5f5f7]"
                  :aria-label="`打开项目 ${project.title}`"
                  title="打开项目"
                  @click.stop="emit('openProjects', project.title)"
                >
                  <svg class="h-3 w-3" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <path d="M5 11l6-6M6 5h5v5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" />
                  </svg>
                </button>
              </div>
            </li>
          </ul>
          <p v-else class="mt-2 text-[11px] text-[#6e6e73] dark:text-[#98989d]">还没有项目</p>
          <button
            type="button"
            class="mt-1 flex w-full items-center gap-2 rounded-md px-1 py-1 text-left text-[11px] hover:bg-black/[0.04] dark:hover:bg-white/[0.06]"
            @click="toggleFilter('__none__')"
          >
            <span
              class="inline-flex h-3.5 w-3.5 shrink-0 items-center justify-center rounded-[3px] border transition-colors"
              :class="isFilterSelected('__none__')
                ? 'border-[#007AFF] bg-[#007AFF] text-white'
                : 'border-black/20 dark:border-white/25'"
              aria-hidden="true"
            >
              <svg v-if="isFilterSelected('__none__')" class="h-2.5 w-2.5" viewBox="0 0 10 10" fill="none">
                <path d="M2 5.2l2 2 4-4.4" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </span>
            <span :class="isFilterSelected('__none__') ? 'text-[#1d1d1f]/80 dark:text-[#f5f5f7]/70' : 'text-[#8e8e93]'">未分类</span>
          </button>
        </div>
      </div>
    </div>

    <Modal
      v-if="detailDay"
      :title="detailLabel"
      class="ws-day-detail"
      @close="detailKey = null"
    >
      <p
        v-if="detailEmpty"
        class="ws-day-detail-empty text-[13px] text-[#6e6e73] dark:text-[#98989d]"
      >这天没有记录</p>
      <div v-else class="space-y-4">
        <section v-for="group in detailGroups" :key="group.key">
          <button
            type="button"
            class="ws-day-detail-group flex w-full items-center gap-2 rounded-md px-1 py-0.5 text-left text-[12px] font-medium text-[#6e6e73] transition-colors duration-150 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 disabled:cursor-default enabled:hover:bg-black/[0.04] enabled:hover:text-[#1d1d1f] dark:text-[#98989d] dark:enabled:hover:bg-white/[0.06] dark:enabled:hover:text-[#f5f5f7]"
            :disabled="group.items.length === 0"
            :title="group.items.length ? '在待办中查看这一天的记录' : undefined"
            :aria-label="group.items.length ? `在待办中查看${group.label} ${group.items.length} 条` : undefined"
            @click="openDayGroup(group)"
          >
            <i class="h-1.5 w-1.5 rounded-full" :class="group.dot" aria-hidden="true"></i>
            {{ group.label }}
            <span class="tabular-nums">{{ group.items.length }}</span>
          </button>
          <ul v-if="group.items.length" class="mt-1.5 space-y-1">
            <li v-for="todo in group.items" :key="todo.name">
              <button
                type="button"
                class="ws-day-detail-item w-full rounded-lg bg-black/[0.03] px-3 py-1.5 text-left transition-colors duration-150 hover:bg-black/[0.06] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:bg-white/[0.05] dark:hover:bg-white/[0.09]"
                :aria-label="`在待办中打开 ${todo.title}`"
                :title="`在待办中打开：${todo.title}`"
                @contextmenu.prevent.stop="emit('todoContextmenu', $event, todo)"
                @click="openTodoDetail(todo)"
              >
                <span class="block text-[13px] text-[#1d1d1f] dark:text-[#f5f5f7]">
                  {{ todo.title }}
                  <span
                    v-if="group.key === 'created' && todo.completed"
                    class="ws-day-detail-mark ml-1.5 inline-flex items-center rounded-full bg-[#34C759]/[0.12] px-1.5 py-px align-[2px] text-[10px] font-medium text-[#248A3D] dark:bg-[#30D158]/[0.16] dark:text-[#30D158]"
                  >完成</span>
                  <span
                    v-else-if="group.key === 'created' && todo.dismissed"
                    class="ws-day-detail-mark ml-1.5 inline-flex items-center rounded-full bg-black/[0.06] px-1.5 py-px align-[2px] text-[10px] font-medium text-[#6e6e73] dark:bg-white/[0.10] dark:text-[#98989d]"
                  >不用处理</span>
                </span>
                <span
                  class="mt-1 flex items-center gap-1.5 text-[11px] text-[#8e8e93] dark:text-[#98989d]"
                  :title="`${detailProject(todo).title} · ${detailProject(todo).statusLabel}`"
                >
                  <i
                    class="h-1.5 w-1.5 shrink-0 rounded-full"
                    :class="detailProject(todo).dot"
                    aria-hidden="true"
                  ></i>
                  <span class="truncate font-medium text-[#1d1d1f]/70 dark:text-[#f5f5f7]/65">{{ detailProject(todo).title }}</span>
                  <span v-if="detailProject(todo).module" class="shrink-0 opacity-50">·</span>
                  <span v-if="detailProject(todo).module" class="truncate">{{ detailProject(todo).module }}</span>
                </span>
              </button>
            </li>
          </ul>
        </section>
      </div>
      <div class="mt-4 flex justify-end">
        <Button variant="ghost" size="sm" class="ws-day-backfill" @click="backfillTodo">
          在这天补记待办
        </Button>
      </div>
    </Modal>

    <Modal
      v-if="reportDialogOpen"
      :title="`生成${reportWord}`"
      class="ws-report-dialog"
      @close="reportDialogOpen = false"
    >
      <div class="flex flex-col gap-4 text-[13px]">
        <p class="text-[12px] text-[#6e6e73] dark:text-[#98989d]">
          选择要汇总的周期；同一周期重复生成会更新同名报告。
        </p>
        <div class="flex flex-wrap gap-2">
          <Button size="sm" variant="secondary" @click="setQuickReportRange('current')">
            {{ currentPeriodWord }}
          </Button>
          <Button size="sm" variant="secondary" @click="setQuickReportRange('previous')">
            {{ previousPeriodWord }}
          </Button>
        </div>
        <div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label class="flex flex-col gap-1.5">
            <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">开始日期</span>
            <input v-model="reportStart" type="date" class="ws-date" />
          </label>
          <label class="flex flex-col gap-1.5">
            <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">结束日期</span>
            <input v-model="reportEnd" type="date" class="ws-date" />
          </label>
        </div>
        <p class="text-[11px] text-[#6e6e73] dark:text-[#98989d]">
          当前选择：{{ reportStart || '—' }} 至 {{ reportEnd || '—' }}
        </p>
        <div class="flex justify-end gap-2">
          <Button variant="ghost" size="sm" :disabled="reporting" @click="reportDialogOpen = false">
            取消
          </Button>
          <Button
            variant="primary"
            size="sm"
            :disabled="reporting || !reportRangeValid"
            @click="generateCustomReport"
          >{{ reporting ? 'AI 生成中…' : '生成报告' }}</Button>
        </div>
      </div>
    </Modal>

    <ContextMenu
      v-if="contextMenu.open"
      :x="contextMenu.x"
      :y="contextMenu.y"
      :items="contextMenu.items"
      @close="contextMenu.open = false"
    />
    <Toast :message="toast" />

  </div>
</template>
