import { messageOf } from '../../shared/utils'
import type {
  EnvironmentAuthConfig,
  EnvironmentAutoLoginConfig,
  ProjectEnvironment
} from '../projects/types'
import { sendApi } from './api'
import { resolveRequestUrl, resolveVariables, variableContext } from './helpers'
import type { ApiAuthConfig, ApiResponse } from './types'

export interface EffectiveAuth {
  type: 'none' | 'bearer' | 'basic' | 'apiKey'
  token: string
  username: string
  password: string
  key: string
  value: string
  location: 'header' | 'query'
  inherited: boolean
  autoLogin: EnvironmentAutoLoginConfig | null
}

function emptyEffective(inherited: boolean): EffectiveAuth {
  return {
    type: 'none',
    token: '',
    username: '',
    password: '',
    key: '',
    value: '',
    location: 'header',
    inherited,
    autoLogin: null
  }
}

export function resolveEffectiveAuth(
  auth: ApiAuthConfig,
  environment: ProjectEnvironment | null | undefined
): EffectiveAuth {
  if (auth.type === 'environment') {
    const envAuth: EnvironmentAuthConfig | undefined = environment?.auth
    if (!envAuth || envAuth.type === 'none') return emptyEffective(true)
    return {
      type: envAuth.type,
      token: envAuth.token,
      username: envAuth.username,
      password: envAuth.password,
      key: envAuth.key,
      value: envAuth.value,
      location: envAuth.location,
      inherited: true,
      autoLogin: envAuth.autoLogin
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

export function usesAutoEnvironmentToken(auth: EffectiveAuth): boolean {
  return auth.inherited && auth.type === 'bearer' && auth.autoLogin?.enabled === true
}

interface CachedToken {
  accessToken: string
  refreshToken: string
  expiresAt: number | null
  fingerprint: string
}

function storageKey(projectName: string, envName: string): string {
  return `workspace:api-env-token:${projectName}:${envName}`
}

function environmentFingerprint(env: ProjectEnvironment): string {
  return JSON.stringify({
    url: env.url,
    variables: env.variables ?? [],
    auth: env.auth ?? null
  })
}

function readCachedToken(projectName: string, env: ProjectEnvironment): CachedToken | null {
  try {
    const raw = localStorage.getItem(storageKey(projectName, env.name))
    if (!raw) return null
    const parsed = JSON.parse(raw) as Partial<CachedToken> | null
    if (!parsed || typeof parsed !== 'object') return null
    if (parsed.fingerprint !== environmentFingerprint(env)) {
      localStorage.removeItem(storageKey(projectName, env.name))
      return null
    }
    return {
      accessToken: typeof parsed.accessToken === 'string' ? parsed.accessToken : '',
      refreshToken: typeof parsed.refreshToken === 'string' ? parsed.refreshToken : '',
      expiresAt: typeof parsed.expiresAt === 'number' ? parsed.expiresAt : null,
      fingerprint: parsed.fingerprint
    }
  } catch {
    return null
  }
}

function writeCachedToken(
  projectName: string,
  env: ProjectEnvironment,
  token: Omit<CachedToken, 'fingerprint'>
): void {
  try {
    const payload: CachedToken = {
      ...token,
      fingerprint: environmentFingerprint(env)
    }
    localStorage.setItem(storageKey(projectName, env.name), JSON.stringify(payload))
  } catch {
    // localStorage 不可用时仍允许本次登录拿到的 Token 本次发送使用
  }
}

export function clearEnvironmentTokenCache(projectName: string, envName: string): void {
  try {
    localStorage.removeItem(storageKey(projectName, envName))
  } catch {
    // ignore storage errors
  }
}

function tokenExpiresAt(token: string): number | null {
  const parts = token.split('.')
  if (parts.length < 2) return null
  try {
    const base64 = parts[1].replace(/-/g, '+').replace(/_/g, '/')
    const padded = base64 + '='.repeat((4 - (base64.length % 4)) % 4)
    const payload = JSON.parse(atob(padded)) as { exp?: unknown }
    return typeof payload.exp === 'number' && Number.isFinite(payload.exp)
      ? payload.exp * 1000
      : null
  } catch {
    return null
  }
}

function valueAtPath(data: unknown, path: string): unknown {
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

function tokenValueAt(data: unknown, path: string): string {
  const value = valueAtPath(data, path)
  if (typeof value === 'string') return value.trim()
  if (typeof value === 'number') return String(value)
  return ''
}

function errorMessageOfResponse(response: ApiResponse, label: string): string {
  const raw = response.body.trim()
  if (raw) {
    try {
      const parsed = JSON.parse(raw) as Record<string, unknown>
      const detail = parsed.detail ?? parsed.message ?? parsed.error
      if (typeof detail === 'string' && detail.trim()) {
        return `${label}失败（HTTP ${response.statusCode}）：${detail.trim()}`
      }
    } catch {
      // keep raw body preview
    }
    return `${label}失败（HTTP ${response.statusCode}）：${raw.slice(0, 200)}`
  }
  return `${label}失败（HTTP ${response.statusCode}）`
}

async function callTokenEndpoint(
  env: ProjectEnvironment,
  rawUrl: string,
  bodyTemplate: string,
  extraVariables: Record<string, string>,
  label: string
): Promise<unknown> {
  const context = variableContext([env], env.name)
  const variables = { ...context.variables, ...extraVariables }
  const url = resolveRequestUrl(rawUrl, [env], env.name, `${label}地址不能为空`)
  const bodyResult = resolveVariables(bodyTemplate, { ...context, variables })
  if (bodyResult.missing.length) {
    throw new Error(`未定义变量：${bodyResult.missing.join('、')}`)
  }
  const body = bodyResult.text.trim()
  const response = await sendApi({
    method: 'POST',
    url,
    params: [],
    headers: [],
    bodyType: body ? 'json' : 'none',
    body,
    skipHistory: true
  })
  if (response.statusCode < 200 || response.statusCode >= 300) {
    throw new Error(errorMessageOfResponse(response, label))
  }
  try {
    return JSON.parse(response.body) as unknown
  } catch {
    throw new Error(`${label}响应不是 JSON`)
  }
}

export interface EnsureTokenOptions {
  projectName: string
  environment: ProjectEnvironment
  forceRefresh?: boolean
  forceLogin?: boolean
}

export async function ensureEnvironmentToken({
  projectName,
  environment,
  forceRefresh = false,
  forceLogin = false
}: EnsureTokenOptions): Promise<string> {
  const auto = environment.auth?.autoLogin
  if (!environment.auth || environment.auth.type !== 'bearer' || !auto?.enabled) {
    throw new Error('当前环境未启用自动获取 Token')
  }
  const cached = readCachedToken(projectName, environment)
  const now = Date.now()
  const skew = 5000
  if (
    !forceRefresh
    && !forceLogin
    && cached?.accessToken
    && (cached.expiresAt == null || cached.expiresAt - skew > now)
  ) {
    return cached.accessToken
  }

  let refreshError: unknown = null
  if (!forceLogin && cached?.refreshToken && auto.refreshUrl) {
    try {
      const payload = await callTokenEndpoint(
        environment,
        auto.refreshUrl,
        auto.refreshBody,
        { refreshToken: cached.refreshToken },
        '刷新 Token'
      )
      const tokenPath = auto.tokenPath.trim() || 'access'
      const accessToken = tokenValueAt(payload, tokenPath)
      if (!accessToken) throw new Error(`刷新 Token 响应缺少 ${tokenPath}`)
      const refreshPath = auto.refreshTokenPath.trim()
      const refreshToken = refreshPath ? tokenValueAt(payload, refreshPath) : ''
      writeCachedToken(projectName, environment, {
        accessToken,
        refreshToken: refreshToken || cached.refreshToken,
        expiresAt: tokenExpiresAt(accessToken)
      })
      return accessToken
    } catch (err) {
      refreshError = err
    }
  }

  if (!auto.loginUrl) {
    if (refreshError) {
      throw new Error(`刷新 Token 失败：${messageOf(refreshError)}；且未配置登录地址`)
    }
    throw new Error('环境未配置自动登录地址')
  }

  try {
    const payload = await callTokenEndpoint(
      environment,
      auto.loginUrl,
      auto.loginBody,
      {},
      '自动登录'
    )
    const tokenPath = auto.tokenPath.trim() || 'access'
    const accessToken = tokenValueAt(payload, tokenPath)
    if (!accessToken) throw new Error(`登录响应缺少 ${tokenPath}`)
    const refreshPath = auto.refreshTokenPath.trim()
    const refreshToken = refreshPath ? tokenValueAt(payload, refreshPath) : ''
    writeCachedToken(projectName, environment, {
      accessToken,
      refreshToken,
      expiresAt: tokenExpiresAt(accessToken)
    })
    return accessToken
  } catch (err) {
    const loginMessage = messageOf(err)
    if (refreshError) {
      throw new Error(
        `刷新 Token 失败（${messageOf(refreshError)}），重新登录失败（${loginMessage}）`
      )
    }
    throw new Error(`自动登录失败：${loginMessage}`)
  }
}
