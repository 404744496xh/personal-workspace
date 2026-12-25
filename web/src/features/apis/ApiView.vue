<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { ApiError } from '../../shared/api'
import { readCache, writeCache } from '../../shared/cache'
import { useContextMenu } from '../../shared/contextMenu'
import { useToast } from '../../shared/lib/toast'
import { copyText, formatDateTime, messageOf } from '../../shared/utils'
import { takeApisTarget } from '../../shared/searchTarget'
import { openJsonWorkbench, registerJsonApplyHandler } from '../../shared/jsonBridge'
import type { JsonWorkbenchContext } from '../../shared/jsonBridge'
import { listProjects } from '../projects/api'
import type { Project } from '../projects/types'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import Select from '../../shared/components/ui/Select.vue'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import ContextMenu from '../../shared/components/ContextMenu.vue'
import Toast from '../../shared/components/Toast.vue'
import ApiResponsePanel from './ApiResponsePanel.vue'
import ApiDocsPane from './ApiDocsPane.vue'
import ApiJsonDock from './ApiJsonDock.vue'
import AiAssistantPanel from './AiAssistantPanel.vue'
import CurlImportDialog from './CurlImportDialog.vue'
import FormDataEditor from './FormDataEditor.vue'
import JsonBodyTable from './JsonBodyTable.vue'
import JsonCodeEditor from '../toolbox/components/JsonCodeEditor.vue'
import KeyValueEditor from './KeyValueEditor.vue'
import PathParamsEditor from './PathParamsEditor.vue'
import SwaggerImportDialog from './SwaggerImportDialog.vue'
import type { ParsedCurl } from './curl'
import { missingRequiredBodyFields } from './bodySchema'
import type { MissingBodyField } from './bodySchema'
import {
  clearHistory,
  createApi,
  deleteApi,
  deleteHistory,
  getApi,
  getHistory,
  listApis,
  listHistory,
  sendApi,
  updateApi
} from './api'
import {
  clearEnvironmentTokenCache,
  ensureEnvironmentToken,
  resolveEffectiveAuth,
  usesAutoEnvironmentToken
} from './envAuth'
import {
  API_AUTH_TYPES,
  API_BODY_TYPES,
  API_METHODS,
  base64FromBytes,
  base64Utf8,
  blankAuth,
  blankDocs,
  cleanAuth,
  cleanFormFields,
  cleanRows,
  copyAuth,
  copyFormFields,
  copyRows,
  deriveTitle,
  extractPathParamNames,
  methodBadgeClass,
  methodTextClass,
  resolveRequestUrl,
  resolveVariables,
  setHeaderValue,
  setParamValue,
  substitutePathParams,
  usesEnvironment,
  variableContext
} from './helpers'
import type {
  ApiAiContext,
  ApiAiSuggestion,
  ApiAuthConfig,
  ApiBodyType,
  ApiFormField,
  ApiFormFilePayload,
  ApiHistorySnapshot,
  ApiHistorySummary,
  ApiKeyValue,
  ApiMethod,
  ApiRequest,
  ApiRequestDocs,
  ApiRequestPayload,
  ApiRequestSummary,
  ApiResponse,
  SelectedFormFile,
  SwaggerImportResult
} from './types'

const cachedApis = readCache<ApiRequestSummary[]>('apis')
const cachedProjects = readCache<Project[]>('projects')

const props = withDefaults(defineProps<{ active?: boolean }>(), { active: true })
const emit = defineEmits<{ unauthorized: [] }>()

const target = takeApisTarget()
const projects = ref<Project[]>(cachedProjects ?? [])
const requests = ref<ApiRequestSummary[]>(cachedApis ?? [])
const keyword = ref(target?.keyword ?? '')
const PROJECT_FILTER_KEY = 'workspace:api-project-filter'
function readProjectFilter(): string | null {
  try {
    return localStorage.getItem(PROJECT_FILTER_KEY)
  } catch {
    return null
  }
}
const projectFilter = ref(target?.project ?? readProjectFilter() ?? '__none__')
watch(projectFilter, (value) => {
  try {
    localStorage.setItem(PROJECT_FILTER_KEY, value)
  } catch {
    // 隐私模式可能拒绝写入；仅影响下次进入时的记忆
  }
})
const METHOD_FILTER_KEY = 'workspace:api-method-filter'
function readMethodFilter(): string {
  try {
    const raw = localStorage.getItem(METHOD_FILTER_KEY) ?? ''
    return (API_METHODS as string[]).includes(raw) ? raw : ''
  } catch {
    return ''
  }
}
const methodFilter = ref(readMethodFilter())
watch(methodFilter, (value) => {
  try {
    if (value) localStorage.setItem(METHOD_FILTER_KEY, value)
    else localStorage.removeItem(METHOD_FILTER_KEY)
  } catch {
    // 隐私模式可能拒绝写入；仅影响下次进入时的记忆
  }
})
const loading = ref(!cachedApis && !cachedProjects)
const error = ref('')
const { toast, show } = useToast()
const { menu: contextMenu, open: openContextMenu } = useContextMenu()

const RECENT_USED_KEY = 'workspace:api-recent-used'
function readRecentUsed(): Record<string, number> {
  try {
    const raw = localStorage.getItem(RECENT_USED_KEY)
    if (!raw) return {}
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
    const result: Record<string, number> = {}
    for (const [name, value] of Object.entries(parsed as Record<string, unknown>)) {
      if (typeof value === 'number' && Number.isFinite(value) && value > 0) result[name] = value
    }
    return result
  } catch {
    return {}
  }
}
const recentUsed = ref<Record<string, number>>(readRecentUsed())
function saveRecentUsed(next: Record<string, number>): void {
  recentUsed.value = next
  try {
    localStorage.setItem(RECENT_USED_KEY, JSON.stringify(next))
  } catch {
    // 隐私模式可能拒绝写入；仅影响排序记忆
  }
}
function markUsed(name: string): void {
  const next = { ...recentUsed.value, [name]: Date.now() }
  const entries = Object.entries(next).sort((left, right) => right[1] - left[1]).slice(0, 300)
  saveRecentUsed(Object.fromEntries(entries))
}
function forgetUsed(name: string): void {
  if (!(name in recentUsed.value)) return
  const next = { ...recentUsed.value }
  delete next[name]
  saveRecentUsed(next)
}
function lastUsedAtOf(item: ApiRequestSummary): number {
  return recentUsed.value[item.name] ?? 0
}
function updatedAtMsOf(item: ApiRequestSummary): number {
  const value = item.updatedAt ? Date.parse(item.updatedAt) : Number.NaN
  return Number.isFinite(value) ? value : 0
}
function lastActivityAtOf(item: ApiRequestSummary): number {
  return Math.max(lastUsedAtOf(item), updatedAtMsOf(item))
}

type ApiSortMode = 'swagger' | 'recent' | 'updated-desc' | 'updated-asc'
const SORT_MODE_KEY = 'workspace:api-sort-mode'
const SORT_MODE_KEY_V2 = 'workspace:api-sort-mode-v2'
function readSortMode(): ApiSortMode {
  try {
    const raw = localStorage.getItem(SORT_MODE_KEY_V2)
    if (raw === 'swagger' || raw === 'recent' || raw === 'updated-desc' || raw === 'updated-asc') {
      return raw
    }
    // 旧版默认值为「最近使用」，升级后默认切到 Swagger 顺序；仅保留显式选择的更新时间排序
    const legacy = localStorage.getItem(SORT_MODE_KEY)
    if (legacy === 'updated-desc' || legacy === 'updated-asc') {
      localStorage.setItem(SORT_MODE_KEY_V2, legacy)
      return legacy
    }
    return 'swagger'
  } catch {
    return 'swagger'
  }
}
const sortMode = ref<ApiSortMode>(readSortMode())
const sortModeLabel = computed(() => {
  if (sortMode.value === 'updated-desc') return '更新时间（新→旧）'
  if (sortMode.value === 'updated-asc') return '更新时间（旧→新）'
  if (sortMode.value === 'recent') return '最近使用'
  return 'Swagger 顺序'
})
function chooseSortMode(value: ApiSortMode): void {
  sortMode.value = value
  try {
    localStorage.setItem(SORT_MODE_KEY_V2, value)
    localStorage.removeItem(SORT_MODE_KEY)
  } catch {
    // 隐私模式下只保留当前会话内的排序方式
  }
}
function openSortMenu(event: MouseEvent): void {
  const rect = (event.currentTarget as HTMLElement | null)?.getBoundingClientRect()
  const anchor = rect
    ? new MouseEvent('click', {
        bubbles: true,
        cancelable: true,
        clientX: Math.max(8, rect.left),
        clientY: rect.bottom + 4
      })
    : event
  openContextMenu(anchor, [
    {
      label: 'Swagger 顺序',
      icon: 'ordered-list',
      hint: '默认',
      checked: sortMode.value === 'swagger',
      onSelect: () => chooseSortMode('swagger')
    },
    {
      label: '最近使用',
      icon: 'clock',
      checked: sortMode.value === 'recent',
      onSelect: () => chooseSortMode('recent')
    },
    {
      label: '更新时间',
      icon: 'clock',
      hint: '新→旧',
      checked: sortMode.value === 'updated-desc',
      onSelect: () => chooseSortMode('updated-desc')
    },
    {
      label: '更新时间',
      icon: 'clock',
      hint: '旧→新',
      checked: sortMode.value === 'updated-asc',
      onSelect: () => chooseSortMode('updated-asc')
    }
  ])
}

type SyncMarkKind = 'updated' | 'created'
interface SyncMarkEntry {
  kind: SyncMarkKind
  project: string
}
const SYNC_MARKS_KEY = 'workspace:api-sync-marks'
function readSyncMarks(): Record<string, SyncMarkEntry> {
  try {
    const raw = sessionStorage.getItem(SYNC_MARKS_KEY)
    if (!raw) return {}
    const parsed: unknown = JSON.parse(raw)
    if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) return {}
    const result: Record<string, SyncMarkEntry> = {}
    for (const [name, value] of Object.entries(parsed as Record<string, unknown>)) {
      if (!value || typeof value !== 'object' || Array.isArray(value)) continue
      const entry = value as Record<string, unknown>
      const kind = entry.kind === 'updated' || entry.kind === 'created' ? entry.kind : null
      if (!kind) continue
      result[name] = {
        kind,
        project: typeof entry.project === 'string' ? entry.project : ''
      }
    }
    return result
  } catch {
    return {}
  }
}
const syncMarks = ref<Record<string, SyncMarkEntry>>(readSyncMarks())
function saveSyncMarks(next: Record<string, SyncMarkEntry>): void {
  syncMarks.value = next
  try {
    sessionStorage.setItem(SYNC_MARKS_KEY, JSON.stringify(next))
  } catch {
    // 会话存储不可用时只保留当前页面内的标记
  }
}
function syncMarkOf(item: ApiRequestSummary): SyncMarkKind | null {
  return syncMarks.value[item.name]?.kind ?? null
}
function syncMarkRankOf(item: ApiRequestSummary): number {
  const kind = syncMarkOf(item)
  return kind === 'created' ? 2 : kind === 'updated' ? 1 : 0
}
function itemSourceOrderOf(item: ApiRequestSummary): number {
  return typeof item.sourceOrder === 'number' && Number.isFinite(item.sourceOrder)
    ? item.sourceOrder
    : Number.MAX_SAFE_INTEGER
}
function compareSwaggerOrder(left: ApiRequestSummary, right: ApiRequestSummary): number {
  const markDiff = syncMarkRankOf(right) - syncMarkRankOf(left)
  if (markDiff) return markDiff
  const orderDiff = itemSourceOrderOf(left) - itemSourceOrderOf(right)
  if (orderDiff) return orderDiff
  const titleDiff = left.title.localeCompare(right.title, 'zh-CN')
  if (titleDiff) return titleDiff
  return left.name.localeCompare(right.name)
}
function groupSyncRankOf(items: ApiRequestSummary[]): number {
  return items.reduce((rank, item) => Math.max(rank, syncMarkRankOf(item)), 0)
}
function groupSourceOrderOf(items: ApiRequestSummary[]): number {
  const rank = groupSyncRankOf(items)
  const ranked = items.filter((item) => syncMarkRankOf(item) === rank)
  const pool = ranked.length ? ranked : items
  return pool.reduce(
    (order, item) => Math.min(order, itemSourceOrderOf(item)),
    Number.MAX_SAFE_INTEGER
  )
}
function applySyncMarks(result: SwaggerImportResult, projectName: string): void {
  const next: Record<string, SyncMarkEntry> = {}
  for (const [name, mark] of Object.entries(syncMarks.value)) {
    if (mark.project !== projectName) next[name] = mark
  }
  for (const name of result.updatedNames ?? []) {
    next[name] = { kind: 'updated', project: projectName }
  }
  for (const name of result.createdNames ?? []) {
    next[name] = { kind: 'created', project: projectName }
  }
  saveSyncMarks(next)
}

const selectedName = ref<string | null>(null)
const title = ref('')
const project = ref('')
const environment = ref('')
const groupName = ref('')
const method = ref<ApiMethod>('GET')
const url = ref('')
const params = ref<ApiKeyValue[]>([])
const headers = ref<ApiKeyValue[]>([])
const bodyType = ref<ApiBodyType>('none')
const body = ref('')
const formFields = ref<ApiFormField[]>([])
const formFiles = ref<SelectedFormFile[]>([])
const auth = ref<ApiAuthConfig>(blankAuth())
const editorEpoch = ref(0)
type RequestTab = 'params' | 'headers' | 'body' | 'auth' | 'docs'
type BodyView = 'raw' | 'table'
const BODY_VIEW_KEY = 'workspace:api-body-view'
function readBodyView(): BodyView {
  try {
    return localStorage.getItem(BODY_VIEW_KEY) === 'table' ? 'table' : 'raw'
  } catch {
    return 'raw'
  }
}
const bodyView = ref<BodyView>(readBodyView())
const bodyTableRef = ref<InstanceType<typeof JsonBodyTable> | null>(null)
const activeTab = ref<RequestTab>('params')
const validationAttempted = ref(false)
const response = ref<ApiResponse | null>(null)
const responseError = ref('')
const responseCollapsed = ref(false)
interface JsonDockState {
  open: boolean
  source: 'request' | 'response'
  method: string
  url: string
  text: string
}
const jsonDock = ref<JsonDockState>({
  open: false,
  source: 'request',
  method: '',
  url: '',
  text: ''
})
const docs = ref<ApiRequestDocs>(blankDocs())
const sending = ref(false)
const showResponsePanel = computed(
  () => sending.value || response.value !== null || Boolean(responseError.value)
)
const saving = ref(false)
const loadingDetail = ref(false)
const pendingAction = ref<(() => void) | null>(null)
const pendingDelete = ref<ApiRequestSummary | null>(null)
const swaggerOpen = ref(false)
const swaggerDefaultProject = ref('')
const curlOpen = ref(false)
const sidebarTab = ref<'requests' | 'history'>('requests')
type ApiListViewMode = 'grouped' | 'flat'
const VIEW_MODE_KEY = 'workspace:api-view-mode'
function readViewMode(): ApiListViewMode {
  try {
    return localStorage.getItem(VIEW_MODE_KEY) === 'flat' ? 'flat' : 'grouped'
  } catch {
    return 'grouped'
  }
}
const viewMode = ref<ApiListViewMode>(readViewMode())
function toggleViewMode(): void {
  viewMode.value = viewMode.value === 'grouped' ? 'flat' : 'grouped'
  try {
    localStorage.setItem(VIEW_MODE_KEY, viewMode.value)
  } catch {
    // 隐私模式下只保留当前会话内的视图切换
  }
}
const history = ref<ApiHistorySummary[]>([])
const historyStatus = ref('')
const historyStatusCodes = computed(() => {
  const codes = new Set<number>()
  for (const item of history.value) {
    if (!item.error && item.statusCode != null) codes.add(item.statusCode)
  }
  return [...codes].sort((left, right) => left - right)
})
const pendingHistoryDelete = ref<ApiHistorySummary | null>(null)
const clearHistoryOpen = ref(false)
const mobileSidebarOpen = ref(false)
const mobilePane = ref<'request' | 'response'>('request')
const focusPane = ref<'split' | 'request' | 'response'>('split')
const SPLIT_HEIGHT_KEY = 'workspace:api-request-height'
function readSplitHeight(): number | null {
  try {
    const value = Number(localStorage.getItem(SPLIT_HEIGHT_KEY))
    return Number.isFinite(value) && value >= 160 && value <= 2400 ? value : null
  } catch {
    return null
  }
}
const requestHeight = ref<number | null>(readSplitHeight())
const customSplit = computed(() => focusPane.value === 'split' && requestHeight.value !== null)
const splitStyle = computed(() => (
  customSplit.value && requestHeight.value !== null
    ? { '--ws-api-request-height': `${requestHeight.value}px` }
    : undefined
))
const SIDEBAR_WIDTH_KEY = 'workspace:api-sidebar-width'
function readSidebarWidth(): number | null {
  try {
    const value = Number(localStorage.getItem(SIDEBAR_WIDTH_KEY))
    return Number.isFinite(value) && value >= 200 && value <= 720 ? value : null
  } catch {
    return null
  }
}
const sidebarWidth = ref<number | null>(readSidebarWidth())
const shellStyle = computed(() => (
  sidebarWidth.value !== null ? { '--ws-api-sidebar-width': `${sidebarWidth.value}px` } : undefined
))
const responsePanel = ref<InstanceType<typeof ApiResponsePanel> | null>(null)

watch(response, (value) => {
  if (value) responseCollapsed.value = false
})

watch(responseError, (value) => {
  if (value) responseCollapsed.value = false
})
const aiOpen = ref(false)
const aiAssistantRef = ref<InstanceType<typeof AiAssistantPanel> | null>(null)
const AI_SENSITIVE_KEY = /(authorization|cookie|token|secret|api[-_]?key|password|session)/i

function startSplitDrag(event: PointerEvent): void {
  if (isNarrowView()) return
  const handle = event.currentTarget as HTMLElement | null
  const main = handle?.parentElement
  const panel = main?.querySelector<HTMLElement>('.ws-api-request-panel')
  if (!main || !panel) return
  event.preventDefault()
  const startY = event.clientY
  const startHeight = panel.getBoundingClientRect().height
  const mainHeight = main.getBoundingClientRect().height
  const minHeight = 160
  const maxHeight = Math.max(minHeight, mainHeight - 170)
  requestHeight.value = Math.round(startHeight)
  const onMove = (ev: PointerEvent): void => {
    const next = Math.min(maxHeight, Math.max(minHeight, startHeight + ev.clientY - startY))
    requestHeight.value = Math.round(next)
  }
  const finish = (): void => {
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', finish)
    window.removeEventListener('pointercancel', finish)
    document.body.style.userSelect = ''
    document.body.style.cursor = ''
    try {
      if (requestHeight.value !== null) {
        localStorage.setItem(SPLIT_HEIGHT_KEY, String(requestHeight.value))
      }
    } catch {
      // 隐私模式下只保留当前会话内的拖拽结果
    }
  }
  document.body.style.userSelect = 'none'
  document.body.style.cursor = 'row-resize'
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', finish)
  window.addEventListener('pointercancel', finish)
}

function resetSplitHeight(): void {
  requestHeight.value = null
  try {
    localStorage.removeItem(SPLIT_HEIGHT_KEY)
  } catch {
    // ignore storage errors
  }
}

function startSidebarDrag(event: PointerEvent): void {
  if (isNarrowView()) return
  const handle = event.currentTarget as HTMLElement | null
  const shell = handle?.parentElement
  const sidebar = shell?.querySelector<HTMLElement>('.ws-api-sidebar')
  if (!shell || !sidebar) return
  event.preventDefault()
  const startX = event.clientX
  const startWidth = sidebar.getBoundingClientRect().width
  const shellWidth = shell.getBoundingClientRect().width
  const minWidth = 200
  const maxWidth = Math.max(minWidth, Math.min(560, shellWidth - 376))
  sidebarWidth.value = Math.round(startWidth)
  const onMove = (ev: PointerEvent): void => {
    const next = Math.min(maxWidth, Math.max(minWidth, startWidth + ev.clientX - startX))
    sidebarWidth.value = Math.round(next)
  }
  const finish = (): void => {
    window.removeEventListener('pointermove', onMove)
    window.removeEventListener('pointerup', finish)
    window.removeEventListener('pointercancel', finish)
    document.body.style.userSelect = ''
    document.body.style.cursor = ''
    try {
      if (sidebarWidth.value !== null) {
        localStorage.setItem(SIDEBAR_WIDTH_KEY, String(sidebarWidth.value))
      }
    } catch {
      // 隐私模式下只保留当前会话内的拖拽结果
    }
  }
  document.body.style.userSelect = 'none'
  document.body.style.cursor = 'col-resize'
  window.addEventListener('pointermove', onMove)
  window.addEventListener('pointerup', finish)
  window.addEventListener('pointercancel', finish)
}

function resetSidebarWidth(): void {
  sidebarWidth.value = null
  try {
    localStorage.removeItem(SIDEBAR_WIDTH_KEY)
  } catch {
    // ignore storage errors
  }
}

function isNarrowView(): boolean {
  return typeof window !== 'undefined' && window.matchMedia('(max-width: 1023px)').matches
}

function revealRequest(): void {
  mobileSidebarOpen.value = false
  if (isNarrowView()) {
    mobilePane.value = 'request'
  } else {
    focusPane.value = 'split'
  }
}

function revealResponse(): void {
  if (isNarrowView()) {
    mobilePane.value = 'response'
  } else if (focusPane.value === 'request') {
    focusPane.value = 'response'
  }
}

function toggleFocus(pane: 'request' | 'response'): void {
  focusPane.value = focusPane.value === pane ? 'split' : pane
}

function toggleResponseCollapse(): void {
  responseCollapsed.value = !responseCollapsed.value
  if (responseCollapsed.value && focusPane.value === 'response') {
    focusPane.value = 'split'
  }
}

function resetResponseView(): void {
  responseCollapsed.value = false
  jsonDock.value.open = false
  if (focusPane.value === 'response') focusPane.value = 'split'
  if (isNarrowView() && mobilePane.value === 'response') mobilePane.value = 'request'
}

function openMobileSidebar(): void {
  mobileSidebarOpen.value = true
}

function closeMobileSidebar(): void {
  mobileSidebarOpen.value = false
}

const projectNameSet = computed(() => new Set(projects.value.map((item) => item.name)))
const projectEnvironments = computed(
  () => projects.value.find((item) => item.name === project.value)?.environments ?? []
)
const selectedEnvironment = computed(
  () => projectEnvironments.value.find((item) => item.name === environment.value) ?? null
)
const environmentVariables = computed(() => selectedEnvironment.value?.variables ?? [])

function varHint(key: string): string {
  return `{{${key}}}`
}

function environmentsOf(projectName: string) {
  return projects.value.find((item) => item.name === projectName)?.environments ?? []
}

function defaultEnvironmentOf(projectName: string): string {
  return environmentsOf(projectName).find((item) => item.url.trim())?.name ?? ''
}

function resolveEnvironmentFor(projectName: string, preferred?: string | null): string {
  const list = environmentsOf(projectName)
  if (preferred && list.some((item) => item.name === preferred)) return preferred
  return defaultEnvironmentOf(projectName)
}

function onProjectChange(value: string): void {
  project.value = value
  environment.value = resolveEnvironmentFor(value, environment.value)
  if (!value) groupName.value = ''
  scheduleAutoSave()
}

function onEnvironmentChange(value: string): void {
  environment.value = value
  scheduleAutoSave()
}

function syncPathParams(
  rows: ApiKeyValue[],
  rawUrl: string,
  currentDocs: ApiRequestDocs
): ApiKeyValue[] {
  const names = extractPathParamNames(rawUrl)
  const pathDocs = (currentDocs.parameters ?? []).filter((item) => (
    item.location.toLowerCase() === 'path'
  ))
  const existing = rows.filter((item) => item.location === 'path')
  const rest = rows.filter((item) => item.location !== 'path')
  const nextPath: ApiKeyValue[] = names.map((name, index) => {
    const found = existing.find((item) => item.key === name)
    if (found) return { ...found, enabled: true, location: 'path' as const }
    const doc = pathDocs.find((item) => item.name === name)
    return {
      key: name,
      value: doc ? doc.default || doc.example || '' : '',
      enabled: true,
      description: doc?.description ?? '',
      location: 'path' as const
    }
  })
  const same = nextPath.length === existing.length
    && nextPath.every((item, index) => {
      const previous = existing[index]
      return previous
        && previous.key === item.key
        && previous.value === item.value
        && previous.enabled === item.enabled
        && (previous.description ?? '') === (item.description ?? '')
    })
  return same ? rows : [...nextPath, ...rest]
}

const pathDocParams = computed(() => (
  docs.value.parameters.filter((item) => item.location.toLowerCase() === 'path')
))
const pathParams = computed<ApiKeyValue[]>({
  get: () => params.value.filter((item) => item.location === 'path'),
  set: (next) => {
    const queryRows = params.value.filter((item) => item.location !== 'path')
    params.value = [...next, ...queryRows]
  }
})
const queryParams = computed<ApiKeyValue[]>({
  get: () => params.value.filter((item) => item.location !== 'path'),
  set: (next) => {
    const pathRows = params.value.filter((item) => item.location === 'path')
    params.value = [...pathRows, ...next]
  }
})

function pathParamValues(
  context: ReturnType<typeof variableContext>
): { values: Record<string, string>; missing: string[] } {
  const names = extractPathParamNames(url.value.trim())
  const rows = params.value.filter((item) => item.location === 'path' && item.enabled)
  const values: Record<string, string> = {}
  const missing: string[] = []
  for (const name of names) {
    const row = rows.find((item) => item.key.trim() === name)
    if (!row) {
      missing.push(name)
      continue
    }
    const resolved = resolveVariables(row.value, context)
    if (resolved.missing.length || !resolved.text.trim()) {
      missing.push(name)
      continue
    }
    values[name] = resolved.text
  }
  return { values, missing }
}

function computeRequiredMissing(): { path: string[]; query: string[]; headers: string[] } {
  const context = variableContext(projectEnvironments.value, environment.value || null)
  const valueFilled = (value: string): boolean => {
    if (!value.trim()) return false
    return resolveVariables(value, context).text.trim().length > 0
  }
  const pathRows = params.value.filter((item) => item.location === 'path' && item.enabled)
  const path = extractPathParamNames(url.value.trim()).filter((name) => {
    const row = pathRows.find((item) => item.key.trim() === name)
    return !row || !valueFilled(row.value)
  })
  const enabledQuery = cleanRows(params.value).filter((item) => (
    item.location !== 'path' && item.enabled
  ))
  const query = [...new Set(docs.value.parameters
    .filter((item) => item.location.toLowerCase() === 'query' && item.required)
    .map((item) => item.name)
    .filter((name) => !enabledQuery.some((row) => (
      row.key === name && valueFilled(row.value)
    ))))]
  const enabledHeaders = cleanRows(headers.value).filter((item) => item.enabled)
  const headersMissing = [...new Set(docs.value.parameters
    .filter((item) => item.location.toLowerCase() === 'header' && item.required)
    .map((item) => item.name)
    .filter((name) => !enabledHeaders.some((row) => (
      row.key.toLowerCase() === name.toLowerCase() && valueFilled(row.value)
    ))))]
  return { path, query, headers: headersMissing }
}

const requiredMissing = computed(() => (
  validationAttempted.value
    ? computeRequiredMissing()
    : { path: [], query: [], headers: [] }
))

watch(url, (value) => {
  const next = syncPathParams(params.value, value, docs.value)
  if (next !== params.value) params.value = next
})

const effectiveUrl = computed<{ text: string; warning: string }>(() => {
  const raw = url.value.trim()
  if (!raw || (!usesEnvironment(raw) && !/\{\{/.test(raw))) return { text: '', warning: '' }
  try {
    const resolved = resolveRequestUrl(raw, projectEnvironments.value, environment.value || null)
    const context = variableContext(projectEnvironments.value, environment.value || null)
    const { values, missing } = pathParamValues(context)
    return {
      text: substitutePathParams(resolved, values),
      warning: missing.length ? `缺少路径参数：${missing.join('、')}` : ''
    }
  } catch (err) {
    return { text: '', warning: messageOf(err) }
  }
})

function projectTitleOf(name: string | null): string {
  if (!name) return ''
  return projects.value.find((item) => item.name === name)?.title ?? ''
}

function requestProjectOf(item: ApiRequestSummary): string | null {
  return item.project && projectNameSet.value.has(item.project) ? item.project : null
}

const filteredRequests = computed(() => {
  const needle = keyword.value.trim().toLowerCase()
  return [...requests.value]
    .filter((item) => {
      const itemProject = requestProjectOf(item)
      if (projectFilter.value === '__none__') {
        if (itemProject) return false
      } else if (projectFilter.value && itemProject !== projectFilter.value) {
        return false
      }
      if (methodFilter.value && item.method !== methodFilter.value) return false
      if (!needle) return true
      return [
        item.title,
        item.url,
        item.method,
        item.groupName ?? '',
        projectTitleOf(itemProject) ?? ''
      ].some((value) => value.toLowerCase().includes(needle))
    })
    .sort((left, right) => {
      if (sortMode.value === 'swagger') return compareSwaggerOrder(left, right)
      if (sortMode.value !== 'recent') {
        const diff = updatedAtMsOf(right) - updatedAtMsOf(left)
        if (diff) return sortMode.value === 'updated-desc' ? diff : -diff
        return left.name.localeCompare(right.name)
      }
      const markDiff = syncMarkRankOf(right) - syncMarkRankOf(left)
      if (markDiff) return markDiff
      const recentDiff = lastActivityAtOf(right) - lastActivityAtOf(left)
      if (recentDiff) return recentDiff
      return (right.updatedAt ?? '').localeCompare(left.updatedAt ?? '')
    })
})

const UNGROUPED_KEY = '__ungrouped__'
const collapsedGroups = ref<string[]>([])

interface RequestGroup {
  key: string
  title: string
  items: ApiRequestSummary[]
}

const requestGroups = computed<RequestGroup[]>(() => {
  const map = new Map<string, ApiRequestSummary[]>()
  for (const item of filteredRequests.value) {
    const key = item.groupName?.trim() || UNGROUPED_KEY
    const list = map.get(key) ?? []
    list.push(item)
    map.set(key, list)
  }
  const groups = [...map.entries()].map(([key, items]) => ({
    key,
    title: key === UNGROUPED_KEY ? '未分组' : key,
    items
  }))
  groups.sort((left, right) => {
    if (sortMode.value === 'swagger') {
      const rankDiff = groupSyncRankOf(right.items) - groupSyncRankOf(left.items)
      if (rankDiff) return rankDiff
      const orderDiff = groupSourceOrderOf(left.items) - groupSourceOrderOf(right.items)
      if (orderDiff) return orderDiff
    } else if (sortMode.value !== 'recent') {
      const leftTime = updatedAtMsOf(left.items[0])
      const rightTime = updatedAtMsOf(right.items[0])
      const diff = rightTime - leftTime
      if (diff) return sortMode.value === 'updated-desc' ? diff : -diff
    } else {
      const markDiff = groupSyncRankOf(right.items) - groupSyncRankOf(left.items)
      if (markDiff) return markDiff
      const recentDiff = Math.max(...right.items.map(lastActivityAtOf), 0)
        - Math.max(...left.items.map(lastActivityAtOf), 0)
      if (recentDiff) return recentDiff
    }
    if (left.key === UNGROUPED_KEY) return 1
    if (right.key === UNGROUPED_KEY) return -1
    return left.title.localeCompare(right.title, 'zh-CN')
  })
  return groups
})

const displayGroups = computed<RequestGroup[]>(() => {
  if (viewMode.value !== 'flat') return requestGroups.value
  if (!filteredRequests.value.length) return []
  return [{ key: '__flat__', title: '', items: filteredRequests.value }]
})

const showGroupHeaders = computed(() => requestGroups.value.length > 1
  || (requestGroups.value.length === 1 && requestGroups.value[0].key !== UNGROUPED_KEY))

function toggleGroup(key: string): void {
  collapsedGroups.value = collapsedGroups.value.includes(key)
    ? collapsedGroups.value.filter((item) => item !== key)
    : [...collapsedGroups.value, key]
}

function historyProjectOf(item: { project: string | null }): string | null {
  return item.project && projectNameSet.value.has(item.project) ? item.project : null
}

function statusClassText(code: number): string {
  if (code >= 100 && code < 200) return '1xx 信息'
  if (code >= 200 && code < 300) return '2xx 成功'
  if (code >= 300 && code < 400) return '3xx 重定向'
  if (code >= 400 && code < 500) return '4xx 客户端错误'
  if (code >= 500 && code < 600) return '5xx 服务端错误'
  return '其他状态码'
}

function matchesHistoryStatus(item: ApiHistorySummary, query: string): boolean {
  const needle = query.trim().toLowerCase()
  if (!needle) return true
  const failed = Boolean(item.error) || item.statusCode == null
  if (failed) {
    return ['失败', '无状态码', 'failed', 'error'].some((text) => text.includes(needle))
  }
  const code = String(item.statusCode)
  if (code.startsWith(needle)) return true
  return statusClassText(item.statusCode ?? 0).toLowerCase().includes(needle)
}

const filteredHistory = computed(() => {
  const needle = keyword.value.trim().toLowerCase()
  const status = historyStatus.value
  return history.value.filter((item) => {
    const itemProject = historyProjectOf(item)
    if (projectFilter.value === '__none__') {
      if (itemProject) return false
    } else if (projectFilter.value && itemProject !== projectFilter.value) {
      return false
    }
    if (!matchesHistoryStatus(item, status)) return false
    if (!needle) return true
    return [
      item.title,
      item.url,
      item.method,
      item.environment ?? '',
      projectTitleOf(itemProject) ?? ''
    ].some((value) => value.toLowerCase().includes(needle))
  })
})

interface StatusSuggestion {
  key: string
  label: string
  value: string
  text: string
}

const statusMenuOpen = ref(false)
const statusActiveKey = ref('')
const statusBoxRef = ref<HTMLElement | null>(null)

const statusSuggestions = computed<StatusSuggestion[]>(() => {
  const needle = historyStatus.value.trim().toLowerCase()
  const matches = (text: string): boolean => !needle || text.toLowerCase().includes(needle)
  return [
    { key: 'all', label: '全部状态码', value: '', text: '全部状态码 所有 all' },
    { key: '2xx', label: '2xx 成功', value: '2xx', text: '2xx 成功 200' },
    { key: '3xx', label: '3xx 重定向', value: '3xx', text: '3xx 重定向 300' },
    { key: '4xx', label: '4xx 客户端错误', value: '4xx', text: '4xx 客户端错误 400' },
    { key: '5xx', label: '5xx 服务端错误', value: '5xx', text: '5xx 服务端错误 500' },
    { key: 'failed', label: '失败 / 无状态码', value: '失败', text: '失败 无状态码 failed error' },
    ...historyStatusCodes.value.map((code) => ({
      key: `code:${code}`,
      label: String(code),
      value: String(code),
      text: `状态码 ${code}`
    }))
  ].filter((option) => matches(option.text))
})

function chooseStatusSuggestion(option: StatusSuggestion): void {
  historyStatus.value = option.value
  statusMenuOpen.value = false
  statusActiveKey.value = ''
}

function clearHistoryStatus(): void {
  historyStatus.value = ''
  statusActiveKey.value = ''
}

function onStatusInputKeydown(event: KeyboardEvent): void {
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    event.preventDefault()
    statusMenuOpen.value = true
    const options = statusSuggestions.value
    if (!options.length) return
    const current = options.findIndex((option) => option.key === statusActiveKey.value)
    const next = event.key === 'ArrowDown'
      ? (current + 1) % options.length
      : current <= 0 ? options.length - 1 : current - 1
    statusActiveKey.value = options[next].key
    return
  }
  if (event.key === 'Enter') {
    const option = statusSuggestions.value.find((item) => item.key === statusActiveKey.value)
    if (option) {
      event.preventDefault()
      chooseStatusSuggestion(option)
    }
    return
  }
  if (event.key === 'Escape') {
    statusMenuOpen.value = false
    statusActiveKey.value = ''
  }
}

function onDocumentPointerDown(event: PointerEvent): void {
  if (!statusMenuOpen.value) return
  if (event.target instanceof Node && statusBoxRef.value?.contains(event.target)) return
  statusMenuOpen.value = false
  statusActiveKey.value = ''
}

watch(historyStatus, () => {
  statusActiveKey.value = ''
})

const enabledParamCount = computed(() => cleanRows(params.value).filter((item) => item.enabled).length)
const enabledHeaderCount = computed(() => cleanRows(headers.value).filter((item) => item.enabled).length)
const hasBody = computed(() => bodyType.value !== 'none'
  || body.value.trim() !== ''
  || cleanFormFields(formFields.value).length > 0)

const authBadge = computed(() => {
  if (auth.value.type === 'environment') {
    const envType = selectedEnvironment.value?.auth?.type
    if (!envType || envType === 'none') return '环境'
    return `环境·${authOptionLabel(envType)}`
  }
  return authOptionLabel(auth.value.type)
})

function authOptionLabel(type: string): string {
  switch (type) {
    case 'bearer':
      return 'Bearer'
    case 'basic':
      return 'Basic'
    case 'apiKey':
      return 'API Key'
    default:
      return ''
  }
}

function clearSelectedEnvironmentToken(): void {
  if (!project.value || !selectedEnvironment.value) return
  clearEnvironmentTokenCache(project.value, selectedEnvironment.value.name)
  show('已清除当前环境的 Token 缓存')
}

const activeBodyBadge = computed(() => {
  if (!hasBody.value) return ''
  if (bodyType.value === 'form-data') return 'FORM'
  if (bodyType.value === 'none') return '有'
  return bodyType.value.toUpperCase()
})

const bodyPlaceholder = computed(() => (
  bodyType.value === 'json' ? '{ "key": "value" }' : '文本请求体'
))

function maskAiItem<T extends { key: string; value: string }>(item: T): T {
  return AI_SENSITIVE_KEY.test(item.key)
    ? { ...item, value: '***' }
    : item
}

const aiContext = computed<ApiAiContext>(() => {
  const responseData = response.value
  return {
    title: title.value.trim() || deriveTitle(method.value, url.value),
    project: projectTitleOf(project.value) || project.value || '',
    projectName: project.value || '',
    requestName: selectedName.value || '',
    environment: environment.value || '',
    authType: auth.value.type,
    method: method.value,
    url: url.value.trim(),
    bodyType: bodyType.value,
    body: body.value.slice(0, 12_000),
    formFields: cleanFormFields(formFields.value).slice(0, 50).map(maskAiItem),
    params: cleanRows(params.value).slice(0, 50).map(maskAiItem),
    headers: cleanRows(headers.value).slice(0, 50).map(maskAiItem),
    response: responseData
      ? {
          statusCode: responseData.statusCode,
          statusText: responseData.statusText,
          durationMs: responseData.durationMs,
          error: responseError.value || '',
          body: responseData.bodyBase64 == null
            ? responseData.body.slice(0, 12_000)
            : '',
          headers: responseData.headers.slice(0, 50).map(maskAiItem)
        }
      : responseError.value
        ? {
            statusCode: null,
            statusText: '',
            durationMs: null,
            error: responseError.value,
            body: '',
            headers: []
          }
        : null
  }
})

function openAiAssistant(prompt = ''): void {
  aiOpen.value = true
  if (!prompt) return
  void nextTick(() => aiAssistantRef.value?.prefill(prompt))
}

function openJsonDock(source: 'request' | 'response'): void {
  if (source === 'response') {
    const current = response.value
    if (!current || current.bodyBase64 != null || !current.body.trim()) {
      show('当前响应没有可处理的 JSON 文本')
      return
    }
    jsonDock.value = {
      open: true,
      source: 'response',
      method: method.value,
      url: current.url || effectiveUrl.value.text || url.value.trim(),
      text: current.body
    }
    return
  }
  if (bodyType.value !== 'json') {
    show('仅 JSON 请求体支持 JSON 工具')
    return
  }
  jsonDock.value = {
    open: true,
    source: 'request',
    method: method.value,
    url: effectiveUrl.value.text || url.value.trim(),
    text: body.value.trim() ? body.value : '{}'
  }
}

function closeJsonDock(): void {
  jsonDock.value.open = false
}

function applyJsonToRequestBody(text: string, source: 'request' | 'response'): void {
  let pretty = text
  try {
    pretty = JSON.stringify(JSON.parse(text), null, 2)
  } catch {
    show('JSON 语法错误，无法写回')
    return
  }
  body.value = pretty
  bodyType.value = 'json'
  if (bodyView.value === 'table') {
    try {
      const parsed: unknown = JSON.parse(pretty)
      if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)) bodyView.value = 'raw'
    } catch {
      bodyView.value = 'raw'
    }
  }
  activeTab.value = 'body'
  revealRequest()
  show(source === 'response' ? '已将响应设为请求体（未保存）' : '已写回请求体（未保存）')
}

function applyJsonDock(text: string): void {
  const source = jsonDock.value.source
  closeJsonDock()
  applyJsonToRequestBody(text, source)
}

function openJsonDockInToolbox(text: string): void {
  const state = jsonDock.value
  closeJsonDock()
  openJsonWorkbench({
    source: state.source,
    title: title.value.trim() || deriveTitle(method.value, url.value),
    method: state.method,
    url: state.url,
    text,
    requestName: selectedName.value
  })
}

function handleToolboxJsonApply(text: string, context: JsonWorkbenchContext): boolean {
  let parsed: unknown
  try {
    parsed = JSON.parse(text)
  } catch {
    show('JSON 语法错误，无法写回')
    return false
  }
  applyJsonToRequestBody(JSON.stringify(parsed, null, 2), context.source)
  return true
}

function looksLikeJson(text: string): boolean {
  if (!text.trim()) return false
  try {
    JSON.parse(text)
    return true
  } catch {
    return false
  }
}

function applyAiSuggestion(suggestion: ApiAiSuggestion): void {
  const changes: string[] = []
  if (suggestion.method) {
    method.value = suggestion.method
    changes.push('方法')
  }
  if (suggestion.url) {
    url.value = suggestion.url
    changes.push('URL')
  }
  if (suggestion.params) {
    params.value = copyRows(suggestion.params)
    changes.push('参数')
  }
  if (suggestion.headers) {
    headers.value = copyRows(suggestion.headers)
    changes.push('请求头')
  }
  if (suggestion.bodyType) {
    bodyType.value = suggestion.bodyType
    changes.push('Body 类型')
  }
  if (suggestion.body !== undefined && suggestion.body !== null) {
    body.value = suggestion.body
    if (!suggestion.bodyType && bodyType.value === 'none') {
      bodyType.value = looksLikeJson(suggestion.body) ? 'json' : 'text'
      changes.push('Body 类型')
    }
    changes.push('请求体')
  }
  if (!changes.length) {
    show('AI 建议里没有可应用的修改')
    return
  }
  params.value = syncPathParams(params.value, url.value, docs.value)
  validationAttempted.value = false
  if (suggestion.body !== undefined || suggestion.bodyType) {
    activeTab.value = 'body'
  } else if (suggestion.params) {
    activeTab.value = 'params'
  } else if (suggestion.headers) {
    activeTab.value = 'headers'
  }
  const narrow = typeof window !== 'undefined' && window.matchMedia('(max-width: 1023px)').matches
  if (narrow) {
    revealRequest()
  } else if (focusPane.value === 'response') {
    focusPane.value = 'split'
  }
  show(`已应用 AI 建议：${[...new Set(changes)].join('、')}（记得保存）`)
}

function onAiUnauthorized(): void {
  emit('unauthorized')
}

const hasDocs = computed(() => {
  const value = docs.value
  return Boolean(value.description)
    || value.parameters.length > 0
    || Boolean(
      value.body
      && (value.body.contentType || value.body.description || value.body.fields.length)
    )
    || value.responses.length > 0
})

const bodyDocFields = computed(() => docs.value.body?.fields ?? [])
const paramDocParams = computed(() => (
  docs.value.parameters.filter((item) => item.location.toLowerCase() === 'query')
))
const headerDocParams = computed(() => (
  docs.value.parameters.filter((item) => item.location.toLowerCase() === 'header')
))

interface BodyValidationResult {
  invalidJson: boolean
  missingJson: MissingBodyField[]
  formMissing: string[]
  formFileMissing: string[]
  message: string
}

function blankBodyValidation(): BodyValidationResult {
  return {
    invalidJson: false,
    missingJson: [],
    formMissing: [],
    formFileMissing: [],
    message: ''
  }
}

function computeBodyValidation(): BodyValidationResult {
  const context = variableContext(projectEnvironments.value, environment.value || null)
  if (bodyType.value === 'json') {
    const resolved = resolveVariables(body.value, context)
    const text = resolved.text.trim()
    if (!text) {
      const missing = missingRequiredBodyFields({}, bodyDocFields.value)
      return {
        invalidJson: false,
        missingJson: missing,
        formMissing: [],
        formFileMissing: [],
        message: missing.length
          ? `请填写必填请求体字段：${missing.map((item) => item.label).join('、')}`
          : ''
      }
    }
    let parsed: unknown
    try {
      parsed = JSON.parse(text)
    } catch {
      if (resolved.missing.length) return blankBodyValidation()
      return { ...blankBodyValidation(), invalidJson: true, message: '请求体不是合法 JSON' }
    }
    const missing = missingRequiredBodyFields(parsed, bodyDocFields.value)
    return {
      invalidJson: false,
      missingJson: missing,
      formMissing: [],
      formFileMissing: [],
      message: missing.length
        ? `请填写必填请求体字段：${missing.map((item) => item.label).join('、')}`
        : ''
    }
  }
  if (bodyType.value === 'form-data') {
    const requiredNames = [...new Set(bodyDocFields.value
      .filter((item) => item.required)
      .map((item) => item.name))]
    const formMissing: string[] = []
    const formFileMissing: string[] = []
    for (const name of requiredNames) {
      const index = formFields.value.findIndex((item) => item.key.trim() === name)
      const row = index >= 0 ? formFields.value[index] : undefined
      if (!row || !row.enabled) {
        formMissing.push(name)
        continue
      }
      if (row.kind === 'file') {
        if (!formFiles.value.some((item) => item.index === index)) formFileMissing.push(name)
        continue
      }
      if (!row.value.trim()) {
        formMissing.push(name)
        continue
      }
      const resolved = resolveVariables(row.value, context)
      if (!resolved.missing.length && !resolved.text.trim()) formMissing.push(name)
    }
    const parts: string[] = []
    if (formMissing.length) parts.push(`请填写必填请求体字段：${formMissing.join('、')}`)
    if (formFileMissing.length) parts.push(`请为必填文件字段选择文件：${formFileMissing.join('、')}`)
    return {
      invalidJson: false,
      missingJson: [],
      formMissing,
      formFileMissing,
      message: parts.join('；')
    }
  }
  return blankBodyValidation()
}

const bodyValidation = computed(() => (
  validationAttempted.value ? computeBodyValidation() : blankBodyValidation()
))
const missingBodyPaths = computed(() => bodyValidation.value.missingJson.map((item) => item.key))
const invalidFormKeys = computed(() => [
  ...bodyValidation.value.formMissing,
  ...bodyValidation.value.formFileMissing
])
const requiredBodyHint = computed(() => {
  const names = [...new Set(bodyDocFields.value
    .filter((item) => item.required)
    .map((item) => item.name))]
  if (!names.length) return ''
  const shown = names.slice(0, 12).join('、')
  return names.length > 12 ? `${shown} 等 ${names.length} 项` : shown
})

function isJsonObjectText(text: string): boolean {
  if (!text.trim()) return true
  try {
    const parsed: unknown = JSON.parse(text)
    return Boolean(parsed) && typeof parsed === 'object' && !Array.isArray(parsed)
  } catch {
    return false
  }
}

function setBodyView(view: BodyView): void {
  if (view === bodyView.value) return
  if (view === 'table' && bodyType.value === 'json' && !isJsonObjectText(body.value)) {
    show('表格视图仅支持合法的 JSON 对象请求体')
    return
  }
  bodyView.value = view
  try {
    localStorage.setItem(BODY_VIEW_KEY, view)
  } catch {
    // 隐私模式下只保留当前会话选择
  }
}

function onBodyTypeChange(value: ApiBodyType): void {
  bodyType.value = value
  if (value === 'json' && bodyView.value === 'table' && !isJsonObjectText(body.value)) {
    bodyView.value = 'raw'
  }
}

const tabs = computed<{ key: RequestTab; label: string; badge: string }[]>(() => {
  const list: { key: RequestTab; label: string; badge: string }[] = [
    { key: 'params', label: '参数', badge: enabledParamCount.value ? String(enabledParamCount.value) : '' },
    { key: 'headers', label: '请求头', badge: enabledHeaderCount.value ? String(enabledHeaderCount.value) : '' },
    { key: 'body', label: '请求体', badge: activeBodyBadge.value },
    { key: 'auth', label: '认证', badge: authBadge.value }
  ]
  if (hasDocs.value) list.push({ key: 'docs', label: '文档', badge: '' })
  return list
})

function ensureValidActiveTab(): void {
  if (activeTab.value === 'docs' && !hasDocs.value) {
    activeTab.value = 'params'
  }
}

function snapshot(): string {
  return JSON.stringify({
    title: title.value.trim(),
    project: project.value || '',
    environment: environment.value || '',
    groupName: groupName.value.trim(),
    method: method.value,
    url: url.value.trim(),
    params: cleanRows(params.value),
    headers: cleanRows(headers.value),
    bodyType: bodyType.value,
    body: body.value,
    formFields: cleanFormFields(formFields.value),
    auth: cleanAuth(auth.value)
  })
}

const baseline = ref(snapshot())
const dirty = computed(() => snapshot() !== baseline.value)
let sentSnapshot: string | null = null

function hasUnsavedChanges(): boolean {
  return dirty.value && snapshot() !== sentSnapshot
}

function markBaseline(): void {
  baseline.value = snapshot()
  sentSnapshot = null
}

const saveStatus = computed(() => {
  if (saving.value) return '保存中…'
  if (dirty.value) return '未保存修改'
  if (selectedName.value) return '已保存'
  return '新请求'
})

function handleError(err: unknown): void {
  if (err instanceof ApiError && err.status === 401) {
    emit('unauthorized')
    return
  }
  show(messageOf(err))
}

let openSeq = 0
let initialized = false

async function load(options: { silent?: boolean } = {}): Promise<void> {
  if (!options.silent) loading.value = true
  error.value = ''
  try {
    const [apiList, projectList, historyList] = await Promise.all([
      listApis(),
      listProjects(),
      listHistory().catch(() => [] as ApiHistorySummary[])
    ])
    requests.value = apiList
    projects.value = projectList
    history.value = historyList
    writeCache('apis', apiList)
    writeCache('projects', projectList)
    if (projectFilter.value && projectFilter.value !== '__none__'
      && !projectList.some((item) => item.name === projectFilter.value)) {
      projectFilter.value = '__none__'
    }
    if (!initialized) {
      initialized = true
      await initializeSelection()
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

async function initializeSelection(): Promise<void> {
  if (target?.requestName) {
    await loadDetail(target.requestName)
    return
  }
  if (projectFilter.value) {
    const match = filteredRequests.value[0]
    if (match) {
      await loadDetail(match.name)
      return
    }
    resetDraft()
    return
  }
  const first = filteredRequests.value[0]
  if (first) await loadDetail(first.name)
  else resetDraft()
}

function resetDraft(): void {
  revealRequest()
  selectedName.value = null
  title.value = ''
  project.value = projectFilter.value && projectFilter.value !== '__none__'
    && projectNameSet.value.has(projectFilter.value)
    ? projectFilter.value
    : ''
  environment.value = resolveEnvironmentFor(project.value, null)
  groupName.value = ''
  method.value = 'GET'
  url.value = ''
  params.value = []
  headers.value = []
  bodyType.value = 'none'
  body.value = ''
  formFields.value = []
  formFiles.value = []
  auth.value = blankAuth()
  editorEpoch.value += 1
  activeTab.value = 'params'
  validationAttempted.value = false
  response.value = null
  responseError.value = ''
  docs.value = blankDocs()
  resetResponseView()
  markBaseline()
}

function applyDetail(detail: ApiRequest): void {
  selectedName.value = detail.name
  title.value = detail.title
  project.value = detail.project && projectNameSet.value.has(detail.project) ? detail.project : ''
  environment.value = resolveEnvironmentFor(project.value, detail.environment)
  groupName.value = project.value ? detail.groupName ?? '' : ''
  method.value = (API_METHODS as string[]).includes(detail.method)
    ? detail.method
    : 'GET'
  url.value = detail.url
  params.value = copyRows(detail.params)
  headers.value = copyRows(detail.headers)
  bodyType.value = API_BODY_TYPES.some((item) => item.value === detail.bodyType)
    ? detail.bodyType
    : 'none'
  body.value = detail.body
  formFields.value = copyFormFields(detail.formFields)
  formFiles.value = []
  auth.value = copyAuth(detail.auth)
  docs.value = detail.docs ?? blankDocs()
  params.value = syncPathParams(params.value, url.value, docs.value)
  validationAttempted.value = false
  editorEpoch.value += 1
  ensureValidActiveTab()
  response.value = null
  responseError.value = ''
  resetResponseView()
  markBaseline()
}

async function loadDetail(name: string): Promise<void> {
  const seq = ++openSeq
  loadingDetail.value = true
  try {
    const detail = await getApi(name)
    if (seq !== openSeq) return
    applyDetail(detail)
  } catch (err) {
    if (seq !== openSeq) return
    handleError(err)
  } finally {
    if (seq === openSeq) loadingDetail.value = false
  }
}

function requestOpen(name: string, force = false): void {
  if (!force && hasUnsavedChanges()) {
    pendingAction.value = () => requestOpen(name, true)
    return
  }
  revealRequest()
  markUsed(name)
  void loadDetail(name)
}

function newRequest(): void {
  if (!hasUnsavedChanges()) {
    resetDraft()
    return
  }
  pendingAction.value = () => resetDraft()
}

function openNewMenu(event: MouseEvent): void {
  const rect = (event.currentTarget as HTMLElement | null)?.getBoundingClientRect()
  const anchor = rect
    ? new MouseEvent('click', {
        bubbles: true,
        cancelable: true,
        clientX: Math.max(8, rect.left),
        clientY: rect.bottom + 4
      })
    : event
  openContextMenu(anchor, [
    { label: '新建请求', icon: 'plus', onSelect: newRequest },
    {
      label: '导入 Swagger',
      icon: 'download',
      disabled: !projects.value.length,
      onSelect: () => {
        switchSidebarTab('requests')
        openSwaggerDialog()
      }
    },
    {
      label: '导入 cURL',
      icon: 'paste',
      onSelect: () => {
        switchSidebarTab('requests')
        openCurlDialog()
      }
    }
  ])
}

function confirmDiscard(): void {
  const action = pendingAction.value
  pendingAction.value = null
  action?.()
}

function payloadOf(): ApiRequestPayload {
  const rawTitle = title.value.trim() || deriveTitle(method.value, url.value)
  return {
    title: rawTitle.slice(0, 200),
    project: project.value || null,
    groupName: project.value ? groupName.value.trim() || null : null,
    environment: project.value ? environment.value || null : null,
    method: method.value,
    url: url.value.trim(),
    params: cleanRows(params.value),
    headers: cleanRows(headers.value),
    bodyType: bodyType.value,
    body: body.value,
    formFields: cleanFormFields(formFields.value),
    auth: cleanAuth(auth.value),
    docs: docs.value
  }
}

function upsertSummary(saved: ApiRequest | ApiRequestSummary): void {
  const summary: ApiRequestSummary = {
    name: saved.name,
    title: saved.title,
    project: saved.project,
    groupName: saved.groupName ?? null,
    method: saved.method,
    url: saved.url,
    environment: saved.environment,
    source: saved.source,
    sourceOrder: saved.sourceOrder ?? null,
    updatedAt: saved.updatedAt
  }
  const index = requests.value.findIndex((item) => item.name === summary.name)
  requests.value = index >= 0
    ? requests.value.map((item, current) => current === index ? summary : item)
    : [summary, ...requests.value]
  writeCache('apis', requests.value)
}

let autoSavePending = false

function scheduleAutoSave(): void {
  if (!selectedName.value || !url.value.trim()) return
  if (saving.value) {
    autoSavePending = true
    return
  }
  void save({ silent: true }).finally(() => {
    if (autoSavePending) {
      autoSavePending = false
      scheduleAutoSave()
    }
  })
}

async function save(options: { silent?: boolean } = {}): Promise<void> {
  if (saving.value) return
  if (!url.value.trim()) {
    if (!options.silent) show('请先填写请求 URL')
    return
  }
  if (selectedName.value && !dirty.value) {
    if (!options.silent) show('没有需要保存的修改')
    return
  }
  saving.value = true
  try {
    const wasNew = !selectedName.value
    const submittedSnapshot = snapshot()
    const payload = payloadOf()
    const saved = selectedName.value
      ? await updateApi(selectedName.value, payload)
      : await createApi(payload)
    selectedName.value = saved.name
    if (snapshot() === submittedSnapshot) {
      title.value = saved.title
      project.value = saved.project && projectNameSet.value.has(saved.project) ? saved.project : ''
      environment.value = resolveEnvironmentFor(project.value, saved.environment)
      groupName.value = saved.groupName ?? ''
      params.value = copyRows(saved.params)
      headers.value = copyRows(saved.headers)
      bodyType.value = saved.bodyType
      body.value = saved.body
      if (!formFiles.value.length) formFields.value = copyFormFields(saved.formFields)
      auth.value = copyAuth(saved.auth)
      docs.value = saved.docs ?? docs.value
      params.value = syncPathParams(params.value, url.value, docs.value)
      markBaseline()
    } else {
      baseline.value = submittedSnapshot
      sentSnapshot = null
    }
    upsertSummary(saved)
    markUsed(saved.name)
    if (!options.silent) show(wasNew ? '已创建并保存' : '已保存')
  } catch (err) {
    handleError(err)
  } finally {
    saving.value = false
  }
}

function failLocal(message: string): void {
  response.value = null
  responseError.value = message
  responseCollapsed.value = false
  revealResponse()
  show(message)
}

async function send(): Promise<void> {
  if (sending.value) return
  const rawUrl = url.value.trim()
  if (!rawUrl) {
    show('请先填写请求 URL')
    return
  }
  const missingRequired = computeRequiredMissing()
  if (missingRequired.path.length) {
    validationAttempted.value = true
    activeTab.value = 'params'
    revealRequest()
    show(`请填写路径参数：${missingRequired.path.join('、')}`)
    return
  }
  if (missingRequired.query.length) {
    validationAttempted.value = true
    activeTab.value = 'params'
    revealRequest()
    show(`请填写必填参数：${missingRequired.query.join('、')}`)
    return
  }
  if (missingRequired.headers.length) {
    validationAttempted.value = true
    activeTab.value = 'headers'
    revealRequest()
    show(`请填写必填请求头：${missingRequired.headers.join('、')}`)
    return
  }
  const bodyIssues = computeBodyValidation()
  if (bodyIssues.message) {
    validationAttempted.value = true
    activeTab.value = 'body'
    revealRequest()
    show(bodyIssues.message)
    return
  }
  validationAttempted.value = false
  let resolvedUrl: string
  try {
    resolvedUrl = resolveRequestUrl(
      rawUrl,
      projectEnvironments.value,
      environment.value || null
    )
  } catch (err) {
    failLocal(messageOf(err))
    return
  }
  const activeEnvironment = selectedEnvironment.value
  const projectName = project.value
  const context = variableContext(projectEnvironments.value, environment.value || null)
  const missing = new Set<string>()
  const resolveText = (value: string): string => {
    const result = resolveVariables(value, context)
    for (const item of result.missing) missing.add(item)
    return result.text
  }
  const baseParams: ApiKeyValue[] = cleanRows(params.value).map((item) => item.enabled
    ? {
        key: resolveText(item.key),
        value: resolveText(item.value),
        enabled: true,
        ...(item.location === 'path' ? { location: 'path' as const } : {})
      }
    : {
        key: item.key,
        value: item.value,
        enabled: false,
        ...(item.location === 'path' ? { location: 'path' as const } : {})
      })
  const baseHeaders = cleanRows(headers.value).map((item) => item.enabled
    ? { key: resolveText(item.key), value: resolveText(item.value), enabled: true }
    : { key: item.key, value: item.value, enabled: false })
  const effectiveAuth = resolveEffectiveAuth(auth.value, activeEnvironment)
  const autoTokenEnabled = usesAutoEnvironmentToken(effectiveAuth)
  const resolvedAuth = {
    token: resolveText(effectiveAuth.token),
    username: resolveText(effectiveAuth.username),
    password: resolveText(effectiveAuth.password),
    key: resolveText(effectiveAuth.key),
    value: resolveText(effectiveAuth.value),
    location: effectiveAuth.location
  }
  let resolvedBody = ''
  if (bodyType.value === 'json' || bodyType.value === 'text') {
    resolvedBody = resolveText(body.value)
  }
  const formData: ApiKeyValue[] = []
  const files: ApiFormFilePayload[] = []
  if (bodyType.value === 'form-data') {
    for (let index = 0; index < formFields.value.length; index += 1) {
      const field = formFields.value[index]
      if (!field.key.trim() || !field.enabled) continue
      const key = resolveText(field.key).trim()
      if (field.kind === 'file') {
        const selected = formFiles.value.find((item) => item.index === index)?.file
        if (!selected) {
          failLocal(`请为表单字段「${field.key.trim()}」选择文件`)
          return
        }
        const bytes = new Uint8Array(await selected.arrayBuffer())
        files.push({
          key,
          filename: selected.name || field.value || 'file',
          contentType: selected.type || 'application/octet-stream',
          dataBase64: base64FromBytes(bytes)
        })
      } else {
        formData.push({ key, value: resolveText(field.value), enabled: true })
      }
    }
  }
  if (missing.size) {
    failLocal(`未定义变量：${[...missing].join('、')}`)
    return
  }
  if (selectedName.value) markUsed(selectedName.value)
  const buildAuthorizedRequest = async (
    forceToken: boolean
  ): Promise<{ params: ApiKeyValue[]; headers: ApiKeyValue[] }> => {
    let nextHeaders = baseHeaders
    let nextParams = baseParams
    let token = resolvedAuth.token
    if (autoTokenEnabled) {
      if (!activeEnvironment) throw new Error('请选择项目环境以自动获取 Token')
      token = await ensureEnvironmentToken({
        projectName,
        environment: activeEnvironment,
        forceRefresh: forceToken
      })
    }
    if (effectiveAuth.type === 'bearer') {
      if (!token) throw new Error('请填写 Bearer Token')
      nextHeaders = setHeaderValue(nextHeaders, 'Authorization', `Bearer ${token}`)
    } else if (effectiveAuth.type === 'basic') {
      if (!resolvedAuth.username && !resolvedAuth.password) {
        throw new Error('请填写 Basic Auth 用户名和密码')
      }
      const encoded = base64Utf8(`${resolvedAuth.username}:${resolvedAuth.password}`)
      nextHeaders = setHeaderValue(nextHeaders, 'Authorization', `Basic ${encoded}`)
    } else if (effectiveAuth.type === 'apiKey') {
      if (!resolvedAuth.key) throw new Error('请填写 API Key 名称')
      if (resolvedAuth.location === 'query') {
        nextParams = setParamValue(nextParams, resolvedAuth.key, resolvedAuth.value)
      } else {
        nextHeaders = setHeaderValue(nextHeaders, resolvedAuth.key, resolvedAuth.value)
      }
    }
    return { params: nextParams, headers: nextHeaders }
  }
  const requestSnapshot: ApiHistorySnapshot = {
    project: project.value || null,
    requestName: selectedName.value,
    title: title.value.trim() || deriveTitle(method.value, rawUrl),
    environment: environment.value || null,
    groupName: groupName.value.trim() || null,
    method: method.value,
    url: rawUrl,
    params: cleanRows(params.value),
    headers: cleanRows(headers.value),
    bodyType: bodyType.value,
    body: body.value,
    formFields: cleanFormFields(formFields.value),
    auth: cleanAuth(auth.value)
  }
  let authorized: { params: ApiKeyValue[]; headers: ApiKeyValue[] }
  try {
    authorized = await buildAuthorizedRequest(false)
  } catch (err) {
    failLocal(messageOf(err))
    return
  }
  sending.value = true
  sentSnapshot = snapshot()
  responseError.value = ''
  responseCollapsed.value = false
  revealResponse()
  try {
    const sendOnce = (auth: { params: ApiKeyValue[]; headers: ApiKeyValue[] }) => sendApi({
      method: method.value,
      url: resolvedUrl,
      params: auth.params,
      headers: auth.headers,
      bodyType: bodyType.value,
      body: resolvedBody,
      formData,
      files,
      snapshot: requestSnapshot
    })
    let result = await sendOnce(authorized)
    if (result.statusCode === 401 && autoTokenEnabled) {
      try {
        const retried = await buildAuthorizedRequest(true)
        result = await sendOnce(retried)
      } catch (err) {
        response.value = null
        responseError.value = messageOf(err)
        show(messageOf(err))
        return
      }
    }
    response.value = result
    if (result.statusCode >= 200 && result.statusCode < 400) {
      responseCollapsed.value = false
      if (isNarrowView()) {
        mobilePane.value = 'response'
      } else {
        focusPane.value = 'response'
      }
    }
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    response.value = null
    responseError.value = messageOf(err)
  } finally {
    sending.value = false
    void refreshHistory()
  }
}

function formatRequestBody(): void {
  if (!body.value.trim()) return
  try {
    body.value = JSON.stringify(JSON.parse(body.value), null, 2)
  } catch {
    show('请求体不是合法 JSON')
  }
}

async function copyFromMenu(text: string, label: string): Promise<void> {
  const ok = await copyText(text)
  show(ok ? label : '复制失败')
}

async function duplicateRequest(item: ApiRequestSummary): Promise<void> {
  try {
    const detail = await getApi(item.name)
    const created = await createApi({
      title: `${detail.title} 副本`.slice(0, 200),
      project: detail.project && projectNameSet.value.has(detail.project) ? detail.project : null,
      groupName: detail.groupName ?? null,
      environment: detail.environment ?? null,
      method: detail.method,
      url: detail.url,
      params: copyRows(detail.params),
      headers: copyRows(detail.headers),
      bodyType: detail.bodyType,
      body: detail.body,
      formFields: copyFormFields(detail.formFields),
      auth: copyAuth(detail.auth),
      docs: detail.docs
    })
    upsertSummary(created)
    requestOpen(created.name)
    show('已复制请求')
  } catch (err) {
    handleError(err)
  }
}

function openRequestMenu(event: MouseEvent, item: ApiRequestSummary): void {
  openContextMenu(event, [
    { label: '打开', icon: 'edit', onSelect: () => requestOpen(item.name) },
    { label: '复制请求', icon: 'copy', onSelect: () => void duplicateRequest(item) },
    { label: '复制 URL', icon: 'link', onSelect: () => void copyFromMenu(item.url, '已复制 URL') },
    { divider: true, label: '' },
    { label: '删除', icon: 'trash', danger: true, onSelect: () => { pendingDelete.value = item } }
  ])
}

async function removeConfirmed(): Promise<void> {
  const item = pendingDelete.value
  pendingDelete.value = null
  if (!item) return
  try {
    await deleteApi(item.name)
    requests.value = requests.value.filter((row) => row.name !== item.name)
    writeCache('apis', requests.value)
    forgetUsed(item.name)
    if (selectedName.value === item.name) {
      openSeq += 1
      loadingDetail.value = false
      resetDraft()
    }
    show('已删除请求')
  } catch (err) {
    handleError(err)
  }
}

function openSwaggerDialog(): void {
  swaggerDefaultProject.value = project.value
    || (projectFilter.value && projectFilter.value !== '__none__' ? projectFilter.value : '')
  swaggerOpen.value = true
}

async function onSwaggerImported(result: SwaggerImportResult, importedProject: string): Promise<void> {
  swaggerOpen.value = false
  applySyncMarks(result, importedProject)
  projectFilter.value = importedProject
  methodFilter.value = ''
  keyword.value = ''
  await load({ silent: true })
  // 同步后有更新 / 新增的分组自动展开，避免折叠状态下看不到标记接口
  const markedGroups = new Set(
    filteredRequests.value
      .filter((item) => syncMarkOf(item))
      .map((item) => item.groupName?.trim() || UNGROUPED_KEY)
  )
  collapsedGroups.value = collapsedGroups.value.filter((key) => !markedGroups.has(key))
  if (!dirty.value) {
    const first = filteredRequests.value.find((item) => syncMarkOf(item))
      ?? filteredRequests.value[0]
    if (first) await loadDetail(first.name)
  }
  show(`Swagger 导入完成：新增 ${result.created}，更新 ${result.updated}，移除 ${result.removed ?? 0}，跳过 ${result.skipped}`)
}

async function refreshHistory(): Promise<void> {
  try {
    history.value = await listHistory()
  } catch {
    // History refresh failure should not break sending.
  }
}

function switchSidebarTab(value: 'requests' | 'history'): void {
  sidebarTab.value = value
  if (value === 'history') void refreshHistory()
}

function applyHistorySnapshot(data: ApiHistorySnapshot): void {
  selectedName.value = null
  title.value = data.title
  project.value = data.project && projectNameSet.value.has(data.project) ? data.project : ''
  environment.value = resolveEnvironmentFor(project.value, data.environment)
  groupName.value = project.value ? data.groupName ?? '' : ''
  method.value = (API_METHODS as string[]).includes(data.method) ? data.method : 'GET'
  url.value = data.url
  params.value = copyRows(data.params)
  headers.value = copyRows(data.headers)
  bodyType.value = API_BODY_TYPES.some((item) => item.value === data.bodyType)
    ? data.bodyType
    : 'none'
  body.value = data.body
  formFields.value = copyFormFields(data.formFields)
  formFiles.value = []
  auth.value = copyAuth(data.auth)
  docs.value = blankDocs()
  params.value = syncPathParams(params.value, url.value, docs.value)
  validationAttempted.value = false
  editorEpoch.value += 1
  activeTab.value = data.bodyType === 'none' ? 'params' : 'body'
  response.value = null
  responseError.value = ''
  resetResponseView()
  markBaseline()
}

async function openHistory(item: ApiHistorySummary, force = false): Promise<void> {
  if (!force && hasUnsavedChanges()) {
    pendingAction.value = () => { void openHistory(item, true) }
    return
  }
  revealRequest()
  try {
    const detail = await getHistory(item.name)
    applyHistorySnapshot(detail.snapshot)
    const requestName = detail.snapshot.requestName
    if (requestName && requests.value.some((row) => row.name === requestName)) markUsed(requestName)
    show('已从历史恢复到编辑器')
  } catch (err) {
    handleError(err)
  }
}

function openHistoryMenu(event: MouseEvent, item: ApiHistorySummary): void {
  openContextMenu(event, [
    { label: '恢复到编辑器', icon: 'restore', onSelect: () => void openHistory(item) },
    { label: '复制 URL', icon: 'link', onSelect: () => void copyFromMenu(item.url, '已复制 URL') },
    { divider: true, label: '' },
    { label: '删除记录', icon: 'trash', danger: true, onSelect: () => { pendingHistoryDelete.value = item } }
  ])
}

async function removeHistoryConfirmed(): Promise<void> {
  const item = pendingHistoryDelete.value
  pendingHistoryDelete.value = null
  if (!item) return
  try {
    await deleteHistory(item.name)
    history.value = history.value.filter((row) => row.name !== item.name)
    show('已删除历史记录')
  } catch (err) {
    handleError(err)
  }
}

async function clearHistoryConfirmed(): Promise<void> {
  clearHistoryOpen.value = false
  try {
    await clearHistory()
    history.value = []
    show('已清空历史记录')
  } catch (err) {
    handleError(err)
  }
}

function openCurlDialog(): void {
  curlOpen.value = true
}

function applyCurl(parsed: ParsedCurl): void {
  curlOpen.value = false
  const apply = (): void => {
    revealRequest()
    if (!project.value && projectFilter.value && projectFilter.value !== '__none__'
      && projectNameSet.value.has(projectFilter.value)) {
      project.value = projectFilter.value
      environment.value = resolveEnvironmentFor(project.value, environment.value)
    }
    selectedName.value = null
    title.value = deriveTitle(parsed.method, parsed.url)
    method.value = parsed.method
    url.value = parsed.url
    params.value = copyRows(parsed.params)
    headers.value = copyRows(parsed.headers)
    bodyType.value = parsed.bodyType
    body.value = parsed.body
    formFields.value = copyFormFields(parsed.formFields)
    formFiles.value = []
    auth.value = copyAuth(parsed.auth)
    docs.value = blankDocs()
    params.value = syncPathParams(params.value, url.value, docs.value)
    validationAttempted.value = false
    editorEpoch.value += 1
    activeTab.value = parsed.bodyType === 'form-data'
      ? 'body'
      : parsed.params.length
        ? 'params'
        : parsed.headers.length
          ? 'headers'
          : 'params'
    response.value = null
    responseError.value = ''
    resetResponseView()
    markBaseline()
    show('已导入 cURL 到编辑器')
  }
  if (hasUnsavedChanges()) pendingAction.value = apply
  else apply()
}

function onFormFilesChange(files: SelectedFormFile[]): void {
  formFiles.value = files
}

function onWindowKeydown(event: KeyboardEvent): void {
  if (!props.active) return
  if (!(event.ctrlKey || event.metaKey)) return
  const key = event.key.toLowerCase()
  if (key === 'enter') {
    event.preventDefault()
    void send()
  } else if (key === 's') {
    event.preventDefault()
    void save()
  } else if (key === 'f') {
    if (response.value && response.value.bodyBase64 == null
      && !document.querySelector('.ws-modal')) {
      event.preventDefault()
      responseCollapsed.value = false
      void nextTick(() => responsePanel.value?.openFind())
    }
  }
}

let unregisterJsonApply: (() => void) | null = null

onMounted(() => {
  window.addEventListener('keydown', onWindowKeydown)
  document.addEventListener('pointerdown', onDocumentPointerDown)
  unregisterJsonApply = registerJsonApplyHandler(handleToolboxJsonApply)
  void load({ silent: Boolean(cachedApis || cachedProjects) })
})

onUnmounted(() => {
  window.removeEventListener('keydown', onWindowKeydown)
  document.removeEventListener('pointerdown', onDocumentPointerDown)
  unregisterJsonApply?.()
  unregisterJsonApply = null
})
</script>

<template>
  <div class="ws-view ws-api-view">
    <p
      v-if="error"
      class="mb-3 rounded-xl bg-[#dc2626]/[0.08] px-4 py-3 text-[13px] text-[#dc2626]"
    >{{ error }}</p>

    <div
      v-if="mobileSidebarOpen"
      class="ws-api-drawer-backdrop lg:hidden"
      aria-hidden="true"
      @click="closeMobileSidebar"
    ></div>

    <div
      v-if="loading"
      class="ws-skeleton h-[560px] animate-pulse rounded-xl bg-black/[0.05] dark:bg-white/[0.06]"
    ></div>

    <div v-else class="ws-api-shell" :style="shellStyle">
      <aside
        class="ws-api-sidebar flex min-h-0 flex-col rounded-xl border border-black/[0.08] bg-white p-3 shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-white/[0.08] dark:bg-[#111111]"
        :class="mobileSidebarOpen ? '' : 'ws-api-drawer-closed'"
      >
        <div class="mb-2 flex items-center justify-between lg:hidden">
          <span class="text-[12px] font-semibold">请求列表</span>
          <button
            type="button"
            class="rounded-md px-2 py-1 text-[11px] font-medium text-[#52525b] transition-colors hover:bg-black/[0.05] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
            @click="closeMobileSidebar"
          >关闭</button>
        </div>
        <h2 class="sr-only">API 请求</h2>
        <div class="flex items-center gap-1.5">
          <div class="flex min-w-0 flex-1 items-center gap-0.5 rounded-lg bg-black/[0.04] p-0.5 dark:bg-white/[0.06]">
            <button
              type="button"
              class="flex h-8 flex-1 items-center justify-center gap-1 rounded-md text-[11px] font-medium transition-colors"
              :class="sidebarTab === 'requests'
                ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
              @click="switchSidebarTab('requests')"
            >已保存<span class="tabular-nums opacity-60">{{ requests.length }}</span></button>
            <button
              type="button"
              class="flex h-8 flex-1 items-center justify-center gap-1 rounded-md text-[11px] font-medium transition-colors"
              :class="sidebarTab === 'history'
                ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
              @click="switchSidebarTab('history')"
            >历史<span class="tabular-nums opacity-60">{{ history.length }}</span></button>
          </div>
          <Button
            variant="secondary"
            size="sm"
            class="ws-api-new h-9 min-h-9 shrink-0 gap-1 px-2.5"
            aria-haspopup="menu"
            title="新建请求，或导入 Swagger / cURL"
            aria-label="新建请求或导入"
            @click="openNewMenu"
          >
            <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M8 3v10M3 8h10" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            新建
            <svg class="h-3 w-3 opacity-60" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M4.5 6.5L8 10l3.5-3.5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </Button>
        </div>

        <div class="mt-2.5 flex flex-col gap-2">
          <div class="relative">
            <Input
              v-model="keyword"
              :class="sidebarTab === 'requests' ? 'pr-[92px]' : ''"
              placeholder="搜索名称、URL、分组或项目"
              aria-label="搜索 API 请求"
            />
            <Select
              v-if="sidebarTab === 'requests'"
              v-model="methodFilter"
              :class="methodFilter
                ? 'absolute right-1 top-1/2 z-10 h-7 w-[84px] -translate-y-1/2 rounded-md border-0 bg-black/[0.08] pl-2 pr-7 text-[11px] font-medium text-[#18181b] ring-0 focus-within:ring-0 dark:bg-white/[0.14] dark:text-[#ededed]'
                : 'absolute right-1 top-1/2 z-10 h-7 w-[84px] -translate-y-1/2 rounded-md border-0 bg-black/[0.04] pl-2 pr-7 text-[11px] text-[#52525b] ring-0 focus-within:ring-0 dark:bg-white/[0.08] dark:text-[#a1a1a1]'"
              aria-label="按请求方法筛选"
              title="按请求方法筛选"
            >
              <option value="">全部方法</option>
              <option v-for="item in API_METHODS" :key="item" :value="item">{{ item }}</option>
            </Select>
          </div>
          <div class="flex items-center gap-1.5">
            <div class="min-w-0" :style="{ flex: '1.2 1 0%' }">
              <Select
                v-model="projectFilter"
                class="w-full pl-2.5 pr-7 text-[12px]"
                aria-label="按项目筛选"
              >
                <option value="">全部项目</option>
                <option value="__none__">未关联项目</option>
                <option v-for="item in projects" :key="item.name" :value="item.name">{{ item.title }}</option>
              </Select>
            </div>
            <button
              v-if="sidebarTab === 'requests'"
              type="button"
              class="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border transition-colors"
              :class="sortMode === 'recent'
                ? 'border-black/[0.08] bg-white text-[#52525b] hover:bg-black/[0.03] hover:text-[#18181b] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#a1a1a1] dark:hover:bg-white/[0.1] dark:hover:text-[#ededed]'
                : 'border-black/20 bg-black/[0.06] text-[#18181b] dark:border-white/20 dark:bg-white/[0.12] dark:text-[#ededed]'"
              aria-haspopup="menu"
              :aria-label="`排序方式：${sortModeLabel}`"
              :title="`排序方式：${sortModeLabel}（点击切换）`"
              @click="openSortMenu"
            >
              <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M5 3v10M2.5 5.5L5 3l2.5 2.5M11 13V3M8.5 10.5L11 13l2.5-2.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
            <button
              v-if="sidebarTab === 'requests'"
              type="button"
              class="flex h-9 shrink-0 items-center gap-1 rounded-lg border border-black/[0.08] bg-white px-2.5 text-[12px] font-medium text-[#52525b] transition-colors hover:bg-black/[0.03] hover:text-[#18181b] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#a1a1a1] dark:hover:bg-white/[0.1] dark:hover:text-[#ededed]"
              :aria-label="viewMode === 'flat' ? '切换为分类视图' : '切换为列表视图'"
              :title="viewMode === 'flat' ? '切换为分类视图' : '切换为列表视图'"
              @click="toggleViewMode"
            >
              <svg v-if="viewMode === 'flat'" class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <rect x="2.5" y="3.5" width="11" height="3.8" rx="1" stroke="currentColor" stroke-width="1.3" />
                <rect x="2.5" y="8.7" width="11" height="3.8" rx="1" stroke="currentColor" stroke-width="1.3" />
              </svg>
              <svg v-else class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <circle cx="3.5" cy="4" r="1" fill="currentColor" />
                <circle cx="3.5" cy="8" r="1" fill="currentColor" />
                <circle cx="3.5" cy="12" r="1" fill="currentColor" />
                <path d="M6 4h7.5M6 8h7.5M6 12h7.5" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
              </svg>
              <span>{{ viewMode === 'flat' ? '分类' : '列表' }}</span>
            </button>
            <div
              v-if="sidebarTab === 'history'"
              ref="statusBoxRef"
              class="relative min-w-0"
              :style="{ flex: '1 1 0%' }"
            >
              <input
                v-model="historyStatus"
                type="text"
                class="h-9 w-full rounded-lg border border-black/[0.08] bg-white pl-2.5 pr-7 text-[12px] text-[#18181b] outline-none transition-[border-color,box-shadow,background-color] duration-200 ease-[var(--ws-ease)] placeholder:text-[#18181b]/35 focus:border-black/20 focus:ring-[3px] focus:ring-black/15 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:placeholder:text-[#ededed]/30"
                placeholder="状态码"
                aria-label="按状态码筛选"
                title="输入状态码筛选：如 401、4xx、成功、失败"
                autocomplete="off"
                spellcheck="false"
                @focus="statusMenuOpen = true"
                @click="statusMenuOpen = true"
                @keydown="onStatusInputKeydown"
              />
              <button
                v-if="historyStatus"
                type="button"
                class="absolute right-1.5 top-1/2 flex h-5 w-5 -translate-y-1/2 items-center justify-center rounded text-[#52525b] transition-colors hover:bg-black/[0.05] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                title="清除状态码筛选"
                aria-label="清除状态码筛选"
                @click.stop="clearHistoryStatus"
              >
                <svg class="h-2.5 w-2.5" viewBox="0 0 10 10" fill="none" aria-hidden="true">
                  <path d="M2.5 2.5l5 5M7.5 2.5l-5 5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
                </svg>
              </button>
              <svg
                v-else
                class="pointer-events-none absolute right-2 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-black/30 dark:text-white/30"
                viewBox="0 0 16 16"
                fill="none"
                aria-hidden="true"
              >
                <path d="M4 6l4 4 4-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
              <div
                v-if="statusMenuOpen && statusSuggestions.length"
                class="ws-api-filter-menu absolute left-0 right-0 top-full z-50 mt-1 max-h-[240px] overflow-y-auto rounded-xl border border-black/[0.08] bg-white p-1 shadow-[0_8px_24px_rgba(0,0,0,0.12)] dark:border-white/[0.12] dark:bg-[#1f1f1f]"
                role="listbox"
                aria-label="状态码筛选建议"
              >
                <button
                  v-for="option in statusSuggestions"
                  :key="option.key"
                  type="button"
                  role="option"
                  :aria-selected="option.value === historyStatus"
                  class="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-left text-[12px] transition-colors"
                  :class="option.value === historyStatus || option.key === statusActiveKey
                    ? 'bg-black/[0.06] text-[#18181b] dark:bg-white/[0.1] dark:text-[#ededed]'
                    : 'text-[#52525b] hover:bg-black/[0.04] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]'"
                  @click="chooseStatusSuggestion(option)"
                >
                  <span class="min-w-0 flex-1 truncate">{{ option.label }}</span>
                  <svg
                    v-if="option.value === historyStatus"
                    class="h-3.5 w-3.5 shrink-0"
                    viewBox="0 0 16 16"
                    fill="none"
                    aria-hidden="true"
                  >
                    <path d="M3.2 8.6l2.6 2.6 6.9-7" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
                  </svg>
                </button>
              </div>
            </div>
          </div>
          <div
            v-if="sidebarTab === 'history'"
            class="flex items-center justify-between px-1 text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]"
          >
            <span>最近 100 条</span>
            <button
              type="button"
              class="rounded-md px-1.5 py-0.5 font-medium text-[#52525b] transition-colors hover:bg-black/[0.05] hover:text-[#dc2626] disabled:opacity-40 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
              :disabled="!history.length"
              @click="clearHistoryOpen = true"
            >清空</button>
          </div>
        </div>

        <div class="ws-api-list mt-3 min-h-0 flex-1 overflow-y-auto">
          <template v-if="sidebarTab === 'requests'">
            <div
              v-if="!filteredRequests.length"
              class="flex flex-col items-center gap-1 rounded-xl border border-dashed border-black/[0.08] px-3 py-8 text-center dark:border-white/10"
            >
              <p class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">
                {{ requests.length ? '没有匹配的请求' : '还没有保存请求' }}
              </p>
              <p class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                {{ requests.length ? '换个关键词或筛选条件试试' : '填写右侧 URL 后即可发送并保存' }}
              </p>
            </div>

            <template
              v-for="group in displayGroups"
              :key="group.key"
            >
              <button
                v-if="viewMode === 'grouped' && showGroupHeaders"
                type="button"
                class="mb-1 flex w-full items-center gap-1 rounded-md px-1.5 py-1 text-left text-[11px] font-medium text-[#52525b] transition-colors hover:bg-black/[0.03] dark:text-[#a1a1a1] dark:hover:bg-white/[0.04]"
                :title="collapsedGroups.includes(group.key) ? '展开分组' : '收起分组'"
                @click="toggleGroup(group.key)"
              >
                <svg
                  class="h-3 w-3 shrink-0 transition-transform"
                  :class="collapsedGroups.includes(group.key) ? '-rotate-90' : ''"
                  viewBox="0 0 12 12"
                  fill="none"
                  aria-hidden="true"
                >
                  <path d="M2.5 4.5L6 8l3.5-3.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
                </svg>
                <span class="min-w-0 flex-1 truncate">{{ group.title }}</span>
                <span class="shrink-0 tabular-nums opacity-60">{{ group.items.length }}</span>
              </button>

              <template v-if="viewMode === 'flat' || !collapsedGroups.includes(group.key)">
                <button
                  v-for="item in group.items"
                  :key="item.name"
                  type="button"
                  class="ws-api-item mb-1 flex w-full flex-col gap-1 rounded-xl border px-2.5 py-2 text-left transition-colors"
                  :class="selectedName === item.name
                    ? 'border-black/20 bg-black/[0.04] dark:border-white/20 dark:bg-white/[0.07]'
                    : 'border-transparent hover:bg-black/[0.03] dark:hover:bg-white/[0.05]'"
                  @click="requestOpen(item.name)"
                  @contextmenu.prevent.stop="openRequestMenu($event, item)"
                >
                  <span class="flex min-w-0 items-center gap-2">
                    <span
                      class="shrink-0 rounded-md px-1.5 py-0.5 text-[10px] font-bold tracking-[0.02em]"
                      :class="methodBadgeClass(item.method)"
                    >{{ item.method }}</span>
                    <span class="min-w-0 flex-1 truncate text-[13px] font-medium text-[#18181b] dark:text-[#ededed]">
                      {{ item.title }}
                    </span>
                  </span>
                  <span class="truncate pl-0.5 font-mono text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
                    {{ item.url || '未填写 URL' }}
                  </span>
                  <span
                    v-if="syncMarkOf(item) || projectTitleOf(requestProjectOf(item)) || item.source === 'SWAGGER'"
                    class="flex flex-wrap items-center gap-1"
                  >
                    <span
                      v-if="syncMarkOf(item)"
                      class="w-fit rounded-full px-1.5 py-0.5 text-[10px] font-semibold"
                      :class="syncMarkOf(item) === 'updated'
                        ? 'bg-[#d97706]/10 text-[#b45309] dark:bg-[#fbbf24]/15 dark:text-[#fcd34d]'
                        : 'bg-[#16a34a]/10 text-[#15803d] dark:bg-[#4ade80]/15 dark:text-[#4ade80]'"
                    >{{ syncMarkOf(item) === 'updated' ? '已更新' : '新增' }}</span>
                    <span
                      v-if="projectTitleOf(requestProjectOf(item))"
                      class="w-fit rounded-full bg-black/[0.05] px-1.5 py-0.5 text-[10px] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]"
                    >{{ projectTitleOf(requestProjectOf(item)) }}</span>
                    <span
                      v-if="item.source === 'SWAGGER'"
                      class="w-fit rounded-full bg-[#2563eb]/10 px-1.5 py-0.5 text-[10px] font-medium text-[#1d4ed8] dark:bg-[#60a5fa]/15 dark:text-[#93c5fd]"
                    >Swagger</span>
                  </span>
                </button>
              </template>
            </template>
          </template>

          <template v-else>
            <div
              v-if="!filteredHistory.length"
              class="flex flex-col items-center gap-1 rounded-xl border border-dashed border-black/[0.08] px-3 py-8 text-center dark:border-white/10"
            >
              <p class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">
                {{ history.length ? '没有匹配的历史记录' : '还没有发送历史' }}
              </p>
              <p class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                {{ history.length ? '换个关键词或筛选条件试试' : '发送一次请求后会自动记录在这里' }}
              </p>
            </div>

            <button
              v-for="item in filteredHistory"
              :key="item.name"
              type="button"
              class="ws-api-history-item mb-1 flex w-full flex-col gap-1 rounded-xl border border-transparent px-2.5 py-2 text-left transition-colors hover:bg-black/[0.03] dark:hover:bg-white/[0.05]"
              @click="openHistory(item)"
              @contextmenu.prevent.stop="openHistoryMenu($event, item)"
            >
              <span class="flex min-w-0 items-center gap-2">
                <span
                  class="shrink-0 rounded-md px-1.5 py-0.5 text-[10px] font-bold tracking-[0.02em]"
                  :class="methodBadgeClass(item.method)"
                >{{ item.method }}</span>
                <span class="min-w-0 flex-1 truncate text-[12px] font-medium text-[#18181b] dark:text-[#ededed]">
                  {{ item.title }}
                </span>
                <span
                  v-if="item.error || item.statusCode == null"
                  class="shrink-0 rounded-md bg-[#dc2626]/10 px-1.5 py-0.5 text-[10px] font-semibold text-[#dc2626]"
                >失败</span>
                <span
                  v-else
                  class="shrink-0 rounded-md px-1.5 py-0.5 text-[10px] font-semibold"
                  :class="item.statusCode >= 200 && item.statusCode < 300
                    ? 'bg-[#16a34a]/10 text-[#15803d] dark:text-[#4ade80]'
                    : 'bg-[#d97706]/10 text-[#b45309] dark:text-[#fbbf24]'"
                >{{ item.statusCode }}</span>
              </span>
              <span class="truncate pl-0.5 font-mono text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
                {{ item.url || '未填写 URL' }}
              </span>
              <span class="flex flex-wrap items-center gap-1 text-[10px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                <span v-if="projectTitleOf(historyProjectOf(item))">{{ projectTitleOf(historyProjectOf(item)) }}</span>
                <span v-if="item.environment">{{ item.environment }}</span>
                <span v-if="item.durationMs != null">{{ item.durationMs }}ms</span>
                <span class="ml-auto tabular-nums">{{ formatDateTime(item.createdAt) }}</span>
              </span>
              <span
                v-if="item.error"
                class="truncate text-[10px] text-[#dc2626] dark:text-[#f87171]"
                :title="item.error"
              >{{ item.error }}</span>
            </button>
          </template>
        </div>
      </aside>

      <div
        class="ws-api-vresizer hidden lg:flex"
        role="separator"
        aria-orientation="vertical"
        aria-label="拖动调整请求列表宽度，双击恢复默认"
        title="拖动调整请求列表宽度，双击恢复默认"
        @pointerdown.prevent="startSidebarDrag"
        @dblclick="resetSidebarWidth"
      >
        <span></span>
      </div>

      <section
        class="ws-api-main"
        :class="[
          customSplit ? 'ws-api-custom-split' : '',
          showResponsePanel ? '' : 'ws-api-response-hidden',
          responseCollapsed ? 'ws-api-response-collapsed' : ''
        ]"
        :style="splitStyle"
      >
        <div class="ws-api-mobilebar flex shrink-0 items-center gap-2 lg:hidden">
          <Button
            variant="secondary"
            size="sm"
            class="h-9 min-h-9 shrink-0 gap-1 px-2.5 text-[12px]"
            title="打开请求列表"
            @click="openMobileSidebar"
          >
            <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M3 4.5h10M3 8h10M3 11.5h6" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
            </svg>
            请求列表
            <span class="text-[10px] tabular-nums opacity-60">{{ requests.length }}</span>
          </Button>
          <div class="flex min-w-0 flex-1 items-center gap-0.5 rounded-lg bg-black/[0.04] p-0.5 dark:bg-white/[0.06]">
            <button
              type="button"
              class="flex h-8 flex-1 items-center justify-center rounded-md text-[12px] font-medium transition-colors"
              :class="!showResponsePanel || mobilePane === 'request'
                ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
              @click="mobilePane = 'request'"
            >编辑请求</button>
            <button
              v-if="showResponsePanel"
              type="button"
              class="flex h-8 flex-1 items-center justify-center gap-1 rounded-md text-[12px] font-medium transition-colors"
              :class="mobilePane === 'response'
                ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
              @click="mobilePane = 'response'"
            >
              查看响应
              <span
                v-if="sending"
                class="h-3 w-3 animate-spin rounded-full border-2 border-current/30 border-t-current"
              ></span>
            </button>
          </div>
        </div>
        <div
          class="ws-api-request-panel relative flex min-h-0 flex-col overflow-hidden rounded-xl border border-black/[0.08] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-white/[0.08] dark:bg-[#111111]"
          :class="[
            loadingDetail ? 'opacity-60' : '',
            mobilePane === 'request' ? '' : 'ws-api-pane-hidden',
            focusPane === 'response' ? 'ws-api-focus-hidden' : '',
            focusPane === 'request' ? 'ws-api-request-expanded' : ''
          ]"
        >
          <div class="flex flex-wrap items-center gap-2 border-b border-black/[0.06] px-4 py-2 dark:border-white/[0.08] lg:py-2.5">
            <input
              v-model="title"
              type="text"
              maxlength="200"
              autocomplete="off"
              class="-mx-2 min-w-[110px] flex-1 rounded-lg border-0 bg-transparent px-2 py-1.5 text-[14px] font-semibold text-[#18181b] outline-none transition-colors placeholder:font-normal placeholder:text-black/25 hover:bg-black/[0.025] focus:bg-black/[0.035] dark:text-[#ededed] dark:placeholder:text-white/25 dark:hover:bg-white/[0.04] dark:focus:bg-white/[0.06] lg:text-[15px]"
              placeholder="请求名称（可选）"
              title="留空保存时按方法和路径自动生成"
              aria-label="请求名称"
              @keydown.enter.prevent="save()"
            />
            <Select
              :model-value="project"
              class="w-[126px] lg:w-[160px]"
              aria-label="关联项目"
              :title="projectTitleOf(project) || '未关联项目'"
              @update:model-value="onProjectChange(String($event))"
            >
              <option value="">未关联项目</option>
              <option v-for="item in projects" :key="item.name" :value="item.name">{{ item.title }}</option>
            </Select>
            <Input
              v-if="project"
              v-model="groupName"
              class="w-[90px] px-2 text-[12px] lg:w-[108px]"
              maxlength="32"
              placeholder="分组"
              aria-label="请求分组"
              title="同项目下的请求可按分组折叠展示"
              autocomplete="off"
              @change="scheduleAutoSave"
            />
            <Select
              v-if="project"
              :model-value="environment"
              class="w-[112px] lg:w-[132px]"
              aria-label="请求环境"
              :title="selectedEnvironment?.url || ''"
              @update:model-value="onEnvironmentChange(String($event))"
            >
              <option value="">{{ projectEnvironments.length ? '不指定环境' : '未配置环境 URL' }}</option>
              <option v-for="item in projectEnvironments" :key="item.name" :value="item.name">
                {{ item.name }}{{ item.url ? '' : '（未配置）' }}
              </option>
            </Select>
            <span
              class="ws-api-save-state inline-flex shrink-0 items-center gap-1.5 text-[11px]"
              :class="dirty ? 'text-[#b45309] dark:text-[#fcd34d]' : 'text-[#a1a1aa] dark:text-[#a1a1a1]'"
            >
              <span
                class="h-1.5 w-1.5 rounded-full"
                :class="dirty
                  ? 'bg-[#d97706] dark:bg-[#fcd34d]'
                  : selectedName ? 'bg-[#16a34a] dark:bg-[#4ade80]' : 'bg-black/20 dark:bg-white/25'"
              ></span>
              {{ saveStatus }}
            </span>
            <Button
              variant="secondary"
              size="sm"
              class="h-9 min-h-9 shrink-0"
              :disabled="saving || loadingDetail || (!dirty && Boolean(selectedName))"
              title="保存请求 (Ctrl+S)"
              @click="save()"
            >{{ saving ? '保存中…' : '保存' }}</Button>
            <Button
              variant="secondary"
              size="sm"
              class="h-9 min-h-9 shrink-0 gap-1 px-2.5"
              title="打开 AI 助手"
              aria-label="打开 AI 助手"
              @click="openAiAssistant()"
            >
              <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M8 1.8l1.2 3.2 3.2 1.2-3.2 1.2L8 10.6 6.8 7.4 3.6 6.2l3.2-1.2z" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round" />
                <path d="M12.4 10.2l.5 1.3 1.3.5-1.3.5-.5 1.3-.5-1.3-1.3-.5 1.3-.5z" stroke="currentColor" stroke-width="1.1" stroke-linejoin="round" />
              </svg>
              AI
            </Button>
            <Button
              variant="ghost"
              size="icon"
              class="ws-api-focus-toggle hidden h-9 w-9 min-h-9 shrink-0 lg:inline-flex"
              :title="focusPane === 'request' ? '还原双栏' : '放大请求区'"
              :aria-label="focusPane === 'request' ? '还原双栏' : '放大请求区'"
              @click="toggleFocus('request')"
            >
              <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M6 3H3v3M10 3h3v3M6 13H3v-3M10 13h3v-3" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </Button>
          </div>

          <div class="flex flex-wrap items-center gap-2 px-4 py-2.5 lg:py-3">
            <Select
              v-model="method"
              class="ws-api-method h-9 w-[108px] shrink-0 pl-3 pr-8 text-[13px] font-bold"
              :class="methodTextClass(method)"
              aria-label="请求方法"
            >
              <option v-for="item in API_METHODS" :key="item" :value="item">{{ item }}</option>
            </Select>
            <Input
              v-model="url"
              class="min-w-[200px] flex-1 font-mono"
              placeholder="https://api.example.com/v1/users 或 /api/v1/users"
              aria-label="请求 URL"
              autocomplete="off"
              spellcheck="false"
              @keydown.enter.prevent="send"
            />
            <Button
              variant="primary"
              class="ws-api-send h-9 min-h-9 shrink-0 px-4"
              :disabled="sending"
              title="发送请求 (Ctrl+Enter)"
              @click="send"
            >
              <span
                v-if="sending"
                class="h-3.5 w-3.5 animate-spin rounded-full border-2 border-current/30 border-t-current"
              ></span>
              <svg v-else class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                <path d="M4 2.8l8.5 5.2L4 13.2V2.8z" fill="currentColor" />
              </svg>
              {{ sending ? '发送中…' : '发送' }}
            </Button>
          </div>

          <div
            v-if="effectiveUrl.text || effectiveUrl.warning || environmentVariables.length"
            class="ws-api-effective-url -mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 px-4 pb-2.5 text-[11px]"
          >
            <span
              v-if="effectiveUrl.text"
              class="flex min-w-[160px] flex-1 items-baseline gap-1.5"
            >
              <span class="shrink-0 text-[#a1a1aa] dark:text-[#a1a1a1]">实际请求</span>
              <span
                class="min-w-0 truncate font-mono text-[#52525b] dark:text-[#a1a1a1]"
                :title="effectiveUrl.text"
              >{{ effectiveUrl.text }}</span>
            </span>
            <span
              v-if="effectiveUrl.warning"
              class="text-[#b45309] dark:text-[#fcd34d]"
              :class="effectiveUrl.text ? 'shrink-0' : ''"
            >
              {{ effectiveUrl.warning }}
            </span>
            <span
              v-if="environmentVariables.length"
              class="flex min-w-0 flex-wrap items-center gap-1"
            >
              <span class="shrink-0 text-[#a1a1aa] dark:text-[#a1a1a1]">环境变量</span>
              <span
                v-for="item in environmentVariables"
                :key="item.key"
                class="max-w-[180px] truncate rounded-md bg-black/[0.04] px-1.5 py-0.5 font-mono text-[10px] text-[#52525b] dark:bg-white/[0.07] dark:text-[#a1a1a1]"
                :title="`${varHint(item.key)} = ${item.value}`"
              >{{ varHint(item.key) }}</span>
            </span>
          </div>

          <div class="flex min-w-0 items-center gap-1 border-b border-black/[0.06] px-3 dark:border-white/[0.08]">
            <button
              v-for="tab in tabs"
              :key="tab.key"
              type="button"
              class="ws-api-tab relative flex h-10 shrink-0 items-center gap-1.5 px-2.5 text-[12px] font-medium transition-colors"
              :class="activeTab === tab.key
                ? 'text-[#18181b] dark:text-[#ededed]'
                : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
              @click="activeTab = tab.key"
            >
              {{ tab.label }}
              <span
                v-if="tab.badge"
                class="rounded-full bg-black/[0.06] px-1.5 py-0.5 text-[10px] tabular-nums text-[#52525b] dark:bg-white/[0.10] dark:text-[#a1a1a1]"
              >{{ tab.badge }}</span>
              <span
                v-if="activeTab === tab.key"
                class="absolute inset-x-1.5 -bottom-px h-0.5 rounded-full bg-[#18181b] dark:bg-[#ededed]"
              ></span>
            </button>
          </div>

          <div class="ws-api-tab-panel flex min-h-0 flex-col px-4 py-3">
            <div v-show="activeTab === 'params'" class="ws-api-tab-pane">
              <PathParamsEditor
                v-if="pathParams.length"
                v-model="pathParams"
                class="mb-3"
                :parameters="pathDocParams"
                :invalid-keys="requiredMissing.path"
              />
              <KeyValueEditor
                v-model="queryParams"
                kind="params"
                :parameters="paramDocParams"
                :invalid-keys="requiredMissing.query"
              />
              <p class="mt-1.5 text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                路径参数会替换 URL 中的 {name} 占位符；勾选的查询参数会拼接到 URL 查询串；键和值都支持 {{ varHint('baseUrl') }} 与环境变量（如 {{ varHint('token') }}）。
              </p>
            </div>

            <div v-show="activeTab === 'headers'" class="ws-api-tab-pane">
              <KeyValueEditor
                v-model="headers"
                kind="headers"
                :parameters="headerDocParams"
                :invalid-keys="requiredMissing.headers"
              />
              <p class="mt-1.5 text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                例如 Authorization、X-Request-ID；值支持 {{ varHint('变量') }}，JSON / 文本请求体会自动补 Content-Type。
              </p>
            </div>

            <div v-show="activeTab === 'body'" class="ws-api-tab-pane ws-api-body-pane">
              <div class="flex shrink-0 flex-wrap items-center gap-2">
                <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">Body 类型</span>
                <div class="flex items-center gap-0.5 rounded-lg bg-black/[0.04] p-0.5 dark:bg-white/[0.06]">
                  <button
                    v-for="item in API_BODY_TYPES"
                    :key="item.value"
                    type="button"
                    class="h-7 rounded-md px-2.5 text-[11px] font-medium transition-colors"
                    :class="bodyType === item.value
                      ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                      : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
                    @click="onBodyTypeChange(item.value)"
                  >{{ item.label }}</button>
                </div>
                <div
                  v-if="bodyType === 'json'"
                  class="flex items-center gap-0.5 rounded-lg bg-black/[0.04] p-0.5 dark:bg-white/[0.06]"
                  role="group"
                  aria-label="请求体编辑方式"
                >
                  <button
                    type="button"
                    class="h-7 rounded-md px-2.5 text-[11px] font-medium transition-colors"
                    :class="bodyView === 'raw'
                      ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                      : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
                    :aria-pressed="bodyView === 'raw'"
                    @click="setBodyView('raw')"
                  >源码</button>
                  <button
                    type="button"
                    class="h-7 rounded-md px-2.5 text-[11px] font-medium transition-colors"
                    :class="bodyView === 'table'
                      ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                      : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
                    :aria-pressed="bodyView === 'table'"
                    @click="setBodyView('table')"
                  >表格</button>
                </div>
                <div class="ml-auto flex items-center gap-1">
                  <Button
                    v-if="bodyType === 'json'"
                    variant="secondary"
                    size="sm"
                    class="h-7 min-h-0 px-2 text-[11px]"
                    title="在侧边 JSON 工具中处理请求体"
                    @click="openJsonDock('request')"
                  >JSON 工具</Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    class="hidden h-7 min-h-0 px-2 text-[11px] lg:inline-flex"
                    :title="focusPane === 'request' ? '还原双栏' : '放大请求体编辑区'"
                    :aria-label="focusPane === 'request' ? '还原双栏' : '放大请求体编辑区'"
                    @click="toggleFocus('request')"
                  >{{ focusPane === 'request' ? '还原' : '放大' }}</Button>
                  <Button
                    variant="ghost"
                    size="sm"
                    class="ws-api-ai-body h-7 min-h-0 px-2 text-[11px]"
                    title="让 AI 写或修改请求体"
                    @click="openAiAssistant(body.trim()
                      ? '请基于当前请求体做优化，并给出完整内容。'
                      : '请根据当前请求写一个合理的请求体，并给出完整内容。')"
                  >
                    <svg class="h-3 w-3" viewBox="0 0 16 16" fill="none" aria-hidden="true">
                      <path d="M8 1.8l1.2 3.2 3.2 1.2-3.2 1.2L8 10.6 6.8 7.4 3.6 6.2l3.2-1.2z" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round" />
                    </svg>
                    AI 写请求体
                  </Button>
                  <Button
                    v-if="bodyType === 'json' && bodyView === 'raw'"
                    variant="ghost"
                    size="sm"
                    class="h-7 min-h-0 px-2 text-[11px]"
                    :disabled="!body.trim()"
                    @click="formatRequestBody"
                  >格式化 JSON</Button>
                </div>
              </div>
              <p
                v-if="validationAttempted && bodyValidation.message"
                class="mt-2 shrink-0 rounded-lg border border-[#dc2626]/20 bg-[#dc2626]/[0.06] px-3 py-1.5 text-[11px] leading-snug text-[#b91c1c] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.08] dark:text-[#fca5a5]"
                role="alert"
              >{{ bodyValidation.message }}</p>
              <p
                v-else-if="bodyType === 'json' && bodyView === 'raw' && requiredBodyHint"
                class="mt-2 shrink-0 text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]"
              >文档必填字段：{{ requiredBodyHint }}</p>
              <p
                v-if="bodyType === 'none'"
                class="mt-2 rounded-lg bg-black/[0.03] px-3 py-2 text-[12px] text-[#52525b] dark:bg-white/[0.04] dark:text-[#a1a1a1]"
              >当前请求不携带 Body；切到 JSON、文本或 FormData 可编辑内容。</p>
              <template v-else-if="bodyType === 'json' && bodyView === 'table'">
                <JsonBodyTable
                  :key="editorEpoch"
                  ref="bodyTableRef"
                  v-model="body"
                  :fields="bodyDocFields"
                  :missing-paths="missingBodyPaths"
                  @view-raw="setBodyView('raw')"
                />
                <div class="mt-1.5 flex shrink-0 flex-wrap items-center gap-x-3 gap-y-1 text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                  <span>留空的行不会写入请求体；字段值会按文档类型转换成 JSON，切回「源码」可查看或继续编辑。</span>
                  <button
                    type="button"
                    class="ml-auto shrink-0 rounded-md px-1.5 py-0.5 font-medium text-[#52525b] transition-colors hover:bg-black/[0.05] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                    @click="bodyTableRef?.clearValues()"
                  >清空值</button>
                </div>
              </template>
              <template v-else-if="bodyType === 'form-data'">
                <FormDataEditor
                  :key="editorEpoch"
                  v-model="formFields"
                  class="mt-2"
                  :fields="bodyDocFields"
                  :invalid-keys="invalidFormKeys"
                  @files-change="onFormFilesChange"
                />
                <p class="mt-1.5 shrink-0 text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                  文件字段随请求以 multipart/form-data 上传；勾选的字段才会发送，文本值支持 {{ varHint('变量') }}，文件需在发送前选择。
                </p>
              </template>
              <template v-else-if="bodyType === 'json'">
                <JsonCodeEditor
                  v-model="body"
                  class="mt-2 min-h-0 flex-1"
                  height-class="min-h-[180px] flex-1"
                  :placeholder="bodyPlaceholder"
                  aria-label="请求体"
                />
              </template>
              <textarea
                v-else
                v-model="body"
                class="ws-api-body mt-2 min-h-[140px] w-full flex-1 resize-none rounded-xl border border-black/[0.08] bg-white/80 px-3 py-2.5 font-mono text-[12px] leading-relaxed text-[#18181b] outline-none transition-[border-color,box-shadow] placeholder:text-black/25 focus:border-black/20 focus:ring-[3px] focus:ring-black/15 dark:border-white/10 dark:bg-white/[0.04] dark:text-[#ededed] dark:placeholder:text-white/25"
                :rows="5"
                spellcheck="false"
                :placeholder="bodyPlaceholder"
                aria-label="请求体"
              ></textarea>
            </div>

            <div v-show="activeTab === 'auth'" class="ws-api-tab-pane">
              <div class="flex flex-wrap items-center gap-2">
                <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">认证方式</span>
                <div class="flex flex-wrap items-center gap-0.5 rounded-lg bg-black/[0.04] p-0.5 dark:bg-white/[0.06]">
                  <button
                    v-for="item in API_AUTH_TYPES"
                    :key="item.value"
                    type="button"
                    class="h-7 rounded-md px-2.5 text-[11px] font-medium transition-colors"
                    :class="auth.type === item.value
                      ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                      : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
                    @click="auth = { ...auth, type: item.value }"
                  >{{ item.label }}</button>
                </div>
              </div>

              <div v-if="auth.type === 'environment'" class="mt-2 grid gap-1.5">
                <p
                  v-if="!project"
                  class="rounded-lg bg-black/[0.03] px-3 py-2 text-[12px] text-[#52525b] dark:bg-white/[0.04] dark:text-[#a1a1a1]"
                >当前请求未关联项目；关联项目并选择环境后会自动使用该环境的默认鉴权，未配置时按无认证发送。</p>
                <p
                  v-else-if="!selectedEnvironment"
                  class="rounded-lg bg-black/[0.03] px-3 py-2 text-[12px] text-[#52525b] dark:bg-white/[0.04] dark:text-[#a1a1a1]"
                >未选择环境；选择环境后会使用该环境配置的默认鉴权。</p>
                <p
                  v-else-if="!selectedEnvironment.auth || selectedEnvironment.auth.type === 'none'"
                  class="rounded-lg bg-black/[0.03] px-3 py-2 text-[12px] text-[#52525b] dark:bg-white/[0.04] dark:text-[#a1a1a1]"
                >环境「{{ selectedEnvironment.name }}」未配置默认鉴权，发送时不附加认证信息。</p>
                <template v-else>
                  <div
                    class="flex flex-wrap items-center gap-x-2 gap-y-1.5 rounded-lg bg-black/[0.03] px-3 py-2 text-[12px] text-[#18181b] dark:bg-white/[0.04] dark:text-[#ededed]"
                  >
                    <span class="font-medium">
                      {{ selectedEnvironment.name }} · {{ authOptionLabel(selectedEnvironment.auth.type) }}
                    </span>
                    <span
                      v-if="selectedEnvironment.auth.autoLogin?.enabled"
                      class="rounded-md bg-[#2563eb]/10 px-1.5 py-0.5 text-[10px] font-medium text-[#1d4ed8] dark:bg-[#60a5fa]/15 dark:text-[#93c5fd]"
                    >自动获取 Token</span>
                    <button
                      v-if="selectedEnvironment.auth.autoLogin?.enabled"
                      type="button"
                      class="ml-auto rounded-md px-2 py-1 text-[11px] font-medium text-[#52525b] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
                      @click="clearSelectedEnvironmentToken"
                    >清除缓存 Token</button>
                  </div>
                  <p class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                    <template v-if="selectedEnvironment.auth.autoLogin?.enabled">
                      发送前自动检查 Token，过期时先刷新、失败后重新登录，遇到 401 会自动重试一次；登录凭证来自环境「{{ selectedEnvironment.name }}」的变量。
                    </template>
                    <template v-else>
                      使用环境「{{ selectedEnvironment.name }}」配置的默认鉴权；值支持变量引用 {{ varHint('token') }} 等。
                    </template>
                    修改请到项目设置中的环境「鉴权」。
                  </p>
                </template>
              </div>

              <p
                v-if="auth.type === 'none'"
                class="mt-2 rounded-lg bg-black/[0.03] px-3 py-2 text-[12px] text-[#52525b] dark:bg-white/[0.04] dark:text-[#a1a1a1]"
              >不自动附加认证信息；需要认证时也可以直接在请求头或参数里填写。</p>

              <div v-else-if="auth.type === 'bearer'" class="mt-2 grid gap-1.5">
                <label class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]" for="ws-api-auth-token">Bearer Token</label>
                <Input
                  id="ws-api-auth-token"
                  v-model="auth.token"
                  class="text-[12px]"
                  placeholder="Token 或 {{token}}"
                  autocomplete="off"
                  spellcheck="false"
                />
                <p class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                  发送时自动写入 Authorization: Bearer &lt;token&gt;，并覆盖同名请求头。
                </p>
              </div>

              <div v-else-if="auth.type === 'basic'" class="mt-2 grid gap-1.5">
                <div class="grid grid-cols-2 gap-2">
                  <div class="grid gap-1">
                    <label class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]" for="ws-api-auth-user">用户名</label>
                    <Input
                      id="ws-api-auth-user"
                      v-model="auth.username"
                      class="text-[12px]"
                      placeholder="用户名或 {{username}}"
                      autocomplete="off"
                      spellcheck="false"
                    />
                  </div>
                  <div class="grid gap-1">
                    <label class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]" for="ws-api-auth-pass">密码</label>
                    <Input
                      id="ws-api-auth-pass"
                      v-model="auth.password"
                      type="password"
                      class="text-[12px]"
                      placeholder="密码或 {{password}}"
                      autocomplete="new-password"
                    />
                  </div>
                </div>
                <p class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                  发送时按 Base64(用户名:密码) 生成 Authorization: Basic。
                </p>
              </div>

              <div v-else-if="auth.type === 'apiKey'" class="mt-2 grid gap-1.5">
                <div class="flex flex-wrap items-center gap-2">
                  <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">添加到</span>
                  <div class="flex items-center gap-0.5 rounded-lg bg-black/[0.04] p-0.5 dark:bg-white/[0.06]">
                    <button
                      type="button"
                      class="h-6 rounded-md px-2 text-[11px] font-medium transition-colors"
                      :class="auth.location === 'header'
                        ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                        : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
                      @click="auth.location = 'header'"
                    >Header</button>
                    <button
                      type="button"
                      class="h-6 rounded-md px-2 text-[11px] font-medium transition-colors"
                      :class="auth.location === 'query'
                        ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
                        : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
                      @click="auth.location = 'query'"
                    >Query</button>
                  </div>
                </div>
                <div class="grid grid-cols-[minmax(0,0.85fr)_minmax(0,1.15fr)] gap-2">
                  <div class="grid gap-1">
                    <label class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]" for="ws-api-auth-key">Key 名称</label>
                    <Input
                      id="ws-api-auth-key"
                      v-model="auth.key"
                      class="text-[12px]"
                      placeholder="X-API-Key"
                      autocomplete="off"
                      spellcheck="false"
                    />
                  </div>
                  <div class="grid gap-1">
                    <label class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]" for="ws-api-auth-value">Key 值</label>
                    <Input
                      id="ws-api-auth-value"
                      v-model="auth.value"
                      class="text-[12px]"
                      placeholder="值或 {{apiKey}}"
                      autocomplete="off"
                      spellcheck="false"
                    />
                  </div>
                </div>
                <p class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                  发送时把 Key 写入{{ auth.location === 'query' ? ' URL 查询参数' : '请求头' }}；Key 名称和值都支持 {{ varHint('变量') }}。
                </p>
              </div>
            </div>

            <div v-show="activeTab === 'docs'" class="ws-api-tab-pane">
              <ApiDocsPane :docs="docs" />
            </div>
          </div>
        </div>

        <div
          v-if="focusPane === 'split' && showResponsePanel && !responseCollapsed"
          class="ws-api-resizer hidden lg:flex"
          role="separator"
          aria-orientation="horizontal"
          aria-label="拖动调整请求与响应高度，双击恢复自动"
          title="拖动调整请求与响应高度，双击恢复自动"
          @pointerdown.prevent="startSplitDrag"
          @dblclick="resetSplitHeight"
        >
          <span></span>
        </div>

        <ApiResponsePanel
          v-if="showResponsePanel"
          ref="responsePanel"
          :focus-expanded="focusPane === 'response'"
          :collapsed="responseCollapsed"
          :class="[
            mobilePane === 'response' ? '' : 'ws-api-pane-hidden',
            focusPane === 'request' ? 'ws-api-focus-hidden' : ''
          ]"
          :loading="sending"
          :error="responseError"
          :response="response"
          :docs="docs"
          @toggle-focus="toggleFocus('response')"
          @toggle-collapse="toggleResponseCollapse"
          @open-json="openJsonDock('response')"
          @ai-explain="openAiAssistant('请结合当前响应解释状态码、关键字段和可能的业务问题。')"
        />

        <ApiJsonDock
          v-if="jsonDock.open"
          :source="jsonDock.source"
          :method="jsonDock.method"
          :url="jsonDock.url"
          :text="jsonDock.text"
          @close="closeJsonDock"
          @apply="applyJsonDock"
          @open-toolbox="openJsonDockInToolbox"
        />
      </section>
    </div>

    <AiAssistantPanel
      ref="aiAssistantRef"
      :open="aiOpen"
      :context="aiContext"
      :session-key="editorEpoch"
      @update:open="aiOpen = $event"
      @apply="applyAiSuggestion"
      @unauthorized="onAiUnauthorized"
    />

    <SwaggerImportDialog
      v-if="swaggerOpen"
      :projects="projects"
      :default-project="swaggerDefaultProject"
      @imported="onSwaggerImported"
      @close="swaggerOpen = false"
    />

    <CurlImportDialog
      v-if="curlOpen"
      @parsed="applyCurl"
      @close="curlOpen = false"
    />

    <ConfirmDialog
      v-if="pendingAction"
      title="放弃未保存的修改？"
      message="当前请求有未保存的修改，继续操作会丢失这些修改。"
      confirm-text="放弃修改"
      @confirm="confirmDiscard"
      @close="pendingAction = null"
    />

    <ConfirmDialog
      v-if="pendingDelete"
      title="删除请求"
      :message="`确定删除「${pendingDelete.title}」？删除后不可恢复。`"
      confirm-text="删除"
      @confirm="removeConfirmed"
      @close="pendingDelete = null"
    />

    <ConfirmDialog
      v-if="pendingHistoryDelete"
      title="删除历史记录"
      :message="`确定删除「${pendingHistoryDelete.title}」的这条发送记录？不会影响已保存的请求。`"
      confirm-text="删除"
      @confirm="removeHistoryConfirmed"
      @close="pendingHistoryDelete = null"
    />

    <ConfirmDialog
      v-if="clearHistoryOpen"
      title="清空发送历史"
      :message="`确定清空全部 ${history.length} 条发送历史？不会影响已保存的请求。`"
      confirm-text="清空"
      @confirm="clearHistoryConfirmed"
      @close="clearHistoryOpen = false"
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
