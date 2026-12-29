<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { ApiError } from '../../shared/api'
import { createProject, deleteProject, listProjects, renameModule, syncProjectLocal, updateProject } from './api'
import { listCommands } from '../commands/api'
import { listNotes } from '../notes/api'
import { listSkills } from '../skills/api'
import { listTodos } from '../todos/api'
import { listApis } from '../apis/api'
import type { NoteSummary } from '../notes/types'
import type { ApiRequestSummary } from '../apis/types'
import type { Project, ProjectPayload } from './types'
import type { QuickCmd } from '../commands/types'
import type { SkillSummary } from '../skills/types'
import type { Todo } from '../todos/types'
import { PROJECT_STATUSES, projectStatusMeta, projectStatusOf } from './projectStatus'
import type { ProjectStatus } from './projectStatus'
import { copyText, messageOf, safeHref } from '../../shared/utils'
import { platformLabel, repoHref } from './repoPlatform'
import { isStandalone } from '../../shared/platform'
import { takeSearchTarget } from '../../shared/searchTarget'
import type { ApisTarget, CommandsTarget, DiagramsTarget, NotesTarget, TodosTarget } from '../../shared/searchTarget'
import { useToast } from '../../shared/lib/toast'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import SearchSelect from '../../shared/components/ui/SearchSelect.vue'
import ProjectForm from './ProjectForm.vue'
import ProjectAgentsDialog from './ProjectAgentsDialog.vue'
import ProjectSkillsDialog from './ProjectSkillsDialog.vue'
import ProjectGitDialog from './ProjectGitDialog.vue'
import ProjectWikiDialog from '../wiki/ProjectWikiDialog.vue'
import ProjectTimeline from './ProjectTimeline.vue'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import Toast from '../../shared/components/Toast.vue'
import ToolsToggle from '../../shared/components/ToolsToggle.vue'
import ContextMenu from '../../shared/components/ContextMenu.vue'
import { useContextMenu } from '../../shared/contextMenu'
import type { ContextMenuItem } from '../../shared/contextMenu'
import { toolsCollapsed } from '../../shared/collapse'
import { readCache, writeCache } from '../../shared/cache'
import { resolveRelatedNotes } from '../notes/relatedNotes'
import {
  MAX_PROJECT_CARD_BUTTONS,
  isProjectCardActionEnabled,
  projectCardOrder
} from './cardActions'
import type { ProjectCardActionKey } from './cardActions'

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
  openApis: [target: ApisTarget]
  openDiagrams: [target: DiagramsTarget]
  openReports: [noteName: string]
}>()
const props = withDefaults(defineProps<{ active?: boolean }>(), { active: true })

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
const wikiProject = ref<Project | null>(null)
const skills = ref<SkillSummary[]>([])
const notes = ref<NoteSummary[]>([])
const commands = ref<QuickCmd[]>([])
const apis = ref<ApiRequestSummary[]>([])
const saving = ref(false)
const pendingDelete = ref<Project | null>(null)
const noteBusy = ref<string | null>(null)
const { toast, show } = useToast()
const standalone = isStandalone()
const syncingLocal = ref('')

async function copyLocalPath(path: string): Promise<void> {
  if (!path) return
  const ok = await copyText(path)
  show(ok ? '已复制本地路径' : '复制失败')
}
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
  return [
    project.title,
    project.note ?? '',
    ...project.modules,
    ...project.tags,
    ...(project.environments ?? []).flatMap((item) => [item.name, item.url])
  ]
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
    applyWikiDeepLink(projectList)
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
  const [todoResult, skillResult, noteResult, commandResult, apiResult] = await Promise.allSettled([
    listTodos({ size: 500 }),
    listSkills(),
    listNotes(),
    listCommands(),
    listApis()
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
  if (noteResult.status === 'fulfilled') {
    notes.value = noteResult.value
  }
  if (commandResult.status === 'fulfilled') {
    commands.value = commandResult.value
  }
  if (apiResult.status === 'fulfilled') {
    apis.value = apiResult.value
  }
}

function projectTodoNames(projectName: string): Set<string> {
  return new Set(
    todos.value.filter((todo) => todo.project === projectName).map((todo) => todo.name)
  )
}

function hasProjectNotes(project: Project): boolean {
  const linkedTodos = projectTodoNames(project.name)
  return notes.value.some((note) => note.project === project.name
    || note.todos.some((name) => linkedTodos.has(name)))
}

function hasProjectCommands(project: Project): boolean {
  return commands.value.some((command) => command.project === project.name)
}

function hasProjectApis(project: Project): boolean {
  return apis.value.some((api) => api.project === project.name)
}

function hasProjectGit(project: Project): boolean {
  return (project.repos ?? []).length > 0
}

function hasProjectLocalDir(project: Project): boolean {
  return (project.repos ?? []).some((repo) => !!repo.localPath)
}

function cardActionsFor(project: Project): ProjectCardActionKey[] {
  const available = new Set<ProjectCardActionKey>(['agents'])
  if (hasProjectNotes(project)) available.add('notes')
  if (statsOf(project.name).total) available.add('todos')
  if (hasProjectCommands(project)) available.add('commands')
  if (hasProjectApis(project)) available.add('api')
  if (hasProjectLocalDir(project)) available.add('wiki')
  if (hasProjectGit(project)) available.add('git')
  return projectCardOrder.value
    .filter((key) => isProjectCardActionEnabled(key) && available.has(key))
    // 删除按钮固定占一个名额
    .slice(0, MAX_PROJECT_CARD_BUTTONS - 1)
}

function skillCount(projectName: string): number {
  return skills.value.filter((skill) => skill.projects.includes(projectName)).length
}

async function syncFromLocal(project: Project): Promise<void> {
  if (syncingLocal.value) return
  syncingLocal.value = project.name
  try {
    const result = await syncProjectLocal(project.name)
    const parts: string[] = []
    if (result.agents) parts.push('AGENTS')
    if (result.skills.length) parts.push(`${result.skills.length} 个技能`)
    show(parts.length ? `已同步 ${parts.join(' 和 ')}` : result.warnings[0] || '没有可同步的内容')
    await load({ silent: true })
  } catch (err) {
    show(messageOf(err))
  } finally {
    syncingLocal.value = ''
  }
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

function openProjectApis(project: Project): void {
  emit('openApis', { project: project.name })
}

function openProjectDiagrams(project: Project): void {
  emit('openDiagrams', { project: project.name })
}

function openProjectMenu(event: MouseEvent, project: Project): void {
  const items: ContextMenuItem[] = []
  if (hasProjectNotes(project)) {
    items.push({
      label: '查看关联文档',
      icon: 'note',
      disabled: noteBusy.value !== null,
      onSelect: () => void openProjectNotes(project)
    })
  }
  if (statsOf(project.name).total) {
    items.push({ label: '查看待办', icon: 'checklist', onSelect: () => openProjectTodos(project) })
  }
  if (hasProjectCommands(project)) {
    items.push({ label: '查看关联命令', icon: 'code', onSelect: () => openProjectCommands(project) })
  }
  items.push(
    { label: '查看 API 请求', icon: 'api', onSelect: () => openProjectApis(project) },
    { label: '查看关联图', icon: 'diagram', onSelect: () => openProjectDiagrams(project) }
  )
  if (hasProjectLocalDir(project)) {
    items.push({ label: '查看架构', icon: 'wiki', onSelect: () => { wikiProject.value = project } })
  }
  items.push({ divider: true, label: '' })
  items.push({ label: '关联Skill', icon: 'skill', onSelect: () => { skillsProject.value = project } })
  items.push({ label: 'AGENTS.md', icon: 'note', onSelect: () => { agentsProject.value = project } })
  if (standalone && (project.repos ?? []).some((repo) => !!repo.localPath)) {
    items.push({
      label: '从本地同步 AGENTS 和 Skill',
      icon: 'refresh',
      onSelect: () => void syncFromLocal(project)
    })
  }
  if (hasProjectGit(project)) {
    items.push({ label: 'Git 历史', icon: 'git', onSelect: () => { gitProject.value = project } })
  }
  items.push(
    { divider: true, label: '' },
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
  )
  openContextMenu(event, items)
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

function openLocalPathMenu(event: MouseEvent, path: string, name: string): void {
  if (!path) return
  openContextMenu(event, [
    { label: '复制本地路径', icon: 'copy', onSelect: () => void copyLocalPath(path) },
    {
      label: '复制仓库名',
      icon: 'title',
      onSelect: () => {
        void copyText(name).then((ok) => show(ok ? '已复制仓库名' : '复制失败'))
      }
    }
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

let wikiDeepLinkApplied = false

function applyWikiDeepLink(projectList: Project[]): void {
  if (wikiDeepLinkApplied) return
  const key = new URLSearchParams(window.location.search).get('wiki')
  if (!key) return
  wikiDeepLinkApplied = true
  const match = projectList.find((project) => project.name === key || project.title === key)
  if (match) wikiProject.value = match
}

function closeWiki(): void {
  wikiProject.value = null
  const url = new URL(window.location.href)
  url.searchParams.delete('wiki')
  url.searchParams.delete('slug')
  history.replaceState(history.state, '', url)
}

onMounted(() => {
  void load({ silent: Boolean(cachedProjects) })
})

watch(() => props.active, (active) => {
  if (active) void load({ silent: true })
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
        :class="showFinished ? 'bg-black/[0.06] text-[#18181b] dark:bg-[#ededed]/[0.20] dark:text-[#ededed]' : ''"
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
      class="ws-state ws-state-error flex flex-col items-center gap-2 rounded-xl border border-black/[0.08] bg-white px-6 py-12 text-center dark:border-white/[0.08] dark:bg-[#111111]"
    >
      <p class="ws-state-title text-[15px] font-semibold">加载失败</p>
      <p class="ws-muted text-[13px] text-[#52525b] dark:text-[#a1a1a1]">{{ error }}</p>
      <Button class="mt-2" @click="load">重试</Button>
    </section>

    <div v-else-if="loading" class="ws-skeleton flex flex-col gap-3" aria-label="正在加载">
      <div
        v-for="index in 3"
        :key="index"
        class="ws-skeleton-row h-40 animate-pulse rounded-xl bg-black/[0.05] dark:bg-white/[0.06]"
      ></div>
    </div>

    <section
      v-else-if="!filteredProjects.length"
      class="ws-state ws-empty flex flex-col items-center gap-2 rounded-xl border border-black/[0.08] bg-white px-6 py-12 text-center dark:border-white/[0.08] dark:bg-[#111111]/50"
      @contextmenu.prevent.stop="openEmptyMenu($event)"
    >
      <p class="ws-state-title text-[15px] font-semibold">
        {{ hiddenProjectCount ? '已归档项目已隐藏' : (hasProjectFilters ? '没有匹配的项目' : '还没有项目') }}
      </p>
      <p class="ws-muted text-[13px] text-[#52525b] dark:text-[#a1a1a1]">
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
        class="ws-project-card group cursor-pointer rounded-xl border border-black/[0.08] bg-white p-5 shadow-[0_1px_2px_rgba(0,0,0,0.04)] transition-colors duration-200 ease-[var(--ws-ease)] hover:bg-white dark:border-white/[0.08] dark:bg-[#111111] dark:hover:bg-[#111111]/85"
        @click="openEdit(project)"
        @contextmenu.prevent.stop="openProjectMenu($event, project)"
      >
        <header class="mb-3 flex items-start justify-between gap-2">
          <div class="min-w-0">
            <h3 class="truncate text-[16px] font-semibold tracking-[-0.01em]">{{ project.title }}</h3>
            <p class="mt-0.5 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
              {{ statsOf(project.name).total }} 个待办 · {{ statsOf(project.name).open }} 个未完成<template
                v-if="statsOf(project.name).dismissed"
              > · {{ statsOf(project.name).dismissed }} 个不用处理</template>
            </p>
          </div>
          <div class="flex shrink-0 items-center opacity-100 transition-opacity lg:opacity-0 lg:group-hover:opacity-100">
            <template v-for="action in cardActionsFor(project)" :key="action">
              <Button
                v-if="action === 'notes'"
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
                v-else-if="action === 'todos'"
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
                v-else-if="action === 'commands'"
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
                v-else-if="action === 'api'"
                variant="ghost"
                size="icon"
                :aria-label="`查看 ${project.title} 的 API 调试`"
                title="API 调试"
                @click.stop="openProjectApis(project)"
              >
                <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                  <path d="M6 2.5v3M10 2.5v3M4.5 5.5h7v2a3.5 3.5 0 01-7 0v-2z" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
                  <path d="M8 11v2.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
                </svg>
              </Button>
              <Button
                v-else-if="action === 'agents'"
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
                v-else-if="action === 'wiki'"
                variant="ghost"
                size="icon"
                :aria-label="`查看 ${project.title} 的 Wiki`"
                title="项目 Wiki"
                @click.stop="wikiProject = project"
              >
                <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                  <rect x="2.5" y="2.5" width="4.5" height="4" rx="1" stroke="currentColor" stroke-width="1.3" />
                  <rect x="9" y="2.5" width="4.5" height="4" rx="1" stroke="currentColor" stroke-width="1.3" />
                  <rect x="2.5" y="9.5" width="4.5" height="4" rx="1" stroke="currentColor" stroke-width="1.3" />
                  <rect x="9" y="9.5" width="4.5" height="4" rx="1" stroke="currentColor" stroke-width="1.3" />
                  <path d="M7 4.5h2M4.75 6.5v3M11.25 6.5v3" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" />
                </svg>
              </Button>
              <Button
                v-else-if="action === 'git'"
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
            </template>
            <Button
              variant="ghost"
              size="icon"
              class="text-[#dc2626]/75 hover:text-[#dc2626]"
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
              v-for="tag in project.tags"
              :key="tag"
              class="ws-project-tag inline-flex items-center gap-1 rounded-full bg-[#2563eb]/[0.08] px-2 py-1 text-[11px] font-medium text-[#1d4ed8] dark:bg-[#60a5fa]/[0.16] dark:text-[#93c5fd]"
              :title="tag === '工作' ? '参与周报 / 月报 / 年终总结' : '项目标签'"
            >{{ tag }}</span>
            <button
              type="button"
              class="inline-flex items-center gap-1 rounded-full px-2 py-1 text-[11px] font-medium transition-colors"
              :class="skillCount(project.name)
                ? 'bg-black/[0.06] text-[#18181b] hover:bg-[#18181b]/[0.16] dark:bg-white/[0.10] dark:text-[#ededed] dark:hover:bg-[#ededed]/[0.24]'
                : 'bg-black/[0.04] text-[#52525b] hover:bg-black/[0.07] dark:bg-white/[0.06] dark:text-[#a1a1a1] dark:hover:bg-white/[0.10]'"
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
            class="ws-project-module shrink-0 whitespace-nowrap rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] text-[#18181b]/70 dark:bg-white/[0.08] dark:text-[#ededed]/70"
            @contextmenu.prevent.stop="openModuleChipMenu($event, project, item)"
          >{{ item }}</span>
        </div>

        <p
          v-if="project.note"
          class="mb-2 line-clamp-2 text-[13px] text-[#52525b] dark:text-[#a1a1a1]"
        >{{ project.note }}</p>

        <div v-if="project.repos?.length" class="mb-2 flex flex-wrap items-center gap-1.5">
          <template v-for="repo in project.repos" :key="repo.id">
            <a
              v-if="repoHref(repo.url)"
              :href="repoHref(repo.url)!"
              target="_blank"
              rel="noopener noreferrer"
              class="inline-flex max-w-full items-center gap-1 truncate rounded-md bg-black/[0.05] px-2 py-0.5 text-[11px] font-medium text-[#18181b]/80 transition-colors hover:bg-black/[0.08] dark:bg-white/[0.08] dark:text-[#ededed]/80 dark:hover:bg-white/[0.12]"
              :title="repo.url || repo.name"
              @click.stop
            >
              <svg class="h-3 w-3 shrink-0" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M6 4.5L2.5 8 6 11.5M10 4.5L13.5 8 10 11.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
              <span class="truncate">{{ repo.name || platformLabel(repo.platform) }}</span>
            </a>
            <span
              v-else
              class="inline-flex max-w-full items-center gap-1 truncate rounded-md bg-black/[0.05] px-2 py-0.5 text-[11px] font-medium text-[#18181b]/70 dark:bg-white/[0.08] dark:text-[#ededed]/70"
            >{{ repo.name || '未命名仓库' }}</span>
          </template>
        </div>

        <div v-if="standalone && (project.repos ?? []).some((repo) => repo.localPath)" class="mb-2 flex flex-col gap-0.5">
          <button
            v-for="repo in project.repos"
            v-show="repo.localPath"
            :key="`local-${repo.id}`"
            type="button"
            class="max-w-full truncate text-left font-mono text-[11px] text-[#52525b] transition-colors hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]"
            :title="repo.localPath || ''"
            @click.stop="copyLocalPath(repo.localPath || '')"
            @contextmenu.prevent.stop="openLocalPathMenu($event, repo.localPath || '', repo.name || platformLabel(repo.platform))"
          >{{ repo.localPath }}</button>
        </div>

        <div v-if="(project.environments ?? []).some((env) => env.url)" class="flex flex-wrap items-center gap-1.5">
          <a
            v-for="env in project.environments.filter((item) => item.url)"
            :key="`${env.name}-${env.url}`"
            :href="safeHref(env.url)"
            target="_blank"
            rel="noopener noreferrer"
            class="inline-flex max-w-full items-center gap-1 rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] font-medium text-[#52525b] transition-colors hover:bg-black/[0.08] hover:text-[#18181b] dark:bg-white/[0.08] dark:text-[#a1a1a1] dark:hover:bg-white/[0.12] dark:hover:text-[#ededed]"
            :title="env.url"
            @click.stop
          >
            <span class="max-w-[120px] truncate">{{ env.name }}</span>
            <svg class="h-3 w-3 shrink-0 opacity-50" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M6 3.5h6.5V10" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" />
              <path d="M12.5 3.5L7.5 8.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
            </svg>
          </a>
        </div>
      </article>
    </div>

    <ProjectAgentsDialog
      v-if="agentsProject"
      :project="agentsProject"
      :skills="skills"
      @close="agentsProject = null"
      @synced="load({ silent: true })"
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

    <ProjectWikiDialog
      v-if="wikiProject"
      :project="wikiProject"
      @close="closeWiki"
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
