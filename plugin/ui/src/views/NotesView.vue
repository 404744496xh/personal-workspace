<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  ApiError,
  createNote,
  deleteNote,
  generateNoteSummary,
  getNote,
  linkNotePost,
  listNoteTemplates,
  listNotes,
  listProjects,
  listTodos,
  updateNote,
  updateProject
} from '../api'
import { createPostDraft, openPostEditor, updatePostContent, updatePostTitle } from '../articles'
import { markdownToHtml } from '../vditor'
import type { Note, NotePayload, NoteSummary, NoteTemplate, Project, Todo } from '../types'
import { PROJECT_STATUSES, projectStatusMeta, projectStatusOf } from '../projectStatus'
import { copyText, excerpt, formatDateTime, messageOf } from '../utils'
import { isReportDocument } from '../reportDocs'
import { takeNotesTarget, takeSearchTarget, setSearchTarget } from '../searchTarget'
import type { TodosTarget } from '../searchTarget'
import { useToast } from '../lib/toast'
import Button from '../components/ui/Button.vue'
import Input from '../components/ui/Input.vue'
import SearchSelect from '../components/ui/SearchSelect.vue'
import NoteEditor from '../components/NoteEditor.vue'
import NoteTemplatesDialog from '../components/NoteTemplatesDialog.vue'
import PostImportDialog from '../components/PostImportDialog.vue'
import ConfirmDialog from '../components/ConfirmDialog.vue'
import Toast from '../components/Toast.vue'
import ToolsToggle from '../components/ToolsToggle.vue'
import ContextMenu from '../components/ContextMenu.vue'
import { useContextMenu } from '../contextMenu'
import type { ContextMenuItem } from '../contextMenu'
import { toolsCollapsed } from '../collapse'
import { readCache, writeCache } from '../cache'
import { DEFAULT_NOTE_TEMPLATES } from '../noteTemplates'
import { preloadMermaidScript } from '../mermaidTheme'

const cachedNotes = readCache<NoteSummary[]>('notes')
const cachedProjects = readCache<Project[]>('projects')
const cachedTodos = readCache<{ items: Todo[]; total: number }>('todos')

const emit = defineEmits<{
  unauthorized: []
  openProjects: [title: string]
  openTodos: [target: TodosTarget]
}>()

const target = takeNotesTarget()
const targetProjectAccepted = Boolean(target?.project
  && (cachedProjects ?? []).some((project) =>
    project.name === target.project && projectStatusOf(project) === 'ARCHIVED'))
const showFinished = ref(targetProjectAccepted)
let targetVisibilityApplied = targetProjectAccepted || !target?.project
const notes = ref<NoteSummary[]>((cachedNotes ?? []).filter((note) => !isReportDocument(note.title)))
const projects = ref<Project[]>(cachedProjects ?? [])
const todos = ref<Todo[]>(cachedTodos?.items ?? [])
const keyword = ref(takeSearchTarget())
const projectFilter = ref(
  target?.project !== undefined ? (target.project === '' ? '__none__' : target.project) : ''
)
const moduleFilter = ref(
  target?.module !== undefined ? (target.module === '' ? '__none__' : target.module) : ''
)
const todoFilter = ref(target?.todo ?? '')
const projectStatus = ref('')
const includeProjectTodos = ref(target?.includeProjectTodos === true)
const pendingNoteName = ref(target?.noteName ?? null)
const pendingCreate = ref(target?.create === true)
const loading = ref(!cachedNotes)
const error = ref('')

const editorOpen = ref(false)
const editing = ref<Note | null>(null)
const opening = ref(false)
const createDefaults = ref<{ project?: string; module?: string; todo?: string }>({})
const saving = ref(false)
const pendingDelete = ref<NoteSummary | null>(null)
const noteTemplates = ref<NoteTemplate[]>(DEFAULT_NOTE_TEMPLATES.map((template) => ({ ...template })))
const templatesOpen = ref(false)
const importOpen = ref(false)
const moreOpen = ref(false)
const moreMenuRef = ref<HTMLElement | null>(null)
const exporting = ref(false)
const { toast, show } = useToast()
const { menu: contextMenu, open: openContextMenu } = useContextMenu()

const sortedNotes = computed(() => [...notes.value].sort((left, right) =>
  (right.updatedAt ?? '').localeCompare(left.updatedAt ?? '')))

const linkedPosts = computed(() =>
  notes.value
    .map((note) => note.post)
    .filter((post): post is string => Boolean(post)))

function projectTitleOf(name: string | null): string {
  if (!name) return ''
  return projects.value.find((project) => project.name === name)?.title ?? ''
}

function noteModuleOf(note: NoteSummary): string {
  if (!note.module) return ''
  const project = note.project
    ? projects.value.find((item) => item.name === note.project)
    : undefined
  return project?.modules.includes(note.module) ? note.module : ''
}

function linkedTodoNames(note: NoteSummary): string[] {
  return note.todos.filter((name) => todos.value.some((todo) => todo.name === name))
}

function todoTitleOf(name: string): string {
  return todos.value.find((todo) => todo.name === name)?.title ?? ''
}

const moduleOptions = computed(() => {
  if (projectFilter.value && projectFilter.value !== '__none__') {
    return projects.value.find((project) => project.name === projectFilter.value)?.modules ?? []
  }
  return [...new Set(projects.value.flatMap((project) => project.modules))]
})

const todoProjectOf = computed(() =>
  new Map(todos.value.map((todo) => [todo.name, todo.project])))

const todoOptions = computed(() =>
  todos.value.filter((todo) => {
    if (projectFilter.value && projectFilter.value !== '__none__'
      && (todo.project ?? '') !== projectFilter.value) {
      return false
    }
    if (moduleFilter.value && moduleFilter.value !== '__none__'
      && (todo.module ?? '') !== moduleFilter.value) {
      return false
    }
    return true
  })
)

const projectOptions = computed(() => [
  { value: '', label: '全部项目' },
  { value: '__none__', label: '未关联项目' },
  ...projects.value.map((project) => ({ value: project.name, label: project.title }))
])

const projectStatusOptions = [
  { value: '', label: '全部状态' },
  ...PROJECT_STATUSES.map((item) => ({ value: item.value, label: item.label }))
]

const moduleSelectOptions = computed(() => [
  { value: '', label: '全部标签' },
  { value: '__none__', label: '未分标签' },
  ...moduleOptions.value.map((item) => ({ value: item, label: item }))
])

const projectStatusMap = computed(() =>
  new Map(projects.value.map((project) => [project.name, projectStatusOf(project)])))
const acceptedProjectNames = computed(() => new Set(
  projects.value
    .filter((project) => projectStatusOf(project) === 'ARCHIVED')
    .map((project) => project.name)))

const hasFilters = computed(() => keyword.value.trim() !== ''
  || projectFilter.value !== '' || projectStatus.value !== ''
  || moduleFilter.value !== '' || todoFilter.value !== '')
const hasHiddenFilters = computed(() => projectFilter.value !== ''
  || projectStatus.value !== '' || moduleFilter.value !== '' || todoFilter.value !== '')

function matchesFilters(note: NoteSummary): boolean {
  if (projectFilter.value) {
    if (projectFilter.value === '__none__') {
      if (note.project) return false
    } else if (note.project !== projectFilter.value) {
      // 项目跳转时把关联到该项目下待办的文档也算进来
      const sameProjectTodo = note.todos.some(
        (name) => todoProjectOf.value.get(name) === projectFilter.value)
      if (!includeProjectTodos.value || !sameProjectTodo) return false
    }
  }
  if (projectStatus.value) {
    const status = note.project ? projectStatusMap.value.get(note.project) : undefined
    if (status == null || status !== projectStatus.value) return false
  }
  if (moduleFilter.value) {
    const module = noteModuleOf(note)
    if (moduleFilter.value === '__none__') {
      if (module) return false
    } else if (module !== moduleFilter.value) {
      return false
    }
  }
  if (todoFilter.value && !note.todos.includes(todoFilter.value)) {
    return false
  }
  return true
}

const hiddenNoteCount = computed(() => showFinished.value
  ? 0
  : notes.value.filter((note) => note.project
    && acceptedProjectNames.value.has(note.project) && matchesFilters(note)).length)

const filteredNotes = computed(() =>
  sortedNotes.value.filter((note) => {
    if (!showFinished.value && note.project
      && acceptedProjectNames.value.has(note.project)) return false
    return matchesFilters(note)
  }))

interface DocumentGroup {
  key: string
  title: string
  status: string | null
  notes: NoteSummary[]
}

const documentGroups = computed<DocumentGroup[]>(() => {
  const map = new Map<string, NoteSummary[]>()
  for (const note of filteredNotes.value) {
    const key = note.project ?? ''
    const list = map.get(key) ?? []
    list.push(note)
    map.set(key, list)
  }
  const groups: DocumentGroup[] = [...map.entries()].map(([key, notes]) => {
    const project = key ? projects.value.find((item) => item.name === key) : undefined
    return {
      key,
      title: project?.title ?? (key ? '原项目已删除' : '未分类'),
      status: project ? projectStatusOf(project) : null,
      notes
    }
  })
  groups.sort((left, right) => {
    if (!left.key) return 1
    if (!right.key) return -1
    return right.notes.length - left.notes.length
      || left.title.localeCompare(right.title)
  })
  return groups
})

let searchTimer: ReturnType<typeof setTimeout> | undefined
let searchSeq = 0

async function searchNotes(): Promise<void> {
  const seq = ++searchSeq
  const term = keyword.value.trim()
  try {
    const noteList = await listNotes(term || undefined)
    if (seq !== searchSeq) return
    notes.value = noteList.filter((note) => !isReportDocument(note.title))
    if (!term) writeCache('notes', notes.value)
  } catch (err) {
    if (seq !== searchSeq) return
    handleError(err)
  }
}

watch(keyword, () => {
  if (searchTimer) window.clearTimeout(searchTimer)
  searchTimer = window.setTimeout(() => {
    void searchNotes()
  }, 250)
})

watch(toolsCollapsed, (collapsed) => {
  if (collapsed) moreOpen.value = false
})

watch(projectFilter, () => {
  includeProjectTodos.value = false
  if (moduleFilter.value && moduleFilter.value !== '__none__'
    && !moduleOptions.value.includes(moduleFilter.value)) {
    moduleFilter.value = ''
  }
  if (todoFilter.value && !todoOptions.value.some((todo) => todo.name === todoFilter.value)) {
    todoFilter.value = ''
  }
})

watch(moduleFilter, () => {
  if (todoFilter.value && !todoOptions.value.some((todo) => todo.name === todoFilter.value)) {
    todoFilter.value = ''
  }
})

function clearFilters(): void {
  keyword.value = ''
  projectFilter.value = ''
  projectStatus.value = ''
  moduleFilter.value = ''
  todoFilter.value = ''
  includeProjectTodos.value = false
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
    const [noteList, projectList, todoList, templateResponse] = await Promise.all([
      listNotes(keyword.value.trim() || undefined),
      listProjects(),
      listTodos({ size: 500 }),
      listNoteTemplates().catch(() => null)
    ])
    notes.value = noteList.filter((note) => !isReportDocument(note.title))
    projects.value = projectList
    if (!targetVisibilityApplied) {
      targetVisibilityApplied = true
      showFinished.value = projectList.some((project) =>
        project.name === target?.project && projectStatusOf(project) === 'ARCHIVED')
    }
    todos.value = todoList.items
    if (templateResponse?.templates) {
      noteTemplates.value = templateResponse.templates
    }
    writeCache('notes', notes.value)
    writeCache('projects', projectList)
    writeCache('todos', { items: todoList.items, total: todoList.total })
    if (pendingCreate.value) {
      pendingCreate.value = false
      openCreateFromTarget()
    } else if (pendingNoteName.value) {
      const note = noteList.find((item) => item.name === pendingNoteName.value)
      pendingNoteName.value = null
      if (note) void openEdit(note)
    }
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

function openCreate(): void {
  const project = projectFilter.value && projectFilter.value !== '__none__'
    ? projectFilter.value
    : ''
  createDefaults.value = {
    project: project || undefined,
    module: project && moduleFilter.value && moduleFilter.value !== '__none__'
      ? moduleFilter.value
      : undefined,
    todo: todoFilter.value || undefined
  }
  editing.value = null
  editorOpen.value = true
}

function openCreateFromTarget(): void {
  const todo = target?.todo
    ? todos.value.find((item) => item.name === target.todo)
    : undefined
  createDefaults.value = {
    project: target?.project || todo?.project || undefined,
    module: target?.module ?? todo?.module ?? undefined,
    todo: target?.todo || undefined
  }
  editing.value = null
  editorOpen.value = true
}

function sanitizeNote(note: Note): Note {
  const project = note.project
    ? projects.value.find((item) => item.name === note.project)
    : undefined
  return {
    ...note,
    module: note.module && project?.modules.includes(note.module) ? note.module : null,
    todos: note.todos.filter((name) => todos.value.some((todo) => todo.name === name))
  }
}

function openEdit(note: NoteSummary): void {
  if (opening.value) return
  opening.value = true
  void getNote(note.name)
    .then((full) => {
      createDefaults.value = {}
      if (full.summary) summarySource.set(full.name, full.content)
      editing.value = sanitizeNote(full)
      editorOpen.value = true
    })
    .catch(handleError)
    .finally(() => {
      opening.value = false
    })
}

function toSummary(note: Note): NoteSummary {
  return {
    name: note.name,
    title: note.title,
    excerpt: excerpt(note.content, 220),
    summary: note.summary,
    tags: note.tags,
    project: note.project,
    module: note.module,
    todos: note.todos,
    updatedAt: note.updatedAt,
    post: note.post
  }
}

function notePayload(note: Note): NotePayload {
  return {
    title: note.title,
    content: note.content,
    summary: note.summary,
    tags: note.tags,
    project: note.project,
    module: note.module,
    todos: note.todos
  }
}

function applyNoteRecord(note: Note): void {
  const summary = toSummary(note)
  const index = notes.value.findIndex((item) => item.name === note.name)
  if (index >= 0) notes.value[index] = summary
  else notes.value = [summary, ...notes.value]
  if (editing.value?.name === note.name) editing.value = note
  writeCache('notes', notes.value)
}

function onImported(note: Note, updated: boolean): void {
  applyNoteRecord(note)
  createDefaults.value = {}
  editing.value = note
  editorOpen.value = true
  show(updated ? '已更新文档' : '已导入文档')
}

function closeEditor(): void {
  if (saving.value) return
  editorOpen.value = false
  editing.value = null
}

function applyTemplates(templates: NoteTemplate[]): void {
  noteTemplates.value = templates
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
  writeCache('projects', projects.value)
}

async function persist(payload: NotePayload): Promise<boolean> {
  if (saving.value) return false
  saving.value = true
  try {
    await ensureProjectModule(payload.project ?? null, payload.module ?? null)
    if (editing.value) {
      const updated = await updateNote(editing.value.name, payload)
      const index = notes.value.findIndex((item) => item.name === updated.name)
      if (index >= 0) notes.value[index] = toSummary(updated)
      editing.value = updated
      scheduleAutoSummary(updated)
    } else {
      const created = await createNote(payload)
      notes.value = [toSummary(created), ...notes.value]
      editing.value = created
      scheduleAutoSummary(created)
    }
    writeCache('notes', notes.value)
    return true
  } catch (err) {
    handleError(err)
    return false
  } finally {
    saving.value = false
  }
}

async function removeConfirmed(): Promise<void> {
  const note = pendingDelete.value
  if (!note) return
  pendingDelete.value = null
  try {
    await deleteNote(note.name)
    notes.value = notes.value.filter((item) => item.name !== note.name)
    writeCache('notes', notes.value)
    show('已删除文档')
  } catch (err) {
    handleError(err)
  }
}

const todoMenuNote = ref<string | null>(null)

function jumpToProject(note: NoteSummary): void {
  const title = projectTitleOf(note.project)
  if (title) emit('openProjects', title)
}

function openLinkedPostFromCard(note: NoteSummary): void {
  if (note.post) openPostEditor(note.post)
}

function jumpToModule(note: NoteSummary): void {
  const module = noteModuleOf(note)
  if (!note.project || !module) return
  emit('openTodos', {
    project: note.project,
    module
  })
}

function jumpToTodo(note: NoteSummary, name: string): void {
  todoMenuNote.value = null
  const title = todoTitleOf(name)
  if (!title) {
    jumpToModule(note)
    return
  }
  setSearchTarget(title)
  emit('openTodos', { status: 'ALL' })
}

function toggleTodoMenu(name: string): void {
  todoMenuNote.value = todoMenuNote.value === name ? null : name
}

function copyFromMenu(text: string, label: string): void {
  void copyText(text).then((ok) => {
    show(ok ? label : '复制失败')
  })
}

function safeFileName(title: string): string {
  return (title.replace(/[\\/:*?"<>|]/g, '_').trim() || 'note').slice(0, 80)
}

async function exportNoteMarkdown(note: NoteSummary): Promise<void> {
  try {
    const full = await getNote(note.name)
    const url = URL.createObjectURL(
      new Blob([full.content ?? ''], { type: 'text/markdown;charset=utf-8' }))
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `${safeFileName(note.title)}.md`
    anchor.click()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    show('已导出 Markdown')
  } catch (err) {
    handleError(err)
  }
}

async function linkNoteWithRetry(note: Note, postName: string): Promise<Note> {
  try {
    return await linkNotePost(note.name, notePayload(note), postName)
  } catch (err) {
    if (!(err instanceof ApiError) || err.status !== 409) throw err
    await new Promise((resolve) => window.setTimeout(resolve, 300))
    return linkNotePost(note.name, notePayload(note), postName)
  }
}

async function exportNoteToPost(note: Note): Promise<void> {
  if (exporting.value) return
  if (!note.title.trim()) {
    show('请先填写文档标题')
    return
  }
  if (!note.content.trim()) {
    show('文档正文为空，无法导出')
    return
  }
  exporting.value = true
  if (!editorOpen.value) show('正在存为草稿…')
  try {
    const html = await markdownToHtml(note.content)
    let postName = note.post ?? ''
    let created = false
    if (postName) {
      const result = await updatePostContent(postName, note.content, html)
      if (result === 'missing') postName = ''
    }
    if (!postName) {
      postName = await createPostDraft(note.title, note.content, html)
      created = true
    }
    // 先建立关联再改标题：即使标题更新失败，重试也不会再建一篇文章
    applyNoteRecord(await linkNoteWithRetry(note, postName))
    if (!created) {
      const result = await updatePostTitle(postName, note.title)
      if (result === 'missing') {
        postName = await createPostDraft(note.title, note.content, html)
        applyNoteRecord(await linkNoteWithRetry(note, postName))
        show('文章已删除，已新建草稿')
        return
      }
    }
    show(created ? '已存为文章草稿' : '已更新文章草稿')
  } catch (err) {
    handleError(err)
  } finally {
    exporting.value = false
  }
}

function exportFromEditor(): void {
  const note = editing.value
  if (note) void exportNoteToPost(note)
}

async function exportPostFromCard(note: NoteSummary): Promise<void> {
  if (exporting.value) return
  try {
    const full = await getNote(note.name)
    await exportNoteToPost(full)
  } catch (err) {
    handleError(err)
  }
}

const summaryBusy = ref<string | null>(null)
// 记录生成摘要时使用的正文，用于判断编辑后是否需要自动更新
const summarySource = new Map<string, string>()
const autoTimers = new Map<string, number>()
const lastAutoAttempt = new Map<string, number>()
const AUTO_SUMMARY_IDLE_MS = 30_000
const AUTO_SUMMARY_COOLDOWN_MS = 2 * 60_000

function applySummary(name: string, summary: string, content: string): void {
  summarySource.set(name, content)
  lastAutoAttempt.set(name, Date.now())
  notes.value = notes.value.map((item) => item.name === name ? { ...item, summary } : item)
}

function scheduleAutoSummary(note: Note): void {
  if (!note.content.trim()) return
  window.clearTimeout(autoTimers.get(note.name))
  autoTimers.set(note.name, window.setTimeout(() => {
    autoTimers.delete(note.name)
    void autoSummarize(note.name)
  }, AUTO_SUMMARY_IDLE_MS))
}

async function autoSummarize(name: string): Promise<void> {
  if (summaryBusy.value) {
    autoTimers.set(name, window.setTimeout(() => {
      autoTimers.delete(name)
      void autoSummarize(name)
    }, 15_000))
    return
  }
  if (Date.now() - (lastAutoAttempt.get(name) ?? 0) < AUTO_SUMMARY_COOLDOWN_MS) {
    const wait = AUTO_SUMMARY_COOLDOWN_MS - (Date.now() - (lastAutoAttempt.get(name) ?? 0))
    autoTimers.set(name, window.setTimeout(() => {
      autoTimers.delete(name)
      void autoSummarize(name)
    }, wait + 1000))
    return
  }
  try {
    const full = await getNote(name)
    if (!full.content.trim()) return
    if (full.summary && summarySource.get(name) === full.content) return
    lastAutoAttempt.set(name, Date.now())
    summaryBusy.value = name
    const result = await generateNoteSummary({
      title: full.title,
      content: full.content,
      note: name
    })
    applySummary(name, result.summary, full.content)
  } catch {
    // 自动生成失败保持静默，等下次编辑或手动生成
  } finally {
    if (summaryBusy.value === name) summaryBusy.value = null
  }
}

async function generateSummaryFor(note: NoteSummary): Promise<void> {
  if (summaryBusy.value) return
  summaryBusy.value = note.name
  try {
    window.clearTimeout(autoTimers.get(note.name))
    const full = await getNote(note.name)
    const result = await generateNoteSummary({
      title: full.title,
      content: full.content,
      note: note.name
    })
    applySummary(note.name, result.summary, full.content)
    show('已生成 AI 摘要')
  } catch (err) {
    handleError(err)
  } finally {
    summaryBusy.value = null
  }
}

async function generateSummaryFromEditor(payload: { title: string; content: string }): Promise<void> {
  const note = editing.value
  if (!note?.name) {
    show('请先保存文档，再生成摘要')
    return
  }
  if (summaryBusy.value) return
  summaryBusy.value = note.name
  try {
    window.clearTimeout(autoTimers.get(note.name))
    const result = await generateNoteSummary({
      title: payload.title || note.title,
      content: payload.content,
      note: note.name
    })
    applySummary(note.name, result.summary, payload.content)
    show('已生成 AI 摘要')
  } catch (err) {
    handleError(err)
  } finally {
    summaryBusy.value = null
  }
}

function openNoteMenu(event: MouseEvent, note: NoteSummary): void {
  const items: ContextMenuItem[] = [
    { label: '打开编辑', icon: 'edit', onSelect: () => openEdit(note) },
    { label: '复制标题', icon: 'title', onSelect: () => copyFromMenu(note.title, '已复制标题') }
  ]
  if (note.excerpt) {
    items.push({
      label: '复制摘要',
      icon: 'copy',
      onSelect: () => copyFromMenu(note.excerpt, '已复制摘要')
    })
  }
  items.push({
    label: '导出 Markdown',
    icon: 'download',
    onSelect: () => void exportNoteMarkdown(note)
  })
  items.push({
    label: note.post ? '更新文章草稿' : '存为文章草稿',
    icon: 'link',
    disabled: exporting.value,
    onSelect: () => void exportPostFromCard(note)
  })
  if (note.post) {
    items.push({
      label: '打开关联文章',
      icon: 'open',
      onSelect: () => openLinkedPostFromCard(note)
    })
  }
  items.push({
    label: note.summary ? '重新生成 AI 摘要' : 'AI 生成摘要',
    icon: 'sparkle',
    disabled: summaryBusy.value !== null,
    onSelect: () => void generateSummaryFor(note)
  })
  const linkedTodos = linkedTodoNames(note)
  const hasTargets = Boolean(
    (note.project && projectTitleOf(note.project)) || noteModuleOf(note) || linkedTodos.length)
  if (hasTargets) items.push({ divider: true, label: '' })
  if (note.project && projectTitleOf(note.project)) {
    items.push({ label: '打开项目', icon: 'folder', onSelect: () => jumpToProject(note) })
  }
  if (noteModuleOf(note)) {
    items.push({ label: '查看标签待办', icon: 'filter', onSelect: () => jumpToModule(note) })
  }
  for (const name of linkedTodos) {
    items.push({
      label: `待办 · ${todoTitleOf(name) || '已删除'}`,
      icon: 'checklist',
      onSelect: () => jumpToTodo(note, name)
    })
  }
  items.push(
    { divider: true, label: '' },
    {
      label: '删除',
      icon: 'trash',
      danger: true,
      onSelect: () => {
        pendingDelete.value = note
      }
    }
  )
  openContextMenu(event, items)
}

function openEmptyMenu(event: MouseEvent): void {
  openContextMenu(event, [
    { label: '新建文档', icon: 'plus', onSelect: openCreate },
    { label: '管理文档模板', icon: 'note', onSelect: () => { templatesOpen.value = true } }
  ])
}

function closeFloatingMenus(event: MouseEvent): void {
  const element = event.target as Element | null
  if (!element?.closest?.('.ws-note-todo-wrap')) todoMenuNote.value = null
  if (moreOpen.value
    && !(event.target instanceof Node && moreMenuRef.value?.contains(event.target))) {
    moreOpen.value = false
  }
}

function closeTodoMenuOnEscape(event: KeyboardEvent): void {
  if (event.key !== 'Escape') return
  todoMenuNote.value = null
  moreOpen.value = false
}

onMounted(() => {
  void load({ silent: Boolean(cachedNotes) })
  preloadMermaidScript()
  document.addEventListener('mousedown', closeFloatingMenus)
  window.addEventListener('keydown', closeTodoMenuOnEscape)
})

onUnmounted(() => {
  if (searchTimer) window.clearTimeout(searchTimer)
  document.removeEventListener('mousedown', closeFloatingMenus)
  window.removeEventListener('keydown', closeTodoMenuOnEscape)
})
</script>

<template>
  <div class="ws-view" :class="editorOpen ? 'ws-view-editor' : ''">
    <NoteTemplatesDialog
      v-if="templatesOpen"
      :templates="noteTemplates"
      @close="templatesOpen = false"
      @change="applyTemplates"
    />

    <PostImportDialog
      v-if="importOpen"
      :linked-posts="linkedPosts"
      @close="importOpen = false"
      @imported="onImported"
    />

    <NoteEditor
      v-if="editorOpen"
      :note="editing"
      :projects="projects"
      :todos="todos"
      :templates="noteTemplates"
      :saving="saving"
      :summary-busy="summaryBusy !== null"
      :exporting="exporting"
      :persist="persist"
      :default-project="createDefaults.project"
      :default-module="createDefaults.module"
      :default-todo="createDefaults.todo"
      @close="closeEditor"
      @manage-templates="templatesOpen = true"
      @summary="generateSummaryFromEditor"
      @export-post="exportFromEditor"
    />

    <template v-else>
      <ToolsToggle
        v-if="toolsCollapsed"
        v-model="keyword"
        :active="hasHiddenFilters"
        placeholder="搜索文档标题或正文"
        search-label="搜索文档"
        @expand="toolsCollapsed = false"
      />
      <template v-if="!toolsCollapsed">
      <div class="ws-toolbar mb-4 flex flex-wrap items-center gap-2">
      <div class="relative min-w-[150px] flex-1 sm:max-w-[340px]">
        <svg
          class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-black/30 dark:text-white/30"
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden="true"
        >
          <circle cx="7" cy="7" r="4.5" stroke="currentColor" stroke-width="1.5" />
          <path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
        </svg>
        <Input v-model="keyword" class="ws-search pl-10" placeholder="搜索文档标题或正文" />
      </div>
      <template v-if="notes.length">
        <SearchSelect
          v-model="projectFilter"
          :options="projectOptions"
          aria-label="按项目筛选"
          class="w-[140px]"
        />
        <span
          v-if="includeProjectTodos && projectFilter && projectFilter !== '__none__'"
          class="inline-flex min-h-8 items-center rounded-full bg-[#007AFF]/[0.10] px-2.5 text-[11px] font-medium text-[#007AFF] dark:bg-[#0A84FF]/[0.16] dark:text-[#64B5FF]"
          title="包含该项目下标签与待办关联的文档"
        >含待办文档</span>
        <span
          v-if="todoFilter"
          class="inline-flex min-h-8 items-center gap-1 rounded-full bg-black/[0.05] px-2.5 text-[11px] text-[#1d1d1f]/70 dark:bg-white/[0.08] dark:text-[#f5f5f7]/70"
          :title="`仅显示关联待办：${todoTitleOf(todoFilter)}`"
        >
          关联待办：{{ todoTitleOf(todoFilter) || '已删除' }}
          <button
            type="button"
            class="rounded-full px-1 text-[#007AFF] transition-colors hover:bg-[#007AFF]/[0.10] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:text-[#64B5FF] dark:hover:bg-[#0A84FF]/[0.14]"
            aria-label="清除关联待办筛选"
            @click="todoFilter = ''"
          >×</button>
        </span>
        <SearchSelect
          v-model="projectStatus"
          :options="projectStatusOptions"
          aria-label="按项目状态筛选"
          class="w-[120px]"
        />
        <SearchSelect
          v-model="moduleFilter"
          :options="moduleSelectOptions"
          :disabled="!moduleOptions.length"
          aria-label="按标签筛选"
          class="w-[120px]"
        />
        <Button
          v-if="hasFilters"
          variant="ghost"
          size="icon"
          aria-label="清除筛选"
          title="清除筛选"
          @click="clearFilters"
        >
          <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path
              d="M4 4l8 8M12 4l-8 8"
              stroke="currentColor"
              stroke-width="1.5"
              stroke-linecap="round"
            />
          </svg>
        </Button>
        <Button
          variant="ghost"
          size="icon"
          class="rounded-full"
          :class="showFinished ? 'bg-[#007AFF]/[0.12] text-[#007AFF] dark:bg-[#0A84FF]/[0.20] dark:text-[#64B5FF]' : ''"
          :aria-label="showFinished ? '隐藏已归档项目的文档' : '显示已归档项目的文档'"
          :title="showFinished ? '隐藏已归档项目的文档' : '显示已归档项目的文档'"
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
      </template>
      <div ref="moreMenuRef" class="relative ml-auto">
        <Button
          variant="ghost"
          size="icon"
          class="ws-notes-more-toggle rounded-full"
          :aria-expanded="moreOpen"
          aria-haspopup="menu"
          aria-label="更多操作"
          title="更多操作"
          @click="moreOpen = !moreOpen"
        >
          <span
            class="flex h-8 w-8 items-center justify-center rounded-full transition-colors duration-200"
            :class="moreOpen ? 'bg-[#007AFF]/[0.12] text-[#007AFF] dark:bg-[#0A84FF]/[0.20] dark:text-[#64B5FF]' : ''"
          >
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <circle cx="3.2" cy="8" r="1.2" fill="currentColor" />
              <circle cx="8" cy="8" r="1.2" fill="currentColor" />
              <circle cx="12.8" cy="8" r="1.2" fill="currentColor" />
            </svg>
          </span>
        </Button>
        <div
          v-if="moreOpen"
          class="ws-notes-more-menu absolute right-0 top-full z-40 mt-1 w-[168px] overflow-hidden rounded-xl border border-black/[0.08] bg-white p-1 shadow-[0_12px_32px_rgba(0,0,0,0.18)] dark:border-white/[0.12] dark:bg-[#2c2c2e]"
          role="menu"
          aria-label="更多操作"
        >
          <button
            type="button"
            role="menuitem"
            class="ws-import-post flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left text-[13px] text-[#1d1d1f] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#f5f5f7] dark:hover:bg-white/[0.06]"
            title="从 Halo 文章导入"
            @click="moreOpen = false; importOpen = true"
          >
            <svg class="h-4 w-4 shrink-0 text-[#6e6e73] dark:text-[#98989d]" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M8 2.5v6M5.5 6.5L8 9l2.5-2.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
              <path d="M3.5 11.5h9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            </svg>
            导入文章
          </button>
          <button
            type="button"
            role="menuitem"
            class="ws-manage-templates flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left text-[13px] text-[#1d1d1f] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#f5f5f7] dark:hover:bg-white/[0.06]"
            title="管理文档模板"
            @click="moreOpen = false; templatesOpen = true"
          >
            <svg class="h-4 w-4 shrink-0 text-[#6e6e73] dark:text-[#98989d]" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <rect x="3.5" y="2.5" width="9" height="11" rx="1.5" stroke="currentColor" stroke-width="1.3" />
              <path d="M5.5 5.5h5M5.5 8h5M5.5 10.5h3" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" />
            </svg>
            模板
          </button>
        </div>
      </div>
      <Button variant="primary" @click="openCreate">
        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M8 3v10M3 8h10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
        </svg>
        新建文档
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
        class="ws-skeleton-row h-32 animate-pulse rounded-[18px] bg-black/[0.05] dark:bg-white/[0.06]"
      ></div>
    </div>

    <section
      v-else-if="!documentGroups.length"
      class="ws-state ws-empty flex flex-col items-center gap-2 rounded-[18px] border border-white/20 bg-white/[0.6] px-6 py-12 text-center backdrop-blur-xl dark:border-white/[0.08] dark:bg-[#1c1c1e]/50"
      @contextmenu.prevent.stop="openEmptyMenu($event)"
    >
      <p class="ws-state-title text-[15px] font-semibold">
        {{ notes.length
          ? (hiddenNoteCount ? '已归档项目的文档已隐藏' : '没有匹配的文档')
          : '还没有文档' }}
      </p>
      <p class="ws-muted text-[13px] text-[#6e6e73] dark:text-[#98989d]">
        {{ notes.length
          ? (hiddenNoteCount ? `已归档项目下有 ${hiddenNoteCount} 篇文档` : '调整筛选条件试试')
          : '用 Markdown 记录排查过程、方案和零散想法' }}
      </p>
      <Button v-if="hiddenNoteCount" class="mt-2" @click="showFinished = true">
        显示已归档项目文档
      </Button>
      <Button v-else-if="hasFilters" class="mt-2" @click="clearFilters">清除筛选</Button>
      <Button v-else-if="!notes.length" class="mt-2" variant="primary" @click="openCreate">
        新建文档
      </Button>
    </section>

    <div v-else class="flex flex-col gap-6">
      <section
        v-for="group in documentGroups"
        :key="group.key || '__none__'"
        class="ws-doc-group"
      >
        <header class="mb-2 flex flex-wrap items-center gap-2">
          <i
            class="h-1.5 w-1.5 rounded-full"
            :class="group.status ? projectStatusMeta(group.status).dot : 'bg-[#8e8e93] dark:bg-[#98989d]'"
            aria-hidden="true"
          ></i>
          <h3 class="text-[13px] font-semibold">{{ group.title }}</h3>
          <span class="rounded-full bg-black/[0.05] px-2 py-0.5 text-[10px] font-medium tabular-nums text-[#6e6e73] dark:bg-white/[0.08] dark:text-[#98989d]">{{ group.notes.length }}</span>
          <span
            v-if="group.status"
            class="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium"
            :class="projectStatusMeta(group.status).badge"
          >
            <i class="h-1.5 w-1.5 rounded-full" :class="projectStatusMeta(group.status).dot" aria-hidden="true"></i>
            {{ projectStatusMeta(group.status).label }}
          </span>
        </header>
        <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
          <article
            v-for="note in group.notes"
            :key="note.name"
        class="ws-note-card group cursor-pointer rounded-[18px] border border-white/20 bg-white/[0.72] p-5 shadow-[0_4px_24px_rgba(0,0,0,0.08)] backdrop-blur-xl saturate-[180%] transition-colors duration-200 ease-[var(--ws-ease)] hover:bg-white/[0.82] dark:border-white/[0.08] dark:bg-[#1c1c1e]/70 dark:hover:bg-[#1c1c1e]/85"
        :class="{ 'relative z-30': todoMenuNote === note.name }"
        @click="openEdit(note)"
        @contextmenu.prevent.stop="openNoteMenu($event, note)"
      >
        <header class="mb-2 flex items-start justify-between gap-2">
          <div class="min-w-0">
            <h3 class="truncate text-[15px] font-semibold">{{ note.title }}</h3>
            <p class="mt-0.5 text-[11px] text-[#6e6e73] dark:text-[#98989d]">
              更新于 {{ formatDateTime(note.updatedAt) }}
            </p>
          </div>
          <div class="flex shrink-0 items-center opacity-100 transition-opacity lg:opacity-0 lg:group-hover:opacity-100">
            <Button
              variant="ghost"
              size="icon"
              class="text-[#FF3B30]/75 hover:text-[#FF3B30]"
              aria-label="删除"
              title="删除"
              @click.stop="pendingDelete = note"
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

        <p class="line-clamp-4 min-h-[64px] text-[13px] leading-relaxed text-[#6e6e73] dark:text-[#98989d]">
          <template v-if="summaryBusy === note.name">AI 摘要生成中…</template>
          <template v-else-if="note.summary">
            <span
              class="ws-ai-summary-tag mr-1.5 inline-flex items-center rounded-full bg-[#007AFF]/[0.10] px-1.5 py-0.5 align-[1px] text-[10px] font-medium text-[#007AFF] dark:bg-[#0A84FF]/[0.16] dark:text-[#64B5FF]"
            >AI 摘要</span>{{ note.summary }}
          </template>
          <template v-else>{{ note.excerpt || '空白文档' }}</template>
        </p>

        <div
          v-if="note.project || noteModuleOf(note) || linkedTodoNames(note).length || note.post"
          class="mt-3 flex flex-wrap items-center gap-1.5"
        >
          <button
            v-if="note.project"
            type="button"
            class="rounded-full bg-[#007AFF]/[0.10] px-2 py-0.5 text-[11px] font-medium text-[#007AFF] transition-colors duration-150 hover:bg-[#007AFF]/[0.18] disabled:cursor-default dark:bg-[#0A84FF]/[0.16] dark:text-[#64B5FF] dark:hover:bg-[#0A84FF]/[0.26]"
            title="打开项目页"
            :disabled="!projectTitleOf(note.project)"
            @click.stop="jumpToProject(note)"
          >{{ projectTitleOf(note.project) || '原项目已删除' }}</button>
          <button
            v-if="note.post"
            type="button"
            class="inline-flex items-center gap-1 rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] text-[#1d1d1f]/60 transition-colors duration-150 hover:bg-black/[0.1] dark:bg-white/[0.08] dark:text-[#f5f5f7]/60 dark:hover:bg-white/[0.14]"
            title="在 Halo 控制台打开关联文章"
            @click.stop="openLinkedPostFromCard(note)"
          >
            <svg class="h-2.5 w-2.5" viewBox="0 0 12 12" fill="none" aria-hidden="true">
              <path d="M5 7l2-2M5.6 3.8l.8-.8a1.7 1.7 0 012.4 2.4l-.8.8M6.4 8.2l-.8.8a1.7 1.7 0 01-2.4-2.4l.8-.8" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" />
            </svg>
            关联文章
          </button>
          <button
            v-if="noteModuleOf(note)"
            type="button"
            class="rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] text-[#1d1d1f]/60 transition-colors duration-150 hover:bg-black/[0.1] dark:bg-white/[0.08] dark:text-[#f5f5f7]/60 dark:hover:bg-white/[0.14]"
            title="查看该标签的待办"
            @click.stop="jumpToModule(note)"
          >标签 · {{ noteModuleOf(note) }}</button>
          <div v-if="linkedTodoNames(note).length" class="ws-note-todo-wrap relative">
            <button
              type="button"
              class="rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] text-[#1d1d1f]/60 transition-colors duration-150 hover:bg-black/[0.1] dark:bg-white/[0.08] dark:text-[#f5f5f7]/60 dark:hover:bg-white/[0.14]"
              :title="linkedTodoNames(note).length > 1 ? '选择关联待办' : '跳转到待办'"
              :aria-haspopup="linkedTodoNames(note).length > 1 ? 'menu' : undefined"
              @click.stop="linkedTodoNames(note).length === 1 ? jumpToTodo(note, linkedTodoNames(note)[0]) : toggleTodoMenu(note.name)"
            >待办 · {{ linkedTodoNames(note).length }}</button>
            <div
              v-if="todoMenuNote === note.name"
              class="ws-note-todo-menu absolute bottom-full left-0 z-30 mb-1 max-h-56 min-w-[180px] max-w-[280px] overflow-y-auto rounded-xl border border-black/[0.08] bg-white py-1 shadow-[0_12px_32px_rgba(0,0,0,0.18)] dark:border-white/[0.12] dark:bg-[#2c2c2e]"
              role="menu"
              aria-label="关联待办"
            >
              <button
                v-for="name in linkedTodoNames(note)"
                :key="name"
                type="button"
                role="menuitem"
                class="block w-full truncate px-3 py-2 text-left text-[12px] text-[#1d1d1f] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#f5f5f7] dark:hover:bg-white/[0.06]"
                @click.stop="jumpToTodo(note, name)"
              >{{ todoTitleOf(name) }}</button>
            </div>
          </div>
        </div>

        <div v-if="note.tags.length" class="mt-3 flex flex-wrap items-center gap-1.5">
          <span class="text-[10px] text-[#6e6e73] dark:text-[#98989d]">标记</span>
          <span
            v-for="item in note.tags"
            :key="item"
            class="rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] text-[#1d1d1f]/60 dark:bg-white/[0.08] dark:text-[#f5f5f7]/60"
          >{{ item }}</span>
        </div>
      </article>
        </div>
      </section>
    </div>

    </template>

    <ConfirmDialog
      v-if="pendingDelete"
      title="删除文档"
      :message="`确定删除「${pendingDelete.title}」？删除后不可恢复。`"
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
