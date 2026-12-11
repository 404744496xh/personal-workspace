import type {
  AiEditResult,
  AiImportResponse,
  BackupCounts,
  Note,
  NotePayload,
  NoteSummary,
  NoteTemplate,
  NoteTemplateResponse,
  GitCommit,
  GitHistory,
  Project,
  ProjectPayload,
  QuickCmd,
  QuickCmdPayload,
  ProjectAgents,
  ReportPayload,
  ReportResult,
  SearchResponse,
  Skill,
  SkillImportResult,
  SkillPayload,
  SkillSummary,
  Todo,
  TodoListResponse,
  TodoPayload,
  AiTestResult,
  ReportDefaults,
  WorkspaceProfile,
  WorkspaceSettings
} from './types'

const API_BASE = '/apis/api.workspace.halo.run/v1alpha1'

export class ApiError extends Error {
  status: number
  code: string

  constructor(status: number, code: string, message: string) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.code = code
  }
}

const RETRYABLE_STATUSES = new Set([502, 503, 504, 520, 521, 522, 523, 524])
const GET_ATTEMPTS = 3
const GET_TIMEOUT_MS = 20_000

function delay(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms))
}

async function fetchWithRetry(url: string, init: RequestInit): Promise<Response> {
  const method = (init.method ?? 'GET').toUpperCase()
  const retryable = method === 'GET'
  const attempts = retryable ? GET_ATTEMPTS : 1
  let lastError: unknown = null
  for (let attempt = 0; attempt < attempts; attempt += 1) {
    const controller = retryable && !init.signal ? new AbortController() : null
    const timer = controller
      ? window.setTimeout(() => controller.abort(), GET_TIMEOUT_MS)
      : undefined
    try {
      const response = await fetch(url, {
        ...init,
        signal: init.signal ?? controller?.signal
      })
      if (timer !== undefined) window.clearTimeout(timer)
      if (!retryable || !RETRYABLE_STATUSES.has(response.status) || attempt === attempts - 1) {
        return response
      }
      await response.body?.cancel()
    } catch (error) {
      if (timer !== undefined) window.clearTimeout(timer)
      lastError = error
      if (!retryable || attempt === attempts - 1) break
      if (error instanceof DOMException && error.name === 'AbortError') break
    }
    await delay(500 * (attempt + 1))
  }
  if (lastError instanceof DOMException && lastError.name === 'AbortError') {
    throw new ApiError(0, 'TIMEOUT', '请求超时，请稍后重试')
  }
  throw new ApiError(0, 'NETWORK', '网络连接失败，请检查网络后重试')
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  if (init.body != null && !(init.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetchWithRetry(`${API_BASE}${path}`, {
    ...init,
    credentials: 'same-origin',
    headers
  })
  if (response.status === 401) {
    throw new ApiError(401, 'UNAUTHORIZED', '请先登录')
  }
  if (!response.ok) {
    let message = `请求失败（HTTP ${response.status}），请稍后重试`
    let code = `HTTP_${response.status}`
    try {
      const body = await response.json()
      if (body?.error?.message) {
        message = body.error.message
      }
      if (body?.error?.code) {
        code = body.error.code
      }
    } catch {
      // Keep the status hint when the response is not JSON.
    }
    throw new ApiError(response.status, code, message)
  }
  if (response.status === 204) {
    return undefined as T
  }
  if (!(response.headers.get('content-type') ?? '').includes('json')) {
    if (response.redirected && new URL(response.url).pathname.startsWith('/login')) {
      throw new ApiError(401, 'UNAUTHORIZED', '请先登录')
    }
    throw new ApiError(502, 'BAD_RESPONSE', '服务暂时不可用，请稍后重试')
  }
  return response.json() as Promise<T>
}

export function listTodos(params: {
  q?: string
  status?: string
  priority?: string
  page?: number
  size?: number
}): Promise<TodoListResponse> {
  const search = new URLSearchParams()
  if (params.q) search.set('q', params.q)
  if (params.status && params.status !== 'ALL') search.set('status', params.status)
  if (params.priority) search.set('priority', params.priority)
  if (params.page) search.set('page', String(params.page))
  if (params.size) search.set('size', String(params.size))
  const query = search.toString()
  return request(`/todos${query ? `?${query}` : ''}`)
}

export function createTodo(payload: TodoPayload): Promise<Todo> {
  return request('/todos', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function updateTodo(name: string, payload: TodoPayload): Promise<Todo> {
  return request(`/todos/${encodeURIComponent(name)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}

export function deleteTodo(name: string): Promise<void> {
  return request(`/todos/${encodeURIComponent(name)}?confirm=true`, {
    method: 'DELETE'
  })
}

export function listProjects(): Promise<Project[]> {
  return request('/projects')
}

export function createProject(payload: ProjectPayload): Promise<Project> {
  return request('/projects', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function updateProject(name: string, payload: ProjectPayload): Promise<Project> {
  return request(`/projects/${encodeURIComponent(name)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}

export function renameModule(name: string, from: string, to: string): Promise<Project> {
  return request(`/projects/${encodeURIComponent(name)}/modules/rename`, {
    method: 'PUT',
    body: JSON.stringify({ from, to })
  })
}

export function deleteProject(name: string): Promise<void> {
  return request(`/projects/${encodeURIComponent(name)}?confirm=true`, {
    method: 'DELETE'
  })
}

export function listCommands(): Promise<QuickCmd[]> {
  return request('/commands')
}

export function createCommand(payload: QuickCmdPayload): Promise<QuickCmd> {
  return request('/commands', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function updateCommand(name: string, payload: QuickCmdPayload): Promise<QuickCmd> {
  return request(`/commands/${encodeURIComponent(name)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}

export function deleteCommand(name: string): Promise<void> {
  return request(`/commands/${encodeURIComponent(name)}?confirm=true`, {
    method: 'DELETE'
  })
}

export function listNotes(keyword?: string): Promise<NoteSummary[]> {
  const term = keyword?.trim()
  return request(term ? `/notes?keyword=${encodeURIComponent(term)}` : '/notes')
}

export function getNote(name: string): Promise<Note> {
  return request(`/notes/${encodeURIComponent(name)}`)
}

export function createNote(payload: NotePayload): Promise<Note> {
  return request('/notes', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function generateReport(payload: ReportPayload): Promise<ReportResult> {
  return pageRequest('/workspace/api/report-v6', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function aiEditNote(payload: {
  title?: string
  content: string
  instruction: string
}): Promise<AiEditResult> {
  return request('/notes/ai-edit', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function updateNote(name: string, payload: NotePayload): Promise<Note> {
  return request(`/notes/${encodeURIComponent(name)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}

export function importNoteFromPost(postName: string, payload: NotePayload): Promise<Note> {
  return request(`/notes?linkPost=${encodeURIComponent(postName)}`, {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function linkNotePost(
  name: string,
  payload: NotePayload,
  postName: string
): Promise<Note> {
  return request(
    `/notes/${encodeURIComponent(name)}?linkPost=${encodeURIComponent(postName)}`,
    {
      method: 'PUT',
      body: JSON.stringify(payload)
    }
  )
}

export function deleteNote(name: string): Promise<void> {
  return request(`/notes/${encodeURIComponent(name)}?confirm=true`, {
    method: 'DELETE'
  })
}

export function listSkills(params: { keyword?: string; project?: string } = {}): Promise<SkillSummary[]> {
  const search = new URLSearchParams()
  if (params.keyword?.trim()) search.set('keyword', params.keyword.trim())
  if (params.project) search.set('project', params.project)
  const query = search.toString()
  return request(query ? `/skills?${query}` : '/skills')
}

export function getSkill(name: string): Promise<Skill> {
  return request(`/skills/${encodeURIComponent(name)}`)
}

export function createSkill(payload: SkillPayload): Promise<Skill> {
  return request('/skills', { method: 'POST', body: JSON.stringify(payload) })
}

export function updateSkill(name: string, payload: SkillPayload): Promise<Skill> {
  return request(`/skills/${encodeURIComponent(name)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}

export function updateSkillProjects(name: string, projects: string[]): Promise<Skill> {
  return request(`/skills/${encodeURIComponent(name)}/projects`, {
    method: 'PUT',
    body: JSON.stringify({ projects })
  })
}

export function deleteSkill(name: string): Promise<void> {
  return request(`/skills/${encodeURIComponent(name)}?confirm=true`, { method: 'DELETE' })
}

export function importSkillZip(file: File, overwrite = false): Promise<SkillImportResult> {
  const form = new FormData()
  form.append('file', file)
  const query = overwrite ? '?overwrite=true' : ''
  return request(`/skills${query}`, { method: 'POST', body: form })
}

export function skillZipUrl(name: string): string {
  return `${API_BASE}/skills/${encodeURIComponent(name)}/download`
}

export function skillFileUrl(name: string, path: string): string {
  return `${API_BASE}/skills/${encodeURIComponent(name)}/file?path=${encodeURIComponent(path)}`
}

export function getProjectAgents(name: string): Promise<ProjectAgents> {
  return request(`/projects/${encodeURIComponent(name)}/agents`)
}

export function saveProjectAgents(name: string, content: string): Promise<ProjectAgents> {
  return request(`/projects/${encodeURIComponent(name)}/agents`, {
    method: 'PUT',
    body: JSON.stringify({ content })
  })
}

export function getProjectGit(name: string): Promise<GitHistory> {
  return request(`/projects/${encodeURIComponent(name)}/git`)
}

export function saveProjectGit(name: string, commits: GitCommit[]): Promise<GitHistory> {
  return request(`/projects/${encodeURIComponent(name)}/git`, {
    method: 'PUT',
    body: JSON.stringify({ commits })
  })
}

export function deleteProjectGit(name: string): Promise<void> {
  return request(`/projects/${encodeURIComponent(name)}/git?confirm=true`, {
    method: 'DELETE'
  })
}

export function getWorkspaceSettings(): Promise<WorkspaceSettings> {
  return pageRequest('/workspace/api/settings')
}

export function saveWorkspaceSettings(
  payload: WorkspaceSettings
): Promise<WorkspaceSettings> {
  return pageRequest('/workspace/api/settings', {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}

export function getWorkspaceProfile(): Promise<WorkspaceProfile> {
  return pageRequest('/workspace/api/profile')
}

// Halo 用户资料写回走 console 接口：Halo 会自己处理密码字段、头像附件和权限
interface HaloUser {
  metadata: { name: string }
  spec: { displayName?: string | null; avatar?: string | null }
}

interface HaloUserDetail {
  user: HaloUser
}

const CONSOLE_BASE = '/apis/api.console.halo.run/v1alpha1'

async function consoleRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  const token = workspaceCsrfToken()
  if (token) headers.set('X-XSRF-TOKEN', token)
  if (init.body != null && !(init.body instanceof FormData)) {
    headers.set('Content-Type', 'application/json')
  }
  const response = await fetch(`${CONSOLE_BASE}${path}`, {
    ...init,
    credentials: 'same-origin',
    headers
  })
  if (!response.ok) {
    let message = `请求失败（HTTP ${response.status}），请稍后重试`
    let code = `HTTP_${response.status}`
    try {
      const body = await response.json()
      if (body?.detail) message = body.detail
      if (body?.title) message = body.title
      if (body?.error?.code) code = body.error.code
    } catch {
      // Keep the status hint when the response is not JSON.
    }
    throw new ApiError(response.status, code, message)
  }
  return response.json() as Promise<T>
}

function haloProfileOf(user: HaloUser): WorkspaceProfile {
  const username = user.metadata?.name ?? ''
  return {
    username,
    displayName: user.spec?.displayName?.trim() || username,
    avatar: user.spec?.avatar ?? ''
  }
}

export async function saveHaloDisplayName(displayName: string): Promise<WorkspaceProfile> {
  const detail = await consoleRequest<HaloUserDetail>('/users/-')
  const user = detail.user
  user.spec.displayName = displayName
  // 只更新自己的资料：/users/- 对应 Halo 的自助资料接口，Halo 只会取 displayName / bio / phone
  const updated = await consoleRequest<HaloUser>('/users/-', {
    method: 'PUT',
    body: JSON.stringify(user)
  })
  return haloProfileOf(updated)
}

export async function uploadHaloAvatar(file: File): Promise<void> {
  const form = new FormData()
  form.append('file', file)
  await consoleRequest('/users/-/avatar', { method: 'POST', body: form })
}

export function getReportDefaults(): Promise<ReportDefaults> {
  return pageRequest('/workspace/api/report-defaults')
}

export function testAiConnection(payload: {
  baseUrl: string
  model: string
  apiKey: string
}): Promise<AiTestResult> {
  return pageRequest('/workspace/api/ai-test', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function uploadImage(file: File): Promise<{ url: string }> {
  const form = new FormData()
  form.append('file', file)
  return request('/images', { method: 'POST', body: form })
}

export function searchWorkspace(keyword: string): Promise<SearchResponse> {
  const query = new URLSearchParams({ q: keyword })
  return request(`/search?${query.toString()}`)
}

export function backupZipUrl(): string {
  return `${API_BASE}/backup`
}

export function importBackupZip(
  file: File,
  replace: boolean,
  onProgress?: (percent: number) => void
): Promise<BackupCounts> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_BASE}/backup?replace=${replace ? 'true' : 'false'}`)
    xhr.responseType = 'json'
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable && onProgress) {
        onProgress(Math.round((event.loaded / event.total) * 100))
      }
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(xhr.response as BackupCounts)
        return
      }
      const body = xhr.response as
        { error?: { code?: string; message?: string } } | null
      reject(new ApiError(
        xhr.status,
        body?.error?.code ?? `HTTP_${xhr.status}`,
        body?.error?.message ?? '导入失败，请稍后重试'
      ))
    }
    xhr.onerror = () => reject(new ApiError(0, 'NETWORK', '网络错误，请稍后重试'))
    xhr.onabort = () => reject(new ApiError(0, 'ABORTED', '导入已取消'))
    const form = new FormData()
    form.append('file', file)
    xhr.send(form)
  })
}

function workspaceCsrfToken(): string {
  return document.getElementById('workspace-app')?.dataset.csrf ?? ''
}

async function pageRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  const token = workspaceCsrfToken()
  if (token) headers.set('X-XSRF-TOKEN', token)
  if (init.body != null) headers.set('Content-Type', 'application/json')
  const response = await fetch(path, {
    ...init,
    credentials: 'same-origin',
    headers
  })
  if (response.status === 401) {
    throw new ApiError(401, 'UNAUTHORIZED', '请先登录')
  }
  if (!response.ok) {
    let message = '请求失败，请稍后重试'
    let code = `HTTP_${response.status}`
    try {
      const body = await response.json()
      if (body?.error?.message) message = body.error.message
      if (body?.error?.code) code = body.error.code
    } catch {
      // Keep the generic message when the response is not JSON.
    }
    throw new ApiError(response.status, code, message)
  }
  return response.json() as Promise<T>
}

function noteTemplateRequest<T>(init: RequestInit = {}): Promise<T> {
  return pageRequest('/workspace/api/note-templates', init)
}

export function generateNoteSummary(
  payload: { title?: string; content: string; note?: string }
): Promise<{ summary: string }> {
  return pageRequest('/workspace/api/note-summary', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function listNoteTemplates(): Promise<NoteTemplateResponse> {
  return noteTemplateRequest()
}

export function saveNoteTemplates(templates: NoteTemplate[]): Promise<NoteTemplateResponse> {
  return noteTemplateRequest({
    method: 'PUT',
    body: JSON.stringify({ templates })
  })
}

export async function aiImport(text: string, project?: string | null): Promise<AiImportResponse> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    'Content-Type': 'application/json'
  }
  // 页面渲染时注入的 CSRF token（Halo 用 XOR 编码，不能直接用 cookie 值）
  const token = document.getElementById('workspace-app')?.dataset.csrf
  if (token) headers['X-XSRF-TOKEN'] = token
  const response = await fetch('/workspace/api/ai-import', {
    method: 'POST',
    credentials: 'same-origin',
    headers,
    body: JSON.stringify(project ? { text, project } : { text })
  })
  if (response.status === 401) {
    throw new ApiError(401, 'UNAUTHORIZED', '请先登录')
  }
  if (!response.ok) {
    let message = response.status >= 500
      ? `请求失败（HTTP ${response.status}），可能是网关超时，请重试`
      : '请求失败，请稍后重试'
    let code = `HTTP_${response.status}`
    try {
      const body = await response.json()
      if (body?.error?.message) message = body.error.message
      if (body?.error?.code) code = body.error.code
    } catch {
      // Keep the gateway hint when the response is not JSON.
    }
    throw new ApiError(response.status, code, message)
  }
  return response.json() as Promise<AiImportResponse>
}

export interface AuthUser {
  username: string
  displayName: string
  role: 'admin' | 'member'
  legacy: boolean
}

export interface ApiTokenRow {
  id: string
  name: string
  createdAt: string
  lastUsedAt: string | null
}

async function authRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers)
  headers.set('Accept', 'application/json')
  if (init.body != null) headers.set('Content-Type', 'application/json')
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    credentials: 'same-origin',
    headers
  })
  if (!response.ok) {
    let message = `请求失败（HTTP ${response.status}）`
    let code = `HTTP_${response.status}`
    try {
      const body = await response.json()
      if (body?.error?.message) message = body.error.message
      if (body?.error?.code) code = body.error.code
    } catch {
      // 不是 JSON 就保留状态码提示
    }
    throw new ApiError(response.status, code, message)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export function getAuthMe(): Promise<AuthUser> {
  return authRequest('/auth/me')
}

export function updateProfile(displayName: string): Promise<AuthUser> {
  return authRequest('/auth/profile', {
    method: 'PATCH',
    body: JSON.stringify({ displayName })
  })
}

export function changePassword(oldPassword: string, newPassword: string): Promise<void> {
  return authRequest('/auth/password', {
    method: 'POST',
    body: JSON.stringify({ oldPassword, newPassword })
  })
}

export function listApiTokens(): Promise<ApiTokenRow[]> {
  return authRequest('/auth/tokens')
}

export function createApiToken(name: string): Promise<ApiTokenRow & { token: string }> {
  return authRequest('/auth/tokens', {
    method: 'POST',
    body: JSON.stringify({ name })
  })
}

export function revokeApiToken(id: string): Promise<void> {
  return authRequest(`/auth/tokens/${encodeURIComponent(id)}`, { method: 'DELETE' })
}
