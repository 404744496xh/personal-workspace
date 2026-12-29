<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ApiError } from '../../shared/api'
import { listNotes } from '../notes/api'
import { listProjects } from '../projects/api'
import { listTodos, updateTodo } from '../todos/api'
import { readCache, writeCache } from '../../shared/cache'
import type { Project } from '../projects/types'
import type { Todo } from '../todos/types'
import type { NotesTarget, TodosTarget } from '../../shared/searchTarget'
import { copyText, formatDate, messageOf, todayString } from '../../shared/utils'
import { resolveRelatedNotes } from '../notes/relatedNotes'
import { useToast } from '../../shared/lib/toast'
import { compareAttention } from '../todos/todoOrder'
import TodoOverview from '../todos/TodoOverview.vue'
import TodoStats from '../todos/TodoStats.vue'
import Toast from '../../shared/components/Toast.vue'
import ContextMenu from '../../shared/components/ContextMenu.vue'
import Button from '../../shared/components/ui/Button.vue'
import { useContextMenu } from '../../shared/contextMenu'
import Checkbox from '../../shared/components/ui/Checkbox.vue'

const PAGE_SIZE = 500
const ACTIVE_SIZE = 8
const cached = readCache<{ items: Todo[]; total: number }>('todos')
const cachedProjects = readCache<Project[]>('projects')
const emit = defineEmits<{
  unauthorized: []
  openTodos: [target: TodosTarget]
  openProjects: [title?: string]
  openNotes: [target: NotesTarget]
  openReports: [noteName: string]
}>()
const props = withDefaults(defineProps<{ active?: boolean }>(), { active: true })

const items = ref<Todo[]>(cached?.items ?? [])
const projects = ref<Project[]>(cachedProjects ?? [])
const total = ref(cached?.total ?? 0)
const loading = ref(!cached)
const error = ref('')
const busy = ref<string | null>(null)
const OVERVIEW_FILTER_KEY = 'workspace:overview-project-filter'

function readOverviewFilter(): string[] | null {
  const raw = localStorage.getItem(OVERVIEW_FILTER_KEY)
  if (!raw) return null
  try {
    const value = JSON.parse(raw)
    if (!Array.isArray(value)) return null
    const names = value.filter((item): item is string => typeof item === 'string')
    return names.length ? names : null
  } catch {
    return null
  }
}

const selectedProjects = ref<string[] | null>(readOverviewFilter())
watch(selectedProjects, (value) => {
  if (value === null) localStorage.removeItem(OVERVIEW_FILTER_KEY)
  else localStorage.setItem(OVERVIEW_FILTER_KEY, JSON.stringify(value))
})

const filterSet = computed(() => selectedProjects.value ? new Set(selectedProjects.value) : null)
const filteredItems = computed(() => {
  const set = filterSet.value
  if (!set) return items.value
  return items.value.filter((todo) => todo.project ? set.has(todo.project) : set.has('__none__'))
})
const filteredProjects = computed(() => {
  const set = filterSet.value
  if (!set) return projects.value
  return projects.value.filter((project) => set.has(project.name))
})

function onFilterProjects(value: string[] | null): void {
  if (value === null || value.length === 0) {
    selectedProjects.value = null
    return
  }
  const universe = [...projects.value.map((project) => project.name), '__none__']
  selectedProjects.value = universe.every((name) => value.includes(name)) ? null : value
}

const { toast, show } = useToast()
const { menu: contextMenu, open: openContextMenu } = useContextMenu()

const openItems = computed(() => filteredItems.value
  .filter((todo) => !todo.completed && !todo.dismissed)
  .sort((a, b) => compareAttention(a, b)))
const inProgress = computed(() => openItems.value.slice(0, ACTIVE_SIZE))

function addDays(key: string, days: number): string {
  const date = new Date(`${key}T00:00:00`)
  date.setDate(date.getDate() + days)
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${month}-${day}`
}

const today = todayString()
const dueSoonLimit = addDays(today, 3)
const dueGroups = computed(() => {
  const overdue: Todo[] = []
  const dueToday: Todo[] = []
  const soon: Todo[] = []
  for (const todo of openItems.value) {
    if (!todo.dueDate) continue
    if (todo.dueDate < today) overdue.push(todo)
    else if (todo.dueDate === today) dueToday.push(todo)
    else if (todo.dueDate <= dueSoonLimit) soon.push(todo)
  }
  const byDate = (a: Todo, b: Todo): number => (a.dueDate ?? '').localeCompare(b.dueDate ?? '')
  overdue.sort(byDate)
  soon.sort(byDate)
  return { overdue, dueToday, soon }
})
const dueTotal = computed(() =>
  dueGroups.value.overdue.length + dueGroups.value.dueToday.length + dueGroups.value.soon.length)
const nextDue = computed(() =>
  dueGroups.value.overdue[0] ?? dueGroups.value.dueToday[0] ?? dueGroups.value.soon[0] ?? null)

function overdueDays(todo: Todo): number {
  if (!todo.dueDate) return 0
  const due = new Date(`${todo.dueDate}T00:00:00`).getTime()
  const current = new Date(`${todayString()}T00:00:00`).getTime()
  return Math.max(0, Math.round((current - due) / 86400000))
}

function dueClass(todo: Todo): string {
  if (!todo.dueDate) return ''
  const current = todayString()
  if (todo.dueDate < current) return 'text-[#dc2626]'
  if (todo.dueDate === current) return 'text-[#d97706] dark:text-[#fbbf24]'
  return ''
}

function openDue(due: 'overdue' | 'today' | 'soon'): void {
  emit('openTodos', { status: 'OPEN', due })
}

function projectLabel(todo: Todo): string {
  if (!todo.project) return '未分类'
  return projects.value.find((project) => project.name === todo.project)?.title ?? '未分类'
}

function moduleOf(todo: Todo): string {
  if (!todo.module) return ''
  const project = todo.project
    ? projects.value.find((item) => item.name === todo.project)
    : undefined
  return project?.modules.includes(todo.module) ? todo.module : ''
}

function openTodoContext(todo: Todo): void {
  emit('openTodos', todo.project ? { status: 'OPEN', project: todo.project } : { status: 'OPEN' })
}

async function openHomeTodoNotes(todo: Todo): Promise<void> {
  try {
    const notes = await listNotes()
    const matched = notes.filter((note) => note.todos.includes(todo.name))
    const { noteName, reportName } = resolveRelatedNotes(notes, matched, todo.title)
    if (reportName) {
      emit('openReports', reportName)
      return
    }
    emit('openNotes', { todo: todo.name, noteName })
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    show(messageOf(err))
  }
}

function openHomeTodoMenu(event: MouseEvent, todo: Todo): void {
  openContextMenu(event, [
    {
      label: '标记完成',
      icon: 'check',
      disabled: busy.value !== null,
      onSelect: () => void toggleTodo(todo)
    },
    {
      label: '在待办中打开',
      icon: 'checklist',
      onSelect: () => openTodoContext(todo)
    },
    {
      label: '查看关联文档',
      icon: 'note',
      onSelect: () => void openHomeTodoNotes(todo)
    },
    { divider: true, label: '' },
    {
      label: '复制标题',
      icon: 'title',
      onSelect: () => {
        void copyText(todo.title).then((ok) => show(ok ? '已复制标题' : '复制失败'))
      }
    }
  ])
}

function openHomeProjectMenu(event: MouseEvent, project: Project): void {
  openContextMenu(event, [
    {
      label: '打开项目',
      icon: 'folder',
      onSelect: () => emit('openProjects', project.title)
    },
    {
      label: '查看该项目待办',
      icon: 'checklist',
      onSelect: () => emit('openTodos', { project: project.name })
    },
    { divider: true, label: '' },
    {
      label: '复制项目名',
      icon: 'copy',
      onSelect: () => {
        void copyText(project.title).then((ok) => show(ok ? '已复制项目名' : '复制失败'))
      }
    }
  ])
}

async function toggleTodo(todo: Todo): Promise<void> {
  if (busy.value) return
  busy.value = todo.name
  const snapshot = items.value.slice()
  const index = items.value.findIndex((item) => item.name === todo.name)
  if (index >= 0) {
    items.value[index] = {
      ...todo,
      completed: true,
      completedAt: new Date().toISOString(),
      dismissed: false,
      dismissedAt: null
    }
  }
  try {
    const updated = await updateTodo(todo.name, {
      title: todo.title,
      detail: todo.detail,
      priority: todo.priority,
      project: todo.project,
      module: todo.module,
      dueDate: todo.dueDate,
      completed: true
    })
    const updatedIndex = items.value.findIndex((item) => item.name === updated.name)
    if (updatedIndex >= 0) items.value[updatedIndex] = updated
    writeCache('todos', { items: items.value, total: total.value })
  } catch (err) {
    items.value = snapshot
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
    } else {
      show(messageOf(err))
    }
  } finally {
    busy.value = null
  }
}

async function load(): Promise<void> {
  loading.value = items.value.length === 0
  error.value = ''
  try {
    const [todoList, projectList] = await Promise.all([
      listTodos({ size: PAGE_SIZE }),
      listProjects()
    ])
    items.value = todoList.items
    projects.value = projectList
    total.value = todoList.total
    writeCache('todos', { items: todoList.items, total: todoList.total })
    writeCache('projects', projectList)
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    error.value = messageOf(err)
  } finally {
    loading.value = false
  }
}

onMounted(load)

watch(() => props.active, (active) => {
  if (active) void load()
})
</script>

<template>
  <div class="ws-home">
    <section
      v-if="error"
      class="ws-state ws-state-error flex flex-col items-center gap-2 rounded-xl border border-black/[0.08] bg-white px-6 py-12 text-center dark:border-white/[0.08] dark:bg-[#111111]"
    >
      <p class="ws-state-title text-[15px] font-semibold">加载失败</p>
      <p class="ws-muted text-[13px] text-[#52525b] dark:text-[#a1a1a1]">{{ error }}</p>
      <Button class="mt-2" @click="load">重试</Button>
    </section>

    <div v-else-if="loading" class="ws-skeleton flex flex-col gap-3" aria-label="正在加载">
      <div class="ws-skeleton-row h-64 animate-pulse rounded-xl bg-black/[0.05] dark:bg-white/[0.06]"></div>
      <div class="grid grid-cols-2 gap-3">
        <div class="h-24 animate-pulse rounded-xl bg-black/[0.05] dark:bg-white/[0.06]"></div>
        <div class="h-24 animate-pulse rounded-xl bg-black/[0.05] dark:bg-white/[0.06]"></div>
      </div>
    </div>

    <TodoOverview
      v-else
      :todos="filteredItems"
      :projects="filteredProjects"
      :all-projects="projects"
      :selected-projects="selectedProjects"
      @filter-projects="onFilterProjects"
      @open-todos="(target) => emit('openTodos', target)"
      @open-projects="(title) => emit('openProjects', title)"
      @open-notes="(target) => emit('openNotes', target)"
      @open-reports="(name) => emit('openReports', name)"
      @todo-contextmenu="openHomeTodoMenu"
      @project-contextmenu="openHomeProjectMenu"
    />

    <section
      v-if="!loading && !error && dueTotal"
      class="ws-home-due mt-4 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-xl border border-[#d97706]/20 bg-white px-4 py-3 text-[12px] shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-[#fbbf24]/20 dark:bg-[#111111]"
    >
      <span class="flex items-center gap-2 font-semibold text-[13px]">
        <svg class="h-4 w-4 text-[#d97706] dark:text-[#fbbf24]" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <circle cx="8" cy="8" r="5.5" stroke="currentColor" stroke-width="1.3" />
          <path d="M8 5v3.2l2.2 1.3" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
        </svg>
        到期
      </span>
      <button
        type="button"
        class="ws-home-due-overdue inline-flex min-h-8 items-center gap-1 rounded-full px-2 tabular-nums transition-colors hover:bg-[#dc2626]/[0.08] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20"
        :class="dueGroups.overdue.length ? 'text-[#dc2626]' : 'text-[#52525b] dark:text-[#a1a1a1]'"
        @click="openDue('overdue')"
      >逾期 <b class="font-semibold">{{ dueGroups.overdue.length }}</b></button>
      <button
        type="button"
        class="ws-home-due-today inline-flex min-h-8 items-center gap-1 rounded-full px-2 tabular-nums transition-colors hover:bg-[#d97706]/[0.08] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20"
        :class="dueGroups.dueToday.length ? 'text-[#d97706] dark:text-[#fbbf24]' : 'text-[#52525b] dark:text-[#a1a1a1]'"
        @click="openDue('today')"
      >今天 <b class="font-semibold">{{ dueGroups.dueToday.length }}</b></button>
      <button
        type="button"
        class="ws-home-due-soon inline-flex min-h-8 items-center gap-1 rounded-full px-2 tabular-nums text-[#52525b] transition-colors hover:bg-black/[0.04] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20 dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]"
        @click="openDue('soon')"
      >3 天内 <b class="font-semibold">{{ dueGroups.soon.length }}</b></button>
      <span
        v-if="nextDue"
        class="ml-auto min-w-0 max-w-full truncate text-[#52525b] dark:text-[#a1a1a1]"
        :title="nextDue.title"
      >最近：{{ nextDue.title }} · {{ nextDue.dueDate }}</span>
    </section>

    <section
      v-if="!loading && !error && inProgress.length"
      class="ws-home-active mt-4 overflow-hidden rounded-xl border border-black/[0.08] bg-white px-2 pb-2 shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-white/[0.08] dark:bg-[#111111]"
    >
      <header class="flex items-center gap-2 px-2 pb-1 pt-3">
        <h2 class="text-[15px] font-semibold tracking-[-0.01em]">进行中</h2>
        <span
          class="rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] font-medium tabular-nums text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]"
        >{{ openItems.length }}</span>
        <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">逾期/今天优先，勾选即完成</span>
        <Button
          variant="ghost"
          size="sm"
          class="ml-auto"
          @click="emit('openTodos', { status: 'OPEN' })"
        >查看全部</Button>
      </header>
      <article
        v-for="todo in inProgress"
        :key="todo.name"
        class="ws-home-active-row flex items-start gap-1 rounded-xl transition-colors duration-200 ease-[var(--ws-ease)] hover:bg-black/[0.03] dark:hover:bg-white/[0.04]"
        @contextmenu.prevent.stop="openHomeTodoMenu($event, todo)"
      >
        <label class="flex h-11 w-11 shrink-0 cursor-pointer items-center justify-center">
          <Checkbox
            class="ws-home-check h-5 w-5"
            :checked="false"
            :disabled="busy !== null"
            :aria-label="`标记 ${todo.title} 完成`"
            @change="toggleTodo(todo)"
          />
        </label>
        <button
          type="button"
          class="min-w-0 flex-1 py-2.5 text-left focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20"
          :title="`到待办页查看「${projectLabel(todo)}」的未完成待办`"
          @click="openTodoContext(todo)"
        >
          <span class="block truncate text-[14px] text-[#18181b] dark:text-[#ededed]">{{ todo.title }}</span>
          <span class="mt-0.5 block truncate text-[11px] tabular-nums text-[#52525b] dark:text-[#a1a1a1]">
            {{ projectLabel(todo) }}<template v-if="moduleOf(todo)"> / {{ moduleOf(todo) }}</template><template
              v-if="todo.dueDate"
            > · <span :class="dueClass(todo)">截止 {{ todo.dueDate }}<template
                v-if="overdueDays(todo)"
              > · 逾期 {{ overdueDays(todo) }} 天</template></span></template><template
              v-else-if="todo.createdAt"
            > · 创建于 {{ formatDate(todo.createdAt) }}</template>
          </span>
        </button>
      </article>
      <p
        v-if="openItems.length > inProgress.length"
        class="px-3 pb-1 pt-1 text-[11px] text-[#52525b] dark:text-[#a1a1a1]"
      >仅显示前 {{ inProgress.length }} 条，其余 {{ openItems.length - inProgress.length }} 条在待办页</p>
    </section>

    <TodoStats
      v-if="!loading && !error"
      class="mt-4 mb-4"
      :todos="filteredItems"
      :projects="filteredProjects"
      :truncated="filteredItems.length < (selectedProjects ? filteredItems.length : total)"
      @open-todos="(target) => emit('openTodos', target)"
    />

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
