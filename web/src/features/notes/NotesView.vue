<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { ApiError } from '../../shared/api'
import { createNote, deleteNote, generateNoteSummary, getNote, listNoteTemplates, listNotes, updateNote } from './api'
import { listProjects, updateProject } from '../projects/api'
import { listTodos } from '../todos/api'
import type { Note, NotePayload, NoteSummary, NoteTemplate } from './types'
import type { Project } from '../projects/types'
import type { Todo } from '../todos/types'
import { projectStatusMeta, projectStatusOf } from '../projects/projectStatus'
import { copyText, excerpt, formatDateTime, messageOf } from '../../shared/utils'
import { isReportDocument } from '../../shared/reportDocs'
import { takeNotesTarget, takeSearchTarget, setSearchTarget } from '../../shared/searchTarget'
import type { TodosTarget } from '../../shared/searchTarget'
import { useToast } from '../../shared/lib/toast'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import SearchSelect from '../../shared/components/ui/SearchSelect.vue'
import NoteEditor from './NoteEditor.vue'
import NoteTemplatesDialog from './NoteTemplatesDialog.vue'
import DiagramEditor from '../diagrams/DiagramEditor.vue'
import { deleteDiagram, getDiagram, listDiagrams } from '../diagrams/api'
import type { Diagram, DiagramSummary } from '../diagrams/types'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import Toast from '../../shared/components/Toast.vue'
import ToolsToggle from '../../shared/components/ToolsToggle.vue'
import ContextMenu from '../../shared/components/ContextMenu.vue'
import { useContextMenu } from '../../shared/contextMenu'
import type { ContextMenuItem } from '../../shared/contextMenu'
import { toolsCollapsed } from '../../shared/collapse'
import { readCache, writeCache } from '../../shared/cache'
import { DEFAULT_NOTE_TEMPLATES } from './noteTemplates'
import { preloadMermaidScript } from './mermaidTheme'

const cachedNotes = readCache<NoteSummary[]>('notes')
const cachedProjects = readCache<Project[]>('projects')
const cachedTodos = readCache<{ items: Todo[]; total: number }>('todos')
const cachedDiagrams = readCache<DiagramSummary[]>('diagrams')

const emit = defineEmits<{
  unauthorized: []
  openProjects: [title: string]
  openTodos: [target: TodosTarget]
}>()
const props = withDefaults(defineProps<{ active?: boolean }>(), { active: true })

const target = takeNotesTarget()
const targetProjectAccepted = Boolean(target?.project
  && (cachedProjects ?? []).some((project) =>
    project.name === target.project && projectStatusOf(project) === 'ARCHIVED'))
const showFinished = ref(targetProjectAccepted)
let targetVisibilityApplied = targetProjectAccepted || !target?.project
const notes = ref<NoteSummary[]>((cachedNotes ?? []).filter((note) => !isReportDocument(note.title)))
const diagrams = ref<DiagramSummary[]>(cachedDiagrams ?? [])
const projects = ref<Project[]>(cachedProjects ?? [])
const todos = ref<Todo[]>(cachedTodos?.items ?? [])
const keyword = ref(takeSearchTarget())
const projectFilter = ref(
  target?.project !== undefined ? (target.project === '' ? '__none__' : target.project) : ''
)
const moduleFilter = ref(
  target?.module !== undefined ? (target.module === '' ? '__none__' : target.module) : ''
)
const kindFilter = ref(target?.kind ?? '')
const todoFilter = ref(target?.todo ?? '')
const includeProjectTodos = ref(target?.includeProjectTodos === true)
const pendingNoteName = ref(target?.noteName ?? noteFromQuery())
const pendingDiagramName = ref(target?.diagramName ?? null)
const pendingCreate = ref(target?.create === true)
const pendingCreateDiagram = ref(target?.createDiagram === true)
const loading = ref(!cachedNotes && !cachedDiagrams)
const error = ref('')

// 文档深链：?note=<name>，便于引用单篇文档、刷新后停留在原篇
function noteFromQuery(): string | null {
  return new URLSearchParams(window.location.search).get('note')
}

function syncNoteQuery(name: string | null): void {
  const url = new URL(window.location.href)
  const current = url.searchParams.get('note')
  if (name === current) return
  if (name) url.searchParams.set('note', name)
  else url.searchParams.delete('note')
  history.replaceState(history.state, '', url)
}

const editorOpen = ref(false)
const editing = ref<Note | null>(null)
const opening = ref(false)
const createDefaults = ref<{ project?: string; module?: string; todo?: string }>({})
const saving = ref(false)
const pendingDelete = ref<DocEntry | null>(null)
const diagramEditorOpen = ref(false)
const editingDiagram = ref<Diagram | null>(null)
const diagramOpening = ref(false)
const diagramDefaults = ref<{ project?: string; module?: string; todo?: string }>({})
const diagramVersion = ref(0)
const noteTemplates = ref<NoteTemplate[]>(DEFAULT_NOTE_TEMPLATES.map((template) => ({ ...template })))
const templatesOpen = ref(false)
const moreOpen = ref(false)
const moreMenuRef = ref<HTMLElement | null>(null)
const { toast, show } = useToast()
const { menu: contextMenu, open: openContextMenu } = useContextMenu()

type EntryKind = 'note' | 'diagram'

interface DocEntry {
  kind: EntryKind
  name: string
  title: string
  excerpt: string
  summary: string | null
  tags: string[]
  project: string | null
  module: string | null
  todos: string[]
  updatedAt: string
  note: NoteSummary | null
  diagram: DiagramSummary | null
}

function noteEntry(note: NoteSummary): DocEntry {
  return {
    kind: 'note',
    name: note.name,
    title: note.title,
    excerpt: note.excerpt,
    summary: note.summary,
    tags: note.tags,
    project: note.project,
    module: note.module,
    todos: note.todos,
    updatedAt: note.updatedAt,
    note,
    diagram: null
  }
}

function diagramEntry(diagram: DiagramSummary): DocEntry {
  return {
    kind: 'diagram',
    name: diagram.name,
    title: diagram.title,
    excerpt: '',
    summary: null,
    tags: [],
    project: diagram.project,
    module: diagram.module,
    todos: diagram.todos,
    updatedAt: diagram.updatedAt,
    note: null,
    diagram
  }
}

const allEntries = computed<DocEntry[]>(() => [
  ...notes.value.map(noteEntry),
  ...diagrams.value.map(diagramEntry)
])

const sortedEntries = computed(() => [...allEntries.value].sort((left, right) =>
  (right.updatedAt ?? '').localeCompare(left.updatedAt ?? '')))

const hasContent = computed(() => notes.value.length > 0 || diagrams.value.length > 0)

function projectTitleOf(name: string | null): string {
  if (!name) return ''
  return projects.value.find((project) => project.name === name)?.title ?? ''
}

function moduleOf(from: { project: string | null; module: string | null }): string {
  if (!from.module) return ''
  const project = from.project
    ? projects.value.find((item) => item.name === from.project)
    : undefined
  return project?.modules.includes(from.module) ? from.module : ''
}

function linkedTodoNames(entry: { todos: string[] }): string[] {
  return entry.todos.filter((name) => todos.value.some((todo) => todo.name === name))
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

const moduleSelectOptions = computed(() => [
  { value: '', label: '全部标签' },
  { value: '__none__', label: '未分标签' },
  ...moduleOptions.value.map((item) => ({ value: item, label: item }))
])

const kindOptions = [
  { value: '', label: '全部类型' },
  { value: 'note', label: '文档' },
  { value: 'diagram', label: '图' }
]

const acceptedProjectNames = computed(() => new Set(
  projects.value
    .filter((project) => projectStatusOf(project) === 'ARCHIVED')
    .map((project) => project.name)))

const hasFilters = computed(() => keyword.value.trim() !== ''
  || projectFilter.value !== ''
  || moduleFilter.value !== '' || todoFilter.value !== ''
  || kindFilter.value !== '')
const hasHiddenFilters = computed(() => projectFilter.value !== ''
  || moduleFilter.value !== '' || todoFilter.value !== ''
  || kindFilter.value !== '')

function matchesFilters(entry: DocEntry): boolean {
  if (kindFilter.value && entry.kind !== kindFilter.value) return false
  if (projectFilter.value) {
    if (projectFilter.value === '__none__') {
      if (entry.project) return false
    } else if (entry.project !== projectFilter.value) {
      // 项目跳转时把关联到该项目下待办的条目也算进来
      const sameProjectTodo = entry.todos.some(
        (name) => todoProjectOf.value.get(name) === projectFilter.value)
      if (!includeProjectTodos.value || !sameProjectTodo) return false
    }
  }
  if (moduleFilter.value) {
    const module = moduleOf(entry)
    if (moduleFilter.value === '__none__') {
      if (module) return false
    } else if (module !== moduleFilter.value) {
      return false
    }
  }
  if (todoFilter.value && !entry.todos.includes(todoFilter.value)) {
    return false
  }
  return true
}

const hiddenEntryCount = computed(() => showFinished.value
  ? 0
  : allEntries.value.filter((entry) => entry.project
    && acceptedProjectNames.value.has(entry.project) && matchesFilters(entry)).length)

const filteredEntries = computed(() =>
  sortedEntries.value.filter((entry) => {
    if (!showFinished.value && entry.project
      && acceptedProjectNames.value.has(entry.project)) return false
    return matchesFilters(entry)
  }))

interface DocumentSection {
  key: string
  title: string
  entries: DocEntry[]
}

interface DocumentGroup {
  key: string
  title: string
  status: string | null
  entries: DocEntry[]
  // 项目下的内容按 module 再分一层；没有标签或只有一个分组时退化成平铺
  sections: DocumentSection[]
}

const UNGROUPED_SECTION = '__ungrouped__'

function sectionsOf(entries: DocEntry[], project?: Project): DocumentSection[] {
  const modules = project?.modules ?? []
  if (!modules.length) return [{ key: '', title: '', entries }]
  const buckets = new Map<string, DocEntry[]>()
  for (const entry of entries) {
    const key = entry.module && modules.includes(entry.module) ? entry.module : UNGROUPED_SECTION
    const list = buckets.get(key) ?? []
    list.push(entry)
    buckets.set(key, list)
  }
  if (buckets.size < 2) return [{ key: '', title: '', entries }]
  // 顺序跟项目里标签的顺序一致，未分标签排最后
  return [...modules, UNGROUPED_SECTION]
    .filter((key) => buckets.has(key))
    .map((key) => ({
      key,
      title: key === UNGROUPED_SECTION ? '未分标签' : key,
      entries: buckets.get(key) ?? []
    }))
}

const documentGroups = computed<DocumentGroup[]>(() => {
  const map = new Map<string, DocEntry[]>()
  for (const entry of filteredEntries.value) {
    const key = entry.project ?? ''
    const list = map.get(key) ?? []
    list.push(entry)
    map.set(key, list)
  }
  const groups: DocumentGroup[] = [...map.entries()].map(([key, entries]) => {
    const project = key ? projects.value.find((item) => item.name === key) : undefined
    return {
      key,
      title: project?.title ?? (key ? '原项目已删除' : '未分类'),
      status: project ? projectStatusOf(project) : null,
      entries,
      sections: sectionsOf(entries, project)
    }
  })
  groups.sort((left, right) => {
    if (!left.key) return 1
    if (!right.key) return -1
    return right.entries.length - left.entries.length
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
    const [noteList, diagramList] = await Promise.all([
      listNotes(term || undefined),
      listDiagrams(term ? { keyword: term } : {})
    ])
    if (seq !== searchSeq) return
    notes.value = noteList.filter((note) => !isReportDocument(note.title))
    diagrams.value = diagramList
    if (!term) {
      writeCache('notes', notes.value)
      writeCache('diagrams', diagrams.value)
    }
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
  moduleFilter.value = ''
  kindFilter.value = ''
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
    const term = keyword.value.trim()
    const [noteList, projectList, todoList, templateResponse, diagramList] = await Promise.all([
      listNotes(term || undefined),
      listProjects(),
      listTodos({ size: 500 }),
      listNoteTemplates().catch(() => null),
      listDiagrams(term ? { keyword: term } : {})
    ])
    notes.value = noteList.filter((note) => !isReportDocument(note.title))
    diagrams.value = diagramList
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
    writeCache('diagrams', diagrams.value)
    writeCache('projects', projectList)
    writeCache('todos', { items: todoList.items, total: todoList.total })
    if (pendingCreateDiagram.value) {
      pendingCreateDiagram.value = false
      openCreateDiagram()
    } else if (pendingDiagramName.value) {
      const diagramName = pendingDiagramName.value
      pendingDiagramName.value = null
      void openDiagramByName(diagramName)
    } else if (pendingCreate.value) {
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
  syncNoteQuery(null)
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
  syncNoteQuery(null)
}

async function openDiagramByName(name: string): Promise<void> {
  if (diagramOpening.value) return
  diagramOpening.value = true
  try {
    editingDiagram.value = await getDiagram(name)
    diagramEditorOpen.value = true
  } catch (err) {
    handleError(err)
  } finally {
    diagramOpening.value = false
  }
}

function openDiagram(diagram: DiagramSummary): void {
  void openDiagramByName(diagram.name)
}

function openCreateDiagram(): void {
  const project = projectFilter.value && projectFilter.value !== '__none__'
    ? projectFilter.value
    : ''
  diagramDefaults.value = {
    project: project || undefined,
    module: project && moduleFilter.value && moduleFilter.value !== '__none__'
      ? moduleFilter.value
      : undefined,
    todo: todoFilter.value || undefined
  }
  editingDiagram.value = null
  diagramEditorOpen.value = true
}

function onDiagramSaved(saved: DiagramSummary): void {
  const index = diagrams.value.findIndex((item) => item.name === saved.name)
  if (index >= 0) diagrams.value[index] = saved
  else diagrams.value = [saved, ...diagrams.value]
  writeCache('diagrams', diagrams.value)
  diagramVersion.value += 1
}

function closeDiagramEditor(): void {
  diagramEditorOpen.value = false
  editingDiagram.value = null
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
      syncNoteQuery(full.name)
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
    purpose: note.purpose ?? 'work',
    updatedAt: note.updatedAt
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
    todos: note.todos,
    purpose: note.purpose ?? 'work'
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

function closeEditor(): void {
  if (saving.value) return
  editorOpen.value = false
  editing.value = null
  syncNoteQuery(null)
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
  const entry = pendingDelete.value
  pendingDelete.value = null
  if (!entry) return
  try {
    if (entry.kind === 'diagram') {
      await deleteDiagram(entry.name)
      diagrams.value = diagrams.value.filter((item) => item.name !== entry.name)
      writeCache('diagrams', diagrams.value)
      show('已删除图')
    } else {
      await deleteNote(entry.name)
      notes.value = notes.value.filter((item) => item.name !== entry.name)
      writeCache('notes', notes.value)
      show('已删除文档')
    }
  } catch (err) {
    handleError(err)
  }
}

const todoMenuNote = ref<string | null>(null)

function jumpToProject(entry: { project: string | null }): void {
  const title = projectTitleOf(entry.project)
  if (title) emit('openProjects', title)
}

function jumpToModule(entry: { project: string | null; module: string | null }): void {
  const module = moduleOf(entry)
  if (!entry.project || !module) return
  emit('openTodos', {
    project: entry.project,
    module
  })
}

function jumpToTodo(entry: { project: string | null; module: string | null; todos: string[] },
  name: string): void {
  todoMenuNote.value = null
  const title = todoTitleOf(name)
  if (!title) {
    jumpToModule(entry)
    return
  }
  setSearchTarget(title)
  emit('openTodos', { status: 'ALL' })
}

function openEntry(entry: DocEntry): void {
  if (entry.kind === 'diagram') {
    if (entry.diagram) openDiagram(entry.diagram)
    return
  }
  if (entry.note) openEdit(entry.note)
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

function openEntryMenu(event: MouseEvent, entry: DocEntry): void {
  if (entry.kind === 'diagram') {
    const items: ContextMenuItem[] = [
      { label: '打开编辑', icon: 'edit', onSelect: () => { if (entry.diagram) openDiagram(entry.diagram) } },
      { label: '复制标题', icon: 'title', onSelect: () => copyFromMenu(entry.title, '已复制标题') }
    ]
    if (entry.project && projectTitleOf(entry.project)) {
      items.push({ divider: true, label: '' })
      items.push({ label: '打开项目', icon: 'folder', onSelect: () => jumpToProject(entry) })
    }
    items.push(
      { divider: true, label: '' },
      { label: '删除', icon: 'trash', danger: true, onSelect: () => { pendingDelete.value = entry } }
    )
    openContextMenu(event, items)
    return
  }
  const note = entry.note
  if (!note) return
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
    label: note.summary ? '重新生成 AI 摘要' : 'AI 生成摘要',
    icon: 'sparkle',
    disabled: summaryBusy.value !== null,
    onSelect: () => void generateSummaryFor(note)
  })
  const linkedTodos = linkedTodoNames(entry)
  const hasTargets = Boolean(
    (entry.project && projectTitleOf(entry.project)) || moduleOf(entry) || linkedTodos.length)
  if (hasTargets) items.push({ divider: true, label: '' })
  if (entry.project && projectTitleOf(entry.project)) {
    items.push({ label: '打开项目', icon: 'folder', onSelect: () => jumpToProject(entry) })
  }
  if (moduleOf(entry)) {
    items.push({ label: '查看标签待办', icon: 'filter', onSelect: () => jumpToModule(entry) })
  }
  for (const name of linkedTodos) {
    items.push({
      label: `待办 · ${todoTitleOf(name) || '已删除'}`,
      icon: 'checklist',
      onSelect: () => jumpToTodo(entry, name)
    })
  }
  items.push(
    { divider: true, label: '' },
    {
      label: '删除',
      icon: 'trash',
      danger: true,
      onSelect: () => {
        pendingDelete.value = entry
      }
    }
  )
  openContextMenu(event, items)
}

function openEmptyMenu(event: MouseEvent): void {
  openContextMenu(event, [
    { label: '新建文档', icon: 'plus', onSelect: openCreate },
    { label: '新建图', icon: 'diagram', onSelect: openCreateDiagram },
    { label: '管理文档模板', icon: 'note', onSelect: () => { templatesOpen.value = true } }
  ])
}

function openCreateMenu(event: MouseEvent): void {
  const rect = (event.currentTarget as HTMLElement | null)?.getBoundingClientRect()
  const anchor = rect
    ? new MouseEvent('click', {
        bubbles: true,
        cancelable: true,
        clientX: rect.left,
        clientY: rect.bottom + 4
      })
    : event
  openContextMenu(anchor, [
    { label: '新建文档', icon: 'note', onSelect: openCreate },
    { label: '新建图', icon: 'diagram', onSelect: openCreateDiagram }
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

watch(() => props.active, (active) => {
  if (active) void load({ silent: true })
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

    <NoteEditor
      v-if="editorOpen"
      :note="editing"
      :projects="projects"
      :todos="todos"
      :templates="noteTemplates"
      :saving="saving"
      :summary-busy="summaryBusy !== null"
      :persist="persist"
      :default-project="createDefaults.project"
      :default-module="createDefaults.module"
      :default-todo="createDefaults.todo"
      :diagram-version="diagramVersion"
      :active="props.active"
      @close="closeEditor"
      @manage-templates="templatesOpen = true"
      @summary="generateSummaryFromEditor"
      @open-diagram="openDiagramByName"
    />

    <template v-else-if="!diagramEditorOpen">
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
      <template v-if="hasContent">
        <SearchSelect
          v-model="projectFilter"
          :options="projectOptions"
          aria-label="按项目筛选"
          class="w-[140px]"
        />
        <span
          v-if="includeProjectTodos && projectFilter && projectFilter !== '__none__'"
          class="inline-flex min-h-8 items-center rounded-full bg-black/[0.06] px-2.5 text-[11px] font-medium text-[#18181b] dark:bg-white/[0.10] dark:text-[#ededed]"
          title="包含该项目下标签与待办关联的文档"
        >含待办文档</span>
        <span
          v-if="todoFilter"
          class="inline-flex min-h-8 items-center gap-1 rounded-full bg-black/[0.05] px-2.5 text-[11px] text-[#18181b]/70 dark:bg-white/[0.08] dark:text-[#ededed]/70"
          :title="`仅显示关联待办：${todoTitleOf(todoFilter)}`"
        >
          关联待办：{{ todoTitleOf(todoFilter) || '已删除' }}
          <button
            type="button"
            class="rounded-full px-1 text-[#18181b] transition-colors hover:bg-black/[0.06] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20 dark:text-[#ededed] dark:hover:bg-[#ededed]/[0.14]"
            aria-label="清除关联待办筛选"
            @click="todoFilter = ''"
          >×</button>
        </span>
        <SearchSelect
          v-model="moduleFilter"
          :options="moduleSelectOptions"
          :disabled="!moduleOptions.length"
          aria-label="按标签筛选"
          class="w-[120px]"
        />
        <SearchSelect
          v-model="kindFilter"
          :options="kindOptions"
          aria-label="按类型筛选"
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
          :class="showFinished ? 'bg-black/[0.06] text-[#18181b] dark:bg-[#ededed]/[0.20] dark:text-[#ededed]' : ''"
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
            :class="moreOpen ? 'bg-black/[0.06] text-[#18181b] dark:bg-[#ededed]/[0.20] dark:text-[#ededed]' : ''"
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
          class="ws-notes-more-menu absolute right-0 top-full z-40 mt-1 w-[168px] overflow-hidden rounded-xl border border-black/[0.08] bg-white p-1 shadow-[0_8px_24px_rgba(0,0,0,0.10)] dark:border-white/[0.12] dark:bg-[#1f1f1f]"
          role="menu"
          aria-label="更多操作"
        >
          <button
            type="button"
            role="menuitem"
            class="ws-manage-templates flex min-h-10 w-full items-center gap-2 rounded-lg px-3 text-left text-[13px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
            title="管理文档模板"
            @click="moreOpen = false; templatesOpen = true"
          >
            <svg class="h-4 w-4 shrink-0 text-[#52525b] dark:text-[#a1a1a1]" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <rect x="3.5" y="2.5" width="9" height="11" rx="1.5" stroke="currentColor" stroke-width="1.3" />
              <path d="M5.5 5.5h5M5.5 8h5M5.5 10.5h3" stroke="currentColor" stroke-width="1.2" stroke-linecap="round" />
            </svg>
            模板
          </button>
        </div>
      </div>
      <Button
        variant="primary"
        class="ws-notes-create"
        aria-haspopup="menu"
        title="新建文档或图"
        @click="openCreateMenu"
      >
        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M8 3v10M3 8h10" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" />
        </svg>
        新建
        <svg class="h-3.5 w-3.5 opacity-70" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M4.5 6.5L8 10l3.5-3.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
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
        class="ws-skeleton-row h-32 animate-pulse rounded-xl bg-black/[0.05] dark:bg-white/[0.06]"
      ></div>
    </div>

    <section
      v-else-if="!documentGroups.length"
      class="ws-state ws-empty flex flex-col items-center gap-2 rounded-xl border border-black/[0.08] bg-white px-6 py-12 text-center dark:border-white/[0.08] dark:bg-[#111111]/50"
      @contextmenu.prevent.stop="openEmptyMenu($event)"
    >
      <p class="ws-state-title text-[15px] font-semibold">
        {{ hasContent
          ? (hiddenEntryCount ? '已归档项目的内容已隐藏' : '没有匹配的文档或图')
          : '还没有文档或图' }}
      </p>
      <p class="ws-muted text-[13px] text-[#52525b] dark:text-[#a1a1a1]">
        {{ hasContent
          ? (hiddenEntryCount ? `已归档项目下有 ${hiddenEntryCount} 项内容` : '调整筛选条件试试')
          : '用 Markdown 记录文档，用 Excalidraw 画图，支持在文档里内嵌图' }}
      </p>
      <Button v-if="hiddenEntryCount" class="mt-2" @click="showFinished = true">
        显示已归档项目内容
      </Button>
      <Button v-else-if="hasFilters" class="mt-2" @click="clearFilters">清除筛选</Button>
      <Button v-else-if="!hasContent" class="mt-2" variant="primary" @click="openCreate">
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
            :class="group.status ? projectStatusMeta(group.status).dot : 'bg-[#a1a1aa] dark:bg-[#a1a1a1]'"
            aria-hidden="true"
          ></i>
          <h3 class="text-[13px] font-semibold">{{ group.title }}</h3>
          <span class="rounded-full bg-black/[0.05] px-2 py-0.5 text-[10px] font-medium tabular-nums text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]">{{ group.entries.length }}</span>
          <span
            v-if="group.status"
            class="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium"
            :class="projectStatusMeta(group.status).badge"
          >
            <i class="h-1.5 w-1.5 rounded-full" :class="projectStatusMeta(group.status).dot" aria-hidden="true"></i>
            {{ projectStatusMeta(group.status).label }}
          </span>
        </header>
        <div class="flex flex-col gap-4">
          <div
            v-for="section in group.sections"
            :key="section.key || '__flat__'"
            class="flex flex-col gap-2"
          >
            <h4
              v-if="group.sections.length > 1"
              class="flex items-center gap-2 text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]"
            >
              <span class="truncate">{{ section.title }}</span>
              <span class="rounded-full bg-black/[0.05] px-1.5 py-0.5 text-[10px] tabular-nums dark:bg-white/[0.08]">{{ section.entries.length }}</span>
            </h4>
            <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
          <article
            v-for="entry in section.entries"
            :key="`${entry.kind}-${entry.name}`"
        class="ws-note-card ws-doc-entry group cursor-pointer rounded-xl border border-black/[0.08] bg-white p-5 shadow-[0_1px_2px_rgba(0,0,0,0.04)] transition-colors duration-200 ease-[var(--ws-ease)] hover:bg-white dark:border-white/[0.08] dark:bg-[#111111] dark:hover:bg-[#111111]/85"
        :class="{ 'relative z-30': todoMenuNote === entry.name }"
        @click="openEntry(entry)"
        @contextmenu.prevent.stop="openEntryMenu($event, entry)"
      >
        <header class="mb-2 flex items-start justify-between gap-2">
          <div class="min-w-0">
            <div class="flex min-w-0 items-center gap-1.5">
              <span
                v-if="entry.kind === 'diagram'"
                class="inline-flex shrink-0 items-center gap-1 rounded-md bg-black/[0.06] px-1.5 py-0.5 text-[10px] font-semibold text-[#52525b] dark:bg-white/[0.10] dark:text-[#a1a1a1]"
                title="Excalidraw 图"
              >图</span>
              <h3 class="truncate text-[15px] font-semibold">{{ entry.title }}</h3>
            </div>
            <p class="mt-0.5 text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
              更新于 {{ formatDateTime(entry.updatedAt) }}
            </p>
          </div>
          <div class="flex shrink-0 items-center opacity-100 transition-opacity lg:opacity-0 lg:group-hover:opacity-100">
            <Button
              variant="ghost"
              size="icon"
              class="text-[#dc2626]/75 hover:text-[#dc2626]"
              aria-label="删除"
              title="删除"
              @click.stop="pendingDelete = entry"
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

        <p class="line-clamp-4 min-h-[64px] text-[13px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
          <template v-if="entry.kind === 'diagram'">Excalidraw 白板，点击打开编辑</template>
          <template v-else-if="summaryBusy === entry.name">AI 摘要生成中…</template>
          <template v-else-if="entry.summary">
            <span
              class="ws-ai-summary-tag mr-1.5 inline-flex items-center rounded-full bg-black/[0.06] px-1.5 py-0.5 align-[1px] text-[10px] font-medium text-[#18181b] dark:bg-white/[0.10] dark:text-[#ededed]"
            >AI 摘要</span>{{ entry.summary }}
          </template>
          <template v-else>{{ entry.excerpt || '空白文档' }}</template>
        </p>

        <div
          v-if="entry.project || moduleOf(entry) || linkedTodoNames(entry).length"
          class="mt-3 flex flex-wrap items-center gap-1.5"
        >
          <button
            v-if="entry.project"
            type="button"
            class="rounded-full bg-black/[0.06] px-2 py-0.5 text-[11px] font-medium text-[#18181b] transition-colors duration-150 hover:bg-[#18181b]/[0.18] disabled:cursor-default dark:bg-white/[0.10] dark:text-[#ededed] dark:hover:bg-[#ededed]/[0.26]"
            title="打开项目页"
            :disabled="!projectTitleOf(entry.project)"
            @click.stop="jumpToProject(entry)"
          >{{ projectTitleOf(entry.project) || '原项目已删除' }}</button>
          <button
            v-if="moduleOf(entry)"
            type="button"
            class="rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] text-[#18181b]/60 transition-colors duration-150 hover:bg-black/[0.1] dark:bg-white/[0.08] dark:text-[#ededed]/60 dark:hover:bg-white/[0.14]"
            title="查看该标签的待办"
            @click.stop="jumpToModule(entry)"
          >标签 · {{ moduleOf(entry) }}</button>
          <div v-if="linkedTodoNames(entry).length" class="ws-note-todo-wrap relative">
            <button
              type="button"
              class="rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] text-[#18181b]/60 transition-colors duration-150 hover:bg-black/[0.1] dark:bg-white/[0.08] dark:text-[#ededed]/60 dark:hover:bg-white/[0.14]"
              :title="linkedTodoNames(entry).length > 1 ? '选择关联待办' : '跳转到待办'"
              :aria-haspopup="linkedTodoNames(entry).length > 1 ? 'menu' : undefined"
              @click.stop="linkedTodoNames(entry).length === 1 ? jumpToTodo(entry, linkedTodoNames(entry)[0]) : toggleTodoMenu(entry.name)"
            >待办 · {{ linkedTodoNames(entry).length }}</button>
            <div
              v-if="todoMenuNote === entry.name"
              class="ws-note-todo-menu absolute bottom-full left-0 z-30 mb-1 max-h-56 min-w-[180px] max-w-[280px] overflow-y-auto rounded-xl border border-black/[0.08] bg-white py-1 shadow-[0_8px_24px_rgba(0,0,0,0.10)] dark:border-white/[0.12] dark:bg-[#1f1f1f]"
              role="menu"
              aria-label="关联待办"
            >
              <button
                v-for="name in linkedTodoNames(entry)"
                :key="name"
                type="button"
                role="menuitem"
                class="block w-full truncate px-3 py-2 text-left text-[12px] text-[#18181b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
                @click.stop="jumpToTodo(entry, name)"
              >{{ todoTitleOf(name) }}</button>
            </div>
          </div>
        </div>

        <div v-if="entry.tags.length" class="mt-3 flex flex-wrap items-center gap-1.5">
          <span class="text-[10px] text-[#52525b] dark:text-[#a1a1a1]">标记</span>
          <span
            v-for="item in entry.tags"
            :key="item"
            class="rounded-full bg-black/[0.05] px-2 py-0.5 text-[11px] text-[#18181b]/60 dark:bg-white/[0.08] dark:text-[#ededed]/60"
          >{{ item }}</span>
        </div>
      </article>
            </div>
          </div>
        </div>
      </section>
    </div>

    </template>

    <DiagramEditor
      v-if="diagramEditorOpen"
      :diagram="editingDiagram"
      :projects="projects"
      :todos="todos"
      :default-project="diagramDefaults.project"
      :default-module="diagramDefaults.module"
      :default-todo="diagramDefaults.todo"
      :active="props.active"
      @close="closeDiagramEditor"
      @saved="onDiagramSaved"
    />

    <ConfirmDialog
      v-if="pendingDelete"
      :title="pendingDelete.kind === 'diagram' ? '删除图' : '删除文档'"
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
