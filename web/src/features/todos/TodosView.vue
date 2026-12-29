<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { ApiError } from '../../shared/api'
import { createProject, listProjects, renameModule, updateProject } from '../projects/api'
import { createTodo, deleteTodo, listTodos, updateTodo } from './api'
import { listNotes } from '../notes/api'
import type { Priority } from '../../shared/types'
import type { Project } from '../projects/types'
import type { Todo, TodoPayload } from './types'
import {
  projectStatusMeta,
  projectStatusOf,
  todoProjectStatusOf
} from '../projects/projectStatus'
import { copyText, formatDateTime, messageOf, priorityLabel } from '../../shared/utils'
import { takeSearchTarget, takeTodosTarget } from '../../shared/searchTarget'
import type { DiagramsTarget, NotesTarget } from '../../shared/searchTarget'
import { isUrgent } from './urgency'
import { isRecurring } from './recurrence'
import { resolveRelatedNotes } from '../notes/relatedNotes'
import TodoForm from './TodoForm.vue'
import QuickAddTodo from './QuickAddTodo.vue'
import TodoRow from './TodoRow.vue'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import DateInput from '../../shared/components/ui/DateInput.vue'
import ModuleEditor from '../../shared/components/ModuleEditor.vue'
import TodoImportDialog from './TodoImportDialog.vue'
import ToolsToggle from '../../shared/components/ToolsToggle.vue'
import ContextMenu from '../../shared/components/ContextMenu.vue'
import Toast from '../../shared/components/Toast.vue'
import { useContextMenu } from '../../shared/contextMenu'
import type { ContextMenuItem } from '../../shared/contextMenu'
import { toolsCollapsed } from '../../shared/collapse'
import { readCache, writeCache } from '../../shared/cache'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import Select from '../../shared/components/ui/Select.vue'
import SearchSelect from '../../shared/components/ui/SearchSelect.vue'
import Checkbox from '../../shared/components/ui/Checkbox.vue'
import {
  PAGE_SIZE,
  PRIORITY_OPTIONS,
  PROJECT_STATUS_OPTIONS,
  SOURCE_OPTIONS,
  SORT_OPTIONS,
  STATUS_OPTIONS,
  VIEWS_KEY,
  VIEW_MODE_KEY,
  buildGroups,
  dueRangeFor,
  filtersEqual,
  groupCollapseKey,
  matchesCreatedRange,
  matchesDueRange,
  matchesFinishedRange,
  moduleCollapseKey,
  moduleOf,
  parseSavedViews,
  projectKeyOf,
  sortTodos,
  todoSearchText,
  type FilterState,
  type ModuleGroup,
  type ProjectGroup,
  type SavedView,
  type SortDirection,
  type SortField,
  type SourceFilter,
  type StatusFilter,
  type TodoViewMode,
  buildCopyText,
  buildTodosCsv,
  groupAllSelected,
  groupOpenTodos,
  groupPartiallySelected,
  groupTodos,
  isEditableTarget,
  isInteractiveTarget,
  matchesStatus,
  projectTitleOf,
  todoNamesOfGroup
} from './helpers'


const cachedTodos = readCache<{ items: Todo[]; total: number }>('todos')
const cachedProjects = readCache<Project[]>('projects')
const projectStatusOptions = PROJECT_STATUS_OPTIONS

const emit = defineEmits<{
  unauthorized: []
  openNotes: [target: NotesTarget]
  openDiagrams: [target: DiagramsTarget]
  openReports: [noteName: string]
}>()
const props = withDefaults(defineProps<{ active?: boolean }>(), { active: true })

const items = ref<Todo[]>(cachedTodos?.items ?? [])
const projects = ref<Project[]>(cachedProjects ?? [])
const total = ref(cachedTodos?.total ?? 0)
const loading = ref(!cachedTodos)
const refreshing = ref(false)
const error = ref('')

const keyword = ref(takeSearchTarget())
const todosTarget = takeTodosTarget()

const status = ref<StatusFilter>(todosTarget?.todo ? 'ALL' : (todosTarget?.status ?? 'OPEN'))
const anyStatus = ref(Boolean(todosTarget?.anyStatus))
const priority = ref<Priority | ''>('')
const source = ref<SourceFilter>(todosTarget?.source ?? 'ALL')
const statusModel = computed({
  get: () => status.value,
  set: (value: string) => { status.value = value as StatusFilter }
})
const priorityModel = computed({
  get: () => priority.value,
  set: (value: string) => { priority.value = value as Priority | '' }
})
const sourceModel = computed({
  get: () => source.value,
  set: (value: string) => { source.value = value as SourceFilter }
})

const initialDueRange = todosTarget?.due ? dueRangeFor(todosTarget.due) : null
const projectStatus = ref('')
const dueFrom = ref(initialDueRange?.from ?? '')
const dueTo = ref(initialDueRange?.to ?? '')
const urgentOnly = ref(Boolean(todosTarget?.urgent))
const activeProject = ref<string | null>(todosTarget?.project ?? null)
const activeModule = ref<string | null>(todosTarget?.module ?? null)

const formOpen = ref(false)
const editing = ref<Todo | null>(null)
const presetCreatedAt = ref('')
const createScope = ref<{ project: string; module: string } | null>(null)
const viewRoot = ref<HTMLElement | null>(null)
let pressStart: { x: number; y: number } | null = null
let dragSincePress = false
let dragSource: Todo | null = null
interface TodoDropTarget { project: string; module: string | null }
const dragTodo = ref<Todo | null>(null)
const dragPoint = ref<{ x: number; y: number } | null>(null)
const dragOver = ref<TodoDropTarget | null>(null)
const dragTargetLabel = computed(() => {
  const target = dragOver.value
  if (!target) return ''
  const title = projects.value.find((project) => project.name === target.project)?.title
    ?? '未分类'
  return target.module ? `${title} · ${target.module}` : title
})
const saving = ref(false)
const pendingDelete = ref<Todo | null>(null)
const busy = ref<string | null>(null)
const noteBusy = ref<string | null>(null)
const toast = ref('')
const toastAction = ref<{ label: string; run: () => void } | null>(null)
const pendingUndo = ref<{ label: string; run: () => void } | null>(null)
let toastTimer: ReturnType<typeof setTimeout> | undefined
let requestSeq = 0
const { menu: contextMenu, open: openContextMenu } = useContextMenu()

const creatingProject = ref(false)
const newProjectTitle = ref('')
const newProjectModules = ref<string[]>([])
const projectEditor = ref<InstanceType<typeof ModuleEditor> | null>(null)
const savingProject = ref(false)
const projectError = ref('')
const addingModuleFor = ref<string | null>(null)
const newModuleName = ref('')
const savingModule = ref(false)
const moduleError = ref('')

const sortField = ref<SortField>(status.value === 'DONE' ? 'completed' : 'attention')
const viewMode = ref<TodoViewMode>(
  localStorage.getItem(VIEW_MODE_KEY) === 'flat' ? 'flat' : 'grouped')
const sortDir = ref<SortDirection>('desc')
const sortOpen = ref(false)
const sortMenuRef = ref<HTMLElement | null>(null)
const moreOpen = ref(false)
const moreMenuRef = ref<HTMLElement | null>(null)
const initialFinishedFrom = todosTarget?.completedOn ?? todosTarget?.completedFrom
  ?? todosTarget?.dismissedOn ?? todosTarget?.dismissedFrom ?? ''
const initialFinishedTo = todosTarget?.completedOn ?? todosTarget?.completedTo
  ?? todosTarget?.dismissedOn ?? todosTarget?.dismissedTo ?? ''
const createdFrom = ref(todosTarget?.createdOn ?? todosTarget?.createdFrom ?? '')
const createdTo = ref(todosTarget?.createdOn ?? todosTarget?.createdTo ?? '')
const completedFrom = ref(initialFinishedFrom)
const completedTo = ref(initialFinishedTo)
const dismissedFrom = ref(initialFinishedFrom)
const dismissedTo = ref(initialFinishedTo)
const selecting = ref(false)
const selected = ref<Set<string>>(new Set())
const importOpen = ref(false)
const bulkBusy = ref(false)
const bulkDeleteOpen = ref(false)
const bulkMenuOpen = ref(false)
const bulkMenuRef = ref<HTMLElement | null>(null)
const copyMenuOpen = ref(false)
const copyMenuRef = ref<HTMLElement | null>(null)
const savedViews = ref<SavedView[]>(parseSavedViews(localStorage.getItem(VIEWS_KEY)))
const viewsOpen = ref(false)
const viewMenuRef = ref<HTMLElement | null>(null)
const savingView = ref(false)
const newViewName = ref('')
const viewError = ref('')
const moveOpen = ref(false)
const moveProject = ref('')
const moveModule = ref('')
const moveSingle = ref(false)
watch(moveProject, () => {
  moveModule.value = ''
})
const showFinished = ref(
  todosTarget?.showFinished ?? (todosTarget?.project
    ? (cachedProjects ?? []).some((project) =>
      project.name === todosTarget.project && projectStatusOf(project) === 'ARCHIVED')
    : false))
let jumpApplied = showFinished.value || !todosTarget?.project
let todoJumpApplied = false
let createApplied = false
const timeOpen = ref(Boolean(todosTarget?.due || todosTarget?.createdOn || todosTarget?.createdFrom
  || todosTarget?.completedOn || todosTarget?.completedFrom
  || todosTarget?.dismissedOn || todosTarget?.dismissedFrom))
const timeMenuRef = ref<HTMLElement | null>(null)
const timePanelRef = ref<HTMLElement | null>(null)
const filterOpen = ref(false)
const filterMenuRef = ref<HTMLElement | null>(null)
const expandedEmptyProjects = ref<Set<string>>(new Set())
const renaming = ref<{ project: string; from: string; text: string } | null>(null)
const savingRename = ref(false)
const renameError = ref('')
const collapsedProjects = ref<Set<string>>(new Set())
const collapsedModules = ref<Set<string>>(new Set())

const hasFilters = computed(() =>
  keyword.value.trim() !== '' || (status.value !== 'ALL' && status.value !== 'OPEN')
  || priority.value !== '' || source.value !== 'ALL'
  || activeProject.value !== null || projectStatus.value !== ''
  || urgentOnly.value || createdFrom.value !== ''
  || createdTo.value !== '' || completedFrom.value !== '' || completedTo.value !== ''
  || dismissedFrom.value !== '' || dismissedTo.value !== ''
  || dueFrom.value !== '' || dueTo.value !== '')
const hasCreatedFilter = computed(() => createdFrom.value !== '' || createdTo.value !== '')
const hasCompletedFilter = computed(() => completedFrom.value !== '' || completedTo.value !== '')
const hasDismissedFilter = computed(() => dismissedFrom.value !== '' || dismissedTo.value !== '')
const hasFinishedFilter = computed(() =>
  hasCompletedFilter.value || hasDismissedFilter.value)
const finishedFromModel = computed({
  get: () => completedFrom.value || dismissedFrom.value,
  set: (value: string) => {
    completedFrom.value = value
    dismissedFrom.value = value
  }
})
const finishedToModel = computed({
  get: () => completedTo.value || dismissedTo.value,
  set: (value: string) => {
    completedTo.value = value
    dismissedTo.value = value
  }
})
function clearFinishedFilter(): void {
  completedFrom.value = ''
  completedTo.value = ''
  dismissedFrom.value = ''
  dismissedTo.value = ''
}
const hasDueFilter = computed(() => dueFrom.value !== '' || dueTo.value !== '')
const hasTimeFilters = computed(() =>
  hasCreatedFilter.value || hasFinishedFilter.value || hasDueFilter.value)
const showEmptyGroups = computed(() =>
  status.value === 'OPEN' && activeProject.value === null && projectStatus.value === ''
  && keyword.value.trim() === '' && priority.value === '' && source.value === 'ALL'
  && !urgentOnly.value && !hasTimeFilters.value)
const currentFilterState = computed<FilterState>(() => ({
  keyword: keyword.value,
  status: status.value,
  priority: priority.value,
  source: source.value,
  project: activeProject.value,
  module: activeModule.value,
  projectStatus: projectStatus.value,
  createdFrom: createdFrom.value,
  createdTo: createdTo.value,
  completedFrom: completedFrom.value,
  completedTo: completedTo.value,
  dismissedFrom: dismissedFrom.value,
  dismissedTo: dismissedTo.value,
  dueFrom: dueFrom.value,
  dueTo: dueTo.value
}))
const activeView = computed(() => urgentOnly.value ? null : (savedViews.value.find(
  (view) => filtersEqual(view.filters, currentFilterState.value)) ?? null))
const hasNonKeywordFilters = computed(() =>
  (status.value !== 'ALL' && status.value !== 'OPEN') || priority.value !== ''
  || source.value !== 'ALL'
  || activeProject.value !== null || projectStatus.value !== '' || urgentOnly.value
  || hasTimeFilters.value)
const timeFilterTitle = computed(() => {
  const parts = [
    hasCreatedFilter.value ? '创建时间' : '',
    hasFinishedFilter.value ? '完成 / 不用处理时间' : '',
    hasDueFilter.value ? '截止时间' : ''
  ].filter(Boolean)
  return parts.length ? `时间筛选：已设置${parts.join('、')}` : '时间筛选'
})

interface FilterChip {
  key: string
  label: string
  value: string
  warning?: boolean
  remove: () => void
}

function rangeLabel(from: string, to: string): string {
  if (from && to) return `${from} ~ ${to}`
  if (from) return `${from} 起`
  return `至 ${to}`
}

const activeFilterChips = computed<FilterChip[]>(() => {
  const chips: FilterChip[] = []
  if (keyword.value.trim()) {
    chips.push({
      key: 'keyword',
      label: '搜索',
      value: keyword.value.trim(),
      remove: () => { keyword.value = '' }
    })
  }
  if (activeProject.value !== null) {
    const title = activeProject.value === ''
      ? '未关联'
      : projects.value.find((project) => project.name === activeProject.value)?.title ?? activeProject.value
    chips.push({
      key: 'project',
      label: '项目',
      value: title,
      remove: () => { activeProject.value = null; activeModule.value = null }
    })
  }
  if (activeModule.value !== null) {
    chips.push({
      key: 'module',
      label: '标签',
      value: activeModule.value === '' ? '未分组' : activeModule.value,
      remove: () => { activeModule.value = null }
    })
  }
  if (projectStatus.value) {
    const label = PROJECT_STATUS_OPTIONS.find((option) => option.value === projectStatus.value)?.label
      ?? projectStatus.value
    chips.push({ key: 'projectStatus', label: '项目状态', value: label, remove: () => { projectStatus.value = '' } })
  }
  if (status.value !== 'OPEN') {
    chips.push({
      key: 'status',
      label: '状态',
      value: STATUS_OPTIONS.find((option) => option.value === status.value)?.label ?? status.value,
      remove: () => { status.value = 'OPEN' }
    })
  }
  if (priority.value) {
    chips.push({
      key: 'priority',
      label: '优先级',
      value: PRIORITY_OPTIONS.find((option) => option.value === priority.value)?.label ?? priorityLabel(priority.value),
      remove: () => { priority.value = '' }
    })
  }
  if (source.value !== 'ALL') {
    chips.push({
      key: 'source',
      label: '来源',
      value: SOURCE_OPTIONS.find((option) => option.value === source.value)?.label ?? source.value,
      remove: () => { source.value = 'ALL' }
    })
  }
  if (urgentOnly.value) {
    chips.push({ key: 'urgent', label: '', value: '快逾期', warning: true, remove: () => { urgentOnly.value = false } })
  }
  if (hasCreatedFilter.value) {
    chips.push({
      key: 'created',
      label: '创建',
      value: rangeLabel(createdFrom.value, createdTo.value),
      remove: () => { createdFrom.value = ''; createdTo.value = '' }
    })
  }
  if (hasFinishedFilter.value) {
    chips.push({
      key: 'finished',
      label: '完成/不用',
      value: rangeLabel(finishedFromModel.value, finishedToModel.value),
      remove: clearFinishedFilter
    })
  }
  if (hasDueFilter.value) {
    chips.push({
      key: 'due',
      label: '截止',
      value: rangeLabel(dueFrom.value, dueTo.value),
      remove: () => { dueFrom.value = ''; dueTo.value = '' }
    })
  }
  return chips
})

const activeFilterCount = computed(() => activeFilterChips.value.filter((chip) => chip.key !== 'keyword').length)

function clearPanelFilters(): void {
  clearScopeFilters()
  status.value = 'OPEN'
  priority.value = ''
  source.value = 'ALL'
  urgentOnly.value = false
}
const filterProjectOptions = computed(() => [
  { value: '', label: '全部' },
  { value: '__none__', label: '未关联' },
  ...projects.value.map((project) => ({ value: project.name, label: project.title }))
])
const filterModuleOptions = computed(() => {
  const modules = activeProject.value && activeProject.value !== ''
    ? projects.value.find((project) => project.name === activeProject.value)?.modules ?? []
    : [...new Set(projects.value.flatMap((project) => project.modules))]
  return [
    { value: '', label: '全部' },
    { value: '__none__', label: '未分组' },
    ...modules.map((name) => ({ value: name, label: name }))
  ]
})
const filterProjectModel = computed({
  get: () => (activeProject.value === '' ? '__none__' : activeProject.value ?? ''),
  set: (value: string) => {
    activeProject.value = value === '__none__' ? '' : value || null
  }
})
const filterModuleModel = computed({
  get: () => (activeModule.value === '' ? '__none__' : activeModule.value ?? ''),
  set: (value: string) => {
    activeModule.value = value === '__none__' ? '' : value || null
  }
})
const sortFieldLabel = computed(
  () => SORT_OPTIONS.find((option) => option.value === sortField.value)?.label ?? '创建时间')
const sortDirectionLabel = computed(() => {
  const desc = sortDir.value === 'desc'
  if (sortField.value === 'attention') return '固定'
  if (sortField.value === 'priority') return desc ? '高→低' : '低→高'
  if (sortField.value === 'due') return desc ? '截止晚→早' : '截止早→晚'
  return desc ? '新→旧' : '旧→新'
})
const hiddenProjectNames = computed(() => new Set(
  projects.value.filter((project) => projectStatusOf(project) === 'ARCHIVED')
    .map((project) => project.name)))
const hiddenTodoCount = computed(() =>
  showFinished.value
    ? 0
    : items.value.filter((todo) => todo.project && hiddenProjectNames.value.has(todo.project)).length)
const dismissedCount = computed(() =>
  status.value === 'ALL' ? items.value.filter((todo) => todo.dismissed).length : 0)
const visibleItems = computed(() => {
  const terms = keyword.value.trim().toLowerCase().split(/\s+/).filter(Boolean)
  const filtered = items.value.filter((todo) => {
    if (!showFinished.value && todo.project
      && hiddenProjectNames.value.has(todo.project)) return false
    if (!matchesStatus(todo, status.value, anyStatus.value)) return false
    if (terms.length) {
      const haystack = todoSearchText(todo, projects.value)
      if (!terms.every((term) => haystack.includes(term))) return false
    }
    if (priority.value && todo.priority !== priority.value) return false
    if (source.value !== 'ALL' && (todo.source ?? 'USER') !== source.value) return false
    if (urgentOnly.value && !isUrgent(todo)) return false
    if (!matchesDueRange(todo, dueFrom.value, dueTo.value)) return false
    if (projectStatus.value
      && todoProjectStatusOf(todo, projects.value) !== projectStatus.value) return false
    if (activeProject.value !== null && projectKeyOf(todo, projects.value) !== activeProject.value) return false
    if (activeModule.value !== null && (todo.module ?? '') !== activeModule.value) return false
    if (!matchesCreatedRange(todo, createdFrom.value, createdTo.value)) return false
    if (!matchesFinishedRange(todo, completedFrom.value, completedTo.value, dismissedFrom.value, dismissedTo.value)) return false
    return true
  })
  return sortTodos(filtered, sortField.value, sortDir.value)
})
const focusItems = computed(() => viewMode.value === 'grouped'
  ? visibleItems.value.filter((todo) => todo.pinned && !todo.completed && !todo.dismissed)
  : [])
const groups = computed(() => {
  if (!focusItems.value.length) {
    return buildGroups(visibleItems.value, projects.value, activeProject.value, showEmptyGroups.value, showFinished.value, hiddenProjectNames.value)
  }
  const focused = new Set(focusItems.value.map((todo) => todo.name))
  return buildGroups(
    visibleItems.value.filter((todo) => !focused.has(todo.name)),
    projects.value, activeProject.value, showEmptyGroups.value, showFinished.value, hiddenProjectNames.value)
})
const orderedVisible = computed(() => [
  ...focusItems.value,
  ...groups.value.flatMap((group) => group.modules.flatMap((module) => module.todos))
])
const selectedTodos = computed(() =>
  orderedVisible.value.filter((todo) => selected.value.has(todo.name)))
const allSelected = computed(() =>
  orderedVisible.value.length > 0
  && orderedVisible.value.every((todo) => selected.value.has(todo.name)))
const moveModules = computed(() =>
  projects.value.find((project) => project.name === moveProject.value)?.modules ?? [])
const displayedTotal = computed(() =>
  hasFilters.value || status.value !== 'ALL' || hiddenTodoCount.value + dismissedCount.value > 0
    ? visibleItems.value.length
    : total.value)
const truncated = computed(() =>
  activeProject.value === null && total.value > items.value.length)






function isProjectCollapsed(key: string): boolean {
  return collapsedProjects.value.has(groupCollapseKey(key))
}

function isEmptyProjectGroup(group: ProjectGroup): boolean {
  return group.key !== '' && group.count === 0 && showEmptyGroups.value
}

function isGroupCollapsed(group: ProjectGroup): boolean {
  if (isEmptyProjectGroup(group)) return !expandedEmptyProjects.value.has(group.key)
  return isProjectCollapsed(group.key)
}

function toggleGroupCollapse(group: ProjectGroup): void {
  if (isEmptyProjectGroup(group)) {
    const next = new Set(expandedEmptyProjects.value)
    if (next.has(group.key)) next.delete(group.key)
    else next.add(group.key)
    expandedEmptyProjects.value = next
    return
  }
  toggleCollapseProject(group.key)
}

function isModuleCollapsed(projectKey: string, moduleKey: string): boolean {
  return collapsedModules.value.has(moduleCollapseKey(projectKey, moduleKey))
}

function toggleCollapseProject(key: string): void {
  const id = groupCollapseKey(key)
  const next = new Set(collapsedProjects.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  collapsedProjects.value = next
}

function toggleCollapseModule(projectKey: string, moduleKey: string): void {
  const id = moduleCollapseKey(projectKey, moduleKey)
  const next = new Set(collapsedModules.value)
  if (next.has(id)) next.delete(id)
  else next.add(id)
  collapsedModules.value = next
}

function expandProject(key: string): void {
  const id = groupCollapseKey(key)
  if (!collapsedProjects.value.has(id)) return
  const next = new Set(collapsedProjects.value)
  next.delete(id)
  collapsedProjects.value = next
}

function expandModule(projectKey: string, moduleKey: string): void {
  const id = moduleCollapseKey(projectKey, moduleKey)
  if (!collapsedModules.value.has(id)) return
  const next = new Set(collapsedModules.value)
  next.delete(id)
  collapsedModules.value = next
}

function toggleProject(key: string): void {
  if (activeProject.value === key && activeModule.value === null) {
    activeProject.value = null
  } else {
    activeProject.value = key
    activeModule.value = null
    expandProject(key)
  }
}

function toggleModule(projectKey: string, moduleKey: string): void {
  if (activeProject.value === projectKey && activeModule.value === moduleKey) {
    activeModule.value = null
  } else {
    activeProject.value = projectKey
    activeModule.value = moduleKey
    expandProject(projectKey)
    expandModule(projectKey, moduleKey)
  }
}

function clearSelection(): void {
  activeProject.value = null
  activeModule.value = null
}

watch(activeProject, () => {
  if (activeModule.value && activeModule.value !== ''
    && !filterModuleOptions.value.some((option) => option.value === activeModule.value)) {
    activeModule.value = null
  }
})

watch(status, (value) => {
  anyStatus.value = false
  if (value === 'DONE' && sortField.value !== 'completed') sortField.value = 'completed'
  else if (value !== 'DONE' && sortField.value === 'completed') sortField.value = 'attention'
})

// 选“完成时间”排序时，当前状态若看不到已完成（未完成 / 不用处理）就自动切到已完成
watch(sortField, (value) => {
  if (value === 'completed' && (status.value === 'OPEN' || status.value === 'DISMISSED')) {
    status.value = 'DONE'
  }
})

function clearScopeFilters(): void {
  clearSelection()
  projectStatus.value = ''
}

function clearAllFilters(): void {
  clearScopeFilters()
  keyword.value = ''
  status.value = 'OPEN'
  priority.value = ''
  source.value = 'ALL'
  urgentOnly.value = false
  createdFrom.value = ''
  createdTo.value = ''
  completedFrom.value = ''
  completedTo.value = ''
  dismissedFrom.value = ''
  dismissedTo.value = ''
  dueFrom.value = ''
  dueTo.value = ''
}


function persistViews(): void {
  localStorage.setItem(VIEWS_KEY, JSON.stringify(savedViews.value))
}


function applyView(view: SavedView): void {
  keyword.value = view.filters.keyword
  status.value = view.filters.status
  priority.value = view.filters.priority
  source.value = view.filters.source
  urgentOnly.value = false
  activeProject.value = view.filters.project
  activeModule.value = view.filters.module
  projectStatus.value = view.filters.projectStatus
  createdFrom.value = view.filters.createdFrom
  createdTo.value = view.filters.createdTo
  completedFrom.value = view.filters.completedFrom
  completedTo.value = view.filters.completedTo
  dismissedFrom.value = view.filters.dismissedFrom
  dismissedTo.value = view.filters.dismissedTo
  dueFrom.value = view.filters.dueFrom
  dueTo.value = view.filters.dueTo
  if (activeProject.value) expandProject(activeProject.value)
  if (activeProject.value && activeModule.value) {
    expandModule(activeProject.value, activeModule.value)
  }
  viewsOpen.value = false
  showToast(`已应用视图「${view.name}」`)
}

function startSaveView(): void {
  savingView.value = true
  newViewName.value = ''
  viewError.value = ''
}

function cancelSaveView(): void {
  savingView.value = false
  newViewName.value = ''
  viewError.value = ''
}

function saveView(): void {
  const name = newViewName.value.trim()
  if (!name) {
    viewError.value = '请输入视图名称'
    return
  }
  if (name.length > 20) {
    viewError.value = '视图名称不能超过 20 个字符'
    return
  }
  if (savedViews.value.some((view) => view.name === name)) {
    viewError.value = '已有同名视图'
    return
  }
  const view: SavedView = {
    id: `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 6)}`,
    name,
    filters: { ...currentFilterState.value }
  }
  savedViews.value = [...savedViews.value, view]
  persistViews()
  cancelSaveView()
  viewsOpen.value = false
  showToast(`已保存视图「${name}」`)
}

function deleteView(view: SavedView): void {
  savedViews.value = savedViews.value.filter((item) => item.id !== view.id)
  persistViews()
  showToast(`已删除视图「${view.name}」`)
}

function createNoteHere(target: NotesTarget): void {
  emit('openNotes', { ...target, create: true })
}

async function openRelatedNotes(key: string, target: NotesTarget): Promise<void> {
  if (noteBusy.value) return
  noteBusy.value = key
  try {
    const notes = await listNotes()
    const matched = notes.filter((note) => {
      if (target.project !== undefined && (note.project ?? '') !== target.project) return false
      if (target.module !== undefined && (note.module ?? '') !== target.module) return false
      if (target.todo !== undefined && !note.todos.includes(target.todo)) return false
      return true
    })
    const todoTitle = target.todo
      ? items.value.find((item) => item.name === target.todo)?.title ?? ''
      : ''
    const { noteName, reportName } = resolveRelatedNotes(notes, matched, todoTitle)
    if (reportName) {
      emit('openReports', reportName)
      return
    }
    emit('openNotes', { ...target, noteName })
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
    } else {
      showToast(messageOf(err))
    }
  } finally {
    noteBusy.value = null
  }
}





const PRIORITY_RANK: Record<Priority, number> = { HIGH: 3, MEDIUM: 2, LOW: 1 }


function toggleSortDir(): void {
  sortDir.value = sortDir.value === 'desc' ? 'asc' : 'desc'
}

function chooseSortField(value: SortField): void {
  sortField.value = value
  sortOpen.value = false
}

function toggleViewMode(): void {
  viewMode.value = viewMode.value === 'grouped' ? 'flat' : 'grouped'
  localStorage.setItem(VIEW_MODE_KEY, viewMode.value)
}

function todoScope(todo: Todo): string {
  const module = moduleOf(todo, projects.value)
  return module ? `${projectTitleOf(todo, projects.value)} · ${module}` : projectTitleOf(todo, projects.value)
}

function filterByScope(todo: Todo): void {
  activeProject.value = projectKeyOf(todo, projects.value)
  activeModule.value = moduleOf(todo, projects.value) || null
}





function showToast(message: string, action?: { label: string; run: () => void }): void {
  toast.value = message
  toastAction.value = action ?? null
  if (toastTimer) window.clearTimeout(toastTimer)
  toastTimer = window.setTimeout(() => {
    toast.value = ''
    toastAction.value = null
  }, action ? 6000 : 2400)
}

function triggerToastAction(): void {
  const action = toastAction.value
  toastAction.value = null
  toast.value = ''
  if (toastTimer) window.clearTimeout(toastTimer)
  action?.run()
}

function showUndoToast(message: string, run: () => void): void {
  const action = {
    label: '撤销',
    run: () => {
      pendingUndo.value = null
      run()
    }
  }
  pendingUndo.value = action
  showToast(message, action)
}

function handleError(err: unknown): void {
  if (err instanceof ApiError && err.status === 401) {
    emit('unauthorized')
    return
  }
  showToast(messageOf(err))
}

function inlineError(err: unknown): string {
  if (err instanceof ApiError && err.status === 401) {
    emit('unauthorized')
    return ''
  }
  return messageOf(err)
}

function persistCache(): void {
  writeCache('todos', { items: items.value, total: total.value })
  writeCache('projects', projects.value)
}

const openTodoTitles = computed(() => items.value
  .filter((todo) => !todo.completed && !todo.dismissed)
  .map((todo) => todo.title))

async function load(options: { silent?: boolean } = {}): Promise<void> {
  const seq = ++requestSeq
  if (!options.silent) loading.value = true
  error.value = ''
  try {
    const [projectList, todoList] = await Promise.all([
      listProjects(),
      listTodos({ size: PAGE_SIZE })
    ])
    if (seq !== requestSeq) return
    projects.value = projectList
    items.value = todoList.items
    total.value = todoList.total
    if (!jumpApplied && todosTarget?.project
      && projectList.some((project) =>
        project.name === todosTarget.project && projectStatusOf(project) === 'ARCHIVED')) {
      showFinished.value = true
    }
    jumpApplied = true
    if (!todoJumpApplied && todosTarget?.todo) {
      todoJumpApplied = true
      const targetName = todosTarget.todo
      const targetTodo = todoList.items.find((todo) => todo.name === targetName)
      if (targetTodo) openEdit(targetTodo)
    }
    if (!createApplied && todosTarget?.create) {
      createApplied = true
      openCreate(todosTarget.createdAt ?? '')
    }
    if (selected.value.size) {
      const alive = new Set(todoList.items.map((todo) => todo.name))
      selected.value = new Set([...selected.value].filter((name) => alive.has(name)))
    }
    if (activeProject.value !== null && activeProject.value !== ''
      && !projectList.some((project) => project.name === activeProject.value)) {
      clearSelection()
    }
    persistCache()
  } catch (err) {
    if (seq !== requestSeq) return
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    error.value = messageOf(err)
  } finally {
    if (seq === requestSeq && !options.silent) loading.value = false
  }
}

async function refreshTodos(): Promise<void> {
  if (refreshing.value) return
  refreshing.value = true
  try {
    await load({ silent: true })
  } finally {
    refreshing.value = false
  }
}

function openCreate(createdAt = '', scope?: { project: string; module: string }): void {
  editing.value = null
  presetCreatedAt.value = createdAt
  createScope.value = scope ?? null
  formOpen.value = true
}
function openEdit(todo: Todo): void {
  presetCreatedAt.value = ''
  createScope.value = null
  editing.value = todo
  formOpen.value = true
}

function closeForm(): void {
  if (saving.value) return
  formOpen.value = false
  editing.value = null
  presetCreatedAt.value = ''
  createScope.value = null
}

function matchedInList(created: Todo): boolean {
  return !hasServerFilters() && matchesClientFilters(created)
}

// 列表刷新可能还在途中，旧响应落地时会覆盖掉刚创建的待办，先让这次刷新失效
function insertCreated(created: Todo): void {
  requestSeq += 1
  items.value = [created, ...items.value]
  total.value += 1
}

async function save(payload: TodoPayload): Promise<void> {
  saving.value = true
  const current = editing.value
  try {
    await ensureProjectModule(payload.project, payload.module)
    if (current) {
      const updated = await updateTodo(current.name, payload)
      const index = items.value.findIndex((item) => item.name === updated.name)
      if (index >= 0) items.value[index] = updated
      showToast('已保存')
    } else {
      const created = await createTodo(payload)
      if (matchedInList(created)) {
        insertCreated(created)
      } else {
        await load({ silent: true })
      }
      showToast('已创建')
    }
    persistCache()
    formOpen.value = false
    editing.value = null
  } catch (err) {
    handleError(err)
  } finally {
    saving.value = false
  }
}

function hasServerFilters(): boolean {
  return keyword.value.trim() !== '' || status.value !== 'ALL' || priority.value !== ''
}

function matchesSelection(todo: Todo): boolean {
  if (activeProject.value !== null && projectKeyOf(todo, projects.value) !== activeProject.value) return false
  if (activeModule.value !== null && (todo.module ?? '') !== activeModule.value) return false
  return true
}

function matchesClientFilters(todo: Todo): boolean {
  return matchesSelection(todo) && matchesCreatedRange(todo, createdFrom.value, createdTo.value)
    && matchesFinishedRange(todo, completedFrom.value, completedTo.value, dismissedFrom.value, dismissedTo.value)
    && matchesDueRange(todo, dueFrom.value, dueTo.value) && (!urgentOnly.value || isUrgent(todo))
}

async function quickCreate(projectKey: string, moduleName: string,
  title: string): Promise<boolean> {
  const trimmed = title.trim()
  if (!trimmed) return false
  if (trimmed.length > 200) {
    showToast('名称不能超过 200 个字符')
    return false
  }
  const payload: TodoPayload = {
    title: trimmed,
    detail: '',
    priority: 'MEDIUM',
    project: projectKey || null,
    module: projectKey ? (moduleName || null) : null,
    reporter: null,
    dueDate: null,
    completed: false
  }
  try {
    await ensureProjectModule(payload.project, payload.module)
    const created = await createTodo(payload)
    if (matchedInList(created)) {
      insertCreated(created)
    } else {
      await load({ silent: true })
    }
    persistCache()
    return true
  } catch (err) {
    handleError(err)
    return false
  }
}

async function ensureProjectModule(projectName: string | null,
  moduleName: string | null): Promise<void> {
  if (!projectName || !moduleName) return
  const project = projects.value.find((item) => item.name === projectName)
  if (!project || project.modules.includes(moduleName)) return
  if (project.modules.length >= 20) {
    throw new ApiError(400, 'MODULE_LIMIT', '每个项目最多 20 个标签')
  }
  const updated = await updateProject(project.name, {
    title: project.title,
    modules: [...project.modules, moduleName]
  })
  const index = projects.value.findIndex((item) => item.name === updated.name)
  if (index >= 0) projects.value[index] = updated
  persistCache()
}

function startCreateProject(): void {
  creatingProject.value = true
  newProjectTitle.value = ''
  newProjectModules.value = []
  projectError.value = ''
}

function cancelCreateProject(): void {
  if (savingProject.value) return
  creatingProject.value = false
  projectError.value = ''
}

async function createInlineProject(): Promise<void> {
  if (!(projectEditor.value?.commit() ?? true)) return
  const titleValue = newProjectTitle.value.trim()
  if (!titleValue) {
    projectError.value = '请输入项目名称'
    return
  }
  if (titleValue.length > 200) {
    projectError.value = '项目名称不能超过 200 个字符'
    return
  }
  savingProject.value = true
  projectError.value = ''
  try {
    const created = await createProject({
      title: titleValue,
      modules: [...newProjectModules.value]
    })
    projects.value = [...projects.value, created]
    creatingProject.value = false
    newProjectTitle.value = ''
    newProjectModules.value = []
    activeProject.value = created.name
    activeModule.value = null
    persistCache()
    showToast('已创建项目')
  } catch (err) {
    projectError.value = inlineError(err)
  } finally {
    savingProject.value = false
  }
}

function startAddModule(projectKey: string): void {
  if (!projectKey) return
  const group = groups.value.find((item) => item.key === projectKey)
  if (group && isEmptyProjectGroup(group) && isGroupCollapsed(group)) {
    expandedEmptyProjects.value = new Set([...expandedEmptyProjects.value, projectKey])
  }
  addingModuleFor.value = projectKey
  newModuleName.value = ''
  moduleError.value = ''
}

function cancelAddModule(): void {
  if (savingModule.value) return
  addingModuleFor.value = null
  moduleError.value = ''
}

async function saveModule(projectKey: string): Promise<void> {
  const name = newModuleName.value.trim()
  if (!name) {
    moduleError.value = '请输入标签名称'
    return
  }
  if (name.length > 32) {
    moduleError.value = '标签不能超过 32 个字符'
    return
  }
  const project = projects.value.find((item) => item.name === projectKey)
  if (!project) return
  if (project.modules.includes(name)) {
    activeProject.value = projectKey
    activeModule.value = name
    addingModuleFor.value = null
    return
  }
  if (project.modules.length >= 20) {
    moduleError.value = '标签最多 20 个'
    return
  }
  savingModule.value = true
  moduleError.value = ''
  try {
    const updated = await updateProject(project.name, {
      title: project.title,
      modules: [...project.modules, name]
    })
    const index = projects.value.findIndex((item) => item.name === updated.name)
    if (index >= 0) projects.value[index] = updated
    addingModuleFor.value = null
    newModuleName.value = ''
    activeProject.value = updated.name
    activeModule.value = null
    persistCache()
    showToast('已添加标签')
  } catch (err) {
    moduleError.value = inlineError(err)
  } finally {
    savingModule.value = false
  }
}

function toggleSelecting(): void {
  selecting.value = !selecting.value
  if (!selecting.value) {
    selected.value = new Set()
    bulkMenuOpen.value = false
    copyMenuOpen.value = false
    moveOpen.value = false
    moveSingle.value = false
  }
}

function handleMenuPointerDown(event: PointerEvent): void {
  const target = event.target
  const inside = (element: HTMLElement | null): boolean =>
    target instanceof Node && Boolean(element?.contains(target))
  if (bulkMenuOpen.value && !inside(bulkMenuRef.value)) bulkMenuOpen.value = false
  if (copyMenuOpen.value && !inside(copyMenuRef.value)) copyMenuOpen.value = false
  if (viewsOpen.value && !inside(viewMenuRef.value)) viewsOpen.value = false
  if (timeOpen.value && !inside(timeMenuRef.value) && !inside(timePanelRef.value)) {
    timeOpen.value = false
  }
  if (filterOpen.value && !inside(filterMenuRef.value)) filterOpen.value = false
  if (sortOpen.value && !inside(sortMenuRef.value)) sortOpen.value = false
  if (moreOpen.value && !inside(moreMenuRef.value)) moreOpen.value = false
}

function handleMenuKeydown(event: KeyboardEvent): void {
  if (!props.active) return
  if (event.key !== 'Escape') {
    if (handleUndoKeydown(event)) return
    handleNavKeydown(event)
    return
  }
  bulkMenuOpen.value = false
  copyMenuOpen.value = false
  viewsOpen.value = false
  timeOpen.value = false
  filterOpen.value = false
  sortOpen.value = false
  moreOpen.value = false
  navIndex.value = -1
}


function handleUndoKeydown(event: KeyboardEvent): boolean {
  if (!(event.ctrlKey || event.metaKey) || event.shiftKey || event.altKey) return false
  if (event.key.toLowerCase() !== 'z') return false
  if (isEditableTarget(event.target)) return false
  if (navBlocked() || bulkBusy.value || busy.value) return false
  const action = pendingUndo.value
  if (!action) return false
  event.preventDefault()
  action.run()
  return true
}

const navIndex = ref(-1)
const navTodos = computed(() => {
  if (viewMode.value === 'flat') return visibleItems.value
  return [
    ...focusItems.value,
    ...groups.value.flatMap((group) => {
      if (isProjectCollapsed(group.key)) return []
      return group.modules.flatMap((module) =>
        isModuleCollapsed(group.key, module.key) ? [] : module.todos)
    })
  ]
})
const navTodoName = computed(() => navTodos.value[navIndex.value]?.name ?? '')

watch(navTodos, (list) => {
  if (navIndex.value >= list.length) navIndex.value = list.length - 1
}, { flush: 'post' })


function navBlocked(): boolean {
  return formOpen.value || importOpen.value || pendingDelete.value !== null
    || bulkDeleteOpen.value || moveOpen.value || renaming.value !== null
    || addingModuleFor.value !== null || contextMenu.open
}

function scrollNavIntoView(): void {
  const name = navTodoName.value
  if (!name) return
  const element = document.querySelector(`[data-todo-name="${CSS.escape(name)}"]`)
  element?.scrollIntoView({ block: 'nearest' })
}

function handleNavKeydown(event: KeyboardEvent): void {
  if (event.defaultPrevented) return
  if (event.ctrlKey || event.metaKey || event.altKey) return
  if (isInteractiveTarget(event.target) || navBlocked()) return
  const list = navTodos.value
  if (!list.length) return
  const key = event.key
  if (key === 'ArrowDown' || key === 'j' || key === 'J') {
    event.preventDefault()
    navIndex.value = navIndex.value < 0 ? 0 : Math.min(list.length - 1, navIndex.value + 1)
    scrollNavIntoView()
    return
  }
  if (key === 'ArrowUp' || key === 'k' || key === 'K') {
    event.preventDefault()
    navIndex.value = navIndex.value < 0 ? 0 : Math.max(0, navIndex.value - 1)
    scrollNavIntoView()
    return
  }
  const todo = list[navIndex.value]
  if (!todo) return
  if (key === 'x' || key === 'X') {
    event.preventDefault()
    void toggle(todo)
  } else if (key === 'Enter') {
    event.preventDefault()
    openEdit(todo)
  }
}

function toggleSelect(name: string): void {
  const next = new Set(selected.value)
  if (next.has(name)) next.delete(name)
  else next.add(name)
  selected.value = next
}

function toggleSelectAll(): void {
  const next = new Set(selected.value)
  if (allSelected.value) {
    for (const todo of orderedVisible.value) next.delete(todo.name)
  } else {
    for (const todo of orderedVisible.value) next.add(todo.name)
  }
  selected.value = next
}




function toggleSelectGroup(names: string[]): void {
  if (!names.length) return
  const next = new Set(selected.value)
  if (groupAllSelected(names, selected.value)) {
    for (const name of names) next.delete(name)
  } else {
    for (const name of names) next.add(name)
  }
  selected.value = next
}

function clearSelected(): void {
  selected.value = new Set()
}



async function writeClipboard(text: string): Promise<boolean> {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      // Fall back to the legacy path below when the async API is unavailable.
    }
  }
  const area = document.createElement('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.opacity = '0'
  document.body.appendChild(area)
  area.select()
  let ok = false
  try {
    ok = document.execCommand('copy')
  } catch {
    ok = false
  }
  document.body.removeChild(area)
  return ok
}

async function copySelected(titlesOnly: boolean): Promise<void> {
  const todos = selectedTodos.value
  if (!todos.length) return
  copyMenuOpen.value = false
  const text = titlesOnly ? todos.map((todo) => todo.title).join('\n') : buildCopyText(todos, projects.value)
  const ok = await writeClipboard(text)
  showToast(ok ? (titlesOnly ? `已复制 ${todos.length} 条标题` : `已复制 ${todos.length} 条待办`) : '复制失败，请手动选择文本')
}

function copyTodo(todo: Todo, titlesOnly: boolean): void {
  void writeClipboard(titlesOnly ? todo.title : buildCopyText([todo], projects.value)).then((ok) => {
    showToast(ok
      ? (titlesOnly ? '已复制标题' : '已复制待办')
      : '复制失败，请手动选择文本')
  })
}

function startMoveTodo(todo: Todo): void {
  if (bulkBusy.value) return
  selected.value = new Set([todo.name])
  selecting.value = true
  moveSingle.value = true
  moveProject.value = todo.project ?? ''
  moveModule.value = ''
  moveOpen.value = true
}

function cancelMovePanel(): void {
  moveOpen.value = false
  if (!moveSingle.value) return
  moveSingle.value = false
  selecting.value = false
  clearSelected()
}

function openTodoMenu(event: MouseEvent, todo: Todo): void {
  if (selecting.value && selected.value.has(todo.name)) {
    openSelectedTodoMenu(event)
    return
  }
  const disabled = busy.value === todo.name || bulkBusy.value
  const items: ContextMenuItem[] = []
  if (selecting.value) {
    items.push({
      label: '选择此项',
      icon: 'check',
      onSelect: () => toggleSelect(todo.name)
    })
  }
  items.push(
    { label: '编辑', icon: 'edit', disabled, onSelect: () => openEdit(todo) },
    {
      label: todo.completed ? '取消完成' : '标记完成',
      icon: todo.completed ? 'restore' : 'check',
      disabled,
      onSelect: () => void toggle(todo)
    },
    {
      label: todo.dismissed ? '恢复到待办' : '标记不用处理',
      icon: todo.dismissed ? 'restore' : 'dismiss',
      disabled,
      onSelect: () => void setDismissed(todo, !todo.dismissed)
    },
    {
      label: todo.pinned ? '取消今日聚焦' : '加入今日聚焦',
      icon: 'pin',
      disabled,
      onSelect: () => void togglePin(todo)
    },
    ...(isRecurring(todo)
      ? [{
          label: '停止重复',
          icon: 'refresh' as const,
          disabled,
          onSelect: () => void stopRecurrence(todo)
        }]
      : []),
    { divider: true, label: '' },
    {
      label: '新建关联文档',
      icon: 'plus',
      disabled: noteBusy.value !== null,
      onSelect: () => createNoteHere({ todo: todo.name })
    },
    {
      label: '查看关联图',
      icon: 'diagram',
      onSelect: () => emit('openDiagrams', { todo: todo.name })
    },
    {
      label: '查看关联文档',
      icon: 'note',
      disabled: noteBusy.value !== null,
      onSelect: () => void openRelatedNotes(`t:${todo.name}`, { todo: todo.name })
    },
    { divider: true, label: '' },
    { label: '仅复制标题', icon: 'title', onSelect: () => copyTodo(todo, true) },
    { label: '复制完整信息', icon: 'copy', onSelect: () => copyTodo(todo, false) },
    { divider: true, label: '' },
    { label: '移动到项目/标签…', icon: 'move', disabled, onSelect: () => startMoveTodo(todo) },
    { label: '删除', icon: 'trash', danger: true, disabled, onSelect: () => askDelete(todo) }
  )
  openContextMenu(event, items)
}

function openSelectedTodoMenu(event: MouseEvent): void {
  const targets = selectedTodos.value
  const disabled = bulkBusy.value || !targets.length
  const priority = targets.length && targets.every((todo) => todo.priority === targets[0].priority)
    ? targets[0].priority
    : null
  openContextMenu(event, [
    { label: '标记完成', icon: 'check', disabled, onSelect: bulkComplete },
    { label: '标记不用处理', icon: 'dismiss', disabled, onSelect: bulkDismiss },
    { divider: true, label: '' },
    {
      label: '高优先级',
      icon: 'priority-high',
      checked: priority === 'HIGH',
      disabled,
      onSelect: () => bulkSetPriority('HIGH')
    },
    {
      label: '中优先级',
      icon: 'priority-medium',
      checked: priority === 'MEDIUM',
      disabled,
      onSelect: () => bulkSetPriority('MEDIUM')
    },
    {
      label: '低优先级',
      icon: 'priority-low',
      checked: priority === 'LOW',
      disabled,
      onSelect: () => bulkSetPriority('LOW')
    },
    { divider: true, label: '' },
    { label: '移动到项目/标签…', icon: 'move', disabled, onSelect: () => { moveSingle.value = false; moveOpen.value = true } },
    {
      label: '删除所选',
      icon: 'trash',
      danger: true,
      disabled,
      onSelect: () => {
        bulkDeleteOpen.value = true
      }
    },
    { divider: true, label: '' },
    { label: '复制完整信息', icon: 'copy', disabled, onSelect: () => void copySelected(false) },
    { label: '仅复制标题', icon: 'title', disabled, onSelect: () => void copySelected(true) },
    { divider: true, label: '' },
    { label: '清除选择', icon: 'close', onSelect: clearSelected }
  ])
}

function openProjectGroupMenu(event: MouseEvent, group: ProjectGroup): void {
  const items: ContextMenuItem[] = [
    {
      label: '新建待办',
      icon: 'plus',
      onSelect: () => openCreate('', { project: group.key, module: '' })
    },
    {
      label: '全部完成',
      icon: 'check',
      disabled: !groupOpenTodos(group).length || bulkBusy.value,
      onSelect: () => completeGroup(group)
    },
    { divider: true, label: '' },
    {
      label: '查看关联文档',
      icon: 'note',
      disabled: noteBusy.value !== null,
      onSelect: () => void openRelatedNotes(`p:${group.key}`, { project: group.key })
    },
    {
      label: '新建文档',
      icon: 'plus',
      onSelect: () => createNoteHere({ project: group.key })
    },
    {
      label: isGroupCollapsed(group) ? '展开项目' : '收起项目',
      icon: isGroupCollapsed(group) ? 'expand' : 'collapse',
      onSelect: () => toggleGroupCollapse(group)
    }
  ]
  if (group.key) {
    items.push({
      label: '添加标签',
      icon: 'plus',
      onSelect: () => startAddModule(group.key)
    })
  }
  items.push(
    { divider: true, label: '' },
    {
      label: activeProject.value === group.key ? '清除项目筛选' : '按此项目筛选',
      icon: 'filter',
      onSelect: () => toggleProject(group.key)
    },
    {
      label: '复制项目名',
      icon: 'copy',
      onSelect: () => {
        void copyText(group.title).then((ok) => {
          showToast(ok ? '已复制项目名' : '复制失败')
        })
      }
    }
  )
  openContextMenu(event, items)
}

function openModuleMenu(event: MouseEvent, group: ProjectGroup, moduleGroup: ModuleGroup): void {
  const items: ContextMenuItem[] = [
    {
      label: '新建待办',
      icon: 'plus',
      onSelect: () => openCreate('', { project: group.key, module: moduleGroup.key })
    },
    {
      label: '全部完成',
      icon: 'check',
      disabled: !groupOpenTodos(moduleGroup).length || bulkBusy.value,
      onSelect: () => completeGroup(moduleGroup)
    },
    { divider: true, label: '' },
    {
      label: '查看关联文档',
      icon: 'note',
      disabled: noteBusy.value !== null,
      onSelect: () => void openRelatedNotes(
        `m:${group.key}:${moduleGroup.key}`,
        { project: group.key, module: moduleGroup.key })
    },
    {
      label: '新建文档',
      icon: 'plus',
      onSelect: () => createNoteHere({
        project: group.key,
        module: moduleGroup.key
      })
    },
    {
      label: isModuleCollapsed(group.key, moduleGroup.key) ? '展开标签' : '收起标签',
      icon: isModuleCollapsed(group.key, moduleGroup.key) ? 'expand' : 'collapse',
      onSelect: () => toggleCollapseModule(group.key, moduleGroup.key)
    }
  ]
  if (group.key && moduleGroup.key) {
    items.push({
      label: '重命名标签',
      icon: 'rename',
      onSelect: () => startRenameModule(group.key, moduleGroup.key)
    })
  }
  items.push(
    { divider: true, label: '' },
    {
      label: activeProject.value === group.key && activeModule.value === moduleGroup.key
        ? '清除标签筛选'
        : '按此标签筛选',
      icon: 'filter',
      onSelect: () => toggleModule(group.key, moduleGroup.key)
    },
    {
      label: '复制标签名',
      icon: 'copy',
      onSelect: () => {
        void copyText(moduleGroup.label).then((ok) => {
          showToast(ok ? '已复制标签名' : '复制失败')
        })
      }
    }
  )
  openContextMenu(event, items)
}

function openEmptyMenu(event: MouseEvent): void {
  openContextMenu(event, [
    { label: '新建待办', icon: 'plus', onSelect: () => openCreate() },
    { label: '粘贴导入待办', icon: 'paste', onSelect: () => { importOpen.value = true } }
  ])
}

interface TodoBefore {
  completed: boolean
  dismissed: boolean
  pinned: boolean
  priority: Priority
  project: string | null
  module: string | null
}

function captureBefore(targets: Todo[]): Map<string, TodoBefore> {
  return new Map(targets.map((todo) => [todo.name, {
    completed: todo.completed,
    dismissed: todo.dismissed,
    pinned: todo.pinned,
    priority: todo.priority,
    project: todo.project,
    module: todo.module
  }]))
}

async function undoBulk(before: Map<string, TodoBefore>): Promise<void> {
  if (!before.size || bulkBusy.value) return
  bulkBusy.value = true
  let failed = 0
  let restored = 0
  for (const [name, old] of before) {
    const current = items.value.find((todo) => todo.name === name)
    if (!current) {
      failed += 1
      continue
    }
    try {
      const updated = await updateTodo(name, {
        title: current.title,
        detail: current.detail,
        priority: old.priority,
        project: old.project,
        module: old.module,
        reporter: current.reporter,
        dueDate: current.dueDate,
        completed: old.completed,
        dismissed: old.dismissed,
        pinned: old.pinned
      })
      const index = items.value.findIndex((todo) => todo.name === name)
      if (index >= 0) items.value[index] = updated
      restored += 1
    } catch (err) {
      failed += 1
      if (err instanceof ApiError && err.status === 401) {
        emit('unauthorized')
        break
      }
    }
  }
  bulkBusy.value = false
  selected.value = new Set()
  persistCache()
  showToast(failed ? `已撤销 ${restored} 条，${failed} 条失败` : `已撤销 ${restored} 条`)
}

async function runBulk(targets: Todo[], optimistic: (todo: Todo) => Todo,
  send: (todo: Todo) => Promise<Todo>, options: { message?: string; undo?: Map<string, TodoBefore> } = {}): Promise<void> {
  if (!targets.length || bulkBusy.value) return
  bulkBusy.value = true
  const snapshot = new Map(items.value.map((todo) => [todo.name, todo]))
  const names = new Set(targets.map((todo) => todo.name))
  items.value = items.value.map((todo) => names.has(todo.name) ? optimistic(todo) : todo)
  let failed = 0
  for (const todo of targets) {
    try {
      const updated = await send(todo)
      const index = items.value.findIndex((item) => item.name === updated.name)
      if (index >= 0) items.value[index] = updated
    } catch (err) {
      failed += 1
      const index = items.value.findIndex((item) => item.name === todo.name)
      const before = snapshot.get(todo.name)
      if (index >= 0 && before) items.value[index] = before
      if (err instanceof ApiError && err.status === 401) {
        emit('unauthorized')
        break
      }
    }
  }
  bulkBusy.value = false
  selected.value = new Set()
  persistCache()
  const undo = options.undo
  if (!failed && undo) {
    showUndoToast(options.message ?? `已处理 ${targets.length} 条`, () => void undoBulk(undo))
  } else {
    showToast(failed
      ? `已处理 ${targets.length - failed} 条，${failed} 条失败`
      : (options.message ?? `已处理 ${targets.length} 条`))
  }
}

function completeNow(targets: Todo[]): void {
  if (!targets.length) return
  const before = captureBefore(targets)
  const now = new Date().toISOString()
  void runBulk(targets,
    (todo) => ({ ...todo, completed: true, completedAt: now, dismissed: false, dismissedAt: null }),
    (todo) => updateTodo(todo.name, {
      title: todo.title,
      detail: todo.detail,
      priority: todo.priority,
      project: todo.project,
      module: todo.module,
      reporter: todo.reporter,
      dueDate: todo.dueDate,
      completed: true,
      pinned: todo.pinned
    }),
    { message: `已完成 ${targets.length} 条`, undo: before })
}

async function stopRecurrence(todo: Todo): Promise<void> {
  if (busy.value) return
  busy.value = todo.name
  const snapshotItems = items.value.slice()
  try {
    const updated = await updateTodo(todo.name, {
      title: todo.title,
      detail: todo.detail,
      priority: todo.priority,
      project: todo.project,
      module: todo.module,
      reporter: todo.reporter,
      dueDate: todo.dueDate,
      completed: todo.completed,
      dismissed: todo.dismissed,
      pinned: todo.pinned,
      recurrence: 'NONE'
    })
    const index = items.value.findIndex((item) => item.name === todo.name)
    if (index >= 0) items.value[index] = updated
    showToast('已停止重复')
  } catch (err) {
    items.value = snapshotItems
    handleError(err)
  } finally {
    busy.value = null
    persistCache()
  }
}

async function togglePin(todo: Todo): Promise<void> {
  if (busy.value) return
  busy.value = todo.name
  const before = captureBefore([todo])
  const nextPinned = !todo.pinned
  const snapshotItems = items.value.slice()
  const index = items.value.findIndex((item) => item.name === todo.name)
  if (index >= 0) items.value[index] = { ...todo, pinned: nextPinned }
  try {
    const updated = await updateTodo(todo.name, {
      title: todo.title,
      detail: todo.detail,
      priority: todo.priority,
      project: todo.project,
      module: todo.module,
      reporter: todo.reporter,
      dueDate: todo.dueDate,
      completed: todo.completed,
      dismissed: todo.dismissed,
      pinned: nextPinned
    })
    const updatedIndex = items.value.findIndex((item) => item.name === todo.name)
    if (updatedIndex >= 0) items.value[updatedIndex] = updated
    showUndoToast(nextPinned ? '已加入今日聚焦' : '已取消聚焦', () => void undoBulk(before))
  } catch (err) {
    items.value = snapshotItems
    handleError(err)
  } finally {
    busy.value = null
    persistCache()
  }
}

function bulkSetPriority(value: Priority): void {
  const targets = selectedTodos.value.filter((todo) => todo.priority !== value)
  if (!targets.length) {
    showToast(`所选待办已是${priorityLabel(value)}优先级`)
    return
  }
  const before = captureBefore(targets)
  void runBulk(targets,
    (todo) => ({ ...todo, priority: value }),
    (todo) => updateTodo(todo.name, {
      title: todo.title,
      detail: todo.detail,
      priority: value,
      project: todo.project,
      module: todo.module,
      reporter: todo.reporter,
      dueDate: todo.dueDate,
      completed: todo.completed,
      dismissed: todo.dismissed,
      pinned: todo.pinned
    }),
    { message: `已设置 ${targets.length} 条为${priorityLabel(value)}优先级`, undo: before })
}


function exportTodosCsv(list: Todo[], label: string): void {
  if (!list.length) {
    showToast('没有可导出的待办')
    return
  }
  const statusText = (todo: Todo): string =>
    todo.completed ? '已完成' : todo.dismissed ? '不用处理' : '未完成'
  const csv = buildTodosCsv(list, projects.value, statusText)
  const url = URL.createObjectURL(new Blob([csv], { type: 'text/csv;charset=utf-8' }))
  const anchor = document.createElement('a')
  const now = new Date()
  const pad = (value: number): string => String(value).padStart(2, '0')
  anchor.href = url
  anchor.download = `${label}-${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-${pad(now.getHours())}${pad(now.getMinutes())}.csv`
  anchor.click()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  showToast(`已导出 ${list.length} 条`)
}
function exportCurrentViewCsv(): void {
  exportTodosCsv(viewMode.value === 'flat' ? visibleItems.value : orderedVisible.value, '待办')
}


function completeGroup(group: ProjectGroup | ModuleGroup): void {
  const targets = groupOpenTodos(group)
  if (!targets.length) {
    showToast('没有未完成的待办')
    return
  }
  completeNow(targets)
}

function bulkComplete(): void {
  const targets = selectedTodos.value.filter((todo) => !todo.completed)
  if (!targets.length) {
    showToast('所选待办都已完成')
    return
  }
  completeNow(targets)
}

function bulkDismiss(): void {
  const targets = selectedTodos.value.filter((todo) => !todo.dismissed)
  if (!targets.length) {
    showToast('所选待办都已不用处理')
    return
  }
  const before = captureBefore(targets)
  const now = new Date().toISOString()
  void runBulk(targets,
    (todo) => ({ ...todo, dismissed: true, dismissedAt: now, completed: false, completedAt: null }),
    (todo) => updateTodo(todo.name, {
      title: todo.title,
      detail: todo.detail,
      priority: todo.priority,
      project: todo.project,
      module: todo.module,
      reporter: todo.reporter,
      dueDate: todo.dueDate,
      completed: false,
      dismissed: true,
      pinned: todo.pinned
    }),
    { message: `已标记 ${targets.length} 条不用处理`, undo: before })
}

async function applyBulkMove(): Promise<void> {
  const targets = selectedTodos.value
  if (!targets.length || bulkBusy.value) return
  const projectKey = moveProject.value || null
  const moduleKey = projectKey ? (moveModule.value || null) : null
  const single = moveSingle.value
  moveSingle.value = false
  moveOpen.value = false
  try {
    await ensureProjectModule(projectKey, moduleKey)
  } catch (err) {
    handleError(err)
    return
  }
  if (single) selecting.value = false
  const before = captureBefore(targets)
  void runBulk(targets,
    (todo) => ({ ...todo, project: projectKey, module: moduleKey }),
    (todo) => updateTodo(todo.name, {
      title: todo.title,
      detail: todo.detail,
      priority: todo.priority,
      project: projectKey,
      module: moduleKey,
      reporter: todo.reporter,
      dueDate: todo.dueDate,
      completed: todo.completed,
      pinned: todo.pinned
    }),
    { message: `已移动 ${targets.length} 条`, undo: before })
}

async function removeBulkConfirmed(): Promise<void> {
  const targets = selectedTodos.value
  bulkDeleteOpen.value = false
  if (!targets.length || bulkBusy.value) return
  bulkBusy.value = true
  const snapshot = items.value.slice()
  const snapshotTotal = total.value
  const names = new Set(targets.map((todo) => todo.name))
  items.value = items.value.filter((todo) => !names.has(todo.name))
  total.value = Math.max(0, total.value - targets.length)
  const deleted = new Set<string>()
  let failed = 0
  for (const todo of targets) {
    try {
      await deleteTodo(todo.name)
      deleted.add(todo.name)
    } catch (err) {
      failed += 1
      if (err instanceof ApiError && err.status === 401) {
        emit('unauthorized')
        break
      }
    }
  }
  if (failed) {
    items.value = snapshot.filter((todo) => !deleted.has(todo.name))
    total.value = snapshotTotal - deleted.size
  }
  bulkBusy.value = false
  selected.value = new Set()
  persistCache()
  showToast(failed
    ? `已删除 ${deleted.size} 条，${failed} 条失败`
    : `已删除 ${targets.length} 条`)
}

function startRenameModule(projectKey: string, from: string): void {
  if (!projectKey) return
  renaming.value = { project: projectKey, from, text: from }
  renameError.value = ''
}

function cancelRenameModule(): void {
  if (savingRename.value) return
  renaming.value = null
  renameError.value = ''
}

async function saveRenameModule(): Promise<void> {
  const current = renaming.value
  if (!current) return
  const to = current.text.trim()
  if (!to) {
    renameError.value = '标签名称不能为空'
    return
  }
  if (to.length > 32) {
    renameError.value = '单个标签不能超过 32 个字符'
    return
  }
  if (to === current.from) {
    cancelRenameModule()
    return
  }
  const project = projects.value.find((item) => item.name === current.project)
  if (project && project.modules.includes(to)) {
    renameError.value = '已存在同名标签'
    return
  }
  savingRename.value = true
  renameError.value = ''
  try {
    const updated = await renameModule(current.project, current.from, to)
    const index = projects.value.findIndex((item) => item.name === updated.name)
    if (index >= 0) projects.value[index] = updated
    items.value = items.value.map((todo) =>
      todo.project === current.project && todo.module === current.from
        ? { ...todo, module: to } : todo)
    if (activeProject.value === current.project && activeModule.value === current.from) {
      activeModule.value = to
    }
    renaming.value = null
    showToast('已重命名标签')
    void load({ silent: true })
  } catch (err) {
    renameError.value = inlineError(err)
  } finally {
    savingRename.value = false
  }
}

async function toggle(todo: Todo): Promise<void> {
  if (busy.value) return
  busy.value = todo.name
  const before = captureBefore([todo])
  const payload: TodoPayload = {
    title: todo.title,
    detail: todo.detail,
    priority: todo.priority,
    project: todo.project,
    module: todo.module,
    reporter: todo.reporter,
    dueDate: todo.dueDate,
    completed: !todo.completed,
    pinned: todo.pinned
  }
  const nextCompleted = !todo.completed
  const nextTodo: Todo = {
    ...todo,
    completed: nextCompleted,
    completedAt: nextCompleted ? new Date().toISOString() : null,
    dismissed: nextCompleted ? false : todo.dismissed,
    dismissedAt: nextCompleted ? null : todo.dismissedAt
  }
  const snapshotItems = items.value.slice()
  const index = items.value.findIndex((item) => item.name === todo.name)
  if (index >= 0) items.value[index] = nextTodo
  try {
    const updated = await updateTodo(todo.name, payload)
    const updatedIndex = items.value.findIndex((item) => item.name === todo.name)
    if (updatedIndex >= 0) items.value[updatedIndex] = updated
    showUndoToast(nextCompleted ? '已完成' : '已恢复为待办', () => void undoBulk(before))
  } catch (err) {
    items.value = snapshotItems
    handleError(err)
  } finally {
    busy.value = null
    persistCache()
  }
}

async function setDismissed(todo: Todo, dismissed: boolean): Promise<void> {
  if (busy.value) return
  busy.value = todo.name
  const before = captureBefore([todo])
  const payload: TodoPayload = {
    title: todo.title,
    detail: todo.detail,
    priority: todo.priority,
    project: todo.project,
    module: todo.module,
    reporter: todo.reporter,
    dueDate: todo.dueDate,
    completed: dismissed ? false : todo.completed,
    dismissed,
    pinned: todo.pinned
  }
  const nextTodo: Todo = {
    ...todo,
    dismissed,
    dismissedAt: dismissed ? new Date().toISOString() : null,
    completed: dismissed ? false : todo.completed,
    completedAt: dismissed ? null : todo.completedAt
  }
  const snapshotItems = items.value.slice()
  const index = items.value.findIndex((item) => item.name === todo.name)
  if (index >= 0) items.value[index] = nextTodo
  try {
    const updated = await updateTodo(todo.name, payload)
    const updatedIndex = items.value.findIndex((item) => item.name === todo.name)
    if (updatedIndex >= 0) items.value[updatedIndex] = updated
    showUndoToast(dismissed ? '已标记为不用处理' : '已恢复到待办', () => void undoBulk(before))
  } catch (err) {
    items.value = snapshotItems
    handleError(err)
  } finally {
    busy.value = null
    persistCache()
  }
}

function askDelete(todo: Todo): void {
  pendingDelete.value = todo
}async function removeConfirmed(): Promise<void> {
  const todo = pendingDelete.value
  if (!todo) return
  const snapshotItems = items.value.slice()
  const snapshotTotal = total.value
  pendingDelete.value = null
  items.value = items.value.filter((item) => item.name !== todo.name)
  total.value = Math.max(0, total.value - 1)
  try {
    await deleteTodo(todo.name)
    showToast('已删除')
  } catch (err) {
    items.value = snapshotItems
    total.value = snapshotTotal
    handleError(err)
  }
  persistCache()
}

// 浏览器会把「按下 → 移动 → 松开」也派发成 click，拖选文字或滑动时
// 会误触发行/分组头的打开与筛选；移动超过阈值后吞掉这次 click。
function onViewPointerDown(event: PointerEvent): void {
  if (event.button !== 0 || !viewRoot.value?.contains(event.target as Node)) return
  pressStart = { x: event.clientX, y: event.clientY }
  dragSincePress = false
  dragSource = null
  if (event.pointerType === 'touch') return
  if (viewMode.value !== 'grouped' || selecting.value || bulkBusy.value) return
  const target = event.target as HTMLElement | null
  if (!target?.closest('.ws-todo-body') || target.closest('button, a, input, label')) return
  const name = target.closest<HTMLElement>('.ws-todo')?.dataset.todoName
  dragSource = items.value.find((todo) => todo.name === name) ?? null
}

function updateDragOver(x: number, y: number): void {
  dragPoint.value = { x, y }
  const target = document.elementFromPoint(x, y)?.closest<HTMLElement>('[data-drop-project]')
  dragOver.value = target
    ? {
        project: target.dataset.dropProject ?? '',
        module: target.hasAttribute('data-drop-module')
          ? (target.dataset.dropModule ?? '')
          : null
      }
    : null
}

function onViewPointerMove(event: PointerEvent): void {
  if (!pressStart) return
  if (!dragSincePress) {
    if (Math.hypot(event.clientX - pressStart.x, event.clientY - pressStart.y) <= 5) return
    dragSincePress = true
    if (dragSource) {
      dragTodo.value = dragSource
      document.body.classList.add('ws-todo-dragging')
      const row = viewRoot.value?.querySelector<HTMLElement>(
        `.ws-todo[data-todo-name="${CSS.escape(dragSource.name)}"]`)
      row?.classList.add('ws-todo-drag-source')
    }
  }
  if (dragTodo.value) updateDragOver(event.clientX, event.clientY)
}

function finishTodoDrag(): void {
  dragTodo.value = null
  dragPoint.value = null
  dragOver.value = null
  document.body.classList.remove('ws-todo-dragging')
  viewRoot.value?.querySelectorAll('.ws-todo-drag-source')
    .forEach((row) => row.classList.remove('ws-todo-drag-source'))
}

function onViewPointerUp(event: PointerEvent): void {
  pressStart = null
  dragSource = null
  if (!dragTodo.value) return
  const todo = dragTodo.value
  updateDragOver(event.clientX, event.clientY)
  const target = dragOver.value
  finishTodoDrag()
  if (target) void moveTodoTo(todo, target)
}

function onViewPointerCancel(): void {
  pressStart = null
  dragSource = null
  finishTodoDrag()
}

async function moveTodoTo(todo: Todo, target: TodoDropTarget): Promise<void> {
  const project = target.project || null
  const module = project ? (target.module || null) : null
  if ((todo.project ?? '') === (project ?? '') && (todo.module ?? '') === (module ?? '')) return
  const before = captureBefore([todo])
  const projectTitle = projects.value.find((item) => item.name === project)?.title ?? project
  const label = project
    ? `${projectTitle}${module ? ` · ${module}` : ''}`
    : '未分类'
  try {
    await ensureProjectModule(project, module)
    const updated = await updateTodo(todo.name, {
      title: todo.title,
      detail: todo.detail,
      priority: todo.priority,
      project,
      module,
      reporter: todo.reporter,
      dueDate: todo.dueDate,
      completed: todo.completed,
      dismissed: todo.dismissed,
      pinned: todo.pinned
    })
    const index = items.value.findIndex((item) => item.name === updated.name)
    if (index >= 0) items.value[index] = updated
    persistCache()
    showUndoToast(`已移动到 ${label}`, () => void undoBulk(before))
  } catch (err) {
    handleError(err)
  }
}

function onViewClickCapture(event: MouseEvent): void {
  if (!dragSincePress) return
  dragSincePress = false
  event.preventDefault()
  event.stopPropagation()
}

onMounted(() => {  void load({ silent: Boolean(cachedTodos) })
  document.addEventListener('pointerdown', handleMenuPointerDown)
  document.addEventListener('keydown', handleMenuKeydown)
  window.addEventListener('pointerdown', onViewPointerDown, true)
  window.addEventListener('pointermove', onViewPointerMove, true)
  window.addEventListener('pointerup', onViewPointerUp, true)
  window.addEventListener('pointercancel', onViewPointerCancel, true)
})

watch(() => props.active, (active) => {
  if (active) void load({ silent: items.value.length > 0 })
})

onUnmounted(() => {
  if (toastTimer) window.clearTimeout(toastTimer)
  pendingUndo.value = null
  finishTodoDrag()
  document.removeEventListener('pointerdown', handleMenuPointerDown)
  document.removeEventListener('keydown', handleMenuKeydown)
  window.removeEventListener('pointerdown', onViewPointerDown, true)
  window.removeEventListener('pointermove', onViewPointerMove, true)
  window.removeEventListener('pointerup', onViewPointerUp, true)
  window.removeEventListener('pointercancel', onViewPointerCancel, true)
})
</script>

<template>
  <div ref="viewRoot" class="ws-view" @click.capture="onViewClickCapture">
    <template v-if="!toolsCollapsed">
    <div class="ws-toolbar relative mb-2 flex flex-wrap items-center gap-1">
      <div class="relative min-w-[140px] flex-1 sm:max-w-[420px]">
        <svg
          class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-black/30 dark:text-white/30"
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden="true"
        >
          <circle cx="7" cy="7" r="4.5" stroke="currentColor" stroke-width="1.5" />
          <path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
        </svg>
        <Input
          v-model="keyword"
          class="ws-search pl-10 pr-11"
          type="search"
          placeholder="搜索标题、详情、姓名、项目…"
          aria-label="搜索待办"
        />
        <div ref="viewMenuRef" class="absolute right-1 top-1/2 z-40 -translate-y-1/2">
          <Button
            variant="ghost"
            size="icon"
            class="ws-view-toggle relative text-[#52525b] dark:text-[#a1a1a1]"
            :class="activeView ? 'text-[#18181b] dark:text-[#ededed]' : ''"
            :aria-expanded="viewsOpen"
            aria-haspopup="menu"
            :aria-label="activeView ? `筛选视图：${activeView.name}` : '筛选视图'"
            :title="activeView ? `当前视图：${activeView.name}` : '筛选视图'"
            @click="viewsOpen = !viewsOpen"
          >
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M4 2.5h8a1 1 0 011 1v10l-5-3-5 3v-10a1 1 0 011-1z"
                stroke="currentColor"
                stroke-width="1.3"
                stroke-linejoin="round"
              />
            </svg>
            <span
              v-if="activeView"
              class="absolute right-1.5 top-1.5 h-1.5 w-1.5 rounded-full bg-[#18181b] dark:bg-[#ededed]"
              aria-hidden="true"
            ></span>
          </Button>
          <div
            v-if="viewsOpen"
            class="ws-view-menu absolute right-0 top-full z-40 mt-1 w-[240px] overflow-hidden rounded-xl border border-black/[0.08] bg-white p-1 shadow-[0_8px_24px_rgba(0,0,0,0.10)] dark:border-white/[0.12] dark:bg-[#1f1f1f]"
            role="menu"
            aria-label="筛选视图"
          >
            <p
              v-if="!savedViews.length"
              class="px-3 py-2 text-[12px] text-[#52525b] dark:text-[#a1a1a1]"
            >还没有保存的视图</p>
            <div
              v-for="view in savedViews"
              :key="view.id"
              class="ws-view-item group/view flex items-center rounded-lg transition-colors duration-150 hover:bg-black/[0.04] dark:hover:bg-white/[0.06]"
            >
              <button
                type="button"
                role="menuitem"
                class="flex min-h-10 min-w-0 flex-1 items-center gap-2 px-3 text-left text-[13px] text-[#18181b] dark:text-[#ededed]"
                @click="applyView(view)"
              >
                <span class="min-w-0 flex-1 truncate">{{ view.name }}</span>
                <svg
                  v-if="activeView?.id === view.id"
                  class="h-3.5 w-3.5 shrink-0 text-[#18181b] dark:text-[#ededed]"
                  viewBox="0 0 16 16"
                  fill="none"
                  aria-hidden="true"
                >
                  <path
                    d="M3.5 8.5l3 3 6-7"
                    stroke="currentColor"
                    stroke-width="1.5"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>
              <button
                type="button"
                role="menuitem"
                class="flex h-10 w-9 shrink-0 items-center justify-center text-[#a1a1aa] transition-colors duration-150 hover:text-[#dc2626]"
                :aria-label="`删除视图 ${view.name}`"
                title="删除视图"
                @click="deleteView(view)"
              >
                <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                  <path
                    d="M2.5 4.5h11M6.5 4.5V3h3v1.5M4 4.5l.6 8.5h6.8l.6-8.5"
                    stroke="currentColor"
                    stroke-width="1.4"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>
            </div>
            <div class="my-1 h-px bg-black/[0.06] dark:bg-white/[0.08]"></div>
            <form v-if="savingView" class="px-2 pb-1 pt-1.5" @submit.prevent="saveView">
              <Input
                v-model="newViewName"
                maxlength="20"
                autofocus
                placeholder="视图名称，如：培训待验证"
                aria-label="视图名称"
                @keydown.esc="cancelSaveView"
              />
              <p
                v-if="viewError"
                class="ws-form-error mt-1 text-[12px] text-[#dc2626]"
                role="alert"
              >{{ viewError }}</p>
              <div class="mt-2 flex justify-end gap-1.5">
                <Button type="button" variant="ghost" size="sm" @click="cancelSaveView">取消</Button>
                <Button type="submit" variant="primary" size="sm">保存</Button>
              </div>
            </form>
            <button
              v-else
              type="button"
              role="menuitem"
              class="flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left text-[13px] text-[#52525b] transition-colors duration-150 hover:bg-black/[0.04] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
              @click="startSaveView"
            >
              <svg class="h-3.5 w-3.5 shrink-0" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M8 3v10M3 8h10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
              </svg>
              保存当前筛选…
            </button>
          </div>
        </div>
      </div>
      <div
        ref="sortMenuRef"
        class="ws-sort-control relative inline-flex h-11 items-stretch rounded-full border border-black/[0.08] bg-white/80 transition-[border-color,background-color] duration-200 ease-[var(--ws-ease)] hover:border-black/[0.14] dark:border-white/10 dark:bg-white/[0.06] dark:hover:border-white/20"
      >
        <button
          type="button"
          class="flex items-center gap-1 whitespace-nowrap text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20 dark:text-[#ededed] dark:hover:bg-white/[0.06]"
          :class="sortField === 'attention' ? 'rounded-full px-3.5' : 'rounded-l-full pl-3.5 pr-1.5'"
          :aria-expanded="sortOpen"
          aria-haspopup="menu"
          :aria-label="`排序字段：${sortFieldLabel}`"
          :title="`排序字段：${sortFieldLabel}`"
          @click="sortOpen = !sortOpen"
        >
          {{ sortFieldLabel }}
          <svg class="h-4 w-4 text-black/30 dark:text-white/30" viewBox="0 0 20 20" fill="none" aria-hidden="true">
            <path
              d="M6 8l4 4 4-4"
              stroke="currentColor"
              stroke-width="1.5"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>
        <span
          v-if="sortField !== 'attention'"
          class="my-2.5 w-px shrink-0 bg-black/[0.08] dark:bg-white/10"
          aria-hidden="true"
        ></span>
        <button
          v-if="sortField !== 'attention'"
          type="button"
          class="ws-sort-dir flex w-11 items-center justify-center rounded-r-full text-[#52525b] transition-colors duration-150 hover:bg-black/[0.04] hover:text-[#18181b] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20 dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
          :aria-label="`排序方向：${sortDirectionLabel}（点击切换）`"
          :title="`排序方向：${sortDirectionLabel}（点击切换）`"
          @click="toggleSortDir"
        >
          <svg v-if="sortDir === 'desc'" class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path
              d="M8 3v10M4.5 9.5L8 13l3.5-3.5"
              stroke="currentColor"
              stroke-width="1.6"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
          <svg v-else class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path
              d="M8 13V3M4.5 6.5L8 3l3.5 3.5"
              stroke="currentColor"
              stroke-width="1.6"
              stroke-linecap="round"
              stroke-linejoin="round"
            />
          </svg>
        </button>
        <div
          v-if="sortOpen"
          class="ws-sort-menu absolute left-0 top-full z-40 mt-1 w-[148px] overflow-hidden rounded-xl border border-black/[0.08] bg-white p-1 shadow-[0_8px_24px_rgba(0,0,0,0.10)] dark:border-white/[0.12] dark:bg-[#1f1f1f]"
          role="menu"
          aria-label="排序字段"
        >
          <button
            v-for="option in SORT_OPTIONS"
            :key="option.value"
            type="button"
            role="menuitemradio"
            :aria-checked="sortField === option.value"
            class="flex min-h-9 w-full items-center gap-2 rounded-lg px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
            @click="chooseSortField(option.value)"
          >
            <span class="flex-1">{{ option.label }}</span>
            <svg
              v-if="sortField === option.value"
              class="h-3.5 w-3.5 shrink-0 text-[#18181b] dark:text-[#ededed]"
              viewBox="0 0 16 16"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M3.5 8.5l3 3 6-7"
                stroke="currentColor"
                stroke-width="1.5"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>
        </div>
      </div>
      <div ref="timeMenuRef" class="relative">
        <button
          type="button"
          class="ws-time-toggle inline-flex h-11 shrink-0 items-center gap-1.5 rounded-full border px-3.5 text-[13px] transition-[border-color,box-shadow,background-color,color] duration-200 ease-[var(--ws-ease)] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20"
          :class="timeOpen || hasTimeFilters
            ? 'border-[#18181b]/45 bg-black/[0.05] text-[#18181b] dark:border-[#ededed]/45 dark:bg-white/[0.08] dark:text-[#ededed]'
            : 'border-black/[0.08] bg-white/80 text-[#18181b] hover:border-black/[0.14] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:hover:border-white/20'"
          :aria-expanded="timeOpen"
          aria-controls="ws-time-filter"
          :aria-label="timeOpen ? '收起时间筛选' : '展开时间筛选'"
          :title="timeFilterTitle"
          @click="timeOpen = !timeOpen"
        >
          <svg class="h-4 w-4 opacity-60" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <rect x="2.5" y="3.5" width="11" height="10" rx="2" stroke="currentColor" stroke-width="1.3" />
            <path d="M2.5 6.5h11M5.5 2.5v2M10.5 2.5v2" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
          </svg>
          时间
          <span
            v-if="hasTimeFilters"
            class="h-1.5 w-1.5 rounded-full bg-current"
            aria-hidden="true"
          ></span>
        </button>
      </div>
      <div ref="filterMenuRef">
        <button
          type="button"
          class="ws-filter-toggle inline-flex h-9 shrink-0 items-center gap-1.5 rounded-full border px-3.5 text-[13px] transition-[border-color,box-shadow,background-color,color] duration-200 ease-[var(--ws-ease)] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20"
          :class="filterOpen || activeFilterCount
            ? 'border-[#18181b]/45 bg-black/[0.05] text-[#18181b] dark:border-[#ededed]/45 dark:bg-white/[0.08] dark:text-[#ededed]'
            : 'border-black/[0.08] bg-white/80 text-[#18181b] hover:border-black/[0.14] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:hover:border-white/20'"
          :aria-expanded="filterOpen"
          aria-controls="ws-filter-panel"
          title="按项目、标签、项目状态、状态、优先级与来源筛选"
          @click="filterOpen = !filterOpen"
        >
          <svg class="h-4 w-4 opacity-60" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M2.5 3.5h11L9.5 8.3v3.4l-3-1.4V8.3L2.5 3.5z" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round" />
          </svg>
          筛选
          <span
            v-if="activeFilterCount"
            class="inline-flex h-4 min-w-4 items-center justify-center rounded-full bg-[#18181b] px-1 text-[10px] font-semibold tabular-nums text-white dark:bg-[#ededed] dark:text-[#0a0a0a]"
          >{{ activeFilterCount }}</span>
        </button>
        <div
          v-if="filterOpen"
          id="ws-filter-panel"
          class="ws-filter-panel absolute left-0 right-0 top-full z-40 mt-2 rounded-xl border border-black/[0.08] bg-white p-4 shadow-[0_8px_24px_rgba(0,0,0,0.10)] dark:border-white/[0.12] dark:bg-[#1f1f1f]"
        >
          <div class="grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-3">
            <label class="flex flex-col gap-1">
              <span class="text-[11px] font-medium text-[#52525b] dark:text-[#a1a1a1]">项目</span>
              <SearchSelect
                v-model="filterProjectModel"
                :options="filterProjectOptions"
                :active="activeProject !== null"
                aria-label="按项目筛选"
                class="w-full"
              />
            </label>
            <label class="flex flex-col gap-1">
              <span class="text-[11px] font-medium text-[#52525b] dark:text-[#a1a1a1]">标签</span>
              <SearchSelect
                v-model="filterModuleModel"
                :options="filterModuleOptions"
                :active="activeModule !== null"
                aria-label="按标签筛选"
                class="w-full"
              />
            </label>
            <label class="flex flex-col gap-1">
              <span class="text-[11px] font-medium text-[#52525b] dark:text-[#a1a1a1]">项目状态</span>
              <SearchSelect
                v-model="projectStatus"
                :options="projectStatusOptions"
                :active="projectStatus !== ''"
                aria-label="按项目状态筛选"
                class="w-full"
              />
            </label>
            <label class="flex flex-col gap-1">
              <span class="text-[11px] font-medium text-[#52525b] dark:text-[#a1a1a1]">状态</span>
              <SearchSelect
                v-model="statusModel"
                :options="STATUS_OPTIONS"
                :active="status !== 'OPEN'"
                aria-label="按完成状态筛选"
                class="w-full"
              />
            </label>
            <label class="flex flex-col gap-1">
              <span class="text-[11px] font-medium text-[#52525b] dark:text-[#a1a1a1]">优先级</span>
              <SearchSelect
                v-model="priorityModel"
                :options="PRIORITY_OPTIONS"
                :active="priority !== ''"
                aria-label="按优先级筛选"
                class="w-full"
              />
            </label>
            <label class="flex flex-col gap-1">
              <span class="text-[11px] font-medium text-[#52525b] dark:text-[#a1a1a1]">来源</span>
              <SearchSelect
                v-model="sourceModel"
                :options="SOURCE_OPTIONS"
                :active="source !== 'ALL'"
                aria-label="按记录来源筛选"
                class="w-full"
              />
            </label>
          </div>
          <div class="mt-3 flex items-center justify-end gap-1.5">
            <Button variant="ghost" size="sm" @click="clearPanelFilters">清除筛选</Button>
            <Button variant="secondary" size="sm" @click="filterOpen = false">完成</Button>
          </div>
        </div>
      </div>
      <div class="ml-auto flex flex-wrap items-center gap-1">
        <Button
          variant="ghost"
          size="sm"
          class="ws-view-mode-toggle"
          :aria-label="viewMode === 'flat' ? '切换为分组视图' : '切换为列表视图'"
          :title="viewMode === 'flat' ? '切换为分组视图' : '切换为列表视图'"
          @click="toggleViewMode()"
        >
          <svg v-if="viewMode === 'flat'" class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <rect x="2.5" y="3.5" width="11" height="3.8" rx="1" stroke="currentColor" stroke-width="1.3" />
            <rect x="2.5" y="8.7" width="11" height="3.8" rx="1" stroke="currentColor" stroke-width="1.3" />
          </svg>
          <svg v-else class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <circle cx="3.5" cy="4" r="1" fill="currentColor" />
            <circle cx="3.5" cy="8" r="1" fill="currentColor" />
            <circle cx="3.5" cy="12" r="1" fill="currentColor" />
            <path d="M6 4h7.5M6 8h7.5M6 12h7.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
          </svg>
          <span class="hidden sm:inline">{{ viewMode === 'flat' ? '分组视图' : '列表视图' }}</span>
        </Button>
        <Button
          variant="ghost"
          size="sm"
          class="ws-import-toggle"
          aria-label="粘贴导入待办"
          title="粘贴导入待办"
          @click="importOpen = true"
        >
          <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <rect x="3.5" y="3" width="9" height="10.5" rx="1.5" stroke="currentColor" stroke-width="1.3" />
            <path d="M6 3.5v-.7a.8.8 0 01.8-.8h2.4a.8.8 0 01.8.8v.7M6 7h4M6 10h3" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
          </svg>
          <span class="hidden sm:inline">粘贴导入</span>
        </Button>
        <div ref="moreMenuRef" class="relative">
          <Button
            variant="ghost"
            size="sm"
            class="ws-more-toggle"
            :aria-expanded="moreOpen"
            aria-haspopup="menu"
            aria-label="更多操作"
            title="更多操作"
            @click="moreOpen = !moreOpen"
          >
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <circle cx="3.2" cy="8" r="1.2" fill="currentColor" />
              <circle cx="8" cy="8" r="1.2" fill="currentColor" />
              <circle cx="12.8" cy="8" r="1.2" fill="currentColor" />
            </svg>
            更多
          </Button>
          <div
            v-if="moreOpen"
            class="ws-more-menu absolute right-0 top-full z-40 mt-1 w-[220px] overflow-hidden rounded-xl border border-black/[0.08] bg-white p-1 shadow-[0_8px_24px_rgba(0,0,0,0.10)] dark:border-white/[0.12] dark:bg-[#1f1f1f]"
            role="menu"
            aria-label="更多操作"
          >
            <button
              type="button"
              role="menuitem"
              class="ws-refresh-todos flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] disabled:pointer-events-none disabled:opacity-40 dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              :disabled="refreshing"
              @click="moreOpen = false; refreshTodos()"
            >{{ refreshing ? '刷新中…' : '刷新待办' }}</button>
            <button
              type="button"
              role="menuitemcheckbox"
              :aria-checked="showFinished"
              class="ws-finished-toggle flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              @click="moreOpen = false; showFinished = !showFinished"
            >
              <span class="flex-1">{{ showFinished ? '隐藏已归档项目的待办' : '显示已归档项目的待办' }}</span>
              <svg v-if="showFinished" class="h-3.5 w-3.5 shrink-0" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M3.5 8.5l3 3 6-7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
            <button
              type="button"
              role="menuitemcheckbox"
              :aria-checked="selecting"
              class="ws-select-toggle flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              @click="moreOpen = false; toggleSelecting()"
            >
              <span class="flex-1">{{ selecting ? '退出多选' : '多选' }}</span>
              <svg v-if="selecting" class="h-3.5 w-3.5 shrink-0" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M3.5 8.5l3 3 6-7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
            <button
              type="button"
              role="menuitem"
              class="ws-export-csv flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] disabled:pointer-events-none disabled:opacity-40 dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              :disabled="!visibleItems.length"
              @click="moreOpen = false; exportCurrentViewCsv()"
            >导出当前视图 CSV</button>
            <div class="my-1 h-px bg-black/[0.06] dark:bg-white/[0.08]"></div>
            <button
              type="button"
              role="menuitem"
              class="flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              @click="moreOpen = false; toolsCollapsed = true"
            >收起筛选与操作</button>
          </div>
        </div>
        <Button
          variant="ghost"
          size="sm"
          class="ws-collapse-tools"
          aria-label="收起筛选与操作"
          title="收起筛选与操作"
          @click="toolsCollapsed = true"
        >
          <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M4 9.5L8 5.5l4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
          </svg>
          <span class="hidden sm:inline">收起</span>
        </Button>
        <Button variant="primary" class="ws-create-todo" aria-label="新建待办" @click="openCreate()">
          <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M8 3v10M3 8h10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
          </svg>
          <span class="hidden sm:inline">新建待办</span>
        </Button>
      </div>
    </div>

    <div v-if="activeFilterChips.length" class="ws-filter-chips mb-4 flex flex-wrap items-center gap-1.5">
      <button
        v-for="chip in activeFilterChips"
        :key="chip.key"
        type="button"
        class="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-full border px-2.5 text-[12px] transition-colors duration-150 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20"
        :class="chip.warning
          ? 'border-[#d97706]/45 bg-[#d97706]/[0.10] text-[#C77700] hover:bg-[#d97706]/[0.16] dark:border-[#fbbf24]/45 dark:bg-[#fbbf24]/[0.14] dark:text-[#f59e0b] dark:hover:bg-[#fbbf24]/[0.20]'
          : 'border-black/[0.08] bg-black/[0.03] text-[#18181b] hover:bg-black/[0.06] dark:border-white/10 dark:bg-white/[0.05] dark:text-[#ededed] dark:hover:bg-white/[0.09]'"
        :title="chip.label ? `移除「${chip.label}」筛选` : '移除快逾期筛选'"
        @click="chip.remove()"
      >
        <span v-if="chip.label" class="opacity-55">{{ chip.label }}</span>
        <span class="font-medium">{{ chip.value }}</span>
        <svg class="h-3 w-3 opacity-55" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
        </svg>
      </button>
      <button
        type="button"
        class="ml-0.5 text-[12px] font-medium text-[#52525b] transition-colors hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]"
        @click="clearAllFilters"
      >清除全部筛选</button>
    </div>

    <div
      v-if="timeOpen"
      id="ws-time-filter"
      ref="timePanelRef"
      class="ws-date-filter mb-4 rounded-xl border border-black/[0.06] bg-white/[0.55] px-4 py-3 text-[12px] text-[#52525b] dark:border-white/[0.08] dark:bg-white/[0.04] dark:text-[#a1a1a1]"
    >
      <div class="grid grid-cols-[repeat(auto-fit,minmax(260px,1fr))] gap-x-6 gap-y-3">
        <div class="ws-date-field min-w-0" data-date-field="created">
          <div class="mb-1.5 flex h-5 items-center justify-between gap-2 text-[11px]">
            <span class="font-medium">创建时间</span>
            <button
              v-if="hasCreatedFilter"
              type="button"
              class="ws-date-clear rounded-full px-1 text-[#18181b] transition-colors hover:bg-black/[0.05] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#18181b]/20 dark:text-[#ededed] dark:hover:bg-[#ededed]/[0.14]"
              title="清除创建时间筛选"
              @click="createdFrom = ''; createdTo = ''"
            >清除</button>
          </div>
          <div class="flex items-center gap-1.5">
            <DateInput v-model="createdFrom" class="min-w-0 flex-1" aria-label="创建时间起" />
            <span class="shrink-0 text-[10px] opacity-60">至</span>
            <DateInput v-model="createdTo" class="min-w-0 flex-1" aria-label="创建时间止" />
          </div>
        </div>
        <div class="ws-date-field min-w-0" data-date-field="finished">
          <div class="mb-1.5 flex h-5 items-center justify-between gap-2 text-[11px]">
            <span class="font-medium">完成 / 不用处理时间</span>
            <button
              v-if="hasFinishedFilter"
              type="button"
              class="ws-date-clear rounded-full px-1 text-[#18181b] transition-colors hover:bg-black/[0.05] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#18181b]/20 dark:text-[#ededed] dark:hover:bg-[#ededed]/[0.14]"
              title="清除完成 / 不用处理时间筛选"
              @click="clearFinishedFilter"
            >清除</button>
          </div>
          <div class="flex items-center gap-1.5">
            <DateInput v-model="finishedFromModel" class="min-w-0 flex-1" aria-label="完成或不用处理时间起" />
            <span class="shrink-0 text-[10px] opacity-60">至</span>
            <DateInput v-model="finishedToModel" class="min-w-0 flex-1" aria-label="完成或不用处理时间止" />
          </div>
        </div>
        <div class="ws-date-field min-w-0" data-date-field="due">
          <div class="mb-1.5 flex h-5 items-center justify-between gap-2 text-[11px]">
            <span class="font-medium">截止时间</span>
            <button
              v-if="hasDueFilter"
              type="button"
              class="ws-date-clear rounded-full px-1 text-[#18181b] transition-colors hover:bg-black/[0.05] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#18181b]/20 dark:text-[#ededed] dark:hover:bg-[#ededed]/[0.14]"
              title="清除截止时间筛选"
              @click="dueFrom = ''; dueTo = ''"
            >清除</button>
          </div>
          <div class="flex items-center gap-1.5">
            <DateInput v-model="dueFrom" class="min-w-0 flex-1" aria-label="截止时间起" />
            <span class="shrink-0 text-[10px] opacity-60">至</span>
            <DateInput v-model="dueTo" class="min-w-0 flex-1" aria-label="截止时间止" />
          </div>
        </div>
      </div>
    </div>
    </template>

    <ToolsToggle
      v-if="toolsCollapsed"
      v-model="keyword"
      :active="hasNonKeywordFilters"
      placeholder="搜索标题、详情、姓名、项目…"
      search-label="搜索待办"
      class="ws-todos-tools-collapsed"
      @expand="toolsCollapsed = false"
    />

    <div
      v-if="selecting"
      class="ws-select-bar relative z-20 mb-4 flex flex-wrap items-center gap-3 rounded-xl border border-black/[0.08] bg-white px-4 py-2 dark:border-white/[0.08] dark:bg-[#111111]"
    >
      <label class="flex min-h-11 cursor-pointer items-center gap-2 text-[13px] font-medium text-[#18181b] dark:text-[#ededed]">
        <Checkbox
          class="ws-select-all h-5 w-5"
          :checked="allSelected"
          :disabled="bulkBusy"
          :indeterminate="selectedTodos.length > 0 && !allSelected"
          aria-label="全选当前列表"
          @change="toggleSelectAll"
        />
        全选
      </label>
      <span class="ws-select-count text-[13px] tabular-nums text-[#52525b] dark:text-[#a1a1a1]">
        已选 {{ selectedTodos.length }} 项
      </span>
      <div class="ml-auto flex flex-wrap items-center justify-end gap-2">
        <div ref="bulkMenuRef" class="relative">
          <Button
            variant="ghost"
            size="sm"
            :disabled="!selectedTodos.length || bulkBusy"
            :aria-expanded="bulkMenuOpen"
            aria-haspopup="menu"
            title="批量操作"
            @click="bulkMenuOpen = !bulkMenuOpen"
          >
            批量操作
            <svg
              class="h-3 w-3 transition-transform duration-200 ease-[var(--ws-ease)]"
              :class="{ 'rotate-180': bulkMenuOpen }"
              viewBox="0 0 16 16"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M3.5 6l4.5 4.5L12.5 6"
                stroke="currentColor"
                stroke-width="1.5"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </Button>
          <div
            v-if="bulkMenuOpen"
            class="ws-bulk-menu absolute right-0 top-full z-30 mt-1 min-w-[168px] overflow-hidden rounded-xl border border-black/[0.08] bg-white py-1 shadow-[0_8px_24px_rgba(0,0,0,0.10)] dark:border-white/[0.12] dark:bg-[#1f1f1f]"
            role="menu"
            aria-label="批量操作"
          >
            <button
              type="button"
              role="menuitem"
              class="ws-bulk-menu-item flex min-h-11 w-full items-center px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              @click="bulkMenuOpen = false; bulkComplete()"
            >标记完成</button>
            <button
              type="button"
              role="menuitem"
              class="ws-bulk-menu-item flex min-h-11 w-full items-center px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              @click="bulkMenuOpen = false; bulkDismiss()"
            >标记不用处理</button>
            <div class="my-1 h-px bg-black/[0.06] dark:bg-white/[0.08]"></div>
            <button
              type="button"
              role="menuitem"
              class="ws-bulk-menu-item flex min-h-11 w-full items-center px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              @click="bulkMenuOpen = false; bulkSetPriority('HIGH')"
            >设为高优先级</button>
            <button
              type="button"
              role="menuitem"
              class="ws-bulk-menu-item flex min-h-11 w-full items-center px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              @click="bulkMenuOpen = false; bulkSetPriority('MEDIUM')"
            >设为中优先级</button>
            <button
              type="button"
              role="menuitem"
              class="ws-bulk-menu-item flex min-h-11 w-full items-center px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              @click="bulkMenuOpen = false; bulkSetPriority('LOW')"
            >设为低优先级</button>
            <div class="my-1 h-px bg-black/[0.06] dark:bg-white/[0.08]"></div>
            <button
              type="button"
              role="menuitem"
              class="ws-bulk-menu-item flex min-h-11 w-full items-center px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              @click="bulkMenuOpen = false; moveOpen = true"
            >移动到…</button>
            <button
              type="button"
              role="menuitem"
              class="ws-bulk-menu-item flex min-h-11 w-full items-center px-3 text-left text-[13px] text-[#dc2626] transition-colors duration-150 hover:bg-[#dc2626]/[0.08]"
              @click="bulkMenuOpen = false; bulkDeleteOpen = true"
            >删除所选</button>
            <div class="my-1 h-px bg-black/[0.06] dark:bg-white/[0.08]"></div>
            <button
              type="button"
              role="menuitem"
              class="ws-bulk-menu-item flex min-h-11 w-full items-center px-3 text-left text-[13px] text-[#52525b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]"
              @click="bulkMenuOpen = false; clearSelected()"
            >清除选择</button>
          </div>
        </div>
        <div ref="copyMenuRef" class="relative">
          <Button
            variant="primary"
            size="sm"
            :disabled="!selectedTodos.length || bulkBusy"
            :aria-expanded="copyMenuOpen"
            aria-haspopup="menu"
            title="复制"
            @click="copyMenuOpen = !copyMenuOpen"
          >
            <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <rect x="5.5" y="5.5" width="8" height="8" rx="1.5" stroke="currentColor" stroke-width="1.4" />
              <path d="M10.5 5.5V4a1.5 1.5 0 00-1.5-1.5H4A1.5 1.5 0 002.5 4v5A1.5 1.5 0 004 10.5h1.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            </svg>
            复制
            <svg
              class="h-3 w-3 transition-transform duration-200 ease-[var(--ws-ease)]"
              :class="{ 'rotate-180': copyMenuOpen }"
              viewBox="0 0 16 16"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M3.5 6l4.5 4.5L12.5 6"
                stroke="currentColor"
                stroke-width="1.5"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </Button>
          <div
            v-if="copyMenuOpen"
            class="ws-copy-menu absolute right-0 top-full z-30 mt-1 min-w-[168px] overflow-hidden rounded-xl border border-black/[0.08] bg-white py-1 shadow-[0_8px_24px_rgba(0,0,0,0.10)] dark:border-white/[0.12] dark:bg-[#1f1f1f]"
            role="menu"
            aria-label="复制"
          >
            <button
              type="button"
              role="menuitem"
              class="ws-bulk-menu-item flex min-h-11 w-full items-center px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              @click="copySelected(false)"
            >复制完整信息</button>
            <button
              type="button"
              role="menuitem"
              class="ws-bulk-menu-item flex min-h-11 w-full items-center px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              @click="copySelected(true)"
            >仅复制标题</button>
            <div class="my-1 h-px bg-black/[0.06] dark:bg-white/[0.08]"></div>
            <button
              type="button"
              role="menuitem"
              class="ws-bulk-menu-item flex min-h-11 w-full items-center px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
              @click="copyMenuOpen = false; exportTodosCsv(selectedTodos, '待办所选')"
            >导出所选 CSV</button>
          </div>
        </div>
        <Button
          variant="ghost"
          size="icon"
          aria-label="退出多选"
          title="退出多选"
          @click="toggleSelecting()"
        >
          <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
          </svg>
        </Button>
      </div>
    </div>

    <div
      v-if="selecting && moveOpen"
      class="ws-bulk-move mb-4 flex flex-wrap items-center gap-2 rounded-xl border border-black/[0.06] bg-white/[0.55] px-4 py-3 text-[12px] text-[#52525b] dark:border-white/[0.08] dark:bg-white/[0.04] dark:text-[#a1a1a1]"
    >
      <span class="font-medium">移动 {{ selectedTodos.length }} 条到</span>
      <Select v-model="moveProject" class="w-[160px]" aria-label="目标项目">
        <option value="">未分类</option>
        <option v-for="project in projects" :key="project.name" :value="project.name">
          {{ project.title }}
        </option>
      </Select>
      <Select v-model="moveModule" class="w-[140px]" :disabled="!moveProject" aria-label="目标标签">
        <option value="">不分标签</option>
        <option v-for="name in moveModules" :key="name" :value="name">{{ name }}</option>
      </Select>
      <Button variant="primary" size="sm" :disabled="bulkBusy" @click="applyBulkMove">确定</Button>
      <Button variant="ghost" size="sm" :disabled="bulkBusy" @click="cancelMovePanel">取消</Button>
    </div>

    <section
      v-if="error"
      class="ws-state ws-state-error flex flex-col items-center gap-2 rounded-xl border border-black/[0.08] bg-white px-6 py-12 text-center dark:border-white/[0.08] dark:bg-[#111111]"
    >
      <p class="ws-state-title text-[15px] font-semibold">加载失败</p>
      <p class="ws-muted text-[13px] text-[#52525b] dark:text-[#a1a1a1]">{{ error }}</p>
      <Button class="mt-2" @click="load()">重试</Button>
    </section>

    <div v-else-if="loading" class="ws-skeleton flex flex-col gap-3" aria-label="正在加载">
      <div
        v-for="index in 3"
        :key="index"
        class="ws-skeleton-row h-24 animate-pulse rounded-xl bg-black/[0.05] dark:bg-white/[0.06]"
      ></div>
    </div>

    <div v-else class="ws-groups flex flex-col gap-4">
      <section
        v-if="viewMode === 'flat' ? !visibleItems.length : !groups.length && !focusItems.length"
        class="ws-state ws-empty flex flex-col items-center gap-2 rounded-xl border border-black/[0.08] bg-white px-6 py-12 text-center dark:border-white/[0.08] dark:bg-[#111111]/50"
        @contextmenu.prevent.stop="openEmptyMenu($event)"
      >
        <p class="ws-state-title text-[15px] font-semibold">
          {{ hasFilters ? '没有匹配的待办'
            : status === 'OPEN' && total > 0 ? '没有未完成的待办'
            : dismissedCount > 0 ? '待办都已标为不用处理' : '还没有待办' }}
        </p>
        <p class="ws-muted text-[13px] text-[#52525b] dark:text-[#a1a1a1]">
          {{ hasFilters ? '换个关键词或筛选条件试试'
            : status === 'OPEN' && total > 0 ? '可在状态筛选切到「已完成」或「不用处理」查看'
            : dismissedCount > 0 ? '需要时可在状态筛选切到「不用处理」找回' : '先写下今天最重要的一件事' }}
        </p>
        <Button
          v-if="hasFilters"
          class="mt-2"
          variant="secondary"
          @click="clearAllFilters"
        >清除筛选</Button>
        <Button
          v-else-if="dismissedCount > 0"
          class="mt-2"
          variant="secondary"
          @click="status = 'DISMISSED'"
        >查看不用处理</Button>
        <Button
          v-else
          class="mt-2"
          variant="primary"
          @click="openCreate()"
        >新建待办</Button>
      </section>

      <template v-if="viewMode === 'grouped'">
      <section
        v-if="focusItems.length"
        class="ws-focus overflow-hidden rounded-xl border border-[#18181b]/20 bg-[#18181b]/[0.04] shadow-[0_4px_24px_rgba(0,0,0,0.06)] dark:border-white/20 dark:bg-[#ededed]/[0.06]"
      >
        <header class="flex items-center gap-2 px-4 pb-1 pt-3">
          <svg class="h-4 w-4 text-[#18181b] dark:text-[#ededed]" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
            <path d="M8 2.5l1.7 3.4 3.8.6-2.7 2.6.6 3.7L8 11.1l-3.4 1.7.6-3.7L2.5 6.5l3.8-.6z" />
          </svg>
          <span class="text-[15px] font-semibold tracking-[-0.01em]">今日聚焦</span>
          <span
            class="ws-focus-count rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] font-medium tabular-nums text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]"
          >{{ focusItems.length }}</span>
        </header>
        <div class="px-2 pb-3 pt-1">
          <TodoRow
            v-for="todo in focusItems"
            :key="`focus-${todo.name}`"
            :todo="todo"
            :selecting="selecting"
            :selected="selected.has(todo.name)"
            :busy="busy === todo.name"
            :bulk-busy="bulkBusy"
            :note-busy="noteBusy !== null"
            :focused="navTodoName === todo.name"
            :scope="todoScope(todo)"
            :project-status="todoProjectStatusOf(todo, projects)"
            @contextmenu.prevent.stop="openTodoMenu($event, todo)"
            @menu="openTodoMenu($event, todo)"
            @select="toggleSelect(todo.name)"
            @toggle="toggle(todo)"
            @edit="openEdit(todo)"
            @create-note="createNoteHere({ todo: todo.name })"
            @related-notes="openRelatedNotes(`t:${todo.name}`, { todo: todo.name })"
            @dismiss="setDismissed(todo, !todo.dismissed)"
            @pin="togglePin(todo)"
            @remove="askDelete(todo)"
            @filter="filterByScope(todo)"
          />
        </div>
      </section>
      <section
        v-for="group in groups"
        :key="group.key || 'unclassified'"
        class="ws-group overflow-hidden rounded-xl border shadow-[0_1px_2px_rgba(0,0,0,0.04)] transition-colors duration-200 ease-[var(--ws-ease)]"
        :data-drop-project="group.key"
        :class="[
          activeProject === group.key && activeModule === null
            ? 'border-black/[0.07] bg-black/[0.02] dark:border-white/[0.12] dark:bg-white/[0.035]'
            : 'border-black/[0.08] bg-white dark:border-white/[0.08] dark:bg-[#111111]',
          dragOver && dragOver.project === group.key && dragOver.module === null
            ? 'ws-drop-target' : ''
        ]"
      >
        <header
          class="ws-group-header group/project flex items-center gap-1 px-2 pb-1 pt-2"
        >
          <label
            v-if="selecting && group.count"
            class="flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center"
          >
            <Checkbox
              class="ws-select h-5 w-5"
              :checked="groupAllSelected(todoNamesOfGroup(group), selected)"
              :disabled="bulkBusy"
              :indeterminate="groupPartiallySelected(todoNamesOfGroup(group), selected)"
              :aria-label="`全选 ${group.title} 的待办`"
              @change="toggleSelectGroup(todoNamesOfGroup(group))"
            />
          </label>
          <button
            type="button"
            class="ws-group-head flex min-h-11 min-w-0 flex-1 items-center gap-2 rounded-full px-3 text-left transition-colors duration-200 ease-[var(--ws-ease)] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20"
            :class="activeProject === group.key
              ? 'text-[#18181b] dark:text-[#ededed]'
              : 'text-[#18181b] hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]'"
            :aria-pressed="!isEmptyProjectGroup(group) && activeProject === group.key"
            @contextmenu.prevent.stop="openProjectGroupMenu($event, group)"
            @click="isEmptyProjectGroup(group) ? toggleGroupCollapse(group) : toggleProject(group.key)"
          >
            <span class="ws-group-title truncate text-[15px] font-semibold tracking-[-0.01em]">
              {{ group.title }}
            </span>
            <span
              class="ws-group-count rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] font-medium tabular-nums text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]"
            >{{ group.count }}</span>
            <span
              v-if="group.status"
              class="ws-group-status hidden shrink-0 items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium sm:inline-flex"
              :class="projectStatusMeta(group.status).badge"
            >
              <i
                class="h-1 w-1 rounded-full"
                :class="projectStatusMeta(group.status).dot"
                aria-hidden="true"
              ></i>
              {{ projectStatusMeta(group.status).label }}
            </span>
          </button>
          <Button
            variant="ghost"
            size="icon"
            class="ws-collapse shrink-0 text-[#52525b] dark:text-[#a1a1a1]"
            :aria-label="isGroupCollapsed(group) ? `展开 ${group.title}` : `收起 ${group.title}`"
            :title="isGroupCollapsed(group) ? '展开' : '收起'"
            @click="toggleGroupCollapse(group)"
          >
            <svg
              class="h-4 w-4 transition-transform duration-200 ease-[var(--ws-ease)]"
              :class="{ 'rotate-90': !isGroupCollapsed(group) }"
              viewBox="0 0 16 16"
              fill="none"
              aria-hidden="true"
            >
              <path
                d="M6 3l4.5 5L6 13"
                stroke="currentColor"
                stroke-width="1.5"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </Button>
          <Button
            v-if="groupOpenTodos(group).length"
            variant="ghost"
            size="icon"
            class="hidden shrink-0 transition-opacity duration-200 ease-[var(--ws-ease)] sm:inline-flex lg:opacity-0 lg:group-hover/project:opacity-100 lg:group-focus-within/project:opacity-100"
            :disabled="bulkBusy"
            :aria-label="`完成 ${group.title} 的全部待办`"
            title="全部完成"
            @click="completeGroup(group)"
          >
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <circle cx="8" cy="8" r="5.5" stroke="currentColor" stroke-width="1.4" />
              <path d="M5.5 8.2l1.7 1.7 3.3-3.4" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </Button>
          <Button
            variant="ghost"
            size="icon"
            class="hidden shrink-0 transition-opacity duration-200 ease-[var(--ws-ease)] sm:inline-flex lg:opacity-0 lg:group-hover/project:opacity-100 lg:group-focus-within/project:opacity-100"
            :disabled="noteBusy !== null"
            :aria-label="`查看 ${group.title} 的关联文档`"
            title="查看关联文档"
            @click="openRelatedNotes(`p:${group.key}`, { project: group.key })"
          >
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M3.5 2.5h7a1 1 0 011 1v9a1 1 0 01-1 1h-7a1 1 0 01-1-1v-9a1 1 0 011-1z"
                stroke="currentColor"
                stroke-width="1.4"
              />
              <path d="M5.5 5h4M5.5 7.5h4M5.5 10h2.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            </svg>
          </Button>
          <Button
            variant="ghost"
            size="icon"
            class="hidden shrink-0 transition-opacity duration-200 ease-[var(--ws-ease)] sm:inline-flex lg:opacity-0 lg:group-hover/project:opacity-100 lg:group-focus-within/project:opacity-100"
            :aria-label="`为 ${group.title} 新建文档`"
            title="新建文档"
            @click="createNoteHere({ project: group.key })"
          >
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M3.5 2.5h7a1 1 0 011 1v9a1 1 0 01-1 1h-7a1 1 0 01-1-1v-9a1 1 0 011-1z"
                stroke="currentColor"
                stroke-width="1.4"
              />
              <path d="M7 5.5v5M4.5 8h5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            </svg>
          </Button>
          <Button
            v-if="group.key"
            variant="ghost"
            size="icon"
            class="hidden sm:inline-flex"
            :aria-label="`在 ${group.title} 下添加标签`"
            title="添加标签"
            @click="startAddModule(group.key)"
          >
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M8 3v10M3 8h10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
            </svg>
          </Button>
          <Button
            variant="ghost"
            size="icon"
            class="shrink-0 sm:hidden"
            :aria-label="`${group.title} 的更多操作`"
            title="更多操作"
            @click="openProjectGroupMenu($event, group)"
          >
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <circle cx="3.5" cy="8" r="1.2" fill="currentColor" />
              <circle cx="8" cy="8" r="1.2" fill="currentColor" />
              <circle cx="12.5" cy="8" r="1.2" fill="currentColor" />
            </svg>
          </Button>
        </header>

        <form
          v-if="addingModuleFor === group.key && !isProjectCollapsed(group.key)"
          class="ws-module-add flex flex-wrap items-start gap-2 px-4 pb-3"
          @submit.prevent="saveModule(group.key)"
        >
          <Input
            v-model="newModuleName"
            class="min-w-[160px] flex-1"
            maxlength="32"
            autofocus
            :placeholder="`为「${group.title}」添加标签`"
            :aria-label="`新标签名称`"
            @keydown.esc="cancelAddModule"
          />
          <Button type="submit" variant="primary" :disabled="savingModule">
            {{ savingModule ? '添加中…' : '添加' }}
          </Button>
          <Button type="button" variant="ghost" :disabled="savingModule" @click="cancelAddModule">
            取消
          </Button>
          <p
            v-if="moduleError"
            class="ws-form-error w-full text-[12px] text-[#dc2626]"
            role="alert"
          >{{ moduleError }}</p>
        </form>

        <div v-if="!isGroupCollapsed(group)" class="px-2 pb-3">
          <template v-if="isEmptyProjectGroup(group)">
            <div v-if="group.modules.length" class="flex flex-wrap items-center gap-1.5 px-2 pb-2 pt-1">
              <span
                v-for="moduleGroup in group.modules"
                :key="moduleGroup.key || 'unassigned'"
                class="rounded-full bg-black/[0.04] px-2.5 py-1 text-[11px] text-[#52525b] dark:bg-white/[0.06] dark:text-[#a1a1a1]"
              >{{ moduleGroup.label }}</span>
            </div>
            <QuickAddTodo
              v-if="!selecting"
              :create="(title) => quickCreate(group.key, '', title)"
              :placeholder="`添加到「${group.title}」…`"
            />
          </template>
          <template v-else>
          <section
            v-for="moduleGroup in group.modules"
            :key="moduleGroup.key || 'unassigned'"
            class="ws-module group/module rounded-2xl transition-colors duration-200 ease-[var(--ws-ease)]"
            :data-drop-project="group.key"
            :data-drop-module="moduleGroup.key"
            :class="[
              activeProject === group.key && activeModule === moduleGroup.key
                ? 'bg-black/[0.035] dark:bg-white/[0.055]'
                : '',
              dragOver && dragOver.project === group.key && dragOver.module === moduleGroup.key
                ? 'ws-drop-target' : ''
            ]"
          >
            <div
              v-if="moduleGroup.label"
              class="ws-module-header flex items-center gap-1"
            >
              <form
                v-if="renaming && renaming.project === group.key && renaming.from === moduleGroup.key"
                class="ws-module-rename flex flex-1 flex-wrap items-center gap-2 px-1 py-1"
                @submit.prevent="saveRenameModule"
              >
                <Input
                  v-model="renaming.text"
                  class="min-w-[140px] flex-1"
                  maxlength="32"
                  autofocus
                  :aria-label="`重命名标签 ${moduleGroup.label}`"
                  @keydown.esc="cancelRenameModule"
                />
                <Button type="submit" variant="primary" size="sm" :disabled="savingRename">
                  {{ savingRename ? '保存中…' : '保存' }}
                </Button>
                <Button type="button" variant="ghost" size="sm" :disabled="savingRename" @click="cancelRenameModule">
                  取消
                </Button>
                <p
                  v-if="renameError"
                  class="ws-form-error w-full text-[12px] text-[#dc2626]"
                  role="alert"
                >{{ renameError }}</p>
              </form>
              <template v-else>
                <label
                  v-if="selecting && moduleGroup.todos.length"
                  class="flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center"
                >
                  <Checkbox
                    class="ws-select h-5 w-5"
                    :checked="groupAllSelected(todoNamesOfGroup(moduleGroup), selected)"
                    :disabled="bulkBusy"
                    :indeterminate="groupPartiallySelected(todoNamesOfGroup(moduleGroup), selected)"
                    :aria-label="`全选 ${moduleGroup.label} 的待办`"
                    @change="toggleSelectGroup(todoNamesOfGroup(moduleGroup))"
                  />
                </label>
                <button
                  type="button"
                  class="ws-module-title flex min-h-11 min-w-0 flex-1 items-center gap-2 rounded-xl px-3 text-left text-[12px] font-medium transition-colors duration-200 ease-[var(--ws-ease)] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20"
                  :class="activeProject === group.key && activeModule === moduleGroup.key
                    ? 'text-[#18181b] dark:text-[#ededed]'
                    : 'text-[#52525b] hover:bg-black/[0.04] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]'"
                  :aria-pressed="activeProject === group.key && activeModule === moduleGroup.key"
                  @contextmenu.prevent.stop="openModuleMenu($event, group, moduleGroup)"
                  @click="toggleModule(group.key, moduleGroup.key)"
                >
                  <span class="truncate">{{ moduleGroup.label }}</span>
                  <span class="text-[11px] tabular-nums opacity-50">{{ moduleGroup.todos.length }}</span>
                </button>
                <Button
                  variant="ghost"
                  size="icon"
                  class="ws-collapse shrink-0 text-[#52525b] dark:text-[#a1a1a1]"
                  :aria-label="isModuleCollapsed(group.key, moduleGroup.key)
                    ? `展开 ${moduleGroup.label}`
                    : `收起 ${moduleGroup.label}`"
                  :title="isModuleCollapsed(group.key, moduleGroup.key) ? '展开' : '收起'"
                  @click="toggleCollapseModule(group.key, moduleGroup.key)"
                >
                  <svg
                    class="h-3.5 w-3.5 transition-transform duration-200 ease-[var(--ws-ease)]"
                    :class="{ 'rotate-90': !isModuleCollapsed(group.key, moduleGroup.key) }"
                    viewBox="0 0 16 16"
                    fill="none"
                    aria-hidden="true"
                  >
                    <path
                      d="M6 3l4.5 5L6 13"
                      stroke="currentColor"
                      stroke-width="1.5"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                    />
                  </svg>
                </Button>
                <Button
                  v-if="groupOpenTodos(moduleGroup).length"
                  variant="ghost"
                  size="icon"
                  class="hidden shrink-0 transition-opacity duration-200 ease-[var(--ws-ease)] sm:inline-flex lg:opacity-0 lg:group-hover/module:opacity-100 lg:group-focus-within/module:opacity-100"
                  :disabled="bulkBusy"
                  :aria-label="`完成 ${moduleGroup.label} 的全部待办`"
                  title="全部完成"
                  @click="completeGroup(moduleGroup)"
                >
                  <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <circle cx="8" cy="8" r="5.5" stroke="currentColor" stroke-width="1.4" />
                    <path d="M5.5 8.2l1.7 1.7 3.3-3.4" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
                  </svg>
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  class="hidden shrink-0 transition-opacity duration-200 ease-[var(--ws-ease)] sm:inline-flex lg:opacity-0 lg:group-hover/module:opacity-100 lg:group-focus-within/module:opacity-100"
                  :disabled="noteBusy !== null"
                  :aria-label="`查看 ${moduleGroup.label} 的关联文档`"
                  title="查看关联文档"
                  @click="openRelatedNotes(`m:${group.key}:${moduleGroup.key}`, { project: group.key, module: moduleGroup.key })"
                >
                  <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <path
                      d="M3.5 2.5h7a1 1 0 011 1v9a1 1 0 01-1 1h-7a1 1 0 01-1-1v-9a1 1 0 011-1z"
                      stroke="currentColor"
                      stroke-width="1.4"
                    />
                    <path d="M5.5 5h4M5.5 7.5h4M5.5 10h2.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
                  </svg>
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  class="hidden shrink-0 transition-opacity duration-200 ease-[var(--ws-ease)] sm:inline-flex lg:opacity-0 lg:group-hover/module:opacity-100 lg:group-focus-within/module:opacity-100"
                  :aria-label="`为 ${moduleGroup.label} 新建文档`"
                  title="新建文档"
                  @click="createNoteHere({ project: group.key, module: moduleGroup.key })"
                >
                  <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <path
                      d="M3.5 2.5h7a1 1 0 011 1v9a1 1 0 01-1 1h-7a1 1 0 01-1-1v-9a1 1 0 011-1z"
                      stroke="currentColor"
                      stroke-width="1.4"
                    />
                    <path d="M7 5.5v5M4.5 8h5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
                  </svg>
                </Button>
                <Button
                  v-if="group.key"
                  variant="ghost"
                  size="icon"
                  class="hidden shrink-0 transition-opacity duration-200 ease-[var(--ws-ease)] sm:inline-flex lg:opacity-0 lg:group-hover/module:opacity-100 lg:group-focus-within/module:opacity-100"
                  :aria-label="`重命名标签 ${moduleGroup.label}`"
                  title="重命名标签"
                  @click="startRenameModule(group.key, moduleGroup.key)"
                >
                  <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <path
                      d="M10.8 2.6a1.4 1.4 0 012 2L5 12.4l-2.6.6.6-2.6 7.8-7.8z"
                      stroke="currentColor"
                      stroke-width="1.4"
                      stroke-linejoin="round"
                    />
                  </svg>
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  class="shrink-0 sm:hidden"
                  :aria-label="`${moduleGroup.label} 的更多操作`"
                  title="更多操作"
                  @click="openModuleMenu($event, group, moduleGroup)"
                >
                  <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                    <circle cx="3.5" cy="8" r="1.2" fill="currentColor" />
                    <circle cx="8" cy="8" r="1.2" fill="currentColor" />
                    <circle cx="12.5" cy="8" r="1.2" fill="currentColor" />
                  </svg>
                </Button>
              </template>
            </div>
            <template v-if="!isModuleCollapsed(group.key, moduleGroup.key)">
              <p
                v-if="moduleGroup.label && !moduleGroup.todos.length"
                class="ws-module-empty px-3 pb-2 pt-1 text-[12px] text-[#18181b]/35 dark:text-[#ededed]/30"
              >暂无待办</p>
              <TodoRow
                v-for="todo in moduleGroup.todos"
                :key="todo.name"
                :todo="todo"
                :selecting="selecting"
                :selected="selected.has(todo.name)"
                :busy="busy === todo.name"
                :bulk-busy="bulkBusy"
                :note-busy="noteBusy !== null"
                :focused="navTodoName === todo.name"
                :project-status="todoProjectStatusOf(todo, projects)"
                @contextmenu.prevent.stop="openTodoMenu($event, todo)"
                @menu="openTodoMenu($event, todo)"
                @select="toggleSelect(todo.name)"
                @toggle="toggle(todo)"
                @edit="openEdit(todo)"
                @create-note="createNoteHere({ todo: todo.name })"
                @related-notes="openRelatedNotes(`t:${todo.name}`, { todo: todo.name })"
                @dismiss="setDismissed(todo, !todo.dismissed)"
                @pin="togglePin(todo)"
                @remove="askDelete(todo)"
              />
              <QuickAddTodo
                v-if="moduleGroup.label && !selecting"
                :create="(title) => quickCreate(group.key, moduleGroup.key, title)"
              />
            </template>
          </section>
          <p
            v-if="!group.modules.length && group.key"
            class="px-3 pb-1 text-[12px] text-[#18181b]/35 dark:text-[#ededed]/30"
          >还没有标签，点右侧 + 添加。</p>
          <QuickAddTodo
            v-if="!selecting"
            :create="(title) => quickCreate(group.key, '', title)"
            :placeholder="group.key ? `添加到「${group.title}」（不分标签）…` : '添加待办…'"
          />
          </template>
        </div>
      </section>
      </template>

      <section
        v-else-if="visibleItems.length"
        class="ws-flat-list overflow-hidden rounded-xl border border-black/[0.08] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-white/[0.08] dark:bg-[#111111]"
      >
        <div class="px-2 pb-3 pt-2">
          <TodoRow
            v-for="todo in visibleItems"
            :key="todo.name"
            :todo="todo"
            :selecting="selecting"
            :selected="selected.has(todo.name)"
            :busy="busy === todo.name"
            :bulk-busy="bulkBusy"
            :note-busy="noteBusy !== null"
            :focused="navTodoName === todo.name"
            :scope="todoScope(todo)"
            :project-status="todoProjectStatusOf(todo, projects)"
            @contextmenu.prevent.stop="openTodoMenu($event, todo)"
            @menu="openTodoMenu($event, todo)"
            @select="toggleSelect(todo.name)"
            @toggle="toggle(todo)"
            @edit="openEdit(todo)"
            @create-note="createNoteHere({ todo: todo.name })"
            @related-notes="openRelatedNotes(`t:${todo.name}`, { todo: todo.name })"
            @dismiss="setDismissed(todo, !todo.dismissed)"
            @pin="togglePin(todo)"
            @remove="askDelete(todo)"
            @filter="filterByScope(todo)"
          />
        </div>
      </section>

      <div
        v-if="viewMode === 'grouped'"
        class="ws-create-project rounded-xl border border-dashed border-black/[0.14] bg-white/50 p-2 dark:border-white/[0.14] dark:bg-white/[0.03]"
      >
        <Button
          v-if="!creatingProject"
          variant="ghost"
          class="w-full justify-start gap-2 px-4"
          @click="startCreateProject"
        >
          <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M8 3v10M3 8h10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
          </svg>
          新建项目
        </Button>
        <form
          v-else
          class="ws-project-form flex flex-col gap-4 p-3"
          @submit.prevent="createInlineProject"
        >
          <div class="flex flex-col gap-1.5">
            <label class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">
              项目名称
            </label>
            <Input
              v-model="newProjectTitle"
              maxlength="200"
              autofocus
              autocomplete="off"
              placeholder="如：个人工作台"
            />
          </div>
          <div class="flex flex-col gap-1.5">
            <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">
              标签（可选，回车或逗号分隔）
            </span>
            <ModuleEditor ref="projectEditor" v-model="newProjectModules" />
          </div>
          <p
            v-if="projectError"
            class="ws-form-error rounded-lg bg-[#dc2626]/[0.08] px-3 py-2 text-[12px] text-[#dc2626]"
            role="alert"
          >{{ projectError }}</p>
          <div class="flex justify-end gap-2">
            <Button type="button" variant="ghost" :disabled="savingProject" @click="cancelCreateProject">
              取消
            </Button>
            <Button type="submit" variant="primary" :disabled="savingProject">
              {{ savingProject ? '创建中…' : '创建项目' }}
            </Button>
          </div>
        </form>
      </div>
    </div>

    <div
      v-if="!loading && !error && visibleItems.length"
      class="ws-pager mt-4 text-center text-[12px] text-[#52525b] dark:text-[#a1a1a1]"
    >
      <span class="ws-pager-total">
        共 {{ displayedTotal }} 条<template v-if="truncated">（仅显示最近 {{ PAGE_SIZE }} 条）</template>
      </span>
      <span class="ws-nav-hint hidden sm:inline"> · ↑↓/J/K 选择，Enter 打开，X 完成，Ctrl+Z 撤销</span>
    </div>

    <Teleport to="body">
      <div
        v-if="dragTodo && dragPoint"
        class="ws-todo-drag-ghost"
        :style="{ left: `${dragPoint.x + 14}px`, top: `${dragPoint.y + 12}px` }"
        aria-hidden="true"
      >
        <span class="ws-todo-drag-ghost__title">{{ dragTodo.title }}</span>
        <span class="ws-todo-drag-ghost__hint">{{ dragTargetLabel || '拖到项目或标签' }}</span>
      </div>
    </Teleport>

    <TodoForm
      v-if="formOpen"
      :todo="editing"
      :projects="projects"
      :saving="saving"
      :default-project="createScope ? createScope.project : (activeProject ?? '')"
      :default-module="createScope ? createScope.module : (activeModule ?? '')"
      :preset-created-at="presetCreatedAt"
      @submit="save"
      @close="closeForm"
    />

    <ConfirmDialog
      v-if="pendingDelete"
      title="删除待办"
      :message="`确定删除「${pendingDelete.title}」？删除后不可恢复。`"
      confirm-text="删除"
      @confirm="removeConfirmed"
      @close="pendingDelete = null"
    />

    <ConfirmDialog
      v-if="bulkDeleteOpen"
      title="删除待办"
      :message="`确定删除选中的 ${selectedTodos.length} 条待办？删除后不可恢复。`"
      confirm-text="删除"
      @confirm="removeBulkConfirmed"
      @close="bulkDeleteOpen = false"
    />

    <TodoImportDialog
      v-if="importOpen"
      :projects="projects"
      :active-project="activeProject"
      :active-module="activeModule"
      :open-titles="openTodoTitles"
      @close="importOpen = false"
      @done="load({ silent: true })"
      @unauthorized="emit('unauthorized')"
    />

    <ContextMenu
      v-if="contextMenu.open"
      :x="contextMenu.x"
      :y="contextMenu.y"
      :items="contextMenu.items"
      @close="contextMenu.open = false"
    />

    <Toast :message="toast" :action-label="toastAction?.label" @action="triggerToastAction" />
  </div>
</template>
