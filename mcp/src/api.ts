export interface Todo {
  name: string
  title: string
  detail: string | null
  priority: 'HIGH' | 'MEDIUM' | 'LOW'
  project: string | null
  module: string | null
  projectStatus: string | null
  reporter: string | null
  dueDate: string | null
  completed: boolean
  completedAt: string | null
  dismissed: boolean
  dismissedAt: string | null
  pinned: boolean
  createdAt: string | null
  source: 'USER' | 'AGENT' | null
}

export interface TodoList {
  items: Todo[]
  total: number
  page: number
  size: number
}

export interface ProjectRepo {
  id: string
  name: string
  platform: 'github' | 'gitlab' | 'gitee' | 'bitbucket' | 'other' | null
  url: string | null
  branch: string | null
  /** 仅独立服务：本机仓库目录，生成项目文档时读它 */
  localPath?: string | null
}

export interface ProjectEnvironmentVariable {
  key: string
  value: string
}

export interface ProjectEnvironmentAutoLogin {
  enabled: boolean
  loginUrl: string
  loginBody: string
  tokenPath: string
  refreshUrl: string
  refreshBody: string
  refreshTokenPath: string
}

export interface ProjectEnvironmentAuth {
  type: 'none' | 'bearer' | 'basic' | 'apiKey'
  token: string
  username: string
  password: string
  key: string
  value: string
  location: 'header' | 'query'
  autoLogin?: ProjectEnvironmentAutoLogin | null
}

export interface ProjectEnvironment {
  name: string
  url: string
  variables?: ProjectEnvironmentVariable[]
  auth?: ProjectEnvironmentAuth
}

export interface Project {
  name: string
  title: string
  modules: string[]
  status: 'NOT_STARTED' | 'DEV' | 'TEST' | 'RELEASED' | 'MAINTENANCE' | 'ARCHIVED'
  note: string | null
  environments: ProjectEnvironment[]
  repos?: ProjectRepo[]
  tags: string[]
  source: 'USER' | 'AGENT' | null
}

export interface NoteSummary {
  name: string
  title: string
  excerpt: string
  summary: string | null
  tags: string[]
  project: string | null
  module: string | null
  todos: string[]
  updatedAt: string
}

export interface Note {
  name: string
  title: string
  content: string | null
  summary: string | null
  tags: string[]
  project: string | null
  module: string | null
  todos: string[]
  updatedAt: string
}

export interface QuickCommand {
  name: string
  title: string
  command: string
  note: string | null
  category: string | null
  tags: string[]
}

export interface SkillSummary {
  name: string
  title: string
  slug: string
  description: string | null
  projects: string[]
  tags: string[]
  fileCount: number
  totalSize: number
  updatedAt: string
}

export interface SkillFile {
  path: string
  size: number
  contentType: string
  text: boolean
  /** includeFiles=false 时不返回 */
  content?: string
}

export interface Skill extends SkillSummary {
  content: string
  files: SkillFile[]
}

export interface WikiPageSummary {
  name: string
  project: string
  slug: string
  title: string
  kind: 'overview' | 'module' | 'flow' | 'data' | 'schema'
  module: string | null
  summary: string | null
  repo: string | null
  revision: string | null
  generatedAt: string
  updatedAt: string
}

export interface WikiPage extends WikiPageSummary {
  html: string
}

export interface WikiPagePayload {
  title: string
  html: string
  kind?: WikiPageSummary['kind']
  module?: string | null
  summary?: string | null
  repo?: string | null
  revision?: string | null
}

export interface ProjectAgents {
  project: string
  content: string
  updatedAt: string | null
}

export interface SearchHit {
  type: string
  name: string
  title: string
  meta: string
}

export interface TodoPayload {
  title: string
  detail: string | null
  priority: 'HIGH' | 'MEDIUM' | 'LOW'
  project: string | null
  module: string | null
  reporter: string | null
  dueDate: string | null
  completed: boolean
  dismissed: boolean
  pinned: boolean
  createdAt: string | null
  source?: 'USER' | 'AGENT' | null
}

export interface ProjectPayload {
  title: string
  modules: string[]
  status: string
  note: string | null
  environments: ProjectEnvironment[]
  repos?: ProjectRepo[]
  tags: string[]
  source?: 'USER' | 'AGENT' | null
}

export interface NotePayload {
  title: string
  content: string | null
  summary: string | null
  tags: string[]
  project: string | null
  module: string | null
  todos: string[]
}

export interface DiagramSummary {
  name: string
  title: string
  project: string | null
  module: string | null
  todos: string[]
  updatedAt: string
}

export interface Diagram extends DiagramSummary {
  scene: string
}

export interface DiagramPayload {
  title: string
  scene?: string
  project?: string | null
  module?: string | null
  todos?: string[]
}

export interface DiagramUpdatePayload {
  title?: string
  scene?: string
  project?: string | null
  module?: string | null
  todos?: string[]
}

export type ApiMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' | 'HEAD' | 'OPTIONS'
export type ApiBodyType = 'none' | 'json' | 'text' | 'form-data'
export type ApiAuthType = 'none' | 'environment' | 'bearer' | 'basic' | 'apiKey'

export interface ApiKeyValue {
  key: string
  value: string
  enabled: boolean
  location?: 'query' | 'path'
}

export interface ApiFormField {
  key: string
  value: string
  enabled: boolean
  kind: 'text' | 'file'
}

export interface ApiAuthConfig {
  type: ApiAuthType
  token: string
  username: string
  password: string
  key: string
  value: string
  location: 'header' | 'query'
}

export interface ApiRequestSummary {
  name: string
  title: string
  project: string | null
  groupName: string | null
  method: ApiMethod
  url: string
  environment: string | null
  source: 'MANUAL' | 'SWAGGER'
  sourceOrder?: number | null
  updatedAt: string
}

export interface ApiRequest extends ApiRequestSummary {
  params: ApiKeyValue[]
  headers: ApiKeyValue[]
  bodyType: ApiBodyType
  body: string
  formFields: ApiFormField[]
  auth: ApiAuthConfig
}

export interface ApiRequestPayload {
  title: string
  project: string | null
  groupName?: string | null
  environment?: string | null
  method: ApiMethod
  url: string
  params: ApiKeyValue[]
  headers: ApiKeyValue[]
  bodyType: ApiBodyType
  body: string
  formFields: ApiFormField[]
  auth: ApiAuthConfig
}

export interface ApiFormFilePayload {
  key: string
  filename: string
  contentType: string
  dataBase64: string
}

export interface ApiSendPayload {
  method: ApiMethod
  url: string
  params: ApiKeyValue[]
  headers: ApiKeyValue[]
  bodyType: ApiBodyType
  body: string
  formData?: ApiKeyValue[]
  files?: ApiFormFilePayload[]
  skipHistory?: boolean
}

export interface ApiResponseHeader {
  key: string
  value: string
}

export interface ApiSendResponse {
  statusCode: number
  statusText: string
  headers: ApiResponseHeader[]
  body: string
  bodyBase64: string | null
  sizeBytes: number
  durationMs: number
  truncated: boolean
  url: string
}

export interface ApiHistorySnapshot {
  project: string | null
  requestName: string | null
  title: string
  environment: string | null
  groupName: string | null
  method: ApiMethod
  url: string
  params: ApiKeyValue[]
  headers: ApiKeyValue[]
  bodyType: ApiBodyType
  body: string
  formFields: ApiFormField[]
  auth: ApiAuthConfig
}

export interface ApiHistorySummary {
  name: string
  project: string | null
  requestName: string | null
  title: string
  method: ApiMethod
  url: string
  environment: string | null
  statusCode: number | null
  statusText: string
  durationMs: number | null
  sizeBytes: number | null
  error: string | null
  createdAt: string
}

const API_PREFIX = '/api/v1'
const TIMEOUT_MS = 20_000

export class WorkspaceApi {
  constructor(
    private readonly baseUrl: string,
    private readonly token: string
  ) {}

  private async request<T>(path: string, init: { method?: string; body?: unknown } = {}): Promise<T> {
    let response: Response
    try {
      response = await fetch(`${this.baseUrl}${API_PREFIX}${path}`, {
        method: init.method ?? 'GET',
        headers: {
          Accept: 'application/json',
          Authorization: `Bearer ${this.token}`,
          ...(init.body === undefined ? {} : { 'Content-Type': 'application/json' })
        },
        body: init.body === undefined ? undefined : JSON.stringify(init.body),
        signal: AbortSignal.timeout(TIMEOUT_MS)
      })
    } catch (error) {
      const reason = error instanceof Error ? error.message : String(error)
      throw new Error(`无法连接 ${this.baseUrl}（${reason}）`)
    }
    const text = await response.text()
    if (!response.ok) {
      throw new Error(apiError(response.status, text))
    }
    return (text ? JSON.parse(text) : undefined) as T
  }

  listTodos(params: {
    q?: string
    status?: string
    priority?: string
    page?: number
    size?: number
  }): Promise<TodoList> {
    const query = new URLSearchParams()
    if (params.q) query.set('q', params.q)
    if (params.status) query.set('status', params.status)
    if (params.priority) query.set('priority', params.priority)
    query.set('page', String(params.page ?? 1))
    query.set('size', String(params.size ?? 20))
    return this.request<TodoList>(`/todos?${query.toString()}`)
  }

  getTodo(name: string): Promise<Todo> {
    return this.request<Todo>(`/todos/${encodeURIComponent(name)}`)
  }

  createTodo(body: TodoPayload): Promise<Todo> {
    return this.request<Todo>('/todos', { method: 'POST', body })
  }

  updateTodo(name: string, body: TodoPayload): Promise<Todo> {
    return this.request<Todo>(`/todos/${encodeURIComponent(name)}`, { method: 'PUT', body })
  }

  listProjects(): Promise<Project[]> {
    return this.request<Project[]>('/projects')
  }

  createProject(body: ProjectPayload): Promise<Project> {
    return this.request<Project>('/projects', { method: 'POST', body })
  }

  updateProject(name: string, body: ProjectPayload): Promise<Project> {
    return this.request<Project>(`/projects/${encodeURIComponent(name)}`, {
      method: 'PUT',
      body
    })
  }

  renameModule(name: string, from: string, to: string): Promise<Project> {
    return this.request<Project>(`/projects/${encodeURIComponent(name)}/modules/rename`, {
      method: 'PUT',
      body: { from, to }
    })
  }

  listNotes(keyword?: string): Promise<NoteSummary[]> {
    const query = keyword ? `?keyword=${encodeURIComponent(keyword)}` : ''
    return this.request<NoteSummary[]>(`/notes${query}`)
  }

  getNote(name: string): Promise<Note> {
    return this.request<Note>(`/notes/${encodeURIComponent(name)}`)
  }

  createNote(body: NotePayload): Promise<Note> {
    return this.request<Note>('/notes', { method: 'POST', body })
  }

  updateNote(name: string, body: NotePayload): Promise<Note> {
    return this.request<Note>(`/notes/${encodeURIComponent(name)}`, { method: 'PUT', body })
  }

  listDiagrams(
    params: { keyword?: string; project?: string; module?: string; todo?: string } = {}
  ): Promise<DiagramSummary[]> {
    const query = new URLSearchParams()
    if (params.keyword) query.set('keyword', params.keyword)
    if (params.project) query.set('project', params.project)
    if (params.module) query.set('module', params.module)
    if (params.todo) query.set('todo', params.todo)
    const suffix = query.toString()
    return this.request<DiagramSummary[]>(`/diagrams${suffix ? `?${suffix}` : ''}`)
  }

  getDiagram(name: string): Promise<Diagram> {
    return this.request<Diagram>(`/diagrams/${encodeURIComponent(name)}`)
  }

  createDiagram(body: DiagramPayload): Promise<Diagram> {
    return this.request<Diagram>('/diagrams', { method: 'POST', body })
  }

  updateDiagram(name: string, body: DiagramUpdatePayload): Promise<Diagram> {
    return this.request<Diagram>(`/diagrams/${encodeURIComponent(name)}`, {
      method: 'PUT',
      body
    })
  }

  listCommands(): Promise<QuickCommand[]> {
    return this.request<QuickCommand[]>('/commands')
  }

  listSkills(params: { keyword?: string; project?: string } = {}): Promise<SkillSummary[]> {
    const query = new URLSearchParams()
    if (params.keyword) query.set('keyword', params.keyword)
    if (params.project) query.set('project', params.project)
    const suffix = query.toString()
    return this.request<SkillSummary[]>(`/skills${suffix ? `?${suffix}` : ''}`)
  }

  getSkill(name: string, includeFiles = true): Promise<Skill> {
    const suffix = includeFiles ? '' : '?includeFiles=false'
    return this.request<Skill>(`/skills/${encodeURIComponent(name)}${suffix}`)
  }

  /** 只取包内单个文本文件，避免整包进内存 */
  async getSkillFileText(name: string, path: string): Promise<string> {
    const url = `${this.baseUrl}${API_PREFIX}/skills/${encodeURIComponent(name)}/file?path=${encodeURIComponent(path)}`
    let response: Response
    try {
      response = await fetch(url, {
        headers: { Authorization: `Bearer ${this.token}` },
        signal: AbortSignal.timeout(TIMEOUT_MS)
      })
    } catch (error) {
      const reason = error instanceof Error ? error.message : String(error)
      throw new Error(`无法连接 ${this.baseUrl}（${reason}）`)
    }
    const text = await response.text()
    if (!response.ok) throw new Error(apiError(response.status, text))
    return text
  }

  listWikiPages(project: string): Promise<WikiPageSummary[]> {
    return this.request<WikiPageSummary[]>(
      `/projects/${encodeURIComponent(project)}/wiki`
    )
  }

  getWikiPage(project: string, slug: string): Promise<WikiPage> {
    return this.request<WikiPage>(
      `/projects/${encodeURIComponent(project)}/wiki/${encodeURIComponent(slug)}`
    )
  }

  saveWikiPage(
    project: string,
    slug: string,
    body: WikiPagePayload
  ): Promise<WikiPageSummary> {
    return this.request<WikiPageSummary>(
      `/projects/${encodeURIComponent(project)}/wiki/${encodeURIComponent(slug)}`,
      { method: 'PUT', body }
    )
  }

  deleteWikiPage(project: string, slug: string): Promise<void> {
    return this.request<void>(
      `/projects/${encodeURIComponent(project)}/wiki/${encodeURIComponent(slug)}?confirm=true`,
      { method: 'DELETE' }
    )
  }

  getProjectAgents(name: string): Promise<ProjectAgents> {
    return this.request<ProjectAgents>(`/projects/${encodeURIComponent(name)}/agents`)
  }

  search(q: string): Promise<{ q: string; hits: SearchHit[] }> {
    return this.request<{ q: string; hits: SearchHit[] }>(
      `/search?q=${encodeURIComponent(q)}`
    )
  }

  listApiRequests(params: { keyword?: string; project?: string } = {}): Promise<ApiRequestSummary[]> {
    const query = new URLSearchParams()
    if (params.keyword) query.set('keyword', params.keyword)
    if (params.project) query.set('project', params.project)
    const suffix = query.toString()
    return this.request<ApiRequestSummary[]>(`/apis${suffix ? `?${suffix}` : ''}`)
  }

  getApiRequest(name: string): Promise<ApiRequest> {
    return this.request<ApiRequest>(`/apis/${encodeURIComponent(name)}`)
  }

  createApiRequest(body: ApiRequestPayload): Promise<ApiRequest> {
    return this.request<ApiRequest>('/apis', { method: 'POST', body })
  }

  updateApiRequest(name: string, body: ApiRequestPayload): Promise<ApiRequest> {
    return this.request<ApiRequest>(`/apis/${encodeURIComponent(name)}`, {
      method: 'PUT',
      body
    })
  }

  sendApiRequest(body: ApiSendPayload & { snapshot?: ApiHistorySnapshot }): Promise<ApiSendResponse> {
    return this.request<ApiSendResponse>('/apis/send', { method: 'POST', body })
  }

  listApiHistory(
    params: { keyword?: string; project?: string; limit?: number } = {}
  ): Promise<ApiHistorySummary[]> {
    const query = new URLSearchParams()
    if (params.keyword) query.set('keyword', params.keyword)
    if (params.project) query.set('project', params.project)
    if (params.limit) query.set('limit', String(params.limit))
    const suffix = query.toString()
    return this.request<ApiHistorySummary[]>(`/apis/history${suffix ? `?${suffix}` : ''}`)
  }

}

function apiError(status: number, text: string): string {
  let message = text.trim()
  try {
    const parsed = JSON.parse(text) as { error?: { message?: string } }
    if (parsed?.error?.message) message = parsed.error.message
  } catch {
    // keep raw text
  }
  if (message.length > 200) message = message.slice(0, 200) + '…'
  if (status === 401 || status === 403) {
    return `工作台拒绝了请求（${status}）：${message || '个人令牌无效或缺少权限'}`
  }
  if (status === 404) {
    return `未找到对应数据（404）：${message || '可能已被删除'}`
  }
  return `工作台接口返回 ${status}：${message}`
}
