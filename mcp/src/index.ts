#!/usr/bin/env node
import fs from 'node:fs'
import { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js'
import { StdioServerTransport } from '@modelcontextprotocol/sdk/server/stdio.js'
import { z } from 'zod'
import {
  WorkspaceApi,
  type ApiAuthConfig,
  type ApiFormField,
  type ApiKeyValue,
  type ApiRequest,
  type ApiRequestPayload,
  type DiagramPayload,
  type DiagramSummary,
  type DiagramUpdatePayload,
  type Note,
  type NotePayload,
  type NoteSummary,
  type Project,
  type ProjectEnvironment,
  type ProjectEnvironmentAutoLogin,
  type ProjectPayload,
  type QuickCommand,
  type Todo,
  type TodoPayload
} from './api.js'
import { normalizeTitle, SIMILARITY_THRESHOLD, titleSimilarity } from './similarity.js'

const BASE_URL = (process.env.WORKSPACE_BASE_URL ?? 'https://www.xiahan.asia').replace(/\/+$/, '')

function resolveToken(): string {
  const direct = process.env.WORKSPACE_TOKEN?.trim()
  if (direct) return direct
  const file = process.env.WORKSPACE_TOKEN_FILE?.trim()
  if (file) {
    try {
      const value = fs.readFileSync(file, 'utf8').trim()
      if (value) return value
      console.error(`personal-workspace-mcp: 令牌文件为空：${file}`)
    } catch {
      console.error(`personal-workspace-mcp: 无法读取令牌文件：${file}`)
    }
  }
  console.error(
    'personal-workspace-mcp: 缺少令牌。请设置 WORKSPACE_TOKEN，或用 WORKSPACE_TOKEN_FILE 指向保存 pat_ 令牌的文件。'
  )
  process.exit(1)
}

const TOKEN = resolveToken()

const api = new WorkspaceApi(BASE_URL, TOKEN)
const server = new McpServer({ name: 'personal-workspace', version: '0.1.0' })

const ok = (data: unknown) => ({
  content: [{ type: 'text' as const, text: JSON.stringify(data, null, 2) }]
})

const blankToNull = (value: string | null | undefined): string | null => {
  if (value == null) return null
  const trimmed = value.trim()
  return trimmed === '' ? null : trimmed
}

const statusEnum = ['ALL', 'OPEN', 'DONE', 'DISMISSED'] as const
const priorityEnum = ['HIGH', 'MEDIUM', 'LOW'] as const
const projectStatusEnum = ['NOT_STARTED', 'DEV', 'TEST', 'RELEASED', 'MAINTENANCE', 'ARCHIVED'] as const

async function resolveProject(ref: string | null | undefined): Promise<Project | null> {
  if (ref == null || ref.trim() === '') return null
  const key = ref.trim()
  const projects = await api.listProjects()
  const byName = projects.find((project) => project.name === key)
  if (byName) return byName
  const byTitle = projects.filter((project) => project.title === key)
  if (byTitle.length === 1) return byTitle[0]
  if (byTitle.length > 1) {
    throw new Error(`项目「${key}」重名，请改用项目 name。`)
  }
  const needle = key.toLowerCase()
  const similar = projects
    .filter((project) => project.title.toLowerCase().includes(needle))
    .slice(0, 8)
    .map((project) => project.title)
  throw new Error(
    `找不到项目「${key}」${similar.length ? `，相近项目：${similar.join('、')}` : ''}。`
  )
}

async function ensureModule(project: Project | null, module: string | null): Promise<void> {
  if (!project || !module || project.modules.includes(module)) return
  if (project.modules.length >= 20) {
    throw new Error(`项目「${project.title}」的标签已达 20 个上限，无法自动加入「${module}」。`)
  }
  const updated = await api.updateProject(project.name, {
    title: project.title,
    modules: [...project.modules, module],
    status: project.status,
    note: project.note,
    environments: project.environments,
    tags: project.tags
  })
  project.modules = updated.modules
}

const apiMethodEnum = ['GET', 'POST', 'PUT', 'PATCH', 'DELETE', 'HEAD', 'OPTIONS'] as const
const apiBodyTypeEnum = ['none', 'json', 'text', 'form-data'] as const
const apiAuthTypeEnum = ['none', 'environment', 'bearer', 'basic', 'apiKey'] as const
const envAuthTypeEnum = ['none', 'bearer', 'basic', 'apiKey'] as const
const apiAuthLocationEnum = ['header', 'query'] as const

const environmentVariableSchema = z.object({
  key: z.string().min(1).max(64),
  value: z.string().max(2000)
})

const environmentAutoLoginSchema = z.object({
  enabled: z.boolean().optional().default(false),
  loginUrl: z.string().max(4096).optional().default(''),
  loginBody: z.string().max(20_000).optional().default(''),
  tokenPath: z.string().max(200).optional().default('access'),
  refreshUrl: z.string().max(4096).optional().default(''),
  refreshBody: z.string().max(20_000).optional().default('{"refresh":"{{refreshToken}}"}'),
  refreshTokenPath: z.string().max(200).optional().default('refresh')
}).nullable().optional()

const environmentAuthSchema = z.object({
  type: z.enum(envAuthTypeEnum).optional().default('none'),
  token: z.string().max(4000).optional().default(''),
  username: z.string().max(256).optional().default(''),
  password: z.string().max(512).optional().default(''),
  key: z.string().max(256).optional().default(''),
  value: z.string().max(4000).optional().default(''),
  location: z.enum(apiAuthLocationEnum).optional().default('header'),
  autoLogin: environmentAutoLoginSchema
}).optional()

const projectEnvironmentSchema = z.object({
  name: z.string().min(1).max(32),
  url: z.string().max(2000),
  variables: z.array(environmentVariableSchema).max(50).optional(),
  auth: environmentAuthSchema
})

const apiKeyValueInputSchema = z.object({
  key: z.string().max(256),
  value: z.string().max(8000).optional(),
  enabled: z.boolean().optional(),
  location: z.enum(['query', 'path']).optional()
})

const apiFormFieldInputSchema = z.object({
  key: z.string().max(256),
  value: z.string().max(8000).optional(),
  enabled: z.boolean().optional(),
  kind: z.enum(['text', 'file']).optional()
})

const apiAuthInputSchema = z.object({
  type: z.enum(apiAuthTypeEnum).optional(),
  token: z.string().max(4000).optional(),
  username: z.string().max(256).optional(),
  password: z.string().max(512).optional(),
  key: z.string().max(256).optional(),
  value: z.string().max(4000).optional(),
  location: z.enum(apiAuthLocationEnum).optional()
}).optional()

function normalizeApiKeyValues(items: z.infer<typeof apiKeyValueInputSchema>[] | undefined): ApiKeyValue[] {
  return (items ?? []).map((item) => ({
    key: item.key.trim(),
    value: item.value ?? '',
    enabled: item.enabled ?? true,
    ...(item.location ? { location: item.location } : {})
  }))
}

function normalizeApiFormFields(
  items: z.infer<typeof apiFormFieldInputSchema>[] | undefined
): ApiFormField[] {
  return (items ?? []).map((item) => ({
    key: item.key.trim(),
    value: item.value ?? '',
    enabled: item.enabled ?? true,
    kind: item.kind ?? 'text'
  }))
}

function normalizeApiAuth(
  patch: z.infer<typeof apiAuthInputSchema> | undefined,
  base?: ApiAuthConfig
): ApiAuthConfig {
  return {
    type: patch?.type ?? base?.type ?? 'none',
    token: patch?.token ?? base?.token ?? '',
    username: patch?.username ?? base?.username ?? '',
    password: patch?.password ?? base?.password ?? '',
    key: patch?.key ?? base?.key ?? '',
    value: patch?.value ?? base?.value ?? '',
    location: patch?.location ?? base?.location ?? 'header'
  }
}

function validateApiEnvironment(
  project: Project | null,
  environment: string | null
): void {
  if (!environment) return
  if (!project) throw new Error('未关联项目的请求不能指定环境，请先设置 project。')
  if (!project.environments.some((item) => item.name === environment)) {
    const names = project.environments.map((item) => item.name).join('、')
    throw new Error(`项目「${project.title}」没有环境「${environment}」${names ? `，可用：${names}` : ''}。`)
  }
}

function selectApiEnvironment(
  project: Project | null,
  preferred: string | null | undefined
): ProjectEnvironment | null {
  if (!project) return null
  if (preferred) {
    const matched = project.environments.find((item) => item.name === preferred)
    if (!matched) {
      const names = project.environments.map((item) => item.name).join('、')
      throw new Error(`项目「${project.title}」没有环境「${preferred}」${names ? `，可用：${names}` : ''}。`)
    }
    return matched
  }
  return project.environments.find((item) => item.url.trim()) ?? null
}

function apiVariableContext(environment: ProjectEnvironment | null): {
  base: string
  variables: Record<string, string>
} {
  const base = (environment?.url ?? '').trim().replace(/\/+$/, '')
  const variables: Record<string, string> = {}
  if (base) variables.baseUrl = base
  for (const item of environment?.variables ?? []) {
    const key = item.key.trim()
    if (key) variables[key] = item.value ?? ''
  }
  return { base, variables }
}

function resolveApiVariables(
  text: string,
  variables: Record<string, string>,
  missing: Set<string>
): string {
  return text.replace(/\{\{\s*([^{}\s]+)\s*\}\}/g, (match, key: string) => {
    if (Object.prototype.hasOwnProperty.call(variables, key)) return variables[key]
    missing.add(key)
    return match
  })
}

function resolveApiRequestUrl(
  rawUrl: string,
  context: { base: string; variables: Record<string, string> },
  missing: Set<string>
): string {
  const url = rawUrl.trim()
  if (!url) throw new Error('请求 URL 不能为空。')
  const usesBase = url.startsWith('/') || /\{\{\s*baseUrl\s*\}\}/i.test(url)
  if (usesBase && !context.base) {
    throw new Error('项目未配置环境 URL，请先在项目设置里填写。')
  }
  const resolved = resolveApiVariables(url, context.variables, missing)
  if (url.startsWith('/')) {
    return `${context.base}/${resolved.replace(/^\/+/, '')}`
  }
  return resolved
}

function setApiHeader(items: ApiKeyValue[], key: string, value: string): ApiKeyValue[] {
  const lowered = key.trim().toLowerCase()
  return [
    ...items.filter((item) => item.key.trim().toLowerCase() !== lowered),
    { key, value, enabled: true }
  ]
}

function setApiParam(items: ApiKeyValue[], key: string, value: string): ApiKeyValue[] {
  return [
    ...items.filter((item) => item.key.trim() !== key),
    { key, value, enabled: true }
  ]
}

async function findApiRequest(ref: string): Promise<ApiRequest> {
  const key = ref.trim()
  if (!key) throw new Error('请提供请求 name 或标题。')
  const list = await api.listApiRequests()
  const byName = list.find((item) => item.name === key)
  if (byName) return api.getApiRequest(byName.name)
  const byTitle = list.filter((item) => item.title === key)
  if (byTitle.length === 1) return api.getApiRequest(byTitle[0].name)
  if (byTitle.length > 1) {
    throw new Error(`请求「${key}」标题重名，请改用请求 name：${byTitle.map((item) => item.name).join('、')}`)
  }
  const needle = key.toLowerCase()
  const similar = list
    .filter((item) => `${item.title} ${item.url}`.toLowerCase().includes(needle))
    .slice(0, 8)
    .map((item) => `${item.title}（${item.name}）`)
  throw new Error(`找不到 API 请求「${key}」${similar.length ? `，相近请求：${similar.join('、')}` : ''}。`)
}

interface EffectiveApiAuth {
  type: 'none' | 'bearer' | 'basic' | 'apiKey'
  token: string
  username: string
  password: string
  key: string
  value: string
  location: 'header' | 'query'
  inherited: boolean
  autoLogin: ProjectEnvironmentAutoLogin | null
}

function effectiveApiAuth(
  auth: ApiAuthConfig,
  environment: ProjectEnvironment | null
): EffectiveApiAuth {
  if (auth.type === 'environment') {
    const envAuth = environment?.auth
    if (!envAuth || envAuth.type === 'none') {
      return {
        type: 'none',
        token: '',
        username: '',
        password: '',
        key: '',
        value: '',
        location: 'header',
        inherited: true,
        autoLogin: null
      }
    }
    return {
      type: envAuth.type,
      token: envAuth.token,
      username: envAuth.username,
      password: envAuth.password,
      key: envAuth.key,
      value: envAuth.value,
      location: envAuth.location,
      inherited: true,
      autoLogin: envAuth.autoLogin ?? null
    }
  }
  return {
    type: auth.type,
    token: auth.token,
    username: auth.username,
    password: auth.password,
    key: auth.key,
    value: auth.value,
    location: auth.location,
    inherited: false,
    autoLogin: null
  }
}

interface McpTokenCacheEntry {
  accessToken: string
  refreshToken: string
  expiresAt: number | null
  fingerprint: string
}

const mcpTokenCache = new Map<string, McpTokenCacheEntry>()

function mcpTokenCacheKey(projectName: string, envName: string): string {
  return `${projectName}:${envName}`
}

function mcpEnvFingerprint(env: ProjectEnvironment): string {
  return JSON.stringify({
    url: env.url,
    variables: env.variables ?? [],
    auth: env.auth ?? null
  })
}

function mcpTokenExpiresAt(token: string): number | null {
  const parts = token.split('.')
  if (parts.length < 2) return null
  try {
    const payload = JSON.parse(Buffer.from(parts[1], 'base64url').toString('utf8')) as { exp?: unknown }
    return typeof payload.exp === 'number' && Number.isFinite(payload.exp) ? payload.exp * 1000 : null
  } catch {
    return null
  }
}

function mcpValueAtPath(data: unknown, path: string): unknown {
  let current: unknown = data
  for (const part of path.split('.').map((item) => item.trim()).filter(Boolean)) {
    if (current == null) return undefined
    if (Array.isArray(current)) {
      const index = Number(part)
      if (!Number.isInteger(index)) return undefined
      current = current[index]
      continue
    }
    if (typeof current === 'object') {
      current = (current as Record<string, unknown>)[part]
      continue
    }
    return undefined
  }
  return current
}

function mcpTokenValueAt(data: unknown, path: string): string {
  const value = mcpValueAtPath(data, path)
  if (typeof value === 'string') return value.trim()
  if (typeof value === 'number') return String(value)
  return ''
}

function mcpErrorMessage(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}

function mcpTokenHttpError(
  response: { statusCode: number; body: string },
  label: string
): string {
  const raw = response.body.trim()
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as Record<string, unknown>
      const detail = parsed.detail ?? parsed.message ?? parsed.error
      if (typeof detail === 'string' && detail.trim()) {
        return `${label}失败（HTTP ${response.statusCode}）：${detail.trim()}`
      }
    } catch {
      // fall through to raw preview
    }
    return `${label}失败（HTTP ${response.statusCode}）：${raw.slice(0, 200)}`
  }
  return `${label}失败（HTTP ${response.statusCode}）`
}

async function callMcpTokenEndpoint(
  env: ProjectEnvironment,
  rawUrl: string,
  bodyTemplate: string,
  extraVariables: Record<string, string>,
  label: string
): Promise<unknown> {
  const context = apiVariableContext(env)
  const variables = { ...context.variables, ...extraVariables }
  const missing = new Set<string>()
  const url = resolveApiRequestUrl(rawUrl, { base: context.base, variables }, missing)
  const body = resolveApiVariables(bodyTemplate, variables, missing)
  if (missing.size) throw new Error(`未定义变量：${[...missing].join('、')}`)
  const response = await api.sendApiRequest({
    method: 'POST',
    url,
    params: [],
    headers: [],
    bodyType: body.trim() ? 'json' : 'none',
    body: body.trim(),
    skipHistory: true
  })
  if (response.statusCode < 200 || response.statusCode >= 300) {
    throw new Error(mcpTokenHttpError(response, label))
  }
  try {
    return JSON.parse(response.body) as unknown
  } catch {
    throw new Error(`${label}响应不是 JSON`)
  }
}

async function ensureMcpEnvironmentToken(
  projectName: string,
  env: ProjectEnvironment,
  forceRefresh = false
): Promise<string> {
  const auto = env.auth?.autoLogin
  if (!env.auth || env.auth.type !== 'bearer' || !auto?.enabled) {
    throw new Error('当前环境未启用自动获取 Token')
  }
  const cacheKey = mcpTokenCacheKey(projectName, env.name)
  const fingerprint = mcpEnvFingerprint(env)
  const existing = mcpTokenCache.get(cacheKey)
  const cached = existing && existing.fingerprint === fingerprint ? existing : null
  const now = Date.now()
  if (
    !forceRefresh
    && cached?.accessToken
    && (cached.expiresAt == null || cached.expiresAt - 5000 > now)
  ) {
    return cached.accessToken
  }

  let refreshError: unknown = null
  const tokenPath = auto.tokenPath.trim() || 'access'
  const refreshPath = auto.refreshTokenPath.trim()
  if (cached?.refreshToken && auto.refreshUrl) {
    try {
      const payload = await callMcpTokenEndpoint(
        env,
        auto.refreshUrl,
        auto.refreshBody,
        { refreshToken: cached.refreshToken },
        '刷新 Token'
      )
      const accessToken = mcpTokenValueAt(payload, tokenPath)
      if (!accessToken) throw new Error(`刷新 Token 响应缺少 ${tokenPath}`)
      const refreshToken = refreshPath ? mcpTokenValueAt(payload, refreshPath) : ''
      mcpTokenCache.set(cacheKey, {
        accessToken,
        refreshToken: refreshToken || cached.refreshToken,
        expiresAt: mcpTokenExpiresAt(accessToken),
        fingerprint
      })
      return accessToken
    } catch (error) {
      refreshError = error
    }
  }

  if (!auto.loginUrl) {
    if (refreshError) {
      throw new Error(`刷新 Token 失败：${mcpErrorMessage(refreshError)}；且未配置登录地址`)
    }
    throw new Error('环境未配置自动登录地址')
  }

  try {
    const payload = await callMcpTokenEndpoint(env, auto.loginUrl, auto.loginBody, {}, '自动登录')
    const accessToken = mcpTokenValueAt(payload, tokenPath)
    if (!accessToken) throw new Error(`登录响应缺少 ${tokenPath}`)
    const refreshToken = refreshPath ? mcpTokenValueAt(payload, refreshPath) : ''
    mcpTokenCache.set(cacheKey, {
      accessToken,
      refreshToken,
      expiresAt: mcpTokenExpiresAt(accessToken),
      fingerprint
    })
    return accessToken
  } catch (error) {
    const loginMessage = mcpErrorMessage(error)
    if (refreshError) {
      throw new Error(
        `刷新 Token 失败（${mcpErrorMessage(refreshError)}），重新登录失败（${loginMessage}）`
      )
    }
    throw new Error(`自动登录失败：${loginMessage}`)
  }
}

function projectTitle(projects: Project[], name: string | null): string | null {
  if (!name) return null
  return projects.find((project) => project.name === name)?.title ?? null
}

function compactTodo(todo: Todo, projects: Project[]) {
  return {
    name: todo.name,
    title: todo.title,
    priority: todo.priority,
    completed: todo.completed,
    dismissed: todo.dismissed,
    pinned: todo.pinned,
    project: todo.project,
    projectTitle: projectTitle(projects, todo.project),
    projectStatus: todo.projectStatus,
    module: todo.module,
    reporter: todo.reporter,
    dueDate: todo.dueDate,
    createdAt: todo.createdAt,
    completedAt: todo.completedAt,
    source: todo.source ?? 'USER'
  }
}

function todoPayload(todo: Todo): TodoPayload {
  return {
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
    createdAt: todo.createdAt
  }
}

function compactNote(note: NoteSummary) {
  return {
    name: note.name,
    title: note.title,
    summary: note.summary,
    excerpt: note.excerpt,
    tags: note.tags,
    project: note.project,
    module: note.module,
    todos: note.todos,
    updatedAt: note.updatedAt
  }
}

function compactDiagram(diagram: DiagramSummary) {
  return {
    name: diagram.name,
    title: diagram.title,
    project: diagram.project,
    module: diagram.module,
    todos: diagram.todos,
    updatedAt: diagram.updatedAt
  }
}

function compactCommand(command: QuickCommand) {
  return {
    name: command.name,
    title: command.title,
    command: command.command,
    note: command.note,
    category: command.category,
    tags: command.tags
  }
}

async function collectTodos(
  params: { status?: string; priority?: string; keyword?: string },
  shouldStop: (items: Todo[]) => boolean
): Promise<Todo[]> {
  const collected: Todo[] = []
  let page = 1
  for (;;) {
    const result = await api.listTodos({
      q: params.keyword,
      status: params.status ?? 'ALL',
      priority: params.priority,
      page,
      size: 500
    })
    collected.push(...result.items)
    if (result.items.length === 0 || collected.length >= result.total || collected.length >= 5000) {
      break
    }
    if (shouldStop(collected)) break
    page += 1
  }
  return collected
}

async function findDuplicateTodos(
  project: string | null,
  title: string
): Promise<{ exact: Todo | null; similar: Todo[] }> {
  const todos = await collectTodos({ status: 'ALL' }, () => false)
  const needle = normalizeTitle(title)
  const scoped = todos.filter((todo) => (todo.project ?? null) === project)
  const exact = scoped.find((todo) => normalizeTitle(todo.title) === needle) ?? null
  const similar = scoped
    .filter((todo) => exact === null || todo.name !== exact.name)
    .map((todo) => ({ todo, score: titleSimilarity(todo.title, title) }))
    .filter((entry) => entry.score >= SIMILARITY_THRESHOLD)
    .sort((a, b) => b.score - a.score)
    .slice(0, 3)
    .map((entry) => entry.todo)
  return { exact, similar }
}

server.registerTool(
  'list_todos',
  {
    title: '查询待办',
    description:
      '查询个人工作台待办。status 默认 OPEN（未完成）；project 可传项目 name 或标题，' +
      '「未关联」表示未分类；module 传「未分组」表示无标签；返回 name 供 update_todo 使用。',
    inputSchema: {
      status: z.enum(statusEnum).optional().default('OPEN').describe('完成状态筛选'),
      priority: z.enum(priorityEnum).optional().describe('优先级筛选'),
      keyword: z.string().max(100).optional().describe('按标题、详情或姓名搜索'),
      project: z.string().max(200).optional().describe('项目 name 或标题；「未关联」= 未分类'),
      module: z.string().max(32).optional().describe('标签名；「未分组」= 无标签'),
      limit: z.number().int().min(1).max(200).optional().default(30).describe('最多返回几条')
    },
    annotations: { readOnlyHint: true }
  },
  async ({ status, priority, keyword, project, module, limit }) => {
    let projectFilter: string | null | undefined
    if (project === '未关联') projectFilter = null
    else if (project) projectFilter = (await resolveProject(project))?.name ?? ''
    const moduleFilter = module === '未分组' ? null : module
    const filterByProject = project !== undefined
    const filterByModule = module !== undefined
    const todos = await collectTodos(
      { status, priority, keyword },
      (items) => items.length >= 1200
    )
    const projects = await api.listProjects()
    const matched = todos.filter((todo) => {
      if (filterByProject && (todo.project ?? null) !== (projectFilter ?? null)) return false
      if (filterByModule && (todo.module ?? null) !== (moduleFilter ?? null)) return false
      return true
    })
    return ok({
      count: Math.min(matched.length, limit ?? 30),
      totalMatched: matched.length,
      skipped: Math.max(0, matched.length - (limit ?? 30)),
      items: matched.slice(0, limit ?? 30).map((todo) => compactTodo(todo, projects))
    })
  }
)

server.registerTool(
  'get_todo',
  {
    title: '读取待办',
    description: '按 name（UUID）读取一条待办的完整字段，包括详情、时间与项目状态快照。',
    inputSchema: {
      name: z.string().min(1).describe('待办 name')
    },
    annotations: { readOnlyHint: true }
  },
  async ({ name }) => {
    const todo = await api.getTodo(name)
    const projects = await api.listProjects()
    return ok({
      ...todo,
      projectTitle: projectTitle(projects, todo.project)
    })
  }
)

server.registerTool(
  'create_todo',
  {
    title: '记录已完成待办',
    description:
      'Agent 记录已完成工作专用：只创建已完成（completed 必须为 true）且来源为 AGENT 的待办。' +
      '创建前会在同项目下查重：标题相同直接拒绝，标题相似会列出疑似待办要求确认。' +
      'project 传项目 name 或标题，不传即未分类；' +
      'module 不存在时会自动加入项目。待办会记录项目当前状态快照；priority 默认 MEDIUM。',
    inputSchema: {
      title: z.string().min(1).max(200).describe('中文一句话，写“业务上做成了什么”'),
      detail: z.string().max(5000).optional()
        .describe('业务变化 + 一句验证结果，简短中文；不要写文件路径、方法名或提交状态'),
      priority: z.enum(priorityEnum).optional().default('MEDIUM'),
      project: z.string().max(200).optional().describe('项目 name 或标题，通常传当前仓库项目'),
      module: z.string().max(32).optional(),
      reporter: z.string().max(64).optional().describe('提出人姓名'),
      dueDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).optional().describe('截止日期 YYYY-MM-DD'),
      completed: z.boolean().optional().default(true)
        .describe('必须为 true；Agent 只记录已完成待办'),
      pinned: z.boolean().optional().describe('加入今日聚焦'),
      createdAt: z.string().max(40).optional().describe('创建时间，默认服务器当前时间'),
      allowDuplicate: z.boolean().optional().default(false)
        .describe('同项目已有相同或相似标题时仍强制新建，默认 false')
    }
  },
  async (input) => {
    if (input.completed === false) {
      throw new Error('Agent 只能记录已完成的待办：completed 必须为 true。'
        + '未完成的工作请留在对话里，不要写入工作台。')
    }
    const project = await resolveProject(input.project)
    if (!project && blankToNull(input.module)) {
      throw new Error('未分类待办不能设置标签，请先指定 project。')
    }
    const module = project ? blankToNull(input.module) : null
    await ensureModule(project, module)
    const title = input.title.trim()
    const { exact, similar } = await findDuplicateTodos(project?.name ?? null, title)
    if (!input.allowDuplicate && exact) {
      throw new Error(
        `已存在相同待办「${exact.title}」（name=${exact.name}，`
        + `${exact.completed ? '已完成' : '未完成'}）。`
        + '请改用 update_todo 补充详情或确认完成；确需再记一条请传 allowDuplicate=true。'
      )
    }
    if (!input.allowDuplicate && similar.length > 0) {
      const list = similar
        .map((todo) => `「${todo.title}」(name=${todo.name})`)
        .join('、')
      throw new Error(
        `发现相似待办：${list}。`
        + '如果本次就是同一件事，请改用 update_todo 补充详情，不要新建；'
        + '确认是不同工作，再传 allowDuplicate=true 重新创建。'
      )
    }
    const created = await api.createTodo({
      title,
      detail: blankToNull(input.detail),
      priority: input.priority,
      project: project?.name ?? null,
      module,
      reporter: blankToNull(input.reporter),
      dueDate: blankToNull(input.dueDate),
      completed: true,
      dismissed: false,
      pinned: input.pinned ?? false,
      createdAt: blankToNull(input.createdAt),
      source: 'AGENT'
    })
    return ok({ created: compactTodo(created, await api.listProjects()) })
  }
)

server.registerTool(
  'update_todo',
  {
    title: '更新待办',
    description:
      '更新待办，只传要改的字段。project 传 null 移到未分类；module 传 null 清除标签；' +
      'completed / dismissed / pinned 分别控制完成、不用处理、今日聚焦；改项目或标签会自动加入缺失标签。',
    inputSchema: {
      name: z.string().min(1).describe('待办 name'),
      title: z.string().min(1).max(200).optional(),
      detail: z.string().max(5000).nullable().optional(),
      priority: z.enum(priorityEnum).optional(),
      project: z.string().max(200).nullable().optional(),
      module: z.string().max(32).nullable().optional().describe('业务域或分组名，可选'),
      reporter: z.string().max(64).nullable().optional(),
      dueDate: z.string().regex(/^\d{4}-\d{2}-\d{2}$/).nullable().optional(),
      completed: z.boolean().optional(),
      dismissed: z.boolean().optional(),
      pinned: z.boolean().optional(),
      createdAt: z.string().max(40).nullable().optional()
    }
  },
  async (input) => {
    const current = await api.getTodo(input.name)
    const projectChanged = input.project !== undefined
    const nextProject = projectChanged
      ? await resolveProject(input.project)
      : input.module !== undefined && current.project
        ? await resolveProject(current.project)
        : undefined

    let nextModule: string | null
    if (input.module !== undefined) {
      nextModule = blankToNull(input.module)
    } else if (projectChanged) {
      nextModule = nextProject && current.module && nextProject.modules.includes(current.module)
        ? current.module
        : null
    } else {
      nextModule = current.module
    }
    const effectiveProject = projectChanged ? nextProject?.name ?? null : current.project
    if (nextModule && !effectiveProject) {
      throw new Error('未分类待办不能设置标签，请先指定 project。')
    }
    await ensureModule(nextProject ?? null, nextModule)

    const next: Todo = {
      ...current,
      title: input.title?.trim() ?? current.title,
      detail: input.detail !== undefined ? blankToNull(input.detail) : current.detail,
      priority: input.priority ?? current.priority,
      project: projectChanged ? nextProject?.name ?? null : current.project,
      module: nextModule,
      reporter: input.reporter !== undefined ? blankToNull(input.reporter) : current.reporter,
      dueDate: input.dueDate !== undefined ? blankToNull(input.dueDate) : current.dueDate,
      completed: input.completed ?? current.completed,
      dismissed: input.dismissed ?? current.dismissed,
      pinned: input.pinned ?? current.pinned,
      createdAt: input.createdAt !== undefined ? blankToNull(input.createdAt) : current.createdAt
    }
    const updated = await api.updateTodo(input.name, todoPayload(next))
    return ok({ updated: compactTodo(updated, await api.listProjects()) })
  }
)

server.registerTool(
  'list_projects',
  {
    title: '查询项目',
    description:
      '列出项目及其标签、项目状态（NOT_STARTED/DEV/TEST/RELEASED/MAINTENANCE/ARCHIVED）、备注与环境 URL（含变量）。' +
      '可用 keyword 过滤标题或标签，用 status 过滤状态。',
    inputSchema: {
      keyword: z.string().max(100).optional(),
      status: z.enum(projectStatusEnum).optional(),
      limit: z.number().int().min(1).max(200).optional().default(100)
    },
    annotations: { readOnlyHint: true }
  },
  async ({ keyword, status, limit }) => {
    const projects = await api.listProjects()
    const needle = keyword?.trim().toLowerCase()
    const matched = projects.filter((project) => {
      if (status && project.status !== status) return false
      if (!needle) return true
      return project.title.toLowerCase().includes(needle)
        || project.modules.some((module) => module.toLowerCase().includes(needle))
    })
    return ok({
      count: Math.min(matched.length, limit ?? 100),
      total: matched.length,
      items: matched.slice(0, limit ?? 100)
    })
  }
)

server.registerTool(
  'create_project',
  {
    title: '新建项目',
    description:
      'Agent 新建项目专用：项目来源会记为 AGENT。按标题去重（忽略空格与标点），' +
      '已存在同名项目时拒绝创建。status 默认 NOT_STARTED；modules 最多 20 个。',
    inputSchema: {
      title: z.string().min(1).max(200).describe('通常传当前仓库目录名'),
      modules: z.array(z.string().min(1).max(32)).max(20).optional(),
      status: z.enum(projectStatusEnum).optional().default('NOT_STARTED'),
      note: z.string().max(2000).optional().describe('可写本地仓库路径'),
      environments: z.array(projectEnvironmentSchema).max(10).optional().describe('环境 URL（含变量），默认开发环境 / 测试环境 / 生产环境'),
      tags: z.array(z.string().min(1).max(32)).max(10).optional()
    }
  },
  async (input) => {
    const title = input.title.trim()
    const projects = await api.listProjects()
    const needle = normalizeTitle(title)
    const duplicate = projects.find((project) => normalizeTitle(project.title) === needle)
    if (duplicate) {
      throw new Error(`已存在同名项目「${duplicate.title}」（name=${duplicate.name}），`
        + '请直接使用该项目，或用 update_project 更新。')
    }
    const created = await api.createProject({
      title,
      modules: input.modules ?? [],
      status: input.status,
      note: blankToNull(input.note),
      environments: input.environments ?? [
        { name: '开发环境', url: '', variables: [] },
        { name: '测试环境', url: '', variables: [] },
        { name: '生产环境', url: '', variables: [] }
      ],
      tags: input.tags ?? [],
      source: 'AGENT'
    })
    return ok({ created })
  }
)

server.registerTool(
  'update_project',
  {
    title: '更新项目',
    description:
      '更新项目，project 传 name 或标题，只传要改的字段。改 status 会推进项目阶段；' +
      'modules 是完整的新标签列表（不是增量）。已归档项目会导致其待办在列表默认隐藏。',
    inputSchema: {
      project: z.string().min(1).max(200).describe('项目 name 或标题'),
      title: z.string().min(1).max(200).optional(),
      modules: z.array(z.string().min(1).max(32)).max(20).optional(),
      status: z.enum(projectStatusEnum).optional(),
      note: z.string().max(2000).nullable().optional(),
      environments: z.array(projectEnvironmentSchema).max(10).optional(),
      tags: z.array(z.string().min(1).max(32)).max(10).optional()
    }
  },
  async (input) => {
    const current = await resolveProject(input.project)
    if (!current) throw new Error('请提供项目 name 或标题。')
    const updated = await api.updateProject(current.name, {
      title: input.title?.trim() ?? current.title,
      modules: input.modules ?? current.modules,
      status: input.status ?? current.status,
      note: input.note !== undefined ? blankToNull(input.note) : current.note,
      environments: input.environments ?? current.environments,
      tags: input.tags ?? current.tags
    })
    return ok({ updated })
  }
)

server.registerTool(
  'rename_project_module',
  {
    title: '重命名项目标签',
    description: '重命名项目下的标签，并同步该项目待办里的标签名。',
    inputSchema: {
      project: z.string().min(1).max(200).describe('项目 name 或标题'),
      from: z.string().min(1).max(32),
      to: z.string().min(1).max(32)
    }
  },
  async ({ project, from, to }) => {
    const current = await resolveProject(project)
    if (!current) throw new Error('请提供项目 name 或标题。')
    return ok({ updated: await api.renameModule(current.name, from.trim(), to.trim()) })
  }
)

server.registerTool(
  'list_api_requests',
  {
    title: '查询 API 请求',
    description:
      '列出按项目保存的 API 调试请求（名称、方法、URL、项目、分组、环境、来源）；' +
      'keyword 匹配标题/URL/分组，project 传项目 name 或标题，group 精确过滤分组。',
    inputSchema: {
      keyword: z.string().max(200).optional(),
      project: z.string().max(200).optional().describe('项目 name 或标题'),
      group: z.string().max(32).optional().describe('分组名，精确匹配'),
      limit: z.number().int().min(1).max(200).optional().default(100)
    },
    annotations: { readOnlyHint: true }
  },
  async ({ keyword, project, group, limit }) => {
    const projectName = project ? (await resolveProject(project))?.name : undefined
    const projects = await api.listProjects()
    const items = await api.listApiRequests({
      keyword: keyword?.trim() || undefined,
      project: projectName
    })
    const groupName = group?.trim()
    const matched = groupName
      ? items.filter((item) => (item.groupName ?? '') === groupName)
      : items
    const cap = limit ?? 100
    return ok({
      count: Math.min(matched.length, cap),
      total: matched.length,
      items: matched.slice(0, cap).map((item) => ({
        ...item,
        projectTitle: projectTitle(projects, item.project)
      }))
    })
  }
)

server.registerTool(
  'get_api_request',
  {
    title: '读取 API 请求',
    description:
      '按 name 或标题读取完整 API 请求（参数、请求头、Body、FormData 字段、认证、分组、环境和变量引用）。',
    inputSchema: {
      request: z.string().min(1).max(200).describe('请求 name 或标题')
    },
    annotations: { readOnlyHint: true }
  },
  async ({ request }) => ok(await findApiRequest(request))
)

server.registerTool(
  'create_api_request',
  {
    title: '新建 API 请求',
    description:
      '保存一条按项目组织的 API 调试请求。URL、参数、请求头、Body、认证和 FormData 文本字段都支持 {{变量}} 和 {{baseUrl}}；' +
      '环境名必须属于关联项目；未关联项目不能设置分组或环境。',
    inputSchema: {
      title: z.string().min(1).max(200),
      project: z.string().max(200).nullable().optional().describe('项目 name 或标题'),
      groupName: z.string().max(32).nullable().optional().describe('同项目下的分组名'),
      environment: z.string().max(32).nullable().optional().describe('项目环境名'),
      method: z.enum(apiMethodEnum).optional().default('GET'),
      url: z.string().min(1).max(4096),
      params: z.array(apiKeyValueInputSchema).max(50).optional(),
      headers: z.array(apiKeyValueInputSchema).max(50).optional(),
      bodyType: z.enum(apiBodyTypeEnum).optional().default('none'),
      body: z.string().max(200_000).optional(),
      formFields: z.array(apiFormFieldInputSchema).max(50).optional(),
      auth: apiAuthInputSchema
    }
  },
  async (input) => {
    const title = input.title.trim()
    if (!title) throw new Error('请求标题不能为空。')
    const url = input.url.trim()
    if (!url) throw new Error('请求 URL 不能为空。')
    const project = await resolveProject(input.project)
    const groupName = blankToNull(input.groupName)
    const environment = blankToNull(input.environment)
    if (groupName && !project) throw new Error('未关联项目的请求不能设置分组，请先设置 project。')
    validateApiEnvironment(project, environment)
    const payload: ApiRequestPayload = {
      title,
      project: project?.name ?? null,
      groupName: project ? groupName : null,
      environment: project ? environment : null,
      method: input.method ?? 'GET',
      url,
      params: normalizeApiKeyValues(input.params),
      headers: normalizeApiKeyValues(input.headers),
      bodyType: input.bodyType ?? 'none',
      body: input.body ?? '',
      formFields: normalizeApiFormFields(input.formFields),
      auth: normalizeApiAuth(input.auth)
    }
    return ok({ created: await api.createApiRequest(payload) })
  }
)

server.registerTool(
  'update_api_request',
  {
    title: '更新 API 请求',
    description:
      '按 name 或标题更新已保存的 API 请求，只传要改的字段；params / headers / formFields 传新数组会整体替换；' +
      'auth 传部分字段会与现有认证合并。project 传 null 会解除关联并清空分组与环境。',
    inputSchema: {
      request: z.string().min(1).max(200).describe('请求 name 或标题'),
      title: z.string().min(1).max(200).optional(),
      project: z.string().max(200).nullable().optional().describe('项目 name 或标题；null 解除关联'),
      groupName: z.string().max(32).nullable().optional(),
      environment: z.string().max(32).nullable().optional(),
      method: z.enum(apiMethodEnum).optional(),
      url: z.string().min(1).max(4096).optional(),
      params: z.array(apiKeyValueInputSchema).max(50).optional(),
      headers: z.array(apiKeyValueInputSchema).max(50).optional(),
      bodyType: z.enum(apiBodyTypeEnum).optional(),
      body: z.string().max(200_000).optional(),
      formFields: z.array(apiFormFieldInputSchema).max(50).optional(),
      auth: apiAuthInputSchema
    }
  },
  async (input) => {
    const current = await findApiRequest(input.request)
    const project = input.project !== undefined
      ? await resolveProject(input.project)
      : await resolveProject(current.project)
    const nextTitle = input.title !== undefined ? input.title.trim() : current.title
    if (!nextTitle) throw new Error('请求标题不能为空。')
    const nextUrl = input.url !== undefined ? input.url.trim() : current.url
    if (!nextUrl) throw new Error('请求 URL 不能为空。')

    const nextGroup = input.groupName !== undefined ? blankToNull(input.groupName) : current.groupName
    if (nextGroup && !project) {
      throw new Error('未关联项目的请求不能设置分组，请先设置 project。')
    }
    const nextGroupName = project ? nextGroup : null

    let nextEnvironment: string | null
    if (input.environment !== undefined) {
      nextEnvironment = blankToNull(input.environment)
    } else {
      const kept = current.environment
        && project?.environments.some((item) => item.name === current.environment)
        ? current.environment
        : null
      nextEnvironment = project ? kept : null
    }
    validateApiEnvironment(project, nextEnvironment)

    const payload: ApiRequestPayload = {
      title: nextTitle,
      project: project?.name ?? null,
      groupName: nextGroupName,
      environment: nextEnvironment,
      method: input.method ?? current.method,
      url: nextUrl,
      params: input.params !== undefined ? normalizeApiKeyValues(input.params) : current.params,
      headers: input.headers !== undefined ? normalizeApiKeyValues(input.headers) : current.headers,
      bodyType: input.bodyType ?? current.bodyType,
      body: input.body !== undefined ? input.body : current.body,
      formFields: input.formFields !== undefined
        ? normalizeApiFormFields(input.formFields)
        : current.formFields,
      auth: input.auth !== undefined ? normalizeApiAuth(input.auth, current.auth) : current.auth
    }
    return ok({ updated: await api.updateApiRequest(current.name, payload) })
  }
)

server.registerTool(
  'send_api_request',
  {
    title: '发送 API 请求',
    description:
      '发送已保存的 API 请求：自动用项目环境 URL 和变量替换 {{变量}} / {{baseUrl}}，并应用 Bearer / Basic / API Key 认证；' +
      '认证方式为「跟随环境」时使用所选环境的默认鉴权，环境启用自动获取 Token 时自动登录/刷新并在 401 时重试一次；' +
      'environment 可临时覆盖所选环境。FormData 文件字段无法经 MCP 上传，含启用文件字段时会提示改用网页端发送；' +
      '二进制响应只返回大小与标记，不返回 base64。发送会记入历史。',
    inputSchema: {
      request: z.string().min(1).max(200).describe('已保存请求的 name 或标题'),
      environment: z.string().max(32).optional().describe('临时覆盖环境名；省略用请求保存的环境或第一个有 URL 的环境')
    }
  },
  async ({ request, environment }) => {
    const saved = await findApiRequest(request)
    let project: Project | null = null
    if (saved.project) {
      const projects = await api.listProjects()
      project = projects.find((item) => item.name === saved.project) ?? null
      if (!project) throw new Error(`请求关联的项目不存在：${saved.project}`)
    }
    if (environment && !project) {
      throw new Error('未关联项目的请求不能指定环境。')
    }
    const selectedEnvironment = selectApiEnvironment(
      project,
      environment ?? saved.environment
    )
    const effectiveAuth = effectiveApiAuth(saved.auth, selectedEnvironment)
    const autoTokenEnabled = effectiveAuth.inherited
      && effectiveAuth.type === 'bearer'
      && effectiveAuth.autoLogin?.enabled === true
    const context = apiVariableContext(selectedEnvironment)
    const missing = new Set<string>()
    const resolveText = (value: string): string =>
      resolveApiVariables(value, context.variables, missing)
    const resolvedUrl = resolveApiRequestUrl(saved.url, context, missing)

    const baseParams = saved.params.map((item) => item.enabled
      ? {
          key: resolveText(item.key),
          value: resolveText(item.value),
          enabled: true,
          ...(item.location ? { location: item.location } : {})
        }
      : { ...item })
    const baseHeaders = saved.headers.map((item) => item.enabled
      ? { key: resolveText(item.key), value: resolveText(item.value), enabled: true }
      : { ...item })

    const resolvedAuth = {
      type: effectiveAuth.type,
      token: autoTokenEnabled ? '' : resolveText(effectiveAuth.token),
      username: resolveText(effectiveAuth.username),
      password: resolveText(effectiveAuth.password),
      key: resolveText(effectiveAuth.key),
      value: resolveText(effectiveAuth.value),
      location: effectiveAuth.location
    }

    let resolvedBody = ''
    if (saved.bodyType === 'json' || saved.bodyType === 'text') {
      resolvedBody = resolveText(saved.body)
    }
    const formData: ApiKeyValue[] = []
    if (saved.bodyType === 'form-data') {
      for (const field of saved.formFields) {
        if (!field.enabled || !field.key.trim()) continue
        if (field.kind === 'file') {
          throw new Error(
            `请求包含文件字段「${field.key.trim()}」，MCP 无法上传文件，请在网页端 API 页面选择文件后发送。`
          )
        }
        formData.push({
          key: resolveText(field.key).trim(),
          value: resolveText(field.value),
          enabled: true
        })
      }
    }
    if (missing.size) {
      throw new Error(`未定义变量：${[...missing].join('、')}`)
    }

    const buildAuthorized = async (
      forceRefresh: boolean
    ): Promise<{ params: ApiKeyValue[]; headers: ApiKeyValue[] }> => {
      let headers = baseHeaders
      let params = baseParams
      let token = resolvedAuth.token
      if (autoTokenEnabled) {
        if (!selectedEnvironment) throw new Error('请选择项目环境以自动获取 Token。')
        token = await ensureMcpEnvironmentToken(
          project?.name ?? saved.project ?? '',
          selectedEnvironment,
          forceRefresh
        )
      }
      if (resolvedAuth.type === 'bearer') {
        if (!token) throw new Error('请填写 Bearer Token。')
        headers = setApiHeader(headers, 'Authorization', `Bearer ${token}`)
      } else if (resolvedAuth.type === 'basic') {
        if (!resolvedAuth.username && !resolvedAuth.password) {
          throw new Error('请填写 Basic Auth 用户名和密码。')
        }
        const encoded = Buffer.from(
          `${resolvedAuth.username}:${resolvedAuth.password}`,
          'utf8'
        ).toString('base64')
        headers = setApiHeader(headers, 'Authorization', `Basic ${encoded}`)
      } else if (resolvedAuth.type === 'apiKey') {
        if (!resolvedAuth.key) throw new Error('请填写 API Key 名称。')
        if (resolvedAuth.location === 'query') {
          params = setApiParam(params, resolvedAuth.key, resolvedAuth.value)
        } else {
          headers = setApiHeader(headers, resolvedAuth.key, resolvedAuth.value)
        }
      }
      return { params, headers }
    }

    const snapshot = {
      project: saved.project,
      requestName: saved.name,
      title: saved.title,
      environment: selectedEnvironment?.name ?? null,
      groupName: saved.groupName,
      method: saved.method,
      url: saved.url,
      params: saved.params,
      headers: saved.headers,
      bodyType: saved.bodyType,
      body: saved.body,
      formFields: saved.formFields,
      auth: saved.auth
    }
    const sendRequest = (
      auth: { params: ApiKeyValue[]; headers: ApiKeyValue[] }
    ) => api.sendApiRequest({
      method: saved.method,
      url: resolvedUrl,
      params: auth.params,
      headers: auth.headers,
      bodyType: saved.bodyType,
      body: resolvedBody,
      formData,
      snapshot
    })

    let authorized = await buildAuthorized(false)
    let result = await sendRequest(authorized)
    if (result.statusCode === 401 && autoTokenEnabled) {
      authorized = await buildAuthorized(true)
      result = await sendRequest(authorized)
    }
    const { bodyBase64, ...rest } = result
    return ok({
      ...rest,
      binary: bodyBase64 != null,
      ...(bodyBase64 != null
        ? { bodyBase64Bytes: Buffer.byteLength(bodyBase64, 'base64') }
        : {})
    })
  }
)

server.registerTool(
  'list_api_history',
  {
    title: '查询 API 发送历史',
    description: '列出最近的 API 发送记录（请求、环境、状态码、耗时、错误），最多保留最近 100 条；可按关键词和项目过滤。',
    inputSchema: {
      keyword: z.string().max(200).optional(),
      project: z.string().max(200).optional().describe('项目 name 或标题'),
      limit: z.number().int().min(1).max(100).optional().default(20)
    },
    annotations: { readOnlyHint: true }
  },
  async ({ keyword, project, limit }) => {
    const projectName = project ? (await resolveProject(project))?.name : undefined
    const projects = await api.listProjects()
    const items = await api.listApiHistory({
      keyword: keyword?.trim() || undefined,
      project: projectName,
      limit: limit ?? 20
    })
    return ok({
      count: items.length,
      items: items.map((item) => ({
        ...item,
        projectTitle: projectTitle(projects, item.project)
      }))
    })
  }
)

server.registerTool(
  'list_notes',
  {
    title: '查询文档',
    description: '按关键词搜索文档（服务端搜索标题与正文），返回摘要；project/module 可再过滤。',
    inputSchema: {
      keyword: z.string().max(200).optional(),
      project: z.string().max(200).optional().describe('项目 name 或标题'),
      module: z.string().max(32).optional(),
      limit: z.number().int().min(1).max(100).optional().default(20)
    },
    annotations: { readOnlyHint: true }
  },
  async ({ keyword, project, module, limit }) => {
    const notes = await api.listNotes(keyword)
    const projectName = project ? (await resolveProject(project))?.name ?? '' : undefined
    const matched = notes.filter((note) => {
      if (projectName !== undefined && (note.project ?? '') !== projectName) return false
      if (module !== undefined && (note.module ?? '') !== module) return false
      return true
    })
    return ok({
      count: Math.min(matched.length, limit ?? 20),
      total: matched.length,
      items: matched.slice(0, limit ?? 20).map(compactNote)
    })
  }
)

server.registerTool(
  'get_note',
  {
    title: '读取文档',
    description: '按 name 读取文档全文（Markdown）与属性。',
    inputSchema: {
      name: z.string().min(1).describe('文档 name')
    },
    annotations: { readOnlyHint: true }
  },
  async ({ name }) => ok(await api.getNote(name))
)

server.registerTool(
  'create_note',
  {
    title: '新建文档',
    description:
      '新建文档，content 为 Markdown。project 传项目 name 或标题；module 不存在时会自动加入项目。' +
      'todos 传关联待办的 name 列表。',
    inputSchema: {
      title: z.string().min(1).max(200),
      content: z.string().max(200000).optional(),
      summary: z.string().max(1000).optional(),
      tags: z.array(z.string().min(1).max(32)).max(10).optional(),
      project: z.string().max(200).optional(),
      module: z.string().max(32).optional(),
      todos: z.array(z.string().min(1).max(64)).max(50).optional()
    }
  },
  async (input) => {
    const project = await resolveProject(input.project)
    if (!project && blankToNull(input.module)) {
      throw new Error('未分类文档不能设置标签，请先指定 project。')
    }
    const module = project ? blankToNull(input.module) : null
    await ensureModule(project, module)
    const created = await api.createNote({
      title: input.title.trim(),
      content: blankToNull(input.content),
      summary: blankToNull(input.summary),
      tags: input.tags ?? [],
      project: project?.name ?? null,
      module,
      todos: input.todos ?? []
    })
    return ok({
      created: {
        name: created.name,
        title: created.title,
        summary: created.summary,
        project: created.project,
        module: created.module,
        todos: created.todos,
        updatedAt: created.updatedAt
      }
    })
  }
)

server.registerTool(
  'update_note',
  {
    title: '更新文档',
    description:
      '更新文档，只传要改的字段。project 传 null 清除项目；module 传 null 清除标签；' +
      'todos 是完整的关联待办 name 列表。',
    inputSchema: {
      name: z.string().min(1).describe('文档 name'),
      title: z.string().min(1).max(200).optional(),
      content: z.string().max(200000).nullable().optional(),
      summary: z.string().max(1000).nullable().optional(),
      tags: z.array(z.string().min(1).max(32)).max(10).optional(),
      project: z.string().max(200).nullable().optional(),
      module: z.string().max(32).nullable().optional().describe('业务域或分组名，可选'),
      todos: z.array(z.string().min(1).max(64)).max(50).optional()
    }
  },
  async (input) => {
    const current = await api.getNote(input.name)
    const projectChanged = input.project !== undefined
    const nextProject = projectChanged
      ? await resolveProject(input.project)
      : input.module !== undefined && current.project
        ? await resolveProject(current.project)
        : undefined
    let nextModule: string | null
    if (input.module !== undefined) {
      nextModule = blankToNull(input.module)
    } else if (projectChanged) {
      nextModule = nextProject && current.module && nextProject.modules.includes(current.module)
        ? current.module
        : null
    } else {
      nextModule = current.module
    }
    const effectiveProject = projectChanged ? nextProject?.name ?? null : current.project
    if (nextModule && !effectiveProject) {
      throw new Error('未分类文档不能设置标签，请先指定 project。')
    }
    await ensureModule(nextProject ?? null, nextModule)
    const payload: NotePayload = {
      title: input.title?.trim() ?? current.title,
      content: input.content !== undefined ? blankToNull(input.content) : current.content,
      summary: input.summary !== undefined ? blankToNull(input.summary) : current.summary,
      tags: input.tags ?? current.tags,
      project: projectChanged ? nextProject?.name ?? null : current.project,
      module: nextModule,
      todos: input.todos ?? current.todos
    }
    const updated = await api.updateNote(input.name, payload)
    return ok({
      updated: {
        name: updated.name,
        title: updated.title,
        summary: updated.summary,
        project: updated.project,
        module: updated.module,
        todos: updated.todos,
        updatedAt: updated.updatedAt
      }
    })
  }
)

server.registerTool(
  'list_diagrams',
  {
    title: '查询图',
    description:
      '列出个人工作台的 Excalidraw 图（仅摘要，不含 scene）。project 可传项目 name 或标题；' +
      'module 传标签名；todo 传关联待办的 name；keyword 搜标题。',
    inputSchema: {
      keyword: z.string().max(200).optional().describe('按标题搜索'),
      project: z.string().max(200).optional().describe('项目 name 或标题'),
      module: z.string().max(32).optional(),
      todo: z.string().max(64).optional().describe('关联待办 name'),
      limit: z.number().int().min(1).max(100).default(20)
    },
    annotations: { readOnlyHint: true }
  },
  async (input) => {
    const project = await resolveProject(input.project)
    const rows = await api.listDiagrams({
      keyword: input.keyword?.trim() || undefined,
      project: project?.name,
      module: input.module?.trim() || undefined,
      todo: input.todo?.trim() || undefined
    })
    return ok({
      count: Math.min(rows.length, input.limit),
      total: rows.length,
      items: rows.slice(0, input.limit).map(compactDiagram)
    })
  }
)

server.registerTool(
  'get_diagram',
  {
    title: '读取图',
    description: '按 name 读取一张图，返回包括 Excalidraw scene JSON 在内的完整字段。',
    inputSchema: {
      name: z.string().min(1).describe('图 name')
    },
    annotations: { readOnlyHint: true }
  },
  async (input) => ok(await api.getDiagram(input.name))
)

server.registerTool(
  'create_diagram',
  {
    title: '新建图',
    description:
      '新建一张 Excalidraw 图。scene 可省略（空画布），也可传完整 .excalidraw JSON；' +
      'project 可传项目 name 或标题，module 不存在会自动加入项目。',
    inputSchema: {
      title: z.string().min(1).max(200),
      scene: z.string().max(6000000).optional().describe('Excalidraw 场景 JSON，可省略'),
      project: z.string().max(200).optional().describe('项目 name 或标题'),
      module: z.string().max(32).optional(),
      todos: z.array(z.string().min(1).max(64)).max(50).optional()
    }
  },
  async (input) => {
    const project = await resolveProject(input.project)
    const module = blankToNull(input.module)
    if (module && !project) {
      throw new Error('未分类图不能设置标签，请先指定 project。')
    }
    await ensureModule(project, module)
    const created = await api.createDiagram({
      title: input.title.trim(),
      scene: input.scene,
      project: project?.name ?? null,
      module,
      todos: input.todos
    })
    return ok({ created: compactDiagram(created) })
  }
)

server.registerTool(
  'update_diagram',
  {
    title: '更新图',
    description:
      '局部更新图，只传要改的字段。project 传 null 清除项目；module 传 null 清除标签；' +
      'todos 是完整的关联待办 name 列表；scene 不传则不改动画布。',
    inputSchema: {
      name: z.string().min(1).describe('图 name'),
      title: z.string().min(1).max(200).optional(),
      scene: z.string().max(6000000).optional().describe('Excalidraw 场景 JSON；不传不改动'),
      project: z.string().max(200).nullable().optional(),
      module: z.string().max(32).nullable().optional().describe('业务域或分组名，可选'),
      todos: z.array(z.string().min(1).max(64)).max(50).optional()
    }
  },
  async (input) => {
    const current = await api.getDiagram(input.name)
    const projectChanged = input.project !== undefined
    const nextProject = projectChanged
      ? await resolveProject(input.project)
      : input.module !== undefined && current.project
        ? await resolveProject(current.project)
        : undefined
    let nextModule: string | null
    if (input.module !== undefined) {
      nextModule = blankToNull(input.module)
    } else if (projectChanged) {
      nextModule = nextProject && current.module && nextProject.modules.includes(current.module)
        ? current.module
        : null
    } else {
      nextModule = current.module
    }
    const effectiveProject = projectChanged ? nextProject?.name ?? null : current.project
    if (nextModule && !effectiveProject) {
      throw new Error('未分类图不能设置标签，请先指定 project。')
    }
    await ensureModule(nextProject ?? null, nextModule)
    const payload: DiagramUpdatePayload = {}
    if (input.title !== undefined) payload.title = input.title.trim()
    if (input.scene !== undefined) payload.scene = input.scene
    if (projectChanged) payload.project = nextProject?.name ?? null
    if (input.module !== undefined || projectChanged) payload.module = nextModule
    if (input.todos !== undefined) payload.todos = input.todos
    const updated = await api.updateDiagram(input.name, payload)
    return ok({ updated: compactDiagram(updated) })
  }
)

server.registerTool(
  'list_commands',
  {
    title: '查询快捷命令',
    description: '列出个人工作台的快捷命令，可按标题、命令内容、备注、分类或标记过滤。',
    inputSchema: {
      keyword: z.string().max(100).optional(),
      limit: z.number().int().min(1).max(200).optional().default(50)
    },
    annotations: { readOnlyHint: true }
  },
  async ({ keyword, limit }) => {
    const commands = await api.listCommands()
    const needle = keyword?.trim().toLowerCase()
    const matched = needle
      ? commands.filter((command) => [
          command.title,
          command.command,
          command.note ?? '',
          command.category ?? '',
          command.tags.join(' ')
        ].join(' ').toLowerCase().includes(needle))
      : commands
    return ok({
      count: Math.min(matched.length, limit ?? 50),
      total: matched.length,
      items: matched.slice(0, limit ?? 50).map(compactCommand)
    })
  }
)

server.registerTool(
  'search',
  {
    title: '全局搜索',
    description: '在工作台内全局搜索项目、标签/标记、待办、文档、图、API 请求和命令，返回命中的类型与 name。',
    inputSchema: {
      q: z.string().min(1).max(100),
      limit: z.number().int().min(1).max(100).optional().default(30)
    },
    annotations: { readOnlyHint: true }
  },
  async ({ q, limit }) => {
    const result = await api.search(q.trim())
    return ok({
      q: result.q,
      count: Math.min(result.hits.length, limit ?? 30),
      hits: result.hits.slice(0, limit ?? 30)
    })
  }
)

server.registerTool(
  'list_skills',
  {
    title: '查询Skill',
    description:
      '列出工作台Skill 包，返回名称、slug、描述、关联项目与文件数；keyword 搜索名称/描述，project 传项目 name 或标题。',
    inputSchema: {
      keyword: z.string().max(200).optional(),
      project: z.string().max(200).optional().describe('项目 name 或标题'),
      limit: z.number().int().min(1).max(200).optional().default(50)
    },
    annotations: { readOnlyHint: true }
  },
  async ({ keyword, project, limit }) => {
    const projectName = project ? (await resolveProject(project))?.name : undefined
    const skills = await api.listSkills({ keyword: keyword?.trim(), project: projectName })
    return ok({
      count: Math.min(skills.length, limit ?? 50),
      total: skills.length,
      items: skills.slice(0, limit ?? 50)
    })
  }
)

server.registerTool(
  'get_skill',
  {
    title: '读取Skill',
    description:
      '按 name、slug 或标题读取Skill 包。默认只返回 SKILL.md 正文和文件清单（path/size/text）；' +
      '传 file 读单个文件的完整文本；大技能包（如 archify）不要设置 includeFiles，' +
      '否则会把包内所有文件内容一次性塞进上下文。',
    inputSchema: {
      ref: z.string().min(1).max(200).describe('Skill name、slug 或标题'),
      file: z
        .string()
        .max(300)
        .optional()
        .describe('包内文件路径，如 references/repository-authoring.md'),
      includeFiles: z
        .boolean()
        .optional()
        .default(false)
        .describe('是否返回全部文件内容，默认 false')
    },
    annotations: { readOnlyHint: true }
  },
  async ({ ref, file, includeFiles }) => {
    const key = ref.trim()
    const skills = await api.listSkills()
    const match = skills.find((skill) =>
      skill.name === key || skill.slug === key || skill.title === key)
    if (!match) throw new Error(`Skill不存在：${key}`)
    if (file) {
      const detail = await api.getSkill(match.name, false)
      const entry = detail.files.find((item) => item.path === file)
      if (!entry) throw new Error(`Skill 内没有这个文件：${file}`)
      if (!entry.text) throw new Error(`这是二进制文件，不能用 file 读取：${file}`)
      return ok({
        name: detail.name,
        slug: detail.slug,
        path: entry.path,
        size: entry.size,
        content: await api.getSkillFileText(match.name, file)
      })
    }
    const detail = await api.getSkill(match.name, includeFiles === true)
    return ok({
      name: detail.name,
      slug: detail.slug,
      title: detail.title,
      description: detail.description,
      projects: detail.projects,
      tags: detail.tags,
      content: detail.content,
      fileCount: detail.files.length,
      files: detail.files
    })
  }
)

server.registerTool(
  'list_project_skills',
  {
    title: '查询项目Skill',
    description: '列出某个项目关联的Skill 包；project 传项目 name 或标题。',
    inputSchema: {
      project: z.string().min(1).max(200).describe('项目 name 或标题')
    },
    annotations: { readOnlyHint: true }
  },
  async ({ project }) => {
    const current = await resolveProject(project)
    if (!current) throw new Error('请提供项目 name 或标题。')
    return ok({ project: current.name, items: await api.listSkills({ project: current.name }) })
  }
)

server.registerTool(
  'get_project_agents',
  {
    title: '读取项目 AGENTS.md',
    description: '读取某个项目的 AGENTS.md；project 传项目 name 或标题，未填写时返回空内容。',
    inputSchema: {
      project: z.string().min(1).max(200).describe('项目 name 或标题')
    },
    annotations: { readOnlyHint: true }
  },
  async ({ project }) => {
    const current = await resolveProject(project)
    if (!current) throw new Error('请提供项目 name 或标题。')
    return ok(await api.getProjectAgents(current.name))
  }
)

server.registerTool(
  'list_wiki_pages',
  {
    title: '查询项目 Wiki 页',
    description:
      '列出某个项目的 Wiki 页（总览/业务域/流程/状态），返回标题、slug、类型、分组、生成时间与提交；不含 HTML。' +
      'project 传项目 name 或标题。生成前先用它查已有页面，按 slug 覆盖。',
    inputSchema: {
      project: z.string().min(1).max(200).describe('项目 name 或标题')
    },
    annotations: { readOnlyHint: true }
  },
  async ({ project }) => {
    const current = await resolveProject(project)
    if (!current) throw new Error('请提供项目 name 或标题。')
    const pages = await api.listWikiPages(current.name)
    return ok({ project: current.name, count: pages.length, items: pages })
  }
)

server.registerTool(
  'save_wiki_page',
  {
    title: '保存项目 Wiki 页',
    description:
      '按 slug 覆盖保存一页 Wiki 内容（archify HTML 或说明文档 HTML）。同项目同 slug 只会保留一页，' +
      'slug 用 overview、module-<模块>、flow-<流程>。project 传项目 name 或标题。',
    inputSchema: {
      project: z.string().min(1).max(200).describe('项目 name 或标题'),
      slug: z
        .string()
        .min(1)
        .max(64)
        .regex(/^[a-z0-9][a-z0-9._-]*$/, '只能用小写字母、数字、点、下划线和连字符')
        .describe('页面标识，如 overview / module-server / flow-report'),
      title: z.string().min(1).max(200),
      html: z.string().min(1).max(4_000_000).describe('完整 HTML 文件内容'),
      kind: z
        .enum(['overview', 'module', 'flow', 'data', 'schema'])
        .optional()
        .default('module'),
      module: z.string().max(32).nullable().optional().describe('业务域或分组名，可选'),
      summary: z.string().max(1000).nullable().optional().describe('一句话说明覆盖范围与已知空缺'),
      repoId: z.string().max(64).nullable().optional().describe('项目 repos[].id'),
      revision: z.string().max(64).nullable().optional().describe('生成时的提交号')
    }
  },
  async (input) => {
    const current = await resolveProject(input.project)
    if (!current) throw new Error('请提供项目 name 或标题。')
    const saved = await api.saveWikiPage(current.name, input.slug, {
      title: input.title.trim(),
      html: input.html,
      kind: input.kind,
      module: blankToNull(input.module),
      summary: blankToNull(input.summary),
      repo: blankToNull(input.repoId),
      revision: blankToNull(input.revision)
    })
    return ok({ saved })
  }
)

server.registerTool(
  'delete_wiki_page',
  {
    title: '删除项目 Wiki 页',
    description: '按 slug 删除某个项目的一页 Wiki 内容；project 传项目 name 或标题。',
    inputSchema: {
      project: z.string().min(1).max(200).describe('项目 name 或标题'),
      slug: z.string().min(1).max(64)
    }
  },
  async ({ project, slug }) => {
    const current = await resolveProject(project)
    if (!current) throw new Error('请提供项目 name 或标题。')
    await api.deleteWikiPage(current.name, slug)
    return ok({ deleted: slug, project: current.name })
  }
)

const transport = new StdioServerTransport()
await server.connect(transport)
console.error(`personal-workspace-mcp ready: ${BASE_URL}`)
