<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import {
  ApiError,
  createProject,
  deleteProject,
  listNotes,
  listProjects,
  listSkills,
  listTodos,
  renameModule,
  updateProject
} from '../api'
import type { Project, ProjectPayload, SkillSummary, Todo } from '../types'
import { PROJECT_STATUSES, projectStatusMeta, projectStatusOf } from '../projectStatus'
import type { ProjectStatus } from '../projectStatus'
import { copyText, messageOf, safeHref } from '../utils'
import { takeSearchTarget } from '../searchTarget'
import type { CommandsTarget, NotesTarget, TodosTarget } from '../searchTarget'
import { useToast } from '../lib/toast'
import Button from '../components/ui/Button.vue'
import Input from '../components/ui/Input.vue'
import SearchSelect from '../components/ui/SearchSelect.vue'
import ProjectForm from '../components/ProjectForm.vue'
import ProjectAgentsDialog from '../components/ProjectAgentsDialog.vue'
import ProjectSkillsDialog from '../components/ProjectSkillsDialog.vue'
import ProjectGitDialog from '../components/ProjectGitDialog.vue'
import ProjectTimeline from '../components/ProjectTimeline.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import Toast from '../components/Toast.vue'
import ToolsToggle from '../components/ToolsToggle.vue'
import ContextMenu from '../components/ContextMenu.vue'
import { useContextMenu } from '../contextMenu'
import { toolsCollapsed } from '../collapse'
import { readCache, writeCache } from '../cache'
import { resolveRelatedNotes } from '../relatedNotes'

const cachedProjects = readCache<Project[]>('projects')
const cachedTodos = readCache<{ items: Todo[]; total: number }>('todos')

interface ProjectStats {
  total: number
  open: number
  done: number
  dismissed: number
}

const emit = defineEmits<{
  unauthorized: []
  openNotes: [target: NotesTarget]
  openTodos: [target: TodosTarget]
  openCommands: [target: CommandsTarget]
  openReports: [noteName: string]
}>()

const projects = ref<Project[]>(cachedProjects ?? [])
const todos = ref<Todo[]>(cachedTodos?.items ?? [])
const keyword = ref(takeSearchTarget())
const initialKeyword = keyword.value.trim()
const showFinished = ref(Boolean(initialKeyword
  && (cachedProjects ?? []).some((project) =>
    project.title === initialKeyword && projectStatusOf(project) === 'ARCHIVED')))
let targetVisibilityApplied = !initialKeyword
const statusFilter = ref<ProjectStatus | ''>('')
const statusOptions = [
  { value: '', label: '全部状态' },
  ...PROJECT_STATUSES.map((item) => ({ value: item.value, label: item.label }))
]
const loading = ref(!cachedProjects)
const error = ref('')

const formOpen = ref(false)
const editing = ref<Project | null>(null)
const agentsProject = ref<Project | null>(null)
const skillsProject = ref<Project | null>(null)
const gitProject = ref<Project | null>(null)
const skills = ref<SkillSummary[]>([])
const saving = ref(false)
const pendingDelete = ref<Project | null>(null)
const noteBusy = ref<string | null>(null)
const { toast, show } = useToast()
const { menu: contextMenu, open: openContextMenu } = useContextMenu()

const stats = computed(() => {
  const result = new Map<string, ProjectStats>()
  for (const todo of todos.value) {
    if (!todo.project) continue
    const entry = result.get(todo.project) ?? { total: 0, open: 0, done: 0, dismissed: 0 }
    entry.total += 1
    if (todo.dismissed) entry.dismissed += 1
    else if (todo.completed) entry.done += 1
    else entry.open += 1
    result.set(todo.project, entry)
  }
  return result
})

const moduleCounts = computed(() => {
  const result = new Map<string, Map<string, number>>()
  for (const todo of todos.value) {
    if (!todo.project || !todo.module) continue
    const counts = result.get(todo.project) ?? new Map<string, number>()
    counts.set(todo.module, (counts.get(todo.module) ?? 0) + 1)
    result.set(todo.project, counts)
  }
  return result
})

function modulesOf(project: Project): string[] {
  const counts = moduleCounts.value.get(project.name)
  return [...project.modules].sort((a, b) => (counts?.get(b) ?? 0) - (counts?.get(a) ?? 0))
}

const hasProjectFilters = computed(() =>
  keyword.value.trim() !== '' || statusFilter.value !== '')

function matchesProjectFilters(project: Project): boolean {
  if (statusFilter.value && projectStatusOf(project) !== statusFilter.value) return false
  const needle = keyword.value.trim().toLowerCase()
  if (!needle) return true
  return [project.title, project.note ?? '', ...project.modules, ...project.links]
    .some((value) => value.toLowerCase().includes(needle))
}

const filteredProjects = computed(() => projects.value.filter((project) => {
  if (!showFinished.value && projectStatusOf(project) === 'ARCHIVED') return false
  return matchesProjectFilters(project)
}))

const hiddenProjectCount = computed(() => showFinished.value
  ? 0
  : projects.value.filter((project) =>
    projectStatusOf(project) === 'ARCHIVED' && matchesProjectFilters(project)).length)

function statsOf(name: string): ProjectStats {
  return stats.value.get(name) ?? { total: 0, open: 0, done: 0, dismissed: 0 }
}

function persistCache(): void {
  writeCache('projects', projects.value)
  writeCache('todos', { items: todos.value, total: todos.value.length })
}

function handleError(err: unknown): void {
  if (err instanceof ApiError && err.status === 401) {
    emit('unauthorized')
    return
  }
  show(messageOf(err))
}

async function load(options: { silent?: boolean } = {}): Promise<void> {
  if (!options.silent) loading.value = true
  error.value = ''
  try {
    // 项目列表先独立加载，待办或 Skill 暂时不可用时不阻塞整个项目页
    const projectList = await listProjects()
    projects.value = projectList
    if (!targetVisibilityApplied) {
      targetVisibilityApplied = true
      showFinished.value = projectList.some((project) =>
        project.title === initialKeyword && projectStatusOf(project) === 'ARCHIVED')
    }
    writeCache('projects', projectList)
    loading.value = false
    void loadStats()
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

async function loadStats(): Promise<void> {
  const [todoResult, skillResult] = await Promise.allSettled([
    listTodos({ size: 500 }),
    listSkills()
  ])
  if (todoResult.status === 'fulfilled') {
    todos.value = todoResult.value.items
    writeCache('todos', {
      items: todoResult.value.items,
      total: todoResult.value.total
    })
  }
  if (skillResult.status === 'fulfilled') {
    skills.value = skillResult.value
  }
}

function skillCount(projectName: string): number {
  return skills.value.filter((skill) => skill.projects.includes(projectName)).length
}

async function reloadSkills(): Promise<void> {
  try {
    skills.value = await listSkills()
  } catch {
    // 关联保存成功后刷新失败不阻塞页面
  }
}

function openCreate(): void {
  editing.value = null
  formOpen.value = true
}

function openEdit(project: Project): void {
  editing.value = project
  formOpen.value = true
}

function closeForm(): void {
  if (saving.value) return
  formOpen.value = false
  editing.value = null
}

async function save(payload: ProjectPayload): Promise<void> {
  saving.value = true
  try {
    if (editing.value) {
      const updated = await updateProject(editing.value.name, payload)
      const index = projects.value.findIndex((item) => item.name === updated.name)
      if (index >= 0) projects.value[index] = updated
      show('已保存')
    } else {
      const created = await createProject(payload)
      projects.value = [...projects.value, created]
      show('已创建项目')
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

function askDelete(project: Project): void {
  pendingDelete.value = project
}

async function openProjectNotes(project: Project): Promise<void> {
  if (noteBusy.value) return
  noteBusy.value = project.name
  try {
    const notes = await listNotes()
    const todoNames = new Set(
      todos.value.filter((todo) => todo.project === project.name).map((todo) => todo.name))
    const matched = notes.filter((note) => note.project === project.name
      || note.todos.some((name) => todoNames.has(name)))
    const { noteName, reportName } = resolveRelatedNotes(notes, matched)
    if (reportName) {
      emit('openReports', reportName)
      return
    }
    emit('openNotes', {
      project: project.name,
      includeProjectTodos: true,
      noteName
    })
  } catch (err) {
    handleError(err)
  } finally {
    noteBusy.value = null
  }
}

function openProjectTodos(project: Project): void {
  emit('openTodos', { project: project.name })
}

function openProjectCommands(project: Project): void {
  emit('openCommands', { project: project.name })
}

function openProjectMenu(event: MouseEvent, project: Project): void {
  openContextMenu(event, [
    {
      label: '查看关联文档',
      icon: 'note',
      disabled: noteBusy.value !== null,
      onSelect: () => void openProjectNotes(project)
    },
    { label: '查看待办', icon: 'checklist', onSelect: () => openProjectTodos(project) },
    { label: '查看关联命令', icon: 'code', onSelect: () => openProjectCommands(project) },
    { label: '关联Skill', icon: 'module', onSelect: () => { skillsProject.value = project } },
    { label: 'AGENTS.md', icon: 'note', onSelect: () => { agentsProject.value = project } },
    { label: 'Git 历史', icon: 'code', onSelect: () => { gitProject.value = project } },
    { label: '编辑', icon: 'edit', onSelect: () => openEdit(project) },
    { divider: true, label: '' },
    {
      label: '复制项目名',
      icon: 'copy',
      onSelect: () => {
        void copyText(project.title).then((ok) => {
          show(ok ? '已复制项目名' : '复制失败')
        })
      }
    },
    { divider: true, label: '' },
    {
      label: '删除',
      icon: 'trash',
      danger: true,
      onSelect: () => askDelete(project)
    }
  ])
}

function openModuleChipMenu(event: MouseEvent, project: Project, moduleName: string): void {
  openContextMenu(event, [
    {
      label: '查看该标签待办',
      icon: 'filter',
      onSelect: () => emit('openTodos', { project: project.name, module: moduleName })
    },
    {
      label: '复制标签名',
      icon: 'copy',
      onSelect: () => {
        void copyText(moduleName).then((ok) => {
          show(ok ? '已复制标签名' : '复制失败')
        })
      }
    }
  ])
}

function openEmptyMenu(event: MouseEvent): void {
  openContextMenu(event, [
    { label: '新建项目', icon: 'plus', onSelect: openCreate }
  ])
}

async function onModuleRenamed(from: string, to: string): Promise<void> {
  const project = editing.value
  if (!project) return
  try {
    const updated = await renameModule(project.name, from, to)
    const index = projects.value.findIndex((item) => item.name === updated.name)
    if (index >= 0) projects.value[index] = updated
    todos.value = todos.value.map((todo) =>
      todo.project === project.name && todo.module === from ? { ...todo, module: to } : todo)
    persistCache()
    show('已重命名标签')
  } catch (err) {
    handleError(err)
  }
}

async function removeConfirmed(): Promise<void> {
  const project = pendingDelete.value
  if (!project) return
  pendingDelete.value = null
  try {
    await deleteProject(project.name)
    projects.value = projects.value.filter((item) => item.name !== project.name)
    persistCache()
    show('已删除项目')
  } catch (err) {
    handleError(err)
  }
}

onMounted(() => {
  void load({ silent: Boolean(cachedProjects) })
})
</script>

<template>
  <div class="ws-view">
    <ToolsToggle
      v-if="toolsCollapsed"
      v-model="keyword"
      :active="statusFilter !== ''"
      placeholder="搜索项目、标签或备注"
      search-label="搜索项目"
      @expand="toolsCollapsed = false"
    />
    <template v-if="!toolsCollapsed">
    <div class="ws-toolbar mb-4 flex flex-wrap items-center gap-2">
      <div class="relative min-w-[180px] flex-1 sm:max-w-[340px]">
        <svg
          class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-black/30 dark:text-white/30"
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden="true"
        >
          <circle cx="7" cy="7" r="4.5" stroke="currentColor" stroke-width="1.5" />
          <path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
        </svg>
        <Input v-model="keyword" class="ws-search pl-10" placeholder="搜索项目、标签或备注" />
      </div>
      <SearchSelect
        v-model="statusFilter"
        :options="statusOptions"
        aria-label="按项目状态筛选"
        class="w-[132px]"
      />
      <Button
        v-if="projects.length"
        variant="ghost"
        size="icon"
        class="rounded-full"
        :class="showFinished ? 'bg-[#007AFF]/[0.12] text-[#007AFF] dark:bg-[#0A84FF]/[0.20] dark:text-[#64B5FF]' : ''"
        :aria-label="showFinished ? '隐藏已归档项目' : '显示已归档项目'"
        :title="showFinished ? '隐藏已归档项目' : '显示已归档项目'"
        :aria-pressed="showFinished"
        @click="showFinished = !showFinished"
      >
        <svg v-if="showFinished" class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path
            d="M1.6 8s2.2-4.2 6.4-4.2S14.4 8 14.4 8s-2.2 4.2-6.4 4.2S1.6 8 1.6 8z"
            stroke="currentColor"
            stroke-width="1.3"
          />
          <circle cx="8" cy="8" r="1.9" stroke="currentColor" stroke-width="1.3" />
        </svg>
        <svg v-else class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path
            d="M1.6 8s2.2-4.2 6.4-4.2S14.4 8 14.4 8s-2.2 4.2-6.4 4.2S1.6 8 1.6 8z"
            stroke="currentColor"
            stroke-width="1.3"
          />
          <circle cx="8" cy="8" r="1.9" stroke="currentColor" stroke-width="1.3" />
          <path d="M3 13L13 3" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
        </svg>
      </Button>
      <Button variant="primary" class="ml-auto" @click="openCreate">
        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M8 3v10M3 8h10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
        </svg>
        新建项目
      </Button>
    </div>
    </template>

    <section
      v-if="error"
      class="ws-state ws-state-error flex flex-col items-center gap-2 rounded-[18px] border border-white/20 bg-white/[0.72] px-6 py-12 text-center backdrop-blur-xl dark:border-white/[0.08] dark:bg-[#1c1c1e]/70"
    >
      <p class="ws-state-title text-[15px] font-semibold">加载失败</p>
      <p class="ws-muted text-[13px] text-[#6e6e73] dark:text-[#98989d]">{{ error }}</p>
      <Button class="mt-2" @click="load">重试</Button>
    </section>

    <div v-else-if="loading" class="ws-skeleton flex flex-col gap-3" aria-label="正在加载">
      <div
        v-for="index in 3"
        :key="index"
        class="ws-skeleton-row h-40 animate-pulse rounded-[18px] bg-black/[0.05] dark:bg-white/[0.06]"
      ></div>
    </div>

    <section
      v-else-if="!filteredProjects.length"
      class="ws-state ws-empty flex flex-col items-center gap-2 rounded-[18px] border border-white/20 bg-white/[0.6] px-6 py-12 text-center backdrop-blur-xl dark:border-white/[0.08] dark:bg-[#1c1c1e]/50"
      @contextmenu.prevent.stop="openEmptyMenu($event)"
    >
      <p class="ws-state-title text-[15px] font-semibold">
        {{ hiddenProjectCount ? '已归档项目已隐藏' : (hasProjectFilters ? '没有匹配的项目' : '还没有项目') }}
      </p>
      <p class="ws-muted text-[13px] text-[#6e6e73] dark:text-[#98989d]">
        {{ hiddenProjectCount
          ? `当前筛选下有 ${hiddenProjectCount} 个已归档项目`
          : (hasProjectFilters ? '换个关键词或状态试试' : '把正在做的事建成项目，集中管理标签、状态和链接') }}
      </p>
      <Button v-if="hiddenProjectCount" class="mt-2" @click="showFinished = true">
        显示已归档项目
      </Button>
      <Button v-else-if="!hasProjectFilters" class="mt-2" variant="primary" @click="openCreate">
        新建项目
      </Button>
    </section>

    <div v-else class="grid grid-cols-1 gap-4 md:grid-cols-2">
      <article
        v-for="project in filteredProjects"
        :key="project.name"
        class="ws-project-card group cursor-pointer rounded-[18px] border border-white/20 bg-white/[0.72] p-5 shadow-[0_4px_24px_rgba(0,0,0,0.08)] backdrop-blur-xl saturate-[180%] transition-colors duration-200 ease-[var(--ws-ease)] hover:bg-white/[0.82] dark:border-white/[0.08] dark:bg-[#1c1c1e]/70 dark:hover:bg-[#1c1c1e]/85"
        @click="openEdit(project)"
        @contextmenu.prevent.stop="openProjectMenu($event, project)"
      >
        <header class="mb-3 flex items-start justify-between gap-2">
          <div class="min-w-0">
            <h3 class="truncate text-[16px] font-semibold tracking-[-0.01em]">{{ project.title }}</h3>
            <p class="mt-0.5 text-[12px] text-[#6e6e73] dark:text-[#98989d]">
              {{ statsOf(project.name).total }} 个待办 · {{ statsOf(project.name).open }} 个未完成<template
                v-if="statsOf(project.name).dismissed"
              > · {{ statsOf(project.name).dismissed }} 个不用处理</template>
            </p>
          </div>
          <div class="flex shrink-0 items-center opacity-100 transition-opacity lg:opacity-0 lg:group-hover:opacity-100">
            <Button
              variant="ghost"
              size="icon"
              :disabled="noteBusy !== null"
              :aria-label="`查看 ${project.title} 的关联文档`"
              title="查看关联文档"
              @click.stop="openProjectNotes(project)"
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
              :aria-label="`查看 ${project.title} 的待办`"
              title="查看待办"
              @click.stop="openProjectTodos(project)"
            >
              <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <rect x="2.5" y="2.5" width="11" height="11" rx="2.5" stroke="currentColor" stroke-width="1.4" />
                <path d="M5.5 8.2l1.8 1.8 3.2-3.6" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </Button>
            <Button
              variant="ghost"
              size="icon"
              :aria-label="`查看 ${project.title} 的命令`"
              title="查看关联命令"
              @click.stop="openProjectCommands(project)"
            >
              <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <rect x="2.5" y="3.5" width="11" height="9" rx="1.5" stroke="currentColor" stroke-width="1.4" />
                <path d="M5 6.5L7 8L5 9.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
                <path d="M8.5 9.5H11" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
              </svg>
            </Button>
            <Button
              variant="ghost"
              size="icon"
              :aria-label="`编辑 ${project.title} 的 AGENTS.md`"
              title="编辑 AGENTS.md"
              @click.stop="agentsProject = project"
            >
              <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M3.5 2.5h6l3 3v8h-9z" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" />
                <path d="M9.5 2.5v3h3" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" />
                <path d="M6 8.5L4.8 9.8 6 11M10 8.5l1.2 1.3L10 11" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </Button>
            <Button
              variant="ghost"
              size="icon"
              :aria-label="`查看 ${project.title} 的 Git 历史`"
              title="Git 历史"
              @click.stop="gitProject = project"
            >
              <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M4 3.5v9M4 7h5a3 3 0 003-3V3.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
                <circle cx="4" cy="3" r="1.5" stroke="currentColor" stroke-width="1.3" />
                <circle cx="4" cy="13" r="1.5" stroke="currentColor" stroke-width="1.3" />
                <circle cx="12" cy="3" r="1.5" stroke="currentColor" stroke-width="1.3" />
              </svg>
            </Button>
            <Button
              variant="ghost"
              size="icon"
              class="text-[#FF3B30]/75 hover:text-[#FF3B30]"
              aria-label="删除"
              title="删除"
              @click.stop="askDelete(project)"
            >
              <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path
                  d="M2.5 4.5h11M6.5 4.5V3h3v1.5M4 4.5l.6 8.5h6.8l.6-8.5"
                  stroke="currentColor"
                  stroke-width="1.4"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </Button>
          </div>
        </header>

        <div class="mb-3 flex flex-col items-start gap-1.5">
          <div class="flex flex-wrap items-center gap-1.5">
            <span
              class="ws-project-status-badge inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 text-[11px] font-medium"
              :class="projectStatusMeta(projectStatusOf(project)).badge"
            >
              <i
                class="h-1.5 w-1.5 rounded-full"
                :class="projectStatusMeta(projectStatusOf(project)).dot"
                aria-hidden="true"
              ></i>
              {{ projectStatusMeta(projectStatusOf(project)).label }}
            </span>
            <span
              v-if="project.source === 'AGENT'"
              class="ws-agent-tag inline-flex items-center gap-1 rounded-full bg-[#5E5CE6]/[0.10] px-2 py-1 text-[11px] font-medium text-[#5E5CE6] dark:bg-[#7D7AFF]/[0.18] dark:text-[#A5A2FF]"
              title="由 AI Agent 自动创建"
            >
              <svg class="h-3 w-3" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
                <path d="M8 1.8l1.2 3.2 3.2 1.2-3.2 1.2L8 10.6 6.8 7.4 3.6 6.2l3.2-1.2z" />
                <path d="M12.6 10.2l.6 1.6 1.6.6-1.6.6-.6 1.6-.6-1.6-1.6-.6 1.6-.6z" opacity=".7" />
              </svg>
              Agent 创建
            </span>
            <span
              v-if="project.reportExcluded"
              class="inline-flex items-center gap-1 rounded-full bg-black/[0.05] px-2 py-1 text-[11px] font-medium text-[#6e6e73] dark:bg-white/[0.08] dark:text-[#98989d]"
              title="不进入周报、月报与年终总结"
            >不参与汇报</span>
            <button
              type="button"
              class="inline-flex items-center gap-1 rounded-full px-2 py-1 text-[11px] font-medium transition-colors"
              :class="skillCount(project.name)
                ? 'bg-[#007AFF]/[0.10] text-[#0062CC] hover:bg-[#007AFF]/[0.16] dark:bg-[#0A84FF]/[0.16] dark:text-[#64B5FF] dark:hover:bg-[#0A84FF]/[0.24]'
                : 'bg-black/[0.04] text-[#6e6e73] hover:bg-black/[0.07] dark:bg-white/[0.06] dark:text-[#98989d] dark:hover:bg-white/[0.10]'"
              :aria-label="`管理 ${project.title} 的关联Skill`"
              @click.stop="skillsProject = project"
            >
              <svg class="h-3 w-3" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M8 2l1.2 3.1L12.3 6l-3.1 1.2L8 10.3 6.8 7.2 3.7 6l3.1-.9L8 2z" stroke="currentColor" stroke-width="1.2" stroke-linejoin="round" />
                <path d="M12.4 10.2l.5 1.3 1.3.5-1.3.5-.5 1.3-.5-1.3-1.3-.5 1.3-.5.5-1.3z" stroke="currentColor" stroke-width="1" stroke-linejoin="round" />
              </svg>
              Skill {{ skillCount(project.name) }}
            </button>
          </div>
          <ProjectTimeline :entries="project.statusHistory ?? []" />
        </div>

        <div
          v-if="project.modules.length"
          class="mb-3 flex min-w-0 flex-nowrap items-center gap-1.5 overflow-hidden"
          :title="modulesOf(project).join(' · ')"
          :style="{ maskImage: 'linear-gradient(to right, #000 90%, transparent)' }"
        >
          <span
            v-for="item in modulesOf(project)"
            :key="item"
            class="ws-project-module shrink-0 whitespace-nowrap rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] text-[#1d1d1f]/70 dark:bg-white/[0.08] dark:text-[#f5f5f7]/70"
            @contextmenu.prevent.stop="openModuleChipMenu($event, project, item)"
          >{{ item }}</span>
        </div>

        <p
          v-if="project.note"
          class="mb-2 line-clamp-2 text-[13px] text-[#6e6e73] dark:text-[#98989d]"
        >{{ project.note }}</p>

        <div v-if="project.links.length" class="flex flex-wrap gap-x-3 gap-y-1">
          <a
            v-for="link in project.links"
            :key="link"
            :href="safeHref(link)"
            target="_blank"
            rel="noopener noreferrer"
            class="max-w-full truncate text-[12px] font-medium text-[#007AFF] hover:underline dark:text-[#64B5FF]"
            @click.stop
            @contextmenu.stop
          >{{ link }}</a>
        </div>
      </article>
    </div>

    <ProjectAgentsDialog
      v-if="agentsProject"
      :project="agentsProject"
      :skills="skills"
      @close="agentsProject = null"
    />

    <ProjectSkillsDialog
      v-if="skillsProject"
      :project="skillsProject"
      :skills="skills"
      @close="skillsProject = null"
      @changed="reloadSkills"
    />

    <ProjectGitDialog
      v-if="gitProject"
      :project="gitProject"
      @close="gitProject = null"
      @unauthorized="emit('unauthorized')"
    />

    <ProjectForm
      v-if="formOpen"
      :project="editing"
      :saving="saving"
      @save="save"
      @renamed="onModuleRenamed"
      @close="closeForm"
    />

    <ConfirmDialog
      v-if="pendingDelete"
      title="删除项目"
      :message="`确定删除「${pendingDelete.title}」？项目下仍有待办时无法删除。`"
      confirm-text="删除"
      @confirm="removeConfirmed"
      @close="pendingDelete = null"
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
