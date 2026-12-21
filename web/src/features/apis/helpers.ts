import type { ProjectEnvironment } from '../projects/types'
import type {
  ApiAuthConfig,
  ApiBodyType,
  ApiFormField,
  ApiKeyValue,
  ApiMethod,
  ApiRequestDocs
} from './types'

export const API_METHODS: ApiMethod[] = [
  'GET',
  'POST',
  'PUT',
  'PATCH',
  'DELETE',
  'HEAD',
  'OPTIONS'
]

export const API_BODY_TYPES: { value: ApiBodyType; label: string }[] = [
  { value: 'none', label: '无' },
  { value: 'json', label: 'JSON' },
  { value: 'text', label: '文本' },
  { value: 'form-data', label: 'FormData' }
]

export const API_AUTH_TYPES: { value: ApiAuthConfig['type']; label: string }[] = [
  { value: 'environment', label: '跟随环境' },
  { value: 'none', label: '无' },
  { value: 'bearer', label: 'Bearer Token' },
  { value: 'basic', label: 'Basic Auth' },
  { value: 'apiKey', label: 'API Key' }
]

export function blankAuth(): ApiAuthConfig {
  return {
    type: 'environment',
    token: '',
    username: '',
    password: '',
    key: '',
    value: '',
    location: 'header'
  }
}

export function copyAuth(auth?: ApiAuthConfig | null): ApiAuthConfig {
  return {
    type: auth?.type ?? 'environment',
    token: auth?.token ?? '',
    username: auth?.username ?? '',
    password: auth?.password ?? '',
    key: auth?.key ?? '',
    value: auth?.value ?? '',
    location: auth?.location === 'query' ? 'query' : 'header'
  }
}

export function cleanAuth(auth: ApiAuthConfig): ApiAuthConfig {
  return {
    type: auth.type,
    token: auth.token.trim(),
    username: auth.username.trim(),
    password: auth.password.trim(),
    key: auth.key.trim(),
    value: auth.value.trim(),
    location: auth.location
  }
}

export function copyRows(items: ApiKeyValue[] | null | undefined): ApiKeyValue[] {
  return (items ?? []).map((item) => ({
    key: item.key ?? '',
    value: item.value ?? '',
    enabled: item.enabled !== false,
    description: item.description ?? '',
    ...(item.location === 'path' ? { location: 'path' as const } : {})
  }))
}

export function cleanRows(items: ApiKeyValue[]): ApiKeyValue[] {
  return items
    .filter((item) => item.key.trim() || item.value)
    .map((item) => ({
      key: item.key.trim(),
      value: item.value,
      enabled: item.enabled,
      description: (item.description ?? '').trim(),
      ...(item.location === 'path' ? { location: 'path' as const } : {})
    }))
}

const PATH_PARAM_PATTERN = /(?<!\{)\{\s*([^{}\s/]+)\s*\}(?!\})/g

function splitUrlTail(rawUrl: string): [string, string] {
  const index = rawUrl.search(/[?#]/)
  return index < 0 ? [rawUrl, ''] : [rawUrl.slice(0, index), rawUrl.slice(index)]
}

export function extractPathParamNames(rawUrl: string): string[] {
  const [pathPart] = splitUrlTail(rawUrl)
  const names: string[] = []
  PATH_PARAM_PATTERN.lastIndex = 0
  let match: RegExpExecArray | null
  while ((match = PATH_PARAM_PATTERN.exec(pathPart)) !== null) {
    const name = match[1]
    if (name && !names.includes(name)) names.push(name)
  }
  return names
}

export function substitutePathParams(
  rawUrl: string,
  values: Record<string, string>
): string {
  const [pathPart, tail] = splitUrlTail(rawUrl)
  const replaced = pathPart.replace(PATH_PARAM_PATTERN, (match, name: string) => {
    if (!Object.prototype.hasOwnProperty.call(values, name)) return match
    const value = values[name].trim()
    if (!value) return match
    return encodeURIComponent(value)
  })
  return replaced + tail
}

export function copyFormFields(items: ApiFormField[] | null | undefined): ApiFormField[] {
  return (items ?? []).map((item) => ({
    key: item.key ?? '',
    value: item.value ?? '',
    enabled: item.enabled !== false,
    kind: item.kind === 'file' ? 'file' : 'text',
    description: item.description ?? ''
  }))
}

export function cleanFormFields(items: ApiFormField[]): ApiFormField[] {
  return items
    .filter((item) => item.key.trim() || item.value)
    .map((item) => ({
      key: item.key.trim(),
      value: item.value,
      enabled: item.enabled,
      kind: item.kind === 'file' ? 'file' : 'text',
      description: (item.description ?? '').trim()
    }))
}

export function blankDocs(): ApiRequestDocs {
  return {
    description: '',
    parameters: [],
    body: null,
    responses: []
  }
}

export interface VariableContext {
  base: string
  variables: Record<string, string>
}

export function variableContext(
  environments: ProjectEnvironment[],
  environmentName: string | null | undefined
): VariableContext {
  const environment = environments.find((item) => item.name === environmentName)
    ?? environments.find((item) => item.url.trim())
  const base = (environment?.url ?? '').trim().replace(/\/+$/, '')
  const variables: Record<string, string> = {}
  if (base) variables.baseUrl = base
  for (const item of environment?.variables ?? []) {
    const key = item.key.trim()
    if (key) variables[key] = item.value ?? ''
  }
  return { base, variables }
}

export function resolveVariables(
  text: string,
  context: VariableContext
): { text: string; missing: string[] } {
  const missing = new Set<string>()
  const resolved = text.replace(/\{\{\s*([^{}\s]+)\s*\}\}/g, (match, key: string) => {
    if (Object.prototype.hasOwnProperty.call(context.variables, key)) {
      return context.variables[key]
    }
    missing.add(key)
    return match
  })
  return { text: resolved, missing: [...missing] }
}

export function usesEnvironment(rawUrl: string): boolean {
  const url = rawUrl.trim()
  return url.startsWith('/') || /\{\{\s*baseUrl\s*\}\}/i.test(url)
}

export function resolveRequestUrl(
  rawUrl: string,
  environments: ProjectEnvironment[],
  environmentName: string | null | undefined,
  emptyMessage = '请输入请求 URL'
): string {
  const url = rawUrl.trim()
  if (!url) throw new Error(emptyMessage)
  const context = variableContext(environments, environmentName)
  const usesBase = usesEnvironment(url)
  if (usesBase && !context.base) {
    throw new Error('项目未配置环境 URL，请先在项目设置里填写')
  }
  const result = resolveVariables(url, context)
  if (result.missing.length) {
    throw new Error(`未定义变量：${result.missing.join('、')}`)
  }
  if (url.startsWith('/')) {
    return `${context.base}/${result.text.replace(/^\/+/, '')}`
  }
  return result.text
}

export function resolveEnvironmentUrl(
  rawUrl: string,
  environments: ProjectEnvironment[],
  environmentName: string | null | undefined,
  emptyMessage = '请输入请求 URL'
): string {
  return resolveRequestUrl(rawUrl, environments, environmentName, emptyMessage)
}

export function setHeaderValue(
  headers: ApiKeyValue[],
  key: string,
  value: string
): ApiKeyValue[] {
  const lowered = key.toLowerCase()
  return [
    ...headers.filter((item) => item.key.trim().toLowerCase() !== lowered),
    { key, value, enabled: true }
  ]
}

export function setParamValue(
  params: ApiKeyValue[],
  key: string,
  value: string
): ApiKeyValue[] {
  return [
    ...params.filter((item) => item.key.trim() !== key),
    { key, value, enabled: true }
  ]
}

export function base64FromBytes(bytes: Uint8Array): string {
  let binary = ''
  const chunk = 0x8000
  for (let index = 0; index < bytes.length; index += chunk) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunk))
  }
  return btoa(binary)
}

export function base64Utf8(text: string): string {
  return base64FromBytes(new TextEncoder().encode(text))
}

export function deriveTitle(method: ApiMethod, rawUrl: string): string {
  const url = rawUrl.trim()
  try {
    const parsed = new URL(url)
    const path = parsed.pathname === '/' ? '' : parsed.pathname
    return `${method} ${path || parsed.host}`.slice(0, 200)
  } catch {
    return `${method} ${url || '请求'}`.slice(0, 200)
  }
}

export function formatBytes(bytes: number): string {
  if (!Number.isFinite(bytes) || bytes < 0) return '0 B'
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(2)} MB`
}

export function findHeader(headers: { key: string; value: string }[], name: string): string {
  const lowered = name.toLowerCase()
  return headers.find((item) => item.key.toLowerCase() === lowered)?.value ?? ''
}

export function methodBadgeClass(method: string): string {
  switch (method.toUpperCase()) {
    case 'GET':
      return 'bg-[#059669]/10 text-[#047857] dark:bg-[#34d399]/15 dark:text-[#6ee7b7]'
    case 'POST':
      return 'bg-[#d97706]/10 text-[#b45309] dark:bg-[#fbbf24]/15 dark:text-[#fcd34d]'
    case 'PUT':
      return 'bg-[#2563eb]/10 text-[#1d4ed8] dark:bg-[#60a5fa]/15 dark:text-[#93c5fd]'
    case 'PATCH':
      return 'bg-[#7c3aed]/10 text-[#6d28d9] dark:bg-[#a78bfa]/15 dark:text-[#c4b5fd]'
    case 'DELETE':
      return 'bg-[#dc2626]/10 text-[#b91c1c] dark:bg-[#f87171]/15 dark:text-[#fca5a5]'
    default:
      return 'bg-black/[0.06] text-[#52525b] dark:bg-white/[0.10] dark:text-[#a1a1a1]'
  }
}

export function methodTextClass(method: string): string {
  switch (method.toUpperCase()) {
    case 'GET':
      return 'text-[#047857] dark:text-[#6ee7b7]'
    case 'POST':
      return 'text-[#b45309] dark:text-[#fcd34d]'
    case 'PUT':
      return 'text-[#1d4ed8] dark:text-[#93c5fd]'
    case 'PATCH':
      return 'text-[#6d28d9] dark:text-[#c4b5fd]'
    case 'DELETE':
      return 'text-[#b91c1c] dark:text-[#fca5a5]'
    default:
      return 'text-[#52525b] dark:text-[#a1a1a1]'
  }
}

export function statusBadgeClass(statusCode: number): string {
  if (statusCode >= 200 && statusCode < 300) {
    return 'bg-[#059669]/10 text-[#047857] dark:bg-[#34d399]/15 dark:text-[#6ee7b7]'
  }
  if (statusCode >= 300 && statusCode < 400) {
    return 'bg-[#d97706]/10 text-[#b45309] dark:bg-[#fbbf24]/15 dark:text-[#fcd34d]'
  }
  if (statusCode >= 400) {
    return 'bg-[#dc2626]/10 text-[#b91c1c] dark:bg-[#f87171]/15 dark:text-[#fca5a5]'
  }
  return 'bg-black/[0.06] text-[#52525b] dark:bg-white/[0.10] dark:text-[#a1a1a1]'
}
