<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import { ApiError } from '../../shared/api'
import { excerpt, messageOf } from '../../shared/utils'
import { takeNotebookTarget } from '../../shared/searchTarget'
import { useToast } from '../../shared/lib/toast'
import { useContextMenu } from '../../shared/contextMenu'
import type { ContextMenuItem } from '../../shared/contextMenu'
import ContextMenu from '../../shared/components/ContextMenu.vue'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import Toast from '../../shared/components/Toast.vue'
import Button from '../../shared/components/ui/Button.vue'
import {
  createNotebookFolder,
  deleteNotebookFolder,
  exportNotebookItem,
  exportNotebookZip,
  getNotebookTree,
  importNotebookFile,
  moveNotebookItem,
  updateNotebookFolder
} from './api'
import type {
  NotebookFolder,
  NotebookImportResult,
  NotebookItem,
  NotebookItemKind
} from './types'
import NotebookIcon from './NotebookIcon.vue'
import LocalDiagramEditor from './LocalDiagramEditor.vue'
import type {
  LocalDirectoryHandle,
  LocalFileEntry,
  LocalFileHandle,
  LocalFolderEntry
} from './localFs'
import {
  isLocalImageName,
  localFileKind,
  pickLocalFolder,
  queryLocalPermission,
  requestLocalPermission,
  resolveLocalDirectory,
  resolveLocalFile,
  scanLocalFolder,
  supportsLocalFolder
} from './localFs'
import { unzipEntries, zipStore } from './localZip'
import {
  clearAssociatedLocalFolder,
  loadAssociatedLocalFolder,
  setAssociatedLocalFolder
} from './localFolderStore'
import NoteEditor from '../notes/NoteEditor.vue'
import NoteTemplatesDialog from '../notes/NoteTemplatesDialog.vue'
import { DEFAULT_NOTE_TEMPLATES } from '../notes/noteTemplates'
import {
  createNote,
  deleteNote,
  generateNoteSummary,
  getNote,
  listNoteTemplates,
  updateNote
} from '../notes/api'
import type { Note, NotePayload, NoteTemplate } from '../notes/types'
import { listProjects, updateProject } from '../projects/api'
import type { Project } from '../projects/types'
import { listTodos } from '../todos/api'
import type { Todo } from '../todos/types'
import DiagramEditor from '../diagrams/DiagramEditor.vue'
import { deleteDiagram, getDiagram } from '../diagrams/api'
import type { Diagram, DiagramSummary } from '../diagrams/types'

type FilterKind = 'all' | NotebookItemKind

interface NotebookTab {
  id: string
  scope: 'cloud' | 'local'
  kind: NotebookItemKind
  name: string | null
  title: string
  folderId: string | null
  note: Note | null
  diagram: Diagram | null
  loading: boolean
  error: string
  localFileId: string
  localFileName: string
  localContent: string
}

interface CloudFolderRow {
  type: 'folder'
  depth: number
  folder: NotebookFolder
  expanded: boolean
  childCount: number
  rootKey: string
  rootLevel: boolean
}

interface CloudItemRow {
  type: 'item'
  depth: number
  item: NotebookItem
  rootKey: string
  rootLevel: boolean
}

interface LocalRootRow {
  type: 'local-root'
  depth: 0
  expanded: boolean
  childCount: number
  locked: boolean
  rootKey: 'local'
  rootLevel: true
}

interface LocalFolderRow {
  type: 'local-folder'
  depth: number
  folder: LocalFolderEntry
  expanded: boolean
  childCount: number
  rootKey: 'local'
  rootLevel: false
}

interface LocalFileRow {
  type: 'local-file'
  depth: number
  file: LocalFileEntry
  rootKey: 'local'
  rootLevel: false
}

type CloudTreeRow = CloudFolderRow | CloudItemRow
type TreeRow = CloudTreeRow | LocalRootRow | LocalFolderRow | LocalFileRow

type SearchRow =
  | { scope: 'cloud'; item: NotebookItem }
  | { scope: 'local'; file: LocalFileEntry }

interface DragState {
  kind: 'folder' | NotebookItemKind | 'local-root'
  id: string
  rootKey: string | null
}

const ROOT_ORDER_KEY = 'workspace:notebook-root-order'
const TREE_COLLAPSED_KEY = 'workspace:notebook-tree-collapsed'
const EMPTY_LOCAL_SCENE = '{"type":"excalidraw","version":2,"source":"personal-workspace","elements":[],"appState":{},"files":{}}'

function readTreeCollapsed(): boolean {
  try {
    return localStorage.getItem(TREE_COLLAPSED_KEY) === '1'
  } catch {
    return false
  }
}

function readRootOrder(): string[] {
  try {
    const raw = localStorage.getItem(ROOT_ORDER_KEY)
    const parsed = raw ? JSON.parse(raw) : []
    return Array.isArray(parsed) ? parsed.filter((value): value is string => typeof value === 'string') : []
  } catch {
    return []
  }
}

interface PendingDelete {
  kind: 'folder' | 'note' | 'diagram'
  id: string
  title: string
  message: string
}

const emit = defineEmits<{ unauthorized: [] }>()
const props = withDefaults(defineProps<{ active?: boolean }>(), { active: true })
const { toast, show } = useToast()
const { menu: rowMenu, open: openMenu } = useContextMenu()

const folders = ref<NotebookFolder[]>([])
const items = ref<NotebookItem[]>([])
const projects = ref<Project[]>([])
const todos = ref<Todo[]>([])
const noteTemplates = ref<NoteTemplate[]>(DEFAULT_NOTE_TEMPLATES.map((template) => ({ ...template })))
const expanded = ref<Set<string>>(new Set())
const filter = ref<FilterKind>('all')
const keyword = ref('')
const loading = ref(true)
const error = ref('')
const treeOpen = ref(false)
const treeCollapsed = ref(readTreeCollapsed())
const desktopLayout = ref(typeof window !== 'undefined' && window.matchMedia('(min-width: 768px)').matches)
const templatesOpen = ref(false)
const renamingFolderId = ref<string | null>(null)
const renameValue = ref('')
const pendingDelete = ref<PendingDelete | null>(null)
const treeScrollRef = ref<HTMLElement | null>(null)
const importInput = ref<HTMLInputElement | null>(null)
const localImportInput = ref<HTMLInputElement | null>(null)
const localImportTarget = ref<string | null>(null)
const importing = ref(false)
const exporting = ref(false)
const localRoot = ref<LocalDirectoryHandle | null>(null)
const localFolderName = ref('')
const localPermission = ref<'granted' | 'needs-permission'>('granted')
const localFolders = ref<LocalFolderEntry[]>([])
const localFiles = ref<LocalFileEntry[]>([])
const localFileHandles = new Map<string, LocalFileHandle>()
const localDirs = new Map<string, LocalDirectoryHandle>()
const localExpanded = ref<Set<string>>(new Set())
const localRootExpanded = ref(true)
const localScanning = ref(false)
const localSaving = ref(false)
const rootOrder = ref<string[]>(readRootOrder())
const dropRoot = ref<{ key: string; place: 'before' | 'after' } | null>(null)
const noteEditorRef = ref<InstanceType<typeof NoteEditor> | null>(null)
const diagramEditorRef = ref<InstanceType<typeof DiagramEditor> | null>(null)
const localDiagramEditorRef = ref<InstanceType<typeof LocalDiagramEditor> | null>(null)
const tabs = ref<NotebookTab[]>([])
const activeTabId = ref<string | null>(null)
const saving = ref(false)
const summaryBusy = ref<string | null>(null)
const dragging = ref<DragState | null>(null)
const dropTarget = ref<string | null>(null)
let expandedInitialized = false
let tabCounter = 0
let targetHandled = false
const initialTarget = takeNotebookTarget()

const filterOptions: { value: FilterKind; label: string }[] = [
  { value: 'all', label: '全部' },
  { value: 'note', label: '文档' },
  { value: 'diagram', label: '图' }
]

const activeTab = computed(() => tabs.value.find((tab) => tab.id === activeTabId.value) ?? null)
const activeItemKey = computed(() => {
  const tab = activeTab.value
  return tab && tab.scope === 'cloud' && tab.name ? `${tab.kind}:${tab.name}` : ''
})

const localActiveFileId = computed(() => activeTab.value?.scope === 'local' ? activeTab.value.localFileId : '')
const foldersById = computed(() => new Map(folders.value.map((folder) => [folder.id, folder])))
const counts = computed(() => {
  const localReady = localRoot.value !== null && localPermission.value === 'granted'
  return {
    folders: folders.value.length + (localReady ? localFolders.value.length : 0),
    notes: items.value.filter((item) => item.kind === 'note').length
      + (localReady ? localFiles.value.filter((file) => file.kind === 'note').length : 0),
    diagrams: items.value.filter((item) => item.kind === 'diagram').length
      + (localReady ? localFiles.value.filter((file) => file.kind === 'diagram').length : 0)
  }
})

function nextTabId(): string {
  tabCounter += 1
  return `nb-tab-${Date.now().toString(36)}-${tabCounter}`
}

function handleError(err: unknown): void {
  if (err instanceof ApiError && err.status === 401) {
    emit('unauthorized')
    return
  }
  show(messageOf(err))
}

function matchesKind(kind: NotebookItemKind): boolean {
  return filter.value === 'all' || filter.value === kind
}

function matchesFilter(item: NotebookItem): boolean {
  return matchesKind(item.kind)
}

const visibleFolderIds = computed(() => {
  const ids = new Set<string>()
  if (filter.value === 'all') {
    folders.value.forEach((folder) => ids.add(folder.id))
    return ids
  }
  const byId = foldersById.value
  items.value.forEach((item) => {
    if (!matchesFilter(item) || !item.folderId) return
    let cursor: string | null = item.folderId
    while (cursor && !ids.has(cursor)) {
      ids.add(cursor)
      cursor = byId.get(cursor)?.parentId ?? null
    }
  })
  return ids
})

const cloudTreeRows = computed<CloudTreeRow[]>(() => {
  const rows: CloudTreeRow[] = []
  const visible = visibleFolderIds.value
  const countChildren = (folderId: string): number => folders.value.filter(
    (folder) => folder.parentId === folderId && visible.has(folder.id)
  ).length + items.value.filter(
    (item) => item.folderId === folderId && matchesFilter(item)
  ).length
  const walk = (parentId: string | null, depth: number, parentKey: string | null): void => {
    const childFolders = folders.value
      .filter((folder) => folder.parentId === parentId && visible.has(folder.id))
      .sort((a, b) => a.position - b.position || a.title.localeCompare(b.title, 'zh-CN'))
    for (const folder of childFolders) {
      const isOpen = expanded.value.has(folder.id)
      const rootKey = parentKey ?? `folder:${folder.id}`
      rows.push({
        type: 'folder',
        depth,
        folder,
        expanded: isOpen,
        childCount: countChildren(folder.id),
        rootKey,
        rootLevel: depth === 0
      })
      if (isOpen) walk(folder.id, depth + 1, rootKey)
    }
    const childItems = items.value
      .filter((item) => (item.folderId ?? null) === parentId && matchesFilter(item))
      .sort((a, b) =>
        (b.updatedAt || '').localeCompare(a.updatedAt || '')
        || a.title.localeCompare(b.title, 'zh-CN'))
    for (const item of childItems) {
      rows.push({
        type: 'item',
        depth,
        item,
        rootKey: parentKey ?? `item:${item.kind}:${item.name}`,
        rootLevel: depth === 0
      })
    }
  }
  walk(null, 0, null)
  return rows
})

const localVisibleFolderIds = computed(() => {
  const ids = new Set<string>()
  if (filter.value === 'all') {
    localFolders.value.forEach((folder) => ids.add(folder.id))
    return ids
  }
  const byId = new Map(localFolders.value.map((folder) => [folder.id, folder]))
  localFiles.value.forEach((file) => {
    if (!matchesKind(file.kind) || !file.parentId) return
    let cursor: string | null = file.parentId
    while (cursor && !ids.has(cursor)) {
      ids.add(cursor)
      cursor = byId.get(cursor)?.parentId ?? null
    }
  })
  return ids
})

function countLocalChildren(parentId: string | null): number {
  const visible = localVisibleFolderIds.value
  return localFolders.value.filter((folder) => folder.parentId === parentId && visible.has(folder.id)).length
    + localFiles.value.filter((file) => (file.parentId ?? null) === parentId && matchesKind(file.kind)).length
}

const localRows = computed<TreeRow[]>(() => {
  if (!localRoot.value) return []
  const locked = localPermission.value !== 'granted'
  const rows: TreeRow[] = [{
    type: 'local-root',
    depth: 0,
    expanded: !locked && localRootExpanded.value,
    childCount: locked ? 0 : countLocalChildren(null),
    locked,
    rootKey: 'local',
    rootLevel: true
  }]
  if (locked || !localRootExpanded.value) return rows
  const visible = localVisibleFolderIds.value
  const byParentFolder = new Map<string | null, LocalFolderEntry[]>()
  localFolders.value
    .filter((folder) => visible.has(folder.id))
    .slice()
    .sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'))
    .forEach((folder) => {
      const key = folder.parentId ?? null
      const list = byParentFolder.get(key) ?? []
      list.push(folder)
      byParentFolder.set(key, list)
    })
  const byParentFile = new Map<string | null, LocalFileEntry[]>()
  localFiles.value
    .filter((file) => matchesKind(file.kind))
    .slice()
    .sort((a, b) => a.name.localeCompare(b.name, 'zh-CN'))
    .forEach((file) => {
      const key = file.parentId ?? null
      const list = byParentFile.get(key) ?? []
      list.push(file)
      byParentFile.set(key, list)
    })
  const walk = (parentId: string | null, depth: number): void => {
    for (const folder of byParentFolder.get(parentId) ?? []) {
      const isOpen = localExpanded.value.has(folder.id)
      rows.push({
        type: 'local-folder',
        depth,
        folder,
        expanded: isOpen,
        childCount: countLocalChildren(folder.id),
        rootKey: 'local',
        rootLevel: false
      })
      if (isOpen) walk(folder.id, depth + 1)
    }
    for (const file of byParentFile.get(parentId) ?? []) {
      rows.push({ type: 'local-file', depth, file, rootKey: 'local', rootLevel: false })
    }
  }
  walk(null, 1)
  return rows
})

const rootKeysInOrder = computed<string[]>(() => {
  const defaults: string[] = []
  if (localRoot.value) defaults.push('local')
  for (const row of cloudTreeRows.value) {
    if (row.rootLevel && !defaults.includes(row.rootKey)) defaults.push(row.rootKey)
  }
  const available = new Set(defaults)
  const ordered: string[] = []
  for (const key of rootOrder.value) {
    if (available.has(key) && !ordered.includes(key)) ordered.push(key)
  }
  for (const key of defaults) {
    if (!ordered.includes(key)) ordered.push(key)
  }
  return ordered
})

const treeRows = computed<TreeRow[]>(() => {
  const groups = new Map<string, TreeRow[]>()
  for (const row of cloudTreeRows.value) {
    const list = groups.get(row.rootKey) ?? []
    list.push(row)
    groups.set(row.rootKey, list)
  }
  if (localRows.value.length) groups.set('local', localRows.value)
  return rootKeysInOrder.value.flatMap((key) => groups.get(key) ?? [])
})

const cloudSearchResults = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  if (!term) return []
  return items.value.filter((item) => {
    if (!matchesFilter(item)) return false
    const haystack = [
      item.title,
      item.project ?? '',
      item.module ?? '',
      item.tags.join(' '),
      item.summary ?? '',
      item.excerpt ?? ''
    ].join(' ').toLowerCase()
    return haystack.includes(term)
  })
})

const localSearchResults = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  if (!term || !localRoot.value || localPermission.value !== 'granted') return []
  return localFiles.value.filter((file) => {
    if (!matchesKind(file.kind)) return false
    return [file.title, file.name, file.path].join(' ').toLowerCase().includes(term)
  })
})

const searchResults = computed<SearchRow[]>(() => [
  ...cloudSearchResults.value.map((item): SearchRow => ({ scope: 'cloud', item })),
  ...localSearchResults.value.map((file): SearchRow => ({ scope: 'local', file }))
])

function openSearchRow(row: SearchRow): void {
  if (row.scope === 'cloud') void openItem(row.item.kind, row.item.name)
  else void openLocalFile(row.file)
}

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (char) => ({
    '&': '&amp;',
    '<': '&lt;',
    '>': '&gt;',
    '"': '&quot;',
    "'": '&#39;'
  }[char] ?? char))
}

function highlightHtml(text: string): string {
  const raw = text || ''
  const term = keyword.value.trim()
  if (!term) return escapeHtml(raw)
  const lower = raw.toLowerCase()
  const needle = term.toLowerCase()
  let out = ''
  let cursor = 0
  while (cursor < raw.length) {
    const index = lower.indexOf(needle, cursor)
    if (index < 0) {
      out += escapeHtml(raw.slice(cursor))
      break
    }
    out += escapeHtml(raw.slice(cursor, index))
    out += '<mark class="rounded bg-black/[0.10] px-0.5 text-inherit dark:bg-white/[0.16]">'
      + escapeHtml(raw.slice(index, index + needle.length)) + '</mark>'
    cursor = index + needle.length
  }
  return out
}

function folderPathText(item: NotebookItem): string {
  const byId = foldersById.value
  const parts: string[] = []
  let cursor = item.folderId
  while (cursor) {
    const folder = byId.get(cursor)
    if (!folder) break
    parts.unshift(folder.title)
    cursor = folder.parentId
  }
  return parts.length ? parts.join(' / ') : '根目录'
}

function localFilePathText(file: LocalFileEntry): string {
  const byId = new Map(localFolders.value.map((folder) => [folder.id, folder]))
  const parts: string[] = [localFolderName.value || '本地文件夹']
  const stack: string[] = []
  let cursor = file.parentId
  while (cursor) {
    const folder = byId.get(cursor)
    if (!folder) break
    stack.unshift(folder.name)
    cursor = folder.parentId
  }
  return [...parts, ...stack].join(' / ')
}

function expandFolder(folderId: string | null | undefined): void {
  if (!folderId) return
  const next = new Set(expanded.value)
  const byId = foldersById.value
  let cursor: string | null = folderId
  while (cursor) {
    next.add(cursor)
    cursor = byId.get(cursor)?.parentId ?? null
  }
  expanded.value = next
}

function toggleFolder(folderId: string): void {
  const next = new Set(expanded.value)
  if (next.has(folderId)) next.delete(folderId)
  else next.add(folderId)
  expanded.value = next
}

const anyExpanded = computed(() => expanded.value.size > 0
  || (localRoot.value !== null && localPermission.value === 'granted'
    && (localRootExpanded.value || localExpanded.value.size > 0)))

function toggleCollapseAll(): void {
  const localReady = localRoot.value !== null && localPermission.value === 'granted'
  if (anyExpanded.value) {
    expanded.value = new Set()
    localExpanded.value = new Set()
    localRootExpanded.value = false
    return
  }
  expanded.value = new Set(folders.value.map((folder) => folder.id))
  if (localReady) {
    localRootExpanded.value = true
    localExpanded.value = new Set(localFolders.value.map((folder) => folder.id))
  }
}

function pruneExpanded(): void {
  const valid = new Set(folders.value.map((folder) => folder.id))
  expanded.value = new Set([...expanded.value].filter((id) => valid.has(id)))
}

function syncTabsWithItems(): void {
  tabs.value.forEach((tab) => {
    if (tab.scope !== 'cloud' || !tab.name) return
    const item = items.value.find((entry) => entry.kind === tab.kind && entry.name === tab.name)
    if (item) tab.folderId = item.folderId
  })
}

async function loadAll(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const [tree, projectList, todoList, templateResponse] = await Promise.all([
      getNotebookTree(),
      listProjects(),
      listTodos({ size: 500 }),
      listNoteTemplates().catch(() => null)
    ])
    folders.value = tree.folders
    items.value = tree.items
    if (!expandedInitialized) {
      expanded.value = new Set(tree.folders.map((folder) => folder.id))
      expandedInitialized = true
    } else {
      pruneExpanded()
    }
    projects.value = projectList
    todos.value = todoList.items
    if (templateResponse?.templates) {
      noteTemplates.value = templateResponse.templates
    }
    syncTabsWithItems()
    if (!targetHandled && initialTarget?.name) {
      targetHandled = true
      const targetItem = tree.items.find((entry) =>
        entry.kind === (initialTarget.kind ?? 'note') && entry.name === initialTarget.name)
      if (targetItem) void openItem(targetItem.kind, targetItem.name)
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

function draftNote(): Note {
  return {
    name: '',
    title: '未命名笔记',
    content: '',
    summary: null,
    tags: [],
    project: null,
    module: null,
    todos: [],
    purpose: 'study',
    updatedAt: ''
  }
}

async function loadTabContent(tab: NotebookTab): Promise<void> {
  if (tab.scope !== 'cloud' || !tab.name) {
    tab.loading = false
    return
  }
  tab.loading = true
  tab.error = ''
  try {
    if (tab.kind === 'note') {
      tab.note = sanitizeNote(await getNote(tab.name))
    } else {
      tab.diagram = await getDiagram(tab.name)
    }
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    tab.error = messageOf(err)
  } finally {
    tab.loading = false
  }
}

async function flushActive(): Promise<boolean> {
  const tab = activeTab.value
  if (!tab || tab.loading || tab.error) return true
  if (tab.scope === 'local') {
    try {
      if (tab.kind === 'note') {
        if (!noteEditorRef.value) return true
        const ok = await noteEditorRef.value.flushPending()
        if (!ok) {
          show('当前本地笔记尚未保存，请检查文件写入权限')
          return false
        }
        return true
      }
      if (localDiagramEditorRef.value) {
        await localDiagramEditorRef.value.save()
        if (localDiagramEditorRef.value.isDirty()) {
          show('当前本地图保存失败，请稍后重试')
          return false
        }
      }
      return true
    } catch (err) {
      show(`保存本地文件失败：${messageOf(err)}`)
      return false
    }
  }
  try {
    if (tab.kind === 'note') {
      if (!noteEditorRef.value) return true
      const ok = await noteEditorRef.value.flushPending()
      if (!ok) {
        show('当前笔记尚未保存，请检查标题后再试')
        return false
      }
      return true
    }
    if (diagramEditorRef.value) {
      await diagramEditorRef.value.save()
      if (diagramEditorRef.value.isDirty()) {
        show('当前图保存失败，请稍后重试')
        return false
      }
    }
    return true
  } catch (err) {
    handleError(err)
    return false
  }
}

function removeTab(id: string): void {
  const index = tabs.value.findIndex((tab) => tab.id === id)
  if (index < 0) return
  tabs.value.splice(index, 1)
  if (activeTabId.value === id) {
    const next = tabs.value[Math.min(index, tabs.value.length - 1)]
    activeTabId.value = next ? next.id : null
  }
}

async function switchTab(id: string): Promise<void> {
  if (activeTabId.value === id) return
  if (!(await flushActive())) return
  activeTabId.value = id
}

async function closeTab(id: string): Promise<void> {
  if (id === activeTabId.value) {
    if (!(await flushActive())) return
  }
  removeTab(id)
}

function onEditorCloseRequested(): void {
  if (activeTabId.value) removeTab(activeTabId.value)
}

function targetFolderId(): string | null {
  const tab = activeTab.value
  if (!tab || tab.scope !== 'cloud') return null
  if (tab.name) {
    const item = items.value.find((entry) => entry.kind === tab.kind && entry.name === tab.name)
    if (item) return item.folderId ?? null
  }
  return tab.folderId ?? null
}

async function openItem(kind: NotebookItemKind, name: string): Promise<void> {
  if (!(await flushActive())) return
  const existing = tabs.value.find((tab) => tab.kind === kind && tab.name === name)
  if (existing) {
    activeTabId.value = existing.id
    treeOpen.value = false
    return
  }
  const item = items.value.find((entry) => entry.kind === kind && entry.name === name)
  const tab: NotebookTab = {
    id: nextTabId(),
    scope: 'cloud',
    kind,
    name,
    title: item?.title || (kind === 'note' ? '未命名笔记' : '未命名图'),
    folderId: item?.folderId ?? null,
    note: null,
    diagram: null,
    loading: true,
    error: '',
    localFileId: '',
    localFileName: '',
    localContent: ''
  }
  tabs.value.push(tab)
  // 取回响应式代理再改字段，否则 loading 变化不会触发界面刷新
  const liveTab = tabs.value[tabs.value.length - 1]
  activeTabId.value = liveTab.id
  treeOpen.value = false
  await loadTabContent(liveTab)
}

async function newNote(folderId?: string | null): Promise<void> {
  if (!(await flushActive())) return
  const target = folderId !== undefined ? folderId : targetFolderId()
  const tab: NotebookTab = {
    id: nextTabId(),
    scope: 'cloud',
    kind: 'note',
    name: null,
    title: '未命名笔记',
    folderId: target,
    note: draftNote(),
    diagram: null,
    loading: false,
    error: '',
    localFileId: '',
    localFileName: '',
    localContent: ''
  }
  tabs.value.push(tab)
  activeTabId.value = tab.id
  expandFolder(target)
  treeOpen.value = false
  show('已新建笔记')
}

async function newDiagram(folderId?: string | null): Promise<void> {
  if (!(await flushActive())) return
  const target = folderId !== undefined ? folderId : targetFolderId()
  const tab: NotebookTab = {
    id: nextTabId(),
    scope: 'cloud',
    kind: 'diagram',
    name: null,
    title: '未命名图',
    folderId: target,
    note: null,
    diagram: null,
    loading: false,
    error: '',
    localFileId: '',
    localFileName: '',
    localContent: ''
  }
  tabs.value.push(tab)
  activeTabId.value = tab.id
  expandFolder(target)
  treeOpen.value = false
  show('已新建图')
}

async function openDiagramByName(name: string): Promise<void> {
  if (!(await flushActive())) return
  let item = items.value.find((entry) => entry.kind === 'diagram' && entry.name === name)
  if (!item) {
    try {
      const full = await getDiagram(name)
      if (full.purpose !== 'study') {
        show('这是文档页的应用图，不能在笔记里打开')
        return
      }
      item = {
        kind: 'diagram',
        name: full.name,
        title: full.title,
        folderId: null,
        project: full.project,
        module: full.module,
        tags: [],
        todos: full.todos,
        summary: null,
        excerpt: null,
        updatedAt: full.updatedAt
      }
      items.value.unshift(item)
    } catch (err) {
      handleError(err)
      return
    }
  }
  const existing = tabs.value.find((tab) => tab.scope === 'cloud' && tab.kind === 'diagram' && tab.name === name)
  if (existing) {
    activeTabId.value = existing.id
    return
  }
  const tab: NotebookTab = {
    id: nextTabId(),
    scope: 'cloud',
    kind: 'diagram',
    name,
    title: item.title,
    folderId: item.folderId,
    note: null,
    diagram: null,
    loading: true,
    error: '',
    localFileId: '',
    localFileName: '',
    localContent: ''
  }
  tabs.value.push(tab)
  const liveTab = tabs.value[tabs.value.length - 1]
  activeTabId.value = liveTab.id
  await loadTabContent(liveTab)
}

async function ensureProjectModule(projectName: string | null, moduleName: string | null): Promise<void> {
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
}

function upsertNoteItem(note: Note, folderId: string | null): void {
  const next: NotebookItem = {
    kind: 'note',
    name: note.name,
    title: note.title,
    folderId,
    project: note.project,
    module: note.module,
    tags: note.tags,
    todos: note.todos,
    summary: note.summary,
    excerpt: excerpt(note.content, 180),
    updatedAt: note.updatedAt
  }
  const index = items.value.findIndex((item) => item.kind === 'note' && item.name === note.name)
  if (index >= 0) items.value.splice(index, 1, next)
  else items.value.unshift(next)
}

async function persistNote(payload: NotePayload): Promise<boolean> {
  const tab = activeTab.value
  if (!tab || tab.scope !== 'cloud' || tab.kind !== 'note' || saving.value) return false
  saving.value = true
  try {
    await ensureProjectModule(payload.project ?? null, payload.module ?? null)
    let saved: Note
    let created = false
    if (tab.name) {
      saved = await updateNote(tab.name, payload)
    } else {
      saved = await createNote({ ...payload, purpose: 'study' })
      created = true
      tab.name = saved.name
      if (!tabs.value.some((entry) => entry.id === tab.id)) return true
    }
    tab.note = saved
    tab.title = saved.title
    let folderId = created
      ? tab.folderId
      : (items.value.find((item) => item.kind === 'note' && item.name === saved.name)?.folderId ?? tab.folderId)
    if (created && folderId) {
      try {
        await moveNotebookItem('note', saved.name, folderId)
      } catch (err) {
        folderId = null
        tab.folderId = null
        handleError(err)
      }
    }
    upsertNoteItem(saved, folderId)
    return true
  } catch (err) {
    handleError(err)
    return false
  } finally {
    saving.value = false
  }
}

async function onDiagramSaved(saved: DiagramSummary): Promise<void> {
  const tab = activeTab.value
  if (!tab || tab.scope !== 'cloud' || tab.kind !== 'diagram') return
  const wasNew = !tab.name
  tab.name = saved.name
  tab.title = saved.title
  let folderId = tab.folderId
  if (wasNew && folderId) {
    try {
      await moveNotebookItem('diagram', saved.name, folderId)
    } catch (err) {
      folderId = null
      tab.folderId = null
      handleError(err)
    }
  } else {
    const existing = items.value.find((item) => item.kind === 'diagram' && item.name === saved.name)
    if (existing) folderId = existing.folderId
  }
  const next: NotebookItem = {
    kind: 'diagram',
    name: saved.name,
    title: saved.title,
    folderId,
    project: saved.project,
    module: saved.module,
    tags: [],
    todos: saved.todos,
    summary: null,
    excerpt: null,
    updatedAt: saved.updatedAt
  }
  const index = items.value.findIndex((item) => item.kind === 'diagram' && item.name === saved.name)
  if (index >= 0) items.value.splice(index, 1, next)
  else items.value.unshift(next)
}

async function handleSummary(payload: { title: string; content: string }): Promise<void> {
  const tab = activeTab.value
  if (!tab || tab.scope !== 'cloud' || tab.kind !== 'note') return
  if (!tab.name) {
    show('请先保存文档，再生成摘要')
    return
  }
  if (summaryBusy.value) return
  summaryBusy.value = tab.name
  try {
    const result = await generateNoteSummary({
      title: payload.title || tab.title,
      content: payload.content,
      note: tab.name
    })
    const item = items.value.find((entry) => entry.kind === 'note' && entry.name === tab.name)
    if (item) item.summary = result.summary
    if (tab.note) tab.note = { ...tab.note, summary: result.summary }
    show('已生成 AI 摘要')
  } catch (err) {
    handleError(err)
  } finally {
    summaryBusy.value = null
  }
}

function applyTemplates(templates: NoteTemplate[]): void {
  noteTemplates.value = templates
}

/* ---------- 树内编辑与菜单 ---------- */
function openMenuAt(x: number, y: number, menuItems: ContextMenuItem[]): void {
  openMenu(new MouseEvent('contextmenu', { clientX: x, clientY: y }), menuItems)
}

function openCreateMenu(event: MouseEvent): void {
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  openMenuAt(rect.left, rect.bottom + 6, [
    { label: '新建笔记', icon: 'note', onSelect: () => { void newNote() } },
    { label: '新建图', icon: 'diagram', onSelect: () => { void newDiagram() } },
    { label: '新建文件夹', icon: 'folder', onSelect: () => { void createFolder(targetFolderId()) } }
  ])
}

function closeLocalTabs(): void {
  tabs.value
    .filter((tab) => tab.scope === 'local')
    .map((tab) => tab.id)
    .forEach((id) => removeTab(id))
}

async function scanLocalRoot(): Promise<void> {
  if (!localRoot.value) return
  localScanning.value = true
  try {
    const result = await scanLocalFolder(localRoot.value)
    localFolders.value = result.folders
    localFiles.value = result.files
    localFileHandles.clear()
    result.handles.forEach((handle, id) => localFileHandles.set(id, handle))
    localDirs.clear()
    result.dirs.forEach((dir, path) => localDirs.set(path, dir))
    localExpanded.value = new Set(result.folders.map((folder) => folder.id))
    localRootExpanded.value = true
    localPermission.value = 'granted'
    const valid = new Set(result.files.map((file) => file.id))
    tabs.value
      .filter((tab) => tab.scope === 'local' && !valid.has(tab.localFileId))
      .map((tab) => tab.id)
      .forEach((id) => removeTab(id))
  } catch (err) {
    show(`读取本地文件夹失败：${messageOf(err)}`)
    localPermission.value = 'needs-permission'
  } finally {
    localScanning.value = false
  }
}

async function restoreLocalAssociation(): Promise<void> {
  const folder = await loadAssociatedLocalFolder()
  if (!folder?.handle) return
  localRoot.value = folder.handle
  localFolderName.value = folder.name || folder.handle.name || '本地文件夹'
  const permission = await queryLocalPermission(folder.handle, 'readwrite')
  if (permission === 'granted' || permission === 'unknown') {
    await scanLocalRoot()
  } else {
    localPermission.value = 'needs-permission'
  }
}

async function openLocalFolder(): Promise<void> {
  if (!supportsLocalFolder()) {
    show('当前浏览器不支持打开本地文件夹，请使用 Chrome 或 Edge')
    return
  }
  try {
    const handle = await pickLocalFolder()
    if (!handle) return
    if (!(await flushActive())) return
    if (localRoot.value) closeLocalTabs()
    localRoot.value = handle
    localFolderName.value = handle.name || '本地文件夹'
    localPermission.value = 'needs-permission'
    localFolders.value = []
    localFiles.value = []
    localFileHandles.clear()
    localDirs.clear()
    localExpanded.value = new Set()
    localRootExpanded.value = true
    void setAssociatedLocalFolder(handle)
    await scanLocalRoot()
  } catch (err) {
    show(`打开本地文件夹失败：${messageOf(err)}`)
  }
}

async function grantLocalAccess(): Promise<void> {
  if (!localRoot.value) return
  if (!(await requestLocalPermission(localRoot.value, 'readwrite'))) {
    show('未获得本地文件夹访问权限')
    return
  }
  await scanLocalRoot()
}

function onLocalRootClick(row: LocalRootRow): void {
  if (row.locked) {
    void grantLocalAccess()
    return
  }
  localRootExpanded.value = !localRootExpanded.value
}

function toggleLocalFolder(folderId: string): void {
  const next = new Set(localExpanded.value)
  if (next.has(folderId)) next.delete(folderId)
  else next.add(folderId)
  localExpanded.value = next
}

function openLocalRootMenuAt(x: number, y: number): void {
  if (!localRoot.value) return
  const items: ContextMenuItem[] = []
  if (localPermission.value !== 'granted') {
    items.push({ label: '恢复访问权限', icon: 'folder', onSelect: () => { void grantLocalAccess() } })
  } else {
    items.push(
      { label: '导入到此文件夹（ZIP）', icon: 'download', onSelect: () => { startLocalImport(null) } },
      { label: '导出本地文件夹（ZIP）', icon: 'archive', onSelect: () => { void exportLocalFolder() } }
    )
  }
  items.push(
    { divider: true, label: '' },
    { label: '切换本地文件夹', icon: 'folder', onSelect: () => { void openLocalFolder() } },
    { divider: true, label: '' },
    { label: '去掉关联（不删除本地文件）', icon: 'close', onSelect: () => { void unlinkLocalFolder() } }
  )
  openMenuAt(x, y, items)
}

function openLocalRootMenu(event: MouseEvent): void {
  openLocalRootMenuAt(event.clientX, event.clientY)
}

function openLocalRootMore(event: MouseEvent): void {
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  openLocalRootMenuAt(rect.left, rect.bottom + 4)
}

async function unlinkLocalFolder(): Promise<void> {
  if (!localRoot.value) return
  const active = activeTab.value
  if (active?.scope === 'local' && !(await flushActive())) return
  closeLocalTabs()
  await clearAssociatedLocalFolder()
  localRoot.value = null
  localFolderName.value = ''
  localPermission.value = 'granted'
  localFolders.value = []
  localFiles.value = []
  localFileHandles.clear()
  localDirs.clear()
  localExpanded.value = new Set()
  localRootExpanded.value = true
  rowMenu.open = false
  show('已去掉本地文件夹关联，本地文件未被修改')
}

function localNoteFor(tab: NotebookTab): Note {
  return {
    name: tab.localFileId,
    title: tab.title,
    content: tab.localContent,
    summary: null,
    tags: [],
    project: null,
    module: null,
    todos: [],
    purpose: 'study',
    updatedAt: ''
  }
}

async function writeLocalTab(tab: NotebookTab, data: string): Promise<boolean> {
  const handle = tab.localFileId ? localFileHandles.get(tab.localFileId) : null
  if (!handle) {
    show('找不到本地文件，请重新打开本地文件夹')
    return false
  }
  if (localSaving.value) return false
  localSaving.value = true
  try {
    const writable = await handle.createWritable()
    try {
      await writable.write(data)
    } finally {
      await writable.close()
    }
    return true
  } catch (err) {
    show(`保存本地文件失败：${messageOf(err)}`)
    return false
  } finally {
    localSaving.value = false
  }
}

async function persistLocalNote(payload: NotePayload): Promise<boolean> {
  const tab = activeTab.value
  if (!tab || tab.scope !== 'local' || tab.kind !== 'note') return false
  const ok = await writeLocalTab(tab, payload.content)
  if (ok) tab.localContent = payload.content
  return ok
}

async function saveLocalScene(scene: string): Promise<boolean> {
  const tab = activeTab.value
  if (!tab || tab.scope !== 'local' || tab.kind !== 'diagram') return false
  const ok = await writeLocalTab(tab, scene)
  if (ok) tab.localContent = scene
  return ok
}

async function openLocalFile(file: LocalFileEntry): Promise<void> {
  if (!(await flushActive())) return
  const existing = tabs.value.find((tab) => tab.scope === 'local' && tab.localFileId === file.id)
  if (existing) {
    activeTabId.value = existing.id
    treeOpen.value = false
    return
  }
  const handle = localFileHandles.get(file.id)
  if (!handle) {
    show('找不到本地文件，请重新打开本地文件夹')
    return
  }
  const tab: NotebookTab = {
    id: nextTabId(),
    scope: 'local',
    kind: file.kind,
    name: null,
    title: file.title,
    folderId: null,
    note: null,
    diagram: null,
    loading: true,
    error: '',
    localFileId: file.id,
    localFileName: file.fileName,
    localContent: ''
  }
  tabs.value.push(tab)
  const liveTab = tabs.value[tabs.value.length - 1]
  activeTabId.value = liveTab.id
  treeOpen.value = false
  try {
    const content = await (await handle.getFile()).text()
    liveTab.localContent = liveTab.kind === 'diagram' && !content.trim() ? EMPTY_LOCAL_SCENE : content
  } catch (err) {
    liveTab.error = messageOf(err)
  } finally {
    liveTab.loading = false
  }
}

function stamp(): string {
  const date = new Date()
  const pad = (value: number): string => String(value).padStart(2, '0')
  return `${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}-${pad(date.getHours())}${pad(date.getMinutes())}`
}

function safeFileName(title: string): string {
  return (title.replace(/[\\/:*?"<>|]/g, '_').trim() || '未命名').slice(0, 80)
}

function downloadBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = filename
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}

function openTransferMenu(event: MouseEvent): void {
  if (importing.value) return
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  const items: ContextMenuItem[] = []
  const localReady = localRoot.value !== null && localPermission.value === 'granted'
  items.push({
    label: '打开本地文件夹',
    icon: 'folder',
    onSelect: () => { void openLocalFolder() }
  })
  items.push({ divider: true, label: '' })
  items.push({
    label: '导入到云端笔记（含 ZIP）',
    icon: 'download',
    onSelect: () => { importInput.value?.click() }
  })
  if (localReady) {
    items.push({
      label: '导入到本地文件夹（含 ZIP）',
      icon: 'download',
      onSelect: () => { startLocalImport() }
    })
  }
  items.push({ divider: true, label: '' })
  items.push({
    label: '导出云端全部（ZIP）',
    icon: 'archive',
    onSelect: () => { void exportAll() }
  })
  if (localReady) {
    items.push({
      label: '导出本地文件夹（ZIP）',
      icon: 'archive',
      onSelect: () => { void exportLocalFolder() }
    })
  }
  openMenuAt(rect.left, rect.bottom + 6, items)
}

async function exportAll(): Promise<void> {
  if (exporting.value) return
  exporting.value = true
  try {
    const blob = await exportNotebookZip()
    downloadBlob(blob, `学习笔记-${stamp()}.zip`)
    show('已开始下载云端学习笔记 ZIP')
  } catch (err) {
    handleError(err)
  } finally {
    exporting.value = false
  }
}

async function exportItem(item: NotebookItem): Promise<void> {
  try {
    const blob = await exportNotebookItem(item.kind, item.name)
    const suffix = item.kind === 'diagram' ? '.excalidraw' : '.md'
    downloadBlob(blob, `${safeFileName(item.title)}${suffix}`)
    show(item.kind === 'diagram' ? '已导出 .excalidraw' : '已导出 Markdown')
  } catch (err) {
    handleError(err)
  }
}

const MAX_LOCAL_IMPORT_BYTES = 100 * 1024 * 1024
const MAX_LOCAL_NOTE_CHARS = 200_000
const MAX_LOCAL_SCENE_CHARS = 6_000_000
const MAX_LOCAL_IMAGE_BYTES = 32 * 1024 * 1024
const MD_IMAGE_SOURCE = String.raw`(!\[[^\]]*\]\(\s*)(<[^>]+>|[^)\s]+)([^)]*\))`
const HTML_IMG_SOURCE = String.raw`(<img\b[^>]*?\bsrc=)(["'])(.*?)\2`

function normalizeLocalRelPath(path: string): string | null {
  const parts: string[] = []
  for (const segment of path.replace(/\\/g, '/').split('/')) {
    if (!segment || segment === '.') continue
    if (segment === '..') {
      if (!parts.length) return null
      parts.pop()
      continue
    }
    if (segment.startsWith('.')) return null
    parts.push(segment)
  }
  return parts.length ? parts.join('/') : ''
}

function joinLocalPath(base: string | null | undefined, rel: string): string {
  const cleanBase = (base ?? '').replace(/^\/+|\/+$/g, '')
  const cleanRel = rel.replace(/^\/+/, '')
  return cleanBase ? `${cleanBase}/${cleanRel}` : cleanRel
}

function resolveMarkdownLocalPath(baseDir: string | null, rawTarget: string): string | null {
  let target = rawTarget.trim()
  if (target.startsWith('<') && target.endsWith('>')) target = target.slice(1, -1).trim()
  if (!target || target.startsWith('/') || target.startsWith('#')) return null
  if (/^data:/i.test(target) || /^[a-zA-Z][a-zA-Z0-9+.-]*:/.test(target)) return null
  let decoded = target.split('#')[0].split('?')[0]
  try {
    decoded = decodeURIComponent(decoded)
  } catch {
    // 保留原始路径
  }
  decoded = decoded.replace(/\\/g, '/')
  if (!decoded) return null
  const parts: string[] = []
  for (const segment of (baseDir ? `${baseDir}/${decoded}` : decoded).split('/')) {
    if (!segment || segment === '.') continue
    if (segment === '..') {
      if (!parts.length) return null
      parts.pop()
      continue
    }
    parts.push(segment)
  }
  return parts.length ? parts.join('/') : null
}

function markdownRelativeImageRefs(content: string): string[] {
  const refs = new Set<string>()
  for (const match of content.matchAll(new RegExp(MD_IMAGE_SOURCE, 'g'))) refs.add(match[2])
  for (const match of content.matchAll(new RegExp(HTML_IMG_SOURCE, 'gi'))) refs.add(match[3])
  return [...refs]
}

function fileToDataUrl(file: Blob): Promise<string> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onload = () => resolve(String(reader.result ?? ''))
    reader.onerror = () => reject(reader.error ?? new Error('读取图片失败'))
    reader.readAsDataURL(file)
  })
}

async function inlineLocalMarkdownImages(content: string, mdFolderId: string | null): Promise<string> {
  if (!localRoot.value) return content
  const replacements = new Map<string, string>()
  for (const raw of markdownRelativeImageRefs(content)) {
    const resolved = resolveMarkdownLocalPath(mdFolderId, raw)
    if (!resolved) continue
    try {
      const handle = await resolveLocalFile(localRoot.value, resolved, false, localDirs)
      const file = await handle.getFile()
      if (file.size > MAX_LOCAL_IMAGE_BYTES) continue
      if (!file.type.startsWith('image/') && !isLocalImageName(resolved)) continue
      replacements.set(raw, await fileToDataUrl(file))
    } catch {
      // 图片缺失时保留原链接
    }
  }
  if (!replacements.size) return content
  let output = content.replace(new RegExp(MD_IMAGE_SOURCE, 'g'),
    (_full, prefix: string, target: string, suffix: string) =>
      `${prefix}${replacements.get(target) ?? target}${suffix}`)
  output = output.replace(new RegExp(HTML_IMG_SOURCE, 'gi'),
    (_full, prefix: string, quote: string, target: string) =>
      `${prefix}${quote}${replacements.get(target) ?? target}${quote}`)
  return output
}

function openLocalFileMenuAt(x: number, y: number, file: LocalFileEntry): void {
  openMenuAt(x, y, [
    { label: '打开', icon: 'edit', onSelect: () => { void openLocalFile(file) } },
    {
      label: file.kind === 'diagram' ? '导出 .excalidraw' : '导出 Markdown',
      icon: 'download',
      onSelect: () => { void exportLocalFile(file) }
    }
  ])
}

function openLocalFileMenu(event: MouseEvent, file: LocalFileEntry): void {
  openLocalFileMenuAt(event.clientX, event.clientY, file)
}

function openLocalFileMore(event: MouseEvent, file: LocalFileEntry): void {
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  openLocalFileMenuAt(rect.left, rect.bottom + 4, file)
}

async function exportLocalFile(file: LocalFileEntry): Promise<void> {
  if (!localRoot.value) return
  try {
    const handle = localFileHandles.get(file.id)
      ?? await resolveLocalFile(localRoot.value, file.id, false, localDirs)
    let content = await (await handle.getFile()).text()
    if (file.kind === 'note') content = await inlineLocalMarkdownImages(content, file.parentId)
    const type = file.kind === 'diagram' ? 'application/json' : 'text/markdown'
    const blob = new Blob([content], { type })
    const suffix = file.kind === 'diagram' ? '.excalidraw' : '.md'
    downloadBlob(blob, file.fileName || `${safeFileName(file.title)}${suffix}`)
    show(file.kind === 'diagram' ? '已导出 .excalidraw' : '已导出 Markdown')
  } catch (err) {
    show(`导出本地文件失败：${messageOf(err)}`)
  }
}

async function exportLocalFolder(): Promise<void> {
  if (!localRoot.value || localPermission.value !== 'granted') {
    show('请先打开并授权本地文件夹')
    return
  }
  if (exporting.value) return
  exporting.value = true
  try {
    const files = new Map<string, Uint8Array | string>()
    for (const folder of localFolders.value) files.set(`${folder.path}/`, new Uint8Array())
    for (const file of localFiles.value) {
      const handle = localFileHandles.get(file.id)
      if (!handle) continue
      const content = await (await handle.getFile()).text()
      files.set(file.path, content)
      if (file.kind !== 'note') continue
      for (const raw of markdownRelativeImageRefs(content)) {
        const resolved = resolveMarkdownLocalPath(file.parentId, raw)
        if (!resolved || files.has(resolved)) continue
        try {
          const imageHandle = await resolveLocalFile(localRoot.value, resolved, false, localDirs)
          const imageFile = await imageHandle.getFile()
          if (imageFile.size > MAX_LOCAL_IMAGE_BYTES) continue
          if (!imageFile.type.startsWith('image/') && !isLocalImageName(resolved)) continue
          files.set(resolved, new Uint8Array(await imageFile.arrayBuffer()))
        } catch {
          // 缺失图片跳过，不影响其它文件
        }
      }
    }
    const zip = zipStore(Array.from(files, ([filePath, data]) => ({
      path: filePath,
      data,
      directory: filePath.endsWith('/')
    })))
    downloadBlob(new Blob([zip], { type: 'application/zip' }),
      `${safeFileName(localFolderName.value || '本地笔记')}-${stamp()}.zip`)
    show(`已开始下载本地文件夹 ZIP（含 ${localFiles.value.length} 个笔记与图）`)
  } catch (err) {
    show(`导出本地文件夹失败：${messageOf(err)}`)
  } finally {
    exporting.value = false
  }
}

function startLocalImport(targetFolderId?: string | null): void {
  if (!localRoot.value || localPermission.value !== 'granted') {
    show('请先打开并授权本地文件夹')
    return
  }
  if (importing.value) return
  if (targetFolderId === undefined) {
    const tab = activeTab.value
    const activeFile = tab?.scope === 'local'
      ? localFiles.value.find((file) => file.id === tab.localFileId)
      : undefined
    localImportTarget.value = activeFile?.parentId ?? null
  } else {
    localImportTarget.value = targetFolderId
  }
  localImportInput.value?.click()
}

async function writeLocalImportEntry(
  targetFolder: string,
  relPath: string,
  data: string | Uint8Array,
  skipExisting: boolean,
  counters: { folders: number }
): Promise<'written' | 'exists'> {
  const root = localRoot.value
  if (!root) throw new Error('本地文件夹未打开')
  const normalized = normalizeLocalRelPath(relPath)
  if (!normalized) throw new Error('文件路径不合法')
  const fullPath = joinLocalPath(targetFolder, normalized)
  if (skipExisting) {
    try {
      await resolveLocalFile(root, fullPath, false, localDirs)
      return 'exists'
    } catch {
      // 文件不存在时继续创建
    }
  }
  const parts = fullPath.split('/')
  parts.pop()
  let prefix = ''
  for (const segment of parts) {
    prefix = prefix ? `${prefix}/${segment}` : segment
    if (localDirs.has(prefix)) continue
    try {
      await resolveLocalDirectory(root, prefix, false, localDirs)
    } catch {
      await resolveLocalDirectory(root, prefix, true, localDirs)
      counters.folders += 1
    }
  }
  const handle = await resolveLocalFile(root, fullPath, true, localDirs)
  const writable = await handle.createWritable()
  try {
    await writable.write(data)
  } finally {
    await writable.close()
  }
  return 'written'
}

async function ensureLocalImportDir(targetFolder: string, relPath: string, counters: { folders: number }): Promise<void> {
  const root = localRoot.value
  if (!root) return
  const normalized = normalizeLocalRelPath(relPath)
  if (!normalized) return
  const fullPath = joinLocalPath(targetFolder, normalized)
  let prefix = ''
  for (const segment of fullPath.split('/')) {
    prefix = prefix ? `${prefix}/${segment}` : segment
    if (localDirs.has(prefix)) continue
    try {
      await resolveLocalDirectory(root, prefix, false, localDirs)
    } catch {
      await resolveLocalDirectory(root, prefix, true, localDirs)
      counters.folders += 1
    }
  }
}

async function uniqueLocalFileName(targetFolder: string, desiredName: string): Promise<string> {
  const root = localRoot.value
  if (!root) return desiredName
  const exists = async (name: string): Promise<boolean> => {
    try {
      await resolveLocalFile(root, joinLocalPath(targetFolder, name), false, localDirs)
      return true
    } catch {
      return false
    }
  }
  if (!(await exists(desiredName))) return desiredName
  const lower = desiredName.toLowerCase()
  const suffix = lower.endsWith('.excalidraw') ? '.excalidraw'
    : lower.endsWith('.markdown') ? '.markdown'
      : lower.endsWith('.md') ? '.md'
        : ''
  const base = suffix ? desiredName.slice(0, -suffix.length) : desiredName
  for (let index = 1; index <= 999; index += 1) {
    const candidate = `${base} (${index})${suffix}`
    if (!(await exists(candidate))) return candidate
  }
  throw new Error('同名文件过多，无法生成新文件名')
}

async function onLocalImportFiles(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  if (!files.length || !localRoot.value || localPermission.value !== 'granted' || importing.value) return
  importing.value = true
  const target = localImportTarget.value ?? ''
  const counters = { folders: 0 }
  let notes = 0
  let diagrams = 0
  let images = 0
  let ignored = 0
  let existing = 0
  let failed = 0
  const warnings: string[] = []
  const warn = (message: string): void => {
    if (warnings.length < 5) warnings.push(message)
  }
  try {
    for (const file of files) {
      try {
        const lower = file.name.toLowerCase()
        if (lower.endsWith('.zip')) {
          if (file.size > MAX_LOCAL_IMPORT_BYTES) throw new Error('ZIP 文件超过 100MB 限制')
          const result = await unzipEntries(await file.arrayBuffer())
          ignored += result.skipped
          result.warnings.forEach(warn)
          for (const entry of result.entries) {
            const normalized = normalizeLocalRelPath(entry.path)
            if (!normalized) {
              ignored += 1
              continue
            }
            if (entry.directory) {
              try {
                await ensureLocalImportDir(target, normalized, counters)
              } catch (err) {
                failed += 1
                warn(`${normalized}：${messageOf(err)}`)
              }
              continue
            }
            const kind = localFileKind(normalized)
            const image = isLocalImageName(normalized)
            if (!kind && !image) {
              ignored += 1
              continue
            }
            if (kind === 'note' && entry.data.length > MAX_LOCAL_NOTE_CHARS) {
              ignored += 1
              warn(`${normalized} 超过文本大小限制，已跳过`)
              continue
            }
            if (kind === 'diagram' && entry.data.length > MAX_LOCAL_SCENE_CHARS) {
              ignored += 1
              warn(`${normalized} 超过图大小限制，已跳过`)
              continue
            }
            if (!kind && entry.data.length > MAX_LOCAL_IMAGE_BYTES) {
              ignored += 1
              warn(`${normalized} 超过图片大小限制，已跳过`)
              continue
            }
            const outcome = await writeLocalImportEntry(target, normalized, entry.data, true, counters)
            if (outcome === 'exists') {
              existing += 1
              continue
            }
            if (kind === 'note') notes += 1
            else if (kind === 'diagram') diagrams += 1
            else images += 1
          }
          continue
        }
        const kind = localFileKind(file.name)
        if (!kind) {
          ignored += 1
          continue
        }
        const text = await file.text()
        if (kind === 'note' && text.length > MAX_LOCAL_NOTE_CHARS) {
          ignored += 1
          warn(`${file.name} 超过文本大小限制，已跳过`)
          continue
        }
        if (kind === 'diagram' && text.length > MAX_LOCAL_SCENE_CHARS) {
          ignored += 1
          warn(`${file.name} 超过图大小限制，已跳过`)
          continue
        }
        const uniqueName = await uniqueLocalFileName(target, file.name)
        await writeLocalImportEntry(target, uniqueName, text, false, counters)
        if (kind === 'note') notes += 1
        else diagrams += 1
      } catch (err) {
        failed += 1
        warn(`${file.name}：${messageOf(err)}`)
      }
    }
    keyword.value = ''
    filter.value = 'all'
    await scanLocalRoot()
    const parts: string[] = []
    if (counters.folders) parts.push(`${counters.folders} 个文件夹`)
    if (notes) parts.push(`${notes} 篇笔记`)
    if (diagrams) parts.push(`${diagrams} 张图`)
    if (images) parts.push(`${images} 张图片`)
    if (ignored) parts.push(`忽略 ${ignored} 个文件`)
    if (existing) parts.push(`跳过已有 ${existing} 个文件`)
    let message = parts.length
      ? `已导入到本地文件夹：${parts.join('、')}`
      : '没有可导入的本地笔记、图或图片'
    if (failed) message += `；${failed} 个文件导入失败`
    if (warnings.length) {
      message += `；${warnings[0]}`
      if (warnings.length > 1) message += ` 等 ${warnings.length} 条提示`
    }
    show(message)
  } catch (err) {
    show(`导入本地文件夹失败：${messageOf(err)}`)
  } finally {
    importing.value = false
  }
}

function summarizeImport(result: NotebookImportResult): string {
  const parts: string[] = []
  if (result.foldersCreated) parts.push(`${result.foldersCreated} 个文件夹`)
  if (result.notesImported) parts.push(`${result.notesImported} 篇笔记`)
  if (result.diagramsImported) parts.push(`${result.diagramsImported} 张图`)
  if (result.imagesImported) parts.push(`${result.imagesImported} 张图片`)
  if (result.ignoredFiles) parts.push(`忽略 ${result.ignoredFiles} 个文件`)
  let message = parts.length ? `已导入：${parts.join('、')}` : '没有可导入的学习笔记、图或图片'
  if (result.warnings.length) {
    message += `；${result.warnings[0]}`
    if (result.warnings.length > 1) message += ` 等 ${result.warnings.length} 条提示`
  }
  return message
}

async function reloadTreeAfterImport(): Promise<void> {
  const tree = await getNotebookTree()
  folders.value = tree.folders
  items.value = tree.items
  expanded.value = new Set(tree.folders.map((folder) => folder.id))
  syncTabsWithItems()
}

async function onImportFiles(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  if (!files.length || importing.value) return
  importing.value = true
  const folderId = targetFolderId()
  const total: NotebookImportResult = {
    foldersCreated: 0,
    notesImported: 0,
    diagramsImported: 0,
    imagesImported: 0,
    ignoredFiles: 0,
    warnings: []
  }
  let failed = 0
  try {
    for (const file of files) {
      try {
        const result = await importNotebookFile(file, folderId)
        total.foldersCreated += result.foldersCreated
        total.notesImported += result.notesImported
        total.diagramsImported += result.diagramsImported
        total.imagesImported += result.imagesImported
        total.ignoredFiles += result.ignoredFiles
        total.warnings.push(...result.warnings)
      } catch (err) {
        if (err instanceof ApiError && err.status === 401) {
          emit('unauthorized')
          return
        }
        failed += 1
        if (total.warnings.length < 5) {
          total.warnings.push(`${file.name}：${messageOf(err)}`)
        }
      }
    }
    keyword.value = ''
    filter.value = 'all'
    await reloadTreeAfterImport()
    const imported = total.notesImported + total.diagramsImported > 0
    let message = summarizeImport(total)
    if (failed) message += `；${failed} 个文件导入失败`
    if (!imported && failed && total.warnings[0]) message = total.warnings[0]
    show(message)
  } catch (err) {
    handleError(err)
  } finally {
    importing.value = false
  }
}

function openRowMenuAt(x: number, y: number, kind: 'folder' | NotebookItemKind, target: NotebookFolder | NotebookItem): void {
  if (kind === 'folder') {
    const folder = target as NotebookFolder
    openMenuAt(x, y, [
      { label: '新建笔记', icon: 'note', onSelect: () => { void newNote(folder.id) } },
      { label: '新建图', icon: 'diagram', onSelect: () => { void newDiagram(folder.id) } },
      { label: '新建子文件夹', icon: 'folder', onSelect: () => { void createFolder(folder.id) } },
      { divider: true, label: '' },
      { label: '重命名', icon: 'edit', onSelect: () => { startRename(folder) } },
      { label: '删除', icon: 'trash', danger: true, onSelect: () => { requestDeleteFolder(folder) } }
    ])
    return
  }
  const item = target as NotebookItem
  const menuItems: ContextMenuItem[] = [
    { label: '打开', icon: 'edit', onSelect: () => { void openItem(item.kind, item.name) } },
    {
      label: item.kind === 'diagram' ? '导出 .excalidraw' : '导出 Markdown',
      icon: 'download',
      onSelect: () => { void exportItem(item) }
    }
  ]
  if (item.folderId) {
    menuItems.push({
      label: '移到根目录',
      icon: 'folder',
      onSelect: () => { void moveItemToRoot(item) }
    })
  }
  menuItems.push({ divider: true, label: '' })
  menuItems.push({
    label: '删除',
    icon: 'trash',
    danger: true,
    onSelect: () => { requestDeleteItem(item) }
  })
  openMenuAt(x, y, menuItems)
}

function openRowMenu(event: MouseEvent, kind: 'folder' | NotebookItemKind, target: NotebookFolder | NotebookItem): void {
  openRowMenuAt(event.clientX, event.clientY, kind, target)
}

function openRowMore(event: MouseEvent, kind: 'folder' | NotebookItemKind, target: NotebookFolder | NotebookItem): void {
  const rect = (event.currentTarget as HTMLElement).getBoundingClientRect()
  openRowMenuAt(rect.left, rect.bottom + 4, kind, target)
}

async function createFolder(parentId: string | null): Promise<void> {
  try {
    const folder = await createNotebookFolder({ title: '新建文件夹', parentId })
    folders.value.push(folder)
    expandFolder(parentId)
    renamingFolderId.value = folder.id
    renameValue.value = folder.title
    await nextTick()
    const input = document.getElementById('notebook-rename-input') as HTMLInputElement | null
    if (input) {
      input.focus()
      input.select()
    }
    show('已新建文件夹')
  } catch (err) {
    handleError(err)
  }
}

function startRename(folder: NotebookFolder): void {
  renamingFolderId.value = folder.id
  renameValue.value = folder.title
  void nextTick(() => {
    const input = document.getElementById('notebook-rename-input') as HTMLInputElement | null
    if (input) {
      input.focus()
      input.select()
    }
  })
}

async function commitRename(): Promise<void> {
  const id = renamingFolderId.value
  if (!id) return
  const folder = folders.value.find((entry) => entry.id === id)
  const value = renameValue.value.trim()
  renamingFolderId.value = null
  renameValue.value = ''
  if (!folder || !value || value === folder.title) return
  const previous = folder.title
  folder.title = value
  try {
    const updated = await updateNotebookFolder(id, { title: value })
    Object.assign(folder, updated)
  } catch (err) {
    folder.title = previous
    handleError(err)
  }
}

function cancelRename(): void {
  renamingFolderId.value = null
  renameValue.value = ''
}

function requestDeleteFolder(folder: NotebookFolder): void {
  pendingDelete.value = {
    kind: 'folder',
    id: folder.id,
    title: '删除文件夹',
    message: `确定删除文件夹「${folder.title || '未命名'}」？其中的文档和图会移到上一级，不会删除内容。`
  }
}

function requestDeleteItem(item: NotebookItem): void {
  pendingDelete.value = {
    kind: item.kind,
    id: item.name,
    title: item.kind === 'diagram' ? '删除图' : '删除文档',
    message: `确定删除「${item.title || '未命名'}」？删除后不可恢复。`
  }
}

function collectFolderIds(rootId: string): Set<string> {
  const ids = new Set<string>([rootId])
  let changed = true
  while (changed) {
    changed = false
    for (const folder of folders.value) {
      if (folder.parentId && ids.has(folder.parentId) && !ids.has(folder.id)) {
        ids.add(folder.id)
        changed = true
      }
    }
  }
  return ids
}

function closeTabsFor(kind: NotebookItemKind, name: string): void {
  tabs.value
    .filter((tab) => tab.kind === kind && tab.name === name)
    .map((tab) => tab.id)
    .forEach((id) => removeTab(id))
}

async function confirmDelete(): Promise<void> {
  const target = pendingDelete.value
  if (!target) return
  pendingDelete.value = null
  rowMenu.open = false
  try {
    if (target.kind === 'folder') {
      const folder = folders.value.find((entry) => entry.id === target.id)
      const parentId = folder?.parentId ?? null
      await deleteNotebookFolder(target.id)
      const doomed = collectFolderIds(target.id)
      folders.value = folders.value.filter((entry) => !doomed.has(entry.id))
      items.value.forEach((item) => {
        if (item.folderId && doomed.has(item.folderId)) item.folderId = parentId
      })
      tabs.value.forEach((tab) => {
        if (tab.folderId && doomed.has(tab.folderId)) tab.folderId = parentId
      })
      expanded.value = new Set([...expanded.value].filter((id) => !doomed.has(id)))
      show('已删除文件夹，内容已移到上一级')
      return
    }
    if (target.kind === 'note') {
      await deleteNote(target.id)
      items.value = items.value.filter((item) => !(item.kind === 'note' && item.name === target.id))
      closeTabsFor('note', target.id)
      show('已删除文档')
      return
    }
    await deleteDiagram(target.id)
    items.value = items.value.filter((item) => !(item.kind === 'diagram' && item.name === target.id))
    closeTabsFor('diagram', target.id)
    show('已删除图')
  } catch (err) {
    handleError(err)
  }
}

async function moveItemToRoot(item: NotebookItem): Promise<void> {
  if (!item.folderId) return
  try {
    await moveNotebookItem(item.kind, item.name, null)
    item.folderId = null
    const tab = tabs.value.find((entry) => entry.kind === item.kind && entry.name === item.name)
    if (tab) tab.folderId = null
    show('已移到根目录')
  } catch (err) {
    handleError(err)
  }
}

/* ---------- 拖拽移动 ---------- */
function onDragStart(event: DragEvent, kind: DragState['kind'], id: string, rootKey: string | null = null): void {
  if (renamingFolderId.value) {
    event.preventDefault()
    return
  }
  dragging.value = { kind, id, rootKey }
  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.setData('text/plain', `${kind}:${id}`)
  }
}

function onDragEnd(): void {
  dragging.value = null
  dropTarget.value = null
  dropRoot.value = null
}

function resolveDropTarget(event: DragEvent): { folderId: string | null; row: HTMLElement | null } {
  const scrollEl = treeScrollRef.value
  const target = event.target instanceof Element ? event.target : null
  if (!scrollEl || !target || !scrollEl.contains(target)) return { folderId: null, row: null }
  const row = target.closest<HTMLElement>('[data-row]')
  if (!row) return { folderId: null, row: null }
  if (row.dataset.rowKind === 'folder') {
    return { folderId: row.dataset.folderId ?? null, row }
  }
  const item = items.value.find((entry) =>
    entry.kind === row.dataset.itemKind && entry.name === row.dataset.itemName)
  return { folderId: item?.folderId ?? null, row }
}

function rootReorderTarget(event: DragEvent, drag: DragState): { key: string; place: 'before' | 'after' } | null {
  if (!drag.rootKey) return null
  const scrollEl = treeScrollRef.value
  const target = event.target instanceof Element ? event.target : null
  if (!scrollEl || !target || !scrollEl.contains(target)) return null
  const row = target.closest<HTMLElement>('[data-row]')
  if (!row || row.dataset.root !== 'true') return null
  const key = row.dataset.rootKey
  if (!key || key === drag.rootKey) return null
  const rect = row.getBoundingClientRect()
  const offset = event.clientY - rect.top
  if (drag.kind !== 'local-root' && row.dataset.rowKind === 'folder'
    && offset > 8 && offset < rect.height - 8) {
    return null
  }
  return { key, place: offset < rect.height / 2 ? 'before' : 'after' }
}

function reorderRoot(fromKey: string, toKey: string, place: 'before' | 'after'): void {
  if (fromKey === toKey) return
  const keys = rootKeysInOrder.value.filter((key) => key !== fromKey)
  const index = keys.indexOf(toKey)
  if (index < 0) return
  keys.splice(place === 'before' ? index : index + 1, 0, fromKey)
  rootOrder.value = keys
  try {
    localStorage.setItem(ROOT_ORDER_KEY, JSON.stringify(keys))
  } catch {
    // 本地存储不可用时只保留本次会话排序
  }
}

function currentParentOfDragging(): string | null | undefined {
  const drag = dragging.value
  if (!drag || drag.kind === 'local-root') return undefined
  if (drag.kind === 'folder') {
    return folders.value.find((folder) => folder.id === drag.id)?.parentId ?? null
  }
  return items.value.find((item) => item.kind === drag.kind && item.name === drag.id)?.folderId ?? null
}

function isValidDrop(drag: DragState | null, folderId: string | null): boolean {
  if (!drag || drag.kind === 'local-root') return false
  if (drag.kind === 'folder' && folderId) {
    let cursor: string | null = folderId
    while (cursor) {
      if (cursor === drag.id) return false
      cursor = foldersById.value.get(cursor)?.parentId ?? null
    }
  }
  return true
}

function onTreeDragOver(event: DragEvent): void {
  const drag = dragging.value
  if (!drag) return
  event.preventDefault()
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
  const rootTarget = rootReorderTarget(event, drag)
  if (rootTarget) {
    dropRoot.value = rootTarget
    dropTarget.value = null
    return
  }
  dropRoot.value = null
  if (drag.kind === 'local-root') {
    dropTarget.value = null
    return
  }
  const resolved = resolveDropTarget(event)
  if (resolved.row?.dataset.rowKind?.startsWith('local-')) {
    dropTarget.value = null
    return
  }
  if (!resolved.row && !treeScrollRef.value) {
    dropTarget.value = null
    return
  }
  const folderId = resolved.row ? resolved.folderId : null
  if (!isValidDrop(drag, folderId) || currentParentOfDragging() === folderId) {
    dropTarget.value = null
    return
  }
  dropTarget.value = folderId ?? '__root__'
}

function onTreeDragLeave(event: DragEvent): void {
  const current = event.currentTarget as HTMLElement | null
  const next = event.relatedTarget as Node | null
  if (!current || !next || !current.contains(next)) {
    dropTarget.value = null
    dropRoot.value = null
  }
}

async function onTreeDrop(event: DragEvent): Promise<void> {
  const drag = dragging.value
  const rootDrop = dropRoot.value
  dragging.value = null
  dropTarget.value = null
  dropRoot.value = null
  if (!drag) return
  if (rootDrop && drag.rootKey && rootDrop.key !== drag.rootKey) {
    reorderRoot(drag.rootKey, rootDrop.key, rootDrop.place)
    return
  }
  if (drag.kind === 'local-root') return
  const resolved = resolveDropTarget(event)
  if (resolved.row?.dataset.rowKind?.startsWith('local-')) return
  const targetFolderId = resolved.row ? resolved.folderId : null
  if (!isValidDrop(drag, targetFolderId)) return
  if (drag.kind === 'folder') {
    const folder = folders.value.find((entry) => entry.id === drag.id)
    if (!folder || folder.parentId === targetFolderId) return
    try {
      const updated = await updateNotebookFolder(drag.id, { parentId: targetFolderId })
      Object.assign(folder, updated)
      expandFolder(targetFolderId)
      show(targetFolderId ? '已移动文件夹' : '已移到根目录')
    } catch (err) {
      handleError(err)
    }
    return
  }
  const item = items.value.find((entry) => entry.kind === drag.kind && entry.name === drag.id)
  if (!item || (item.folderId ?? null) === targetFolderId) return
  try {
    await moveNotebookItem(item.kind, item.name, targetFolderId)
    item.folderId = targetFolderId
    const tab = tabs.value.find((entry) => entry.kind === item.kind && entry.name === item.name)
    if (tab) tab.folderId = targetFolderId
    expandFolder(targetFolderId)
    const targetFolder = targetFolderId ? foldersById.value.get(targetFolderId) : null
    show('已移动到「' + (targetFolder?.title ?? '根目录') + '」')
  } catch (err) {
    handleError(err)
  }
}

let desktopQuery: MediaQueryList | null = null

function syncDesktopLayout(event?: MediaQueryListEvent): void {
  desktopLayout.value = event ? event.matches : Boolean(desktopQuery?.matches)
}

function setTreeCollapsed(value: boolean): void {
  treeCollapsed.value = value
  try {
    localStorage.setItem(TREE_COLLAPSED_KEY, value ? '1' : '0')
  } catch {
    // 本地存储不可用时只保留本次会话的折叠状态
  }
}

function toggleTreePane(): void {
  if (desktopLayout.value) {
    setTreeCollapsed(!treeCollapsed.value)
    treeOpen.value = false
    return
  }
  treeOpen.value = true
}

onMounted(() => {
  desktopQuery = window.matchMedia('(min-width: 768px)')
  syncDesktopLayout()
  desktopQuery.addEventListener('change', syncDesktopLayout)
  void loadAll()
  void restoreLocalAssociation()
})

// 切到其他模块时尽量把当前编辑保存掉，避免 900ms 防抖内的改动丢失
onBeforeUnmount(() => {
  desktopQuery?.removeEventListener('change', syncDesktopLayout)
  void flushActive()
})
</script>

<template>
  <div class="ws-view notebook-view flex h-[calc(100dvh-12rem)] min-h-[560px] flex-col lg:h-[calc(100dvh-4rem)]">
    <div
      v-if="treeOpen"
      class="fixed inset-0 z-40 bg-black/35 md:hidden"
      aria-hidden="true"
      @click="treeOpen = false"
    ></div>
    <div
      class="flex min-h-0 flex-1 overflow-hidden rounded-xl border border-black/[0.08] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-white/[0.08] dark:bg-[#111111]"
    >
      <!-- 笔记树 -->
      <aside
        class="notebook-tree-pane flex shrink-0 flex-col border-r border-black/[0.08] bg-white dark:border-white/[0.08] dark:bg-[#111111]"
        :class="{ 'notebook-tree-open': treeOpen, 'notebook-tree-collapsed': treeCollapsed }"
        aria-label="笔记树"
      >
        <div class="flex flex-col gap-2 px-3 pb-2 pt-3">
          <div class="flex items-start justify-between gap-2">
            <div class="min-w-0">
              <h2 class="text-[16px] font-semibold tracking-[-0.02em]">笔记</h2>
              <p class="mt-0.5 text-[11px] leading-relaxed text-[#71717a] dark:text-[#a1a1a1]">
                {{ counts.folders }} 个文件夹 · {{ counts.notes }} 篇学习笔记 · {{ counts.diagrams }} 张学习图
              </p>
            </div>
            <div class="flex flex-none items-center gap-1">
              <button
                type="button"
                class="grid h-8 w-8 place-items-center rounded-lg text-[#52525b] transition-colors hover:bg-black/[0.05] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
                aria-label="打开本地文件夹"
                title="打开本地文件夹（只加载 Markdown / Excalidraw）"
                @click.stop="openLocalFolder"
              >
                <NotebookIcon name="folder" :size="16" />
              </button>
              <button
                type="button"
                class="grid h-8 w-8 place-items-center rounded-lg text-[#52525b] transition-colors hover:bg-black/[0.05] hover:text-[#18181b] disabled:opacity-50 dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
                aria-label="导入导出"
                title="导入 / 导出"
                :disabled="importing || exporting"
                @click.stop="openTransferMenu($event)"
              >
                <NotebookIcon name="transfer" :size="16" />
              </button>
              <button
                type="button"
                class="inline-flex h-8 items-center gap-1 rounded-lg bg-[#18181b] px-2.5 text-[12px] font-semibold text-white transition-opacity hover:opacity-85 dark:bg-[#ededed] dark:text-[#0a0a0a]"
                aria-haspopup="menu"
                @click.stop="openCreateMenu($event)"
              >
                <NotebookIcon name="plus" :size="12" />新建<NotebookIcon name="chevron-down" :size="10" class="opacity-70" />
              </button>
              <button
                type="button"
                class="grid h-8 w-8 place-items-center rounded-lg text-[#52525b] hover:bg-black/[0.05] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] md:hidden"
                aria-label="关闭笔记树"
                @click="treeOpen = false"
              >
                <NotebookIcon name="x" :size="14" />
              </button>
            </div>
          </div>

          <div
            class="flex h-[34px] items-center gap-1.5 rounded-lg border border-black/[0.08] bg-[#fafafa] px-2.5 transition-colors focus-within:border-black/20 focus-within:bg-white dark:border-white/[0.10] dark:bg-white/[0.04] dark:focus-within:border-white/25 dark:focus-within:bg-white/[0.06]"
          >
            <NotebookIcon name="search" :size="13" class="text-[#71717a] dark:text-[#a1a1a1]" />
            <input
              v-model="keyword"
              type="search"
              class="min-w-0 flex-1 border-0 bg-transparent text-[12px] text-[#18181b] outline-none placeholder:text-[#899099] dark:text-[#ededed] dark:placeholder:text-[#8a8a93]"
              placeholder="搜索笔记、图或本地文件"
              aria-label="搜索笔记树"
              autocomplete="off"
            >
            <button
              v-if="keyword"
              type="button"
              class="grid h-5 w-5 place-items-center rounded text-[#71717a] hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
              aria-label="清除搜索"
              @click="keyword = ''"
            >
              <NotebookIcon name="x" :size="11" />
            </button>
          </div>

          <div class="flex items-center gap-1" role="group" aria-label="筛选条目类型">
            <button
              v-for="option in filterOptions"
              :key="option.value"
              type="button"
              class="inline-flex h-6 items-center rounded-full px-2.5 text-[11px] font-medium transition-colors"
              :class="filter === option.value
                ? 'bg-[#e9e9ec] text-[#18181b] dark:bg-white/[0.14] dark:text-[#ededed]'
                : 'text-[#52525b] hover:bg-black/[0.04] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]'"
              :aria-pressed="filter === option.value"
              @click="filter = option.value"
            >{{ option.label }}</button>
          </div>
        </div>

        <div
          ref="treeScrollRef"
          class="min-h-0 flex-1 overflow-y-auto px-2 pb-3"
          :class="{ 'ws-drop-target rounded-lg': dropTarget === '__root__' }"
          role="tree"
          aria-label="笔记树"
          @dragover.prevent="onTreeDragOver"
          @dragleave="onTreeDragLeave"
          @drop.prevent="onTreeDrop"
        >
          <div v-if="loading" class="flex flex-col gap-2 px-1 py-2" aria-label="正在加载">
            <div
              v-for="index in 6"
              :key="index"
              class="h-7 animate-pulse rounded-lg bg-black/[0.05] dark:bg-white/[0.06]"
            ></div>
          </div>
          <div v-else-if="error" class="px-2 py-6 text-center">
            <p class="text-[12px] font-medium">加载失败</p>
            <p class="mt-1 text-[11px] text-[#52525b] dark:text-[#a1a1a1]">{{ error }}</p>
            <Button class="mt-3" variant="secondary" @click="loadAll">重试</Button>
          </div>
          <template v-else-if="keyword.trim()">
            <div v-if="!searchResults.length" class="px-2 py-8 text-center text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
              没有匹配的笔记或图
              <div>
                <button type="button" class="text-[11px] font-medium underline underline-offset-2" @click="keyword = ''">清除搜索</button>
              </div>
            </div>
            <button
              v-for="row in searchResults"
              :key="row.scope === 'cloud' ? 'c:' + row.item.kind + ':' + row.item.name : 'l:' + row.file.id"
              type="button"
              class="flex w-full items-start gap-2 rounded-lg px-2 py-1.5 text-left transition-colors hover:bg-black/[0.04] dark:hover:bg-white/[0.06]"
              @click="openSearchRow(row)"
            >
              <NotebookIcon
                :name="(row.scope === 'cloud' ? row.item.kind : row.file.kind) === 'diagram' ? 'diagram' : 'file'"
                :size="15"
                class="mt-0.5 text-[#71717a] dark:text-[#a1a1a1]"
              />
              <span class="flex min-w-0 flex-col gap-0.5">
                <template v-if="row.scope === 'cloud'">
                  <span class="truncate text-[12.5px] font-medium text-[#18181b] dark:text-[#ededed]" v-html="highlightHtml(row.item.title)"></span>
                  <span class="truncate text-[11px] text-[#71717a] dark:text-[#a1a1a1]">
                    {{ folderPathText(row.item) }} · {{ row.item.kind === 'diagram' ? '图' : '文档' }}
                  </span>
                </template>
                <template v-else>
                  <span class="truncate text-[12.5px] font-medium text-[#18181b] dark:text-[#ededed]" v-html="highlightHtml(row.file.title || row.file.name)"></span>
                  <span class="truncate text-[11px] text-[#71717a] dark:text-[#a1a1a1]">
                    {{ localFilePathText(row.file) }} · 本地{{ row.file.kind === 'diagram' ? '图' : '文档' }}
                  </span>
                </template>
              </span>
            </button>
          </template>
          <div v-else-if="!treeRows.length" class="px-2 py-8 text-center text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
            还没有学习笔记或图，点击右上角新建。
          </div>
          <template v-else>
            <template
              v-for="row in treeRows"
              :key="row.type === 'folder'
                ? 'f:' + row.folder.id
                : row.type === 'item'
                  ? row.item.kind + ':' + row.item.name
                  : row.type === 'local-root'
                    ? 'local-root'
                    : row.type === 'local-folder'
                      ? 'lf:' + row.folder.id
                      : 'lfi:' + row.file.id"
            >
              <!-- 本地文件夹根节点 -->
              <div
                v-if="row.type === 'local-root'"
                data-row
                data-row-kind="local-root"
                data-root="true"
                data-root-key="local"
                class="group relative flex h-[30px] cursor-pointer select-none items-center gap-1 rounded-lg pr-7 text-[13px] font-medium text-[#18181b] transition-colors hover:bg-black/[0.04] dark:text-[#ededed] dark:hover:bg-white/[0.06]"
                :class="{
                  'bg-[#e9e9ec] dark:bg-white/[0.14]': row.locked && activeTab?.scope === 'local',
                  'shadow-[inset_0_2px_0_#18181b] dark:shadow-[inset_0_2px_0_#ededed]': dropRoot?.key === 'local' && dropRoot.place === 'before',
                  'shadow-[inset_0_-2px_0_#18181b] dark:shadow-[inset_0_-2px_0_#ededed]': dropRoot?.key === 'local' && dropRoot.place === 'after'
                }"
                :style="{ paddingLeft: '8px' }"
                :aria-expanded="row.expanded"
                :title="row.locked ? '需要重新授权才能读取本地文件夹' : localFolderName"
                draggable="true"
                @click="onLocalRootClick(row)"
                @contextmenu.prevent="openLocalRootMenu"
                @dragstart="onDragStart($event, 'local-root', 'local', 'local')"
                @dragend="onDragEnd"
              >
                <button
                  type="button"
                  class="grid h-[17px] w-[17px] shrink-0 place-items-center rounded text-[#71717a] hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                  :aria-label="(row.expanded ? '折叠 ' : '展开 ') + localFolderName"
                  @click.stop="onLocalRootClick(row)"
                >
                  <NotebookIcon
                    name="chevron-right"
                    :size="12"
                    class="transition-transform"
                    :class="{ 'rotate-90': row.expanded }"
                  />
                </button>
                <NotebookIcon
                  :name="row.expanded ? 'folder-open' : 'folder'"
                  :size="15"
                  class="text-[#71717a] dark:text-[#a1a1a1]"
                />
                <span class="min-w-0 flex-1 truncate">{{ localFolderName }}</span>
                <span class="inline-flex h-4 shrink-0 items-center rounded bg-black/[0.06] px-1 text-[10px] font-medium text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]">本地</span>
                <span v-if="row.locked" class="shrink-0 text-[10px] font-medium text-[#b45309] dark:text-[#fbbf24]">需授权</span>
                <span v-else class="font-mono text-[11px] text-[#71717a] transition-opacity group-hover:opacity-0 dark:text-[#a1a1a1]">{{ row.childCount }}</span>
                <button
                  type="button"
                  class="absolute right-1 top-1/2 grid h-6 w-6 -translate-y-1/2 place-items-center rounded text-[#71717a] opacity-100 transition-opacity hover:bg-black/[0.06] hover:text-[#18181b] focus-visible:opacity-100 md:opacity-0 md:group-hover:opacity-100 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                  aria-label="本地文件夹操作"
                  title="本地文件夹操作"
                  @click.stop="openLocalRootMore"
                >
                  <NotebookIcon name="more" :size="14" />
                </button>
              </div>
              <!-- 本地子文件夹 -->
              <div
                v-else-if="row.type === 'local-folder'"
                data-row
                data-row-kind="local-folder"
                class="group relative flex h-[30px] cursor-pointer select-none items-center gap-1 rounded-lg pr-7 text-[13px] text-[#52525b] transition-colors hover:bg-black/[0.04] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
                :style="{ paddingLeft: (row.depth * 14 + 8) + 'px' }"
                :aria-expanded="row.expanded"
                @click="toggleLocalFolder(row.folder.id)"
              >
                <button
                  type="button"
                  class="grid h-[17px] w-[17px] shrink-0 place-items-center rounded text-[#71717a] hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                  :aria-label="(row.expanded ? '折叠 ' : '展开 ') + row.folder.name"
                  @click.stop="toggleLocalFolder(row.folder.id)"
                >
                  <NotebookIcon
                    name="chevron-right"
                    :size="12"
                    class="transition-transform"
                    :class="{ 'rotate-90': row.expanded }"
                  />
                </button>
                <NotebookIcon
                  :name="row.expanded ? 'folder-open' : 'folder'"
                  :size="15"
                  class="text-[#71717a] dark:text-[#a1a1a1]"
                />
                <span class="min-w-0 flex-1 truncate">{{ row.folder.name }}</span>
                <span class="font-mono text-[11px] text-[#71717a] dark:text-[#a1a1a1]">{{ row.childCount }}</span>
              </div>
              <!-- 本地文件 -->
              <div
                v-else-if="row.type === 'local-file'"
                data-row
                data-row-kind="local-file"
                class="group relative flex h-[30px] cursor-pointer select-none items-center gap-1.5 rounded-lg pr-7 text-[13px] text-[#52525b] transition-colors hover:bg-black/[0.04] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
                :class="localActiveFileId === row.file.id
                  ? 'bg-[#e9e9ec] font-semibold text-[#18181b] dark:bg-white/[0.14] dark:text-[#ededed]'
                  : ''"
                :style="{ paddingLeft: (row.depth * 14 + 8) + 'px' }"
                :title="row.file.path"
                @click="openLocalFile(row.file)"
                @contextmenu.prevent="openLocalFileMenu($event, row.file)"
              >
                <span class="w-[17px] shrink-0" aria-hidden="true"></span>
                <NotebookIcon
                  :name="row.file.kind === 'diagram' ? 'diagram' : 'file'"
                  :size="15"
                  class="text-[#71717a] group-hover:text-current dark:text-[#a1a1a1]"
                  :class="{ 'text-current': localActiveFileId === row.file.id }"
                />
                <span class="min-w-0 flex-1 truncate">{{ row.file.title || row.file.name }}</span>
                <button
                  type="button"
                  class="absolute right-1 top-1/2 grid h-6 w-6 -translate-y-1/2 place-items-center rounded text-[#71717a] opacity-100 transition-opacity hover:bg-black/[0.06] hover:text-[#18181b] focus-visible:opacity-100 md:opacity-0 md:group-hover:opacity-100 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                  aria-label="更多操作"
                  title="更多操作"
                  @click.stop="openLocalFileMore($event, row.file)"
                >
                  <NotebookIcon name="more" :size="14" />
                </button>
              </div>
              <!-- 云端文件夹 -->
              <div
                v-else-if="row.type === 'folder'"
                data-row
                data-row-kind="folder"
                :data-folder-id="row.folder.id"
                :data-root="row.rootLevel ? 'true' : undefined"
                :data-root-key="row.rootLevel ? row.rootKey : undefined"
                class="group relative flex h-[30px] cursor-pointer select-none items-center gap-1 rounded-lg pr-7 text-[13px] text-[#52525b] transition-colors hover:bg-black/[0.04] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
                :class="{
                  'ws-drop-target': dropTarget === row.folder.id,
                  'shadow-[inset_0_2px_0_#18181b] dark:shadow-[inset_0_2px_0_#ededed]': row.rootLevel && dropRoot?.key === row.rootKey && dropRoot.place === 'before',
                  'shadow-[inset_0_-2px_0_#18181b] dark:shadow-[inset_0_-2px_0_#ededed]': row.rootLevel && dropRoot?.key === row.rootKey && dropRoot.place === 'after'
                }"
                :style="{ paddingLeft: (row.depth * 14 + 8) + 'px' }"
                :aria-expanded="row.expanded"
                draggable="true"
                @click="toggleFolder(row.folder.id)"
                @contextmenu.prevent="openRowMenu($event, 'folder', row.folder)"
                @dragstart="onDragStart($event, 'folder', row.folder.id, row.rootLevel ? row.rootKey : null)"
                @dragend="onDragEnd"
              >
                <button
                  type="button"
                  class="grid h-[17px] w-[17px] shrink-0 place-items-center rounded text-[#71717a] hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                  :aria-label="(row.expanded ? '折叠 ' : '展开 ') + row.folder.title"
                  @click.stop="toggleFolder(row.folder.id)"
                >
                  <NotebookIcon
                    name="chevron-right"
                    :size="12"
                    class="transition-transform"
                    :class="{ 'rotate-90': row.expanded }"
                  />
                </button>
                <NotebookIcon
                  :name="row.expanded ? 'folder-open' : 'folder'"
                  :size="15"
                  class="text-[#71717a] dark:text-[#a1a1a1]"
                />
                <template v-if="renamingFolderId === row.folder.id">
                  <input
                    id="notebook-rename-input"
                    v-model="renameValue"
                    type="text"
                    maxlength="100"
                    class="h-6 min-w-0 flex-1 rounded border border-[#18181b] bg-white px-1.5 text-[12px] text-[#18181b] outline-none dark:border-[#ededed] dark:bg-[#111111] dark:text-[#ededed]"
                    aria-label="重命名文件夹"
                    @click.stop
                    @keydown.enter.prevent="commitRename"
                    @keydown.esc.prevent="cancelRename"
                    @blur="commitRename"
                  >
                </template>
                <template v-else>
                  <span class="min-w-0 flex-1 truncate">{{ row.folder.title || '未命名' }}</span>
                  <span class="font-mono text-[11px] text-[#71717a] transition-opacity group-hover:opacity-0 dark:text-[#a1a1a1]">{{ row.childCount }}</span>
                </template>
                <button
                  type="button"
                  class="absolute right-1 top-1/2 grid h-6 w-6 -translate-y-1/2 place-items-center rounded text-[#71717a] opacity-100 transition-opacity hover:bg-black/[0.06] hover:text-[#18181b] focus-visible:opacity-100 md:opacity-0 md:group-hover:opacity-100 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                  aria-label="更多操作"
                  title="更多操作"
                  @click.stop="openRowMore($event, 'folder', row.folder)"
                >
                  <NotebookIcon name="more" :size="14" />
                </button>
              </div>
              <!-- 云端文档 / 图 -->
              <div
                v-else
                data-row
                data-row-kind="item"
                :data-item-kind="row.item.kind"
                :data-item-name="row.item.name"
                :data-root="row.rootLevel ? 'true' : undefined"
                :data-root-key="row.rootLevel ? row.rootKey : undefined"
                class="group relative flex h-[30px] cursor-pointer select-none items-center gap-1.5 rounded-lg pr-7 text-[13px] text-[#52525b] transition-colors hover:bg-black/[0.04] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
                :class="{
                  'bg-[#e9e9ec] font-semibold text-[#18181b] dark:bg-white/[0.14] dark:text-[#ededed]': activeItemKey === row.item.kind + ':' + row.item.name,
                  'shadow-[inset_0_2px_0_#18181b] dark:shadow-[inset_0_2px_0_#ededed]': row.rootLevel && dropRoot?.key === row.rootKey && dropRoot.place === 'before',
                  'shadow-[inset_0_-2px_0_#18181b] dark:shadow-[inset_0_-2px_0_#ededed]': row.rootLevel && dropRoot?.key === row.rootKey && dropRoot.place === 'after'
                }"
                :style="{ paddingLeft: (row.depth * 14 + 8) + 'px' }"
                draggable="true"
                @click="openItem(row.item.kind, row.item.name)"
                @contextmenu.prevent="openRowMenu($event, row.item.kind, row.item)"
                @dragstart="onDragStart($event, row.item.kind, row.item.name, row.rootLevel ? row.rootKey : null)"
                @dragend="onDragEnd"
              >
                <span class="w-[17px] shrink-0" aria-hidden="true"></span>
                <NotebookIcon
                  :name="row.item.kind === 'diagram' ? 'diagram' : 'file'"
                  :size="15"
                  class="text-[#71717a] group-hover:text-current dark:text-[#a1a1a1]"
                  :class="{ 'text-current': activeItemKey === row.item.kind + ':' + row.item.name }"
                />
                <span class="min-w-0 flex-1 truncate">{{ row.item.title || '未命名' }}</span>
                <button
                  type="button"
                  class="absolute right-1 top-1/2 grid h-6 w-6 -translate-y-1/2 place-items-center rounded text-[#71717a] opacity-100 transition-opacity hover:bg-black/[0.06] hover:text-[#18181b] focus-visible:opacity-100 md:opacity-0 md:group-hover:opacity-100 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                  aria-label="更多操作"
                  title="更多操作"
                  @click.stop="openRowMore($event, row.item.kind, row.item)"
                >
                  <NotebookIcon name="more" :size="14" />
                </button>
              </div>
            </template>
          </template>
        </div>

        <div class="flex items-center justify-between gap-2 border-t border-black/[0.08] px-3 py-2 text-[11px] text-[#71717a] dark:border-white/[0.08] dark:text-[#a1a1a1]">
          <span class="truncate">拖拽根节点可排序，拖到文件夹即可移动</span>
          <button
            type="button"
            class="shrink-0 rounded px-1 py-0.5 text-[11px] font-medium text-[#52525b] hover:bg-black/[0.04] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
            @click="toggleCollapseAll"
          >{{ anyExpanded ? '收起全部' : '展开全部' }}</button>
        </div>
      </aside>

      <!-- 编辑区 -->
      <section class="flex min-w-0 flex-1 flex-col bg-[#fafafa] dark:bg-[#0a0a0a]">
        <div class="flex h-10 flex-none items-stretch border-b border-black/[0.08] bg-white dark:border-white/[0.08] dark:bg-[#111111]">
          <button
            type="button"
            class="grid w-10 flex-none place-items-center border-r border-black/[0.08] text-[#52525b] hover:bg-black/[0.04] dark:border-white/[0.08] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]"
            :aria-label="desktopLayout ? (treeCollapsed ? '展开笔记树' : '收起笔记树') : '打开笔记树'"
            :title="desktopLayout ? (treeCollapsed ? '展开笔记树' : '收起笔记树') : '笔记树'"
            :aria-expanded="desktopLayout ? !treeCollapsed : treeOpen"
            @click="toggleTreePane"
          >
            <NotebookIcon name="panel-left" :size="16" />
          </button>
          <div class="no-scrollbar flex min-w-0 flex-1 items-stretch overflow-x-auto" role="tablist" aria-label="已打开的笔记与图">
            <div
              v-for="tab in tabs"
              :key="tab.id"
              role="tab"
              :aria-selected="tab.id === activeTabId"
              tabindex="0"
              :title="(tab.scope === 'local' ? '本地 · ' : '') + (tab.title || '未命名')"
              class="group relative flex max-w-[200px] flex-none cursor-pointer items-center gap-1.5 border-r border-black/[0.08] pl-3 pr-1 text-[12.5px] outline-none transition-colors focus-visible:bg-black/[0.03] dark:border-white/[0.08] dark:focus-visible:bg-white/[0.06]"
              :class="tab.id === activeTabId
                ? 'bg-[#fafafa] font-semibold text-[#18181b] after:absolute after:inset-x-0 after:bottom-[-1px] after:h-0.5 after:bg-[#18181b] dark:bg-[#0a0a0a] dark:text-[#ededed] dark:after:bg-[#ededed]'
                : 'text-[#52525b] hover:bg-black/[0.03] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.05] dark:hover:text-[#ededed]'"
              @click="switchTab(tab.id)"
              @keydown.enter.prevent="switchTab(tab.id)"
              @keydown.space.prevent="switchTab(tab.id)"
            >
              <NotebookIcon
                :name="tab.kind === 'diagram' ? 'diagram' : 'file'"
                :size="13"
                class="text-[#71717a] dark:text-[#a1a1a1]"
                :class="{ 'text-current dark:text-current': tab.id === activeTabId }"
              />
              <span v-if="tab.scope === 'local'" class="shrink-0 rounded bg-black/[0.06] px-1 text-[10px] font-medium text-[#71717a] dark:bg-white/[0.08] dark:text-[#a1a1a1]">本地</span>
              <span class="truncate">{{ tab.title || '未命名' }}</span>
              <button
                type="button"
                class="grid h-5 w-5 flex-none place-items-center rounded text-[#71717a] opacity-65 transition hover:bg-black/[0.06] hover:text-[#18181b] hover:opacity-100 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                :aria-label="'关闭 ' + (tab.title || '未命名')"
                title="关闭"
                tabindex="-1"
                @click.stop="closeTab(tab.id)"
              >
                <NotebookIcon name="x" :size="11" />
              </button>
            </div>
          </div>
        </div>

        <div class="flex min-h-0 flex-1 flex-col overflow-hidden">
          <template v-if="activeTab">
            <div v-if="activeTab.loading" class="flex flex-1 items-center justify-center text-[13px] text-[#52525b] dark:text-[#a1a1a1]">
              正在加载…
            </div>
            <div v-else-if="activeTab.error" class="flex flex-1 flex-col items-center justify-center gap-2 px-6 text-center">
              <p class="text-[14px] font-semibold">加载失败</p>
              <p class="max-w-[320px] text-[12px] text-[#52525b] dark:text-[#a1a1a1]">{{ activeTab.error }}</p>
              <Button v-if="activeTab.scope === 'cloud'" class="mt-1" @click="loadTabContent(activeTab)">重试</Button>
            </div>
            <div v-else class="notebook-editor-host flex min-h-0 flex-1 flex-col p-3">
              <template v-if="activeTab.scope === 'local'">
                <NoteEditor
                  v-if="activeTab.kind === 'note'"
                  ref="noteEditorRef"
                  :key="activeTab.id"
                  :note="localNoteFor(activeTab)"
                  :projects="[]"
                  :todos="[]"
                  :templates="[]"
                  :saving="localSaving"
                  :persist="persistLocalNote"
                  :close-on-save="false"
                  :active="props.active"
                  local-mode
                  @close="onEditorCloseRequested"
                />
                <LocalDiagramEditor
                  v-else
                  ref="localDiagramEditorRef"
                  :key="activeTab.id"
                  :file-name="activeTab.localFileName || activeTab.title"
                  :title="activeTab.title"
                  :scene="activeTab.localContent || ''"
                  :save="saveLocalScene"
                  :active="props.active"
                  @close="onEditorCloseRequested"
                />
              </template>
              <template v-else>
                <NoteEditor
                  v-if="activeTab.kind === 'note'"
                  ref="noteEditorRef"
                  :key="activeTab.id"
                  :note="activeTab.note"
                  :projects="projects"
                  :todos="todos"
                  :templates="noteTemplates"
                  :saving="saving"
                  :summary-busy="Boolean(activeTab.name && summaryBusy === activeTab.name)"
                  :persist="persistNote"
                  :close-on-save="false"
                  :active="props.active"
                  diagram-purpose="study"
                  @close="onEditorCloseRequested"
                  @manage-templates="templatesOpen = true"
                  @summary="handleSummary"
                  @open-diagram="openDiagramByName"
                />
                <DiagramEditor
                  v-else
                  ref="diagramEditorRef"
                  :key="activeTab.id"
                  :diagram="activeTab.diagram"
                  :projects="projects"
                  :todos="todos"
                  purpose="study"
                  :active="props.active"
                  embedded
                  @saved="onDiagramSaved"
                  @close="onEditorCloseRequested"
                />
              </template>
            </div>
          </template>
          <div v-else class="flex flex-1 flex-col items-center justify-center gap-2 px-6 py-12 text-center">
            <span
              class="mb-1 grid h-12 w-12 place-items-center rounded-2xl border border-black/[0.08] bg-white text-[#52525b] dark:border-white/[0.08] dark:bg-[#111111] dark:text-[#a1a1a1]"
            >
              <NotebookIcon name="book" :size="24" />
            </span>
            <h3 class="text-[16px] font-semibold">选择一篇笔记或图</h3>
            <p class="max-w-[320px] text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
              左侧笔记树里的学习笔记和图都会在这里打开，切换节点会保留已打开的标签页。
            </p>
            <div class="mt-2 flex flex-wrap justify-center gap-2">
              <Button variant="primary" @click="newNote()">新建笔记</Button>
              <Button @click="newDiagram()">新建图</Button>
              <Button @click="openLocalFolder">打开本地文件夹</Button>
            </div>
          </div>
        </div>
      </section>
    </div>

    <input
      ref="importInput"
      type="file"
      class="hidden"
      multiple
      accept=".md,.markdown,.excalidraw,.excalidraw.json,.zip,text/markdown,application/zip,application/json"
      @change="onImportFiles"
    >
    <input
      ref="localImportInput"
      type="file"
      class="hidden"
      multiple
      accept=".md,.markdown,.excalidraw,.excalidraw.json,.zip,text/markdown,application/zip,application/json"
      @change="onLocalImportFiles"
    >
    <ContextMenu
      v-if="rowMenu.open"
      :x="rowMenu.x"
      :y="rowMenu.y"
      :items="rowMenu.items"
      @close="rowMenu.open = false"
    />
    <NoteTemplatesDialog
      v-if="templatesOpen"
      :templates="noteTemplates"
      @close="templatesOpen = false"
      @change="applyTemplates"
    />
    <ConfirmDialog
      v-if="pendingDelete"
      :title="pendingDelete.title"
      :message="pendingDelete.message"
      confirm-text="删除"
      @confirm="confirmDelete"
      @close="pendingDelete = null"
    />
    <Toast :message="toast" />
  </div>
</template>

<style scoped>
.no-scrollbar {
  scrollbar-width: none;
}
.no-scrollbar::-webkit-scrollbar {
  display: none;
}

.notebook-tree-pane {
  position: fixed;
  top: 0;
  bottom: 0;
  left: 0;
  z-index: 50;
  width: min(304px, 86vw);
  visibility: hidden;
  transform: translateX(-103%);
  transition: transform 200ms var(--ws-ease), visibility 0s linear 200ms;
}
.notebook-tree-pane.notebook-tree-open {
  visibility: visible;
  transform: none;
  transition: transform 200ms var(--ws-ease), visibility 0s;
  box-shadow: 0 0 40px rgba(0, 0, 0, 0.2);
}

@media (min-width: 768px) {
  .notebook-tree-pane {
    position: static;
    width: 264px;
    visibility: visible;
    transform: none;
    transition: none;
    box-shadow: none;
    z-index: auto;
  }
  .notebook-tree-pane.notebook-tree-collapsed {
    display: none;
  }
}

.notebook-editor-host :deep(.ws-note-editor) {
  flex: 1 1 auto;
  min-height: 0;
}

.notebook-editor-host :deep(.notebook-diagram-editor) {
  flex: 1 1 auto;
  min-height: 0;
  height: 100%;
}
</style>
