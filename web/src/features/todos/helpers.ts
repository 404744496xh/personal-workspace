import type { Priority } from '../../shared/types'
import type { Project } from '../projects/types'
import type { Todo } from './types'
import type { ProjectStatus } from '../projects/projectStatus'
import { PROJECT_STATUSES, projectStatusOf } from '../projects/projectStatus'
import { addDays, formatDate, formatDateTime, priorityLabel, todayString } from '../../shared/utils'
import { isRecurring, recurrenceLabel } from './recurrence'
import { compareAttention } from './todoOrder'
import type { DueFilter } from '../../shared/searchTarget'

export type StatusFilter = 'ALL' | 'OPEN' | 'DONE' | 'DISMISSED'
export type SourceFilter = 'ALL' | 'USER' | 'AGENT'
export type SortField = 'attention' | 'created' | 'completed' | 'due' | 'priority'
export type SortDirection = 'desc' | 'asc'
export type TodoViewMode = 'grouped' | 'flat'

export const VIEW_MODE_KEY = 'workspace:todo-view-mode'
export const VIEWS_KEY = 'personal-workspace-todo-views'
export const PAGE_SIZE = 500

export interface FilterState {
  keyword: string
  status: StatusFilter
  priority: Priority | ''
  source: SourceFilter
  project: string | null
  module: string | null
  projectStatus: string
  createdFrom: string
  createdTo: string
  completedFrom: string
  completedTo: string
  dismissedFrom: string
  dismissedTo: string
  dueFrom: string
  dueTo: string
}

export interface SavedView {
  id: string
  name: string
  filters: FilterState
}

export interface ModuleGroup {
  key: string
  label: string
  todos: Todo[]
}

export interface ProjectGroup {
  key: string
  title: string
  count: number
  status: ProjectStatus | null
  modules: ModuleGroup[]
}

export const STATUS_OPTIONS: { value: StatusFilter; label: string }[] = [
  { value: 'ALL', label: '全部' },
  { value: 'OPEN', label: '未完成' },
  { value: 'DONE', label: '已完成' },
  { value: 'DISMISSED', label: '不用处理' }
]
export const PRIORITY_OPTIONS: { value: Priority | ''; label: string }[] = [
  { value: '', label: '全部' },
  { value: 'HIGH', label: '高' },
  { value: 'MEDIUM', label: '中' },
  { value: 'LOW', label: '低' }
]
export const SOURCE_OPTIONS: { value: SourceFilter; label: string }[] = [
  { value: 'ALL', label: '全部' },
  { value: 'USER', label: '人工' },
  { value: 'AGENT', label: 'Agent' }
]
export const SORT_OPTIONS: { value: SortField; label: string }[] = [
  { value: 'attention', label: '到期优先' },
  { value: 'created', label: '创建时间' },
  { value: 'completed', label: '完成时间' },
  { value: 'due', label: '截止时间' },
  { value: 'priority', label: '优先级' }
]
export const PROJECT_STATUS_OPTIONS = [
  { value: '', label: '全部' },
  ...PROJECT_STATUSES.map((item) => ({ value: item.value, label: item.label }))
]

const PRIORITY_RANK: Record<Priority, number> = { HIGH: 3, MEDIUM: 2, LOW: 1 }

export function dueRangeFor(filter: DueFilter): { from: string; to: string } {
  const today = todayString()
  if (filter === 'overdue') return { from: '', to: addDays(today, -1) }
  if (filter === 'today') return { from: today, to: today }
  return { from: addDays(today, 1), to: addDays(today, 3) }
}

export function todoSearchText(todo: Todo, projects: Project[]): string {
  const project = todo.project
    ? projects.find((item) => item.name === todo.project)
    : undefined
  return [
    todo.title,
    todo.detail,
    todo.reporter,
    project?.title,
    todo.module,
    priorityLabel(todo.priority),
    recurrenceLabel(todo.recurrence),
    todo.dueDate,
    formatDate(todo.createdAt),
    formatDate(todo.completedAt)
  ].filter(Boolean).join(' ').toLowerCase()
}

export function projectKeyOf(todo: Todo, projects: Project[]): string {
  return todo.project && projects.some((project) => project.name === todo.project)
    ? todo.project
    : ''
}

export function groupCollapseKey(key: string): string {
  return key || 'unclassified'
}

export function moduleCollapseKey(projectKey: string, moduleKey: string): string {
  return `${groupCollapseKey(projectKey)}::${moduleKey || ''}`
}

export function matchesDueRange(
  todo: Todo, dueFrom: string, dueTo: string
): boolean {
  if (!dueFrom && !dueTo) return true
  if (!todo.dueDate) return false
  if (dueFrom && todo.dueDate < dueFrom) return false
  if (dueTo && todo.dueDate > dueTo) return false
  return true
}

export function matchesCreatedRange(
  todo: Todo, createdFrom: string, createdTo: string
): boolean {
  if (!createdFrom && !createdTo) return true
  if (!todo.createdAt) return false
  const day = formatDate(todo.createdAt)
  if (createdFrom && day < createdFrom) return false
  if (createdTo && day > createdTo) return false
  return true
}

export function matchesCompletedRange(
  todo: Todo, completedFrom: string, completedTo: string
): boolean {
  if (!completedFrom && !completedTo) return true
  if (!todo.completedAt) return false
  const day = formatDate(todo.completedAt)
  if (completedFrom && day < completedFrom) return false
  if (completedTo && day > completedTo) return false
  return true
}

// 与日历口径一致：不用处理时间取 dismissedAt，历史数据缺失时退回创建时间
export function matchesDismissedRange(
  todo: Todo, dismissedFrom: string, dismissedTo: string
): boolean {
  if (!dismissedFrom && !dismissedTo) return true
  if (!todo.dismissed) return false
  const at = todo.dismissedAt || todo.createdAt
  if (!at) return false
  const day = formatDate(at)
  if (dismissedFrom && day < dismissedFrom) return false
  if (dismissedTo && day > dismissedTo) return false
  return true
}

// 完成和不用处理互斥，时间筛选合成一组：命中任一状态的时间区间即可
export function matchesFinishedRange(
  todo: Todo,
  completedFrom: string,
  completedTo: string,
  dismissedFrom: string,
  dismissedTo: string
): boolean {
  const hasCompleted = Boolean(completedFrom || completedTo)
  const hasDismissed = Boolean(dismissedFrom || dismissedTo)
  if (!hasCompleted && !hasDismissed) return true
  if (hasCompleted && matchesCompletedRange(todo, completedFrom, completedTo)) return true
  if (hasDismissed && matchesDismissedRange(todo, dismissedFrom, dismissedTo)) return true
  return false
}

export function sortTodos(
  list: Todo[], sortField: SortField, sortDir: SortDirection
): Todo[] {
  if (sortField === 'attention') {
    return [...list].sort((a, b) => compareAttention(a, b))
  }
  const direction = sortDir === 'desc' ? -1 : 1
  const keyOf = (todo: Todo): string | null => {
    if (sortField === 'created') return todo.createdAt
    if (sortField === 'completed') return todo.completedAt
    return todo.dueDate
  }
  return [...list].sort((a, b) => {
    if (a.pinned !== b.pinned) return a.pinned ? -1 : 1
    // 其他排序模式下循环任务同样沉底
    if (isRecurring(a) !== isRecurring(b)) return isRecurring(a) ? 1 : -1
    if (sortField === 'priority') {
      return (PRIORITY_RANK[a.priority] - PRIORITY_RANK[b.priority]) * direction
    }
    const left = keyOf(a)
    const right = keyOf(b)
    // 无完成时间 / 无截止时间的待办始终排在末尾
    if (!left && !right) return 0
    if (!left) return 1
    if (!right) return -1
    return left < right ? -direction : left > right ? direction : 0
  })
}

export function moduleOf(todo: Todo, projects: Project[]): string {
  if (!todo.module) return ''
  const project = todo.project
    ? projects.find((item) => item.name === todo.project)
    : undefined
  return project?.modules.includes(todo.module) ? todo.module : ''
}

export function countTodos(modules: Map<string, Todo[]>): number {
  let count = 0
  for (const list of modules.values()) count += list.length
  return count
}

export function buildModuleGroups(
  bucket: Map<string, Todo[]>, preferred: string[], includeEmpty: boolean
): ModuleGroup[] {
  const result: ModuleGroup[] = []
  const used = new Set<string>()
  // 当前筛选下有待办的标签（含未分标签）按待办排序顺序靠前
  for (const [name, todos] of bucket) {
    result.push({ key: name, label: name, todos })
    used.add(name)
  }
  if (includeEmpty) {
    for (const name of preferred) {
      if (used.has(name)) continue
      result.push({ key: name, label: name, todos: [] })
    }
  }
  return result
}

export function buildGroups(
  todos: Todo[],
  projectList: Project[],
  expandProject: string | null,
  includeEmptyProjects: boolean,
  showFinished: boolean,
  hiddenProjectNames: Set<string>
): ProjectGroup[] {
  const projectMap = new Map(projectList.map((project) => [project.name, project]))
  const buckets = new Map<string, Map<string, Todo[]>>()
  for (const todo of todos) {
    const projectName = todo.project && projectMap.has(todo.project) ? todo.project : ''
    const project = projectName ? projectMap.get(projectName) : undefined
    // 项目里已删除的标签不再单独成组，待办回落到「未分标签」
    const moduleName = todo.module && project?.modules.includes(todo.module) ? todo.module : ''
    const modules = buckets.get(projectName) ?? new Map<string, Todo[]>()
    const list = modules.get(moduleName) ?? []
    list.push(todo)
    modules.set(moduleName, list)
    buckets.set(projectName, modules)
  }
  const result: ProjectGroup[] = []
  const emitted = new Set<string>()
  // 当前筛选下有待办的项目按待办排序顺序靠前，空项目补在末尾
  for (const [projectName, moduleBuckets] of buckets) {
    if (projectName === '') {
      result.push({
        key: '',
        title: '未分类',
        count: countTodos(moduleBuckets),
        status: null,
        modules: buildModuleGroups(moduleBuckets, [], false)
      })
      continue
    }
    const project = projectMap.get(projectName)
    if (!project) continue
    result.push({
      key: project.name,
      title: project.title,
      count: countTodos(moduleBuckets),
      status: projectStatusOf(project),
      modules: buildModuleGroups(
        moduleBuckets,
        project.modules,
        includeEmptyProjects || project.name === expandProject
      )
    })
    emitted.add(project.name)
  }
  for (const project of projectList) {
    if (emitted.has(project.name)) continue
    const expanded = project.name === expandProject
    if (!showFinished && hiddenProjectNames.has(project.name) && !expanded) continue
    if (!expanded && !includeEmptyProjects) continue
    result.push({
      key: project.name,
      title: project.title,
      count: 0,
      status: projectStatusOf(project),
      modules: buildModuleGroups(new Map(), project.modules, expanded || includeEmptyProjects)
    })
  }
  return result
}

export function parseSavedViews(raw: string | null): SavedView[] {
  try {
    const parsed = JSON.parse(raw ?? '[]')
    if (!Array.isArray(parsed)) return []
    return parsed.flatMap((value): SavedView[] => {
      if (!value || typeof value !== 'object') return []
      const view = value as Partial<SavedView>
      if (typeof view.id !== 'string' || typeof view.name !== 'string' || !view.filters) return []
      const filters = view.filters as Partial<FilterState>
      const completedFrom = typeof filters.completedFrom === 'string' ? filters.completedFrom : ''
      const completedTo = typeof filters.completedTo === 'string' ? filters.completedTo : ''
      const dismissedFrom = typeof filters.dismissedFrom === 'string' ? filters.dismissedFrom : ''
      const dismissedTo = typeof filters.dismissedTo === 'string' ? filters.dismissedTo : ''
      // 旧视图把完成、不用处理时间存成两组，界面上合并为一组后统一成同一区间
      const finishedFrom = completedFrom || dismissedFrom
      const finishedTo = completedTo || dismissedTo
      return [{
        id: view.id,
        name: view.name.slice(0, 20),
        filters: {
          keyword: typeof filters.keyword === 'string' ? filters.keyword : '',
          status: filters.status === 'ALL' || filters.status === 'DONE'
            || filters.status === 'DISMISSED' ? filters.status : 'OPEN',
          priority: filters.priority === 'HIGH' || filters.priority === 'MEDIUM'
            || filters.priority === 'LOW' ? filters.priority : '',
          source: filters.source === 'USER' || filters.source === 'AGENT'
            ? filters.source : 'ALL',
          project: typeof filters.project === 'string' ? filters.project : null,
          module: typeof filters.project === 'string' && typeof filters.module === 'string'
            ? filters.module : null,
          projectStatus: PROJECT_STATUSES.some((item) => item.value === filters.projectStatus)
            ? filters.projectStatus as string : '',
          createdFrom: typeof filters.createdFrom === 'string' ? filters.createdFrom : '',
          createdTo: typeof filters.createdTo === 'string' ? filters.createdTo : '',
          completedFrom: finishedFrom,
          completedTo: finishedTo,
          dismissedFrom: finishedFrom,
          dismissedTo: finishedTo,
          dueFrom: typeof filters.dueFrom === 'string' ? filters.dueFrom : '',
          dueTo: typeof filters.dueTo === 'string' ? filters.dueTo : ''
        }
      }]
    })
  } catch {
    return []
  }
}

export function filtersEqual(left: FilterState, right: FilterState): boolean {
  return left.keyword === right.keyword && left.status === right.status
    && left.priority === right.priority && left.source === right.source
    && left.project === right.project
    && left.module === right.module && left.projectStatus === right.projectStatus
    && left.createdFrom === right.createdFrom
    && left.createdTo === right.createdTo && left.completedFrom === right.completedFrom
    && left.completedTo === right.completedTo
    && left.dueFrom === right.dueFrom && left.dueTo === right.dueTo
    && left.dismissedFrom === right.dismissedFrom
    && left.dismissedTo === right.dismissedTo
}

export function matchesStatus(
  todo: Todo, status: StatusFilter, anyStatus: boolean
): boolean {
  if (anyStatus && status === 'ALL') return true
  if (status === 'OPEN') return !todo.completed && !todo.dismissed
  if (status === 'DONE') return todo.completed
  if (status === 'DISMISSED') return todo.dismissed
  return !todo.dismissed
}

export function isEditableTarget(target: EventTarget | null): boolean {
  const element = target instanceof Element ? target : null
  if (!element) return false
  const field = element.closest('input, textarea, select')
  if (field instanceof HTMLInputElement) {
    return !['checkbox', 'radio', 'button', 'submit', 'reset', 'file', 'color', 'range']
      .includes(field.type)
  }
  if (field) return true
  return Boolean(element.closest(
    '[contenteditable=""], [contenteditable="true"], [contenteditable="plaintext-only"]'))
}

export function isInteractiveTarget(target: EventTarget | null): boolean {
  const element = target instanceof Element ? target : null
  return Boolean(element?.closest(
    'input, textarea, select, button, a, [contenteditable=""], [contenteditable="true"], [contenteditable="plaintext-only"], [role="button"]'))
}

export function todoNamesOfGroup(group: ProjectGroup | ModuleGroup): string[] {
  if ('modules' in group) {
    return group.modules.flatMap((module) => module.todos.map((todo) => todo.name))
  }
  return group.todos.map((todo) => todo.name)
}

export function groupAllSelected(names: string[], selected: Set<string>): boolean {
  return names.length > 0 && names.every((name) => selected.has(name))
}

export function groupPartiallySelected(names: string[], selected: Set<string>): boolean {
  const count = names.filter((name) => selected.has(name)).length
  return count > 0 && count < names.length
}

export function groupTodos(group: ProjectGroup | ModuleGroup): Todo[] {
  return 'modules' in group
    ? group.modules.flatMap((module) => module.todos)
    : group.todos
}

export function groupOpenTodos(group: ProjectGroup | ModuleGroup): Todo[] {
  return groupTodos(group).filter((todo) => !todo.completed && !todo.dismissed)
}

export function projectTitleOf(todo: Todo, projects: Project[]): string {
  if (!todo.project) return '未分类'
  return projects.find((project) => project.name === todo.project)?.title ?? '未分类'
}

export function buildCopyText(todos: Todo[], projects: Project[]): string {
  return todos.map((todo) => {
    const marker = todo.completed ? '[x]' : todo.dismissed ? '[-]' : '[ ]'
    let line = `${marker} ${todo.title}（${priorityLabel(todo.priority)}） — ${projectTitleOf(todo, projects)}`
    const module = moduleOf(todo, projects)
    if (module) line += ` / ${module}`
    if (todo.reporter) line += ` · 姓名 ${todo.reporter}`
    if (todo.dueDate) line += ` · 截止 ${todo.dueDate}`
    if (todo.dismissed) line += ' · 不用处理'
    if (todo.completedAt) line += ` · 完成于 ${formatDateTime(todo.completedAt)}`
    if (todo.detail) line += `\n    ${todo.detail.replace(/\r?\n/g, '\n    ')}`
    return line
  }).join('\n')
}

export function csvCell(value: string): string {
  return `"${value.replaceAll('"', '""')}"`
}

export function buildTodosCsv(
  todos: Todo[], projects: Project[], formatStatus: (todo: Todo) => string
): string {
  const projectTitle = (name: string | null): string =>
    name ? (projects.find((project) => project.name === name)?.title ?? '') : ''
  const header = ['状态', '优先级', '聚焦', '项目', '标签', '待办', '详情', '姓名', '创建时间', '完成时间', '截止日期']
  const rows = todos.map((todo) => [
    formatStatus(todo),
    priorityLabel(todo.priority),
    todo.pinned ? '是' : '',
    projectTitle(todo.project),
    moduleOf(todo, projects),
    todo.title,
    todo.detail ?? '',
    todo.reporter ?? '',
    todo.createdAt ? formatDateTime(todo.createdAt) : '',
    todo.completedAt ? formatDateTime(todo.completedAt) : '',
    todo.dueDate ?? ''
  ])
  return '\uFEFF' + [header, ...rows]
    .map((row) => row.map(csvCell).join(',')).join('\r\n')
}
