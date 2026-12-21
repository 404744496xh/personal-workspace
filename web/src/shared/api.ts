import type { SearchResponse } from './types'


export const API_BASE = '/api/v1'


const RETRYABLE_STATUSES = new Set([502, 503, 504, 520, 521, 522, 523, 524])


const GET_ATTEMPTS = 3


const GET_TIMEOUT_MS = 20_000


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


function delay(ms: number): Promise<void> {
  return new Promise((resolve) => window.setTimeout(resolve, ms))
}


export async function fetchWithRetry(url: string, init: RequestInit): Promise<Response> {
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


export async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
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


export function workspaceCsrfToken(): string {
  return document.getElementById('workspace-app')?.dataset.csrf ?? ''
}


export async function pageRequest<T>(path: string, init: RequestInit = {}): Promise<T> {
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


export interface AttachmentUpload {
  id: string
  url: string
  filename: string
  contentType: string
  size: number
  textStatus: string
}


interface PresignResponse {
  mode: 'existing' | 'direct' | 'proxy'
  url?: string | null
  uploadUrl?: string | null
  method?: string
  headers?: Record<string, string>
  token?: string | null
  expiresIn?: number
  attachment?: AttachmentUpload | null
}


async function sha256Hex(file: File): Promise<string | null> {
  if (!crypto?.subtle) return null
  try {
    const digest = await crypto.subtle.digest('SHA-256', await file.arrayBuffer())
    return Array.from(new Uint8Array(digest))
      .map((byte) => byte.toString(16).padStart(2, '0'))
      .join('')
  } catch {
    return null
  }
}


function proxyUpload(file: File): Promise<AttachmentUpload> {
  const form = new FormData()
  form.append('file', file)
  return request('/attachments', { method: 'POST', body: form })
}


export async function uploadAttachment(file: File): Promise<AttachmentUpload> {
  const digest = file.size > 0 ? await sha256Hex(file) : null
  if (!digest) return proxyUpload(file)
  let presign: PresignResponse
  try {
    presign = await request<PresignResponse>('/attachments/presign', {
      method: 'POST',
      body: JSON.stringify({
        filename: file.name || 'attachment',
        contentType: file.type || 'application/octet-stream',
        size: file.size,
        sha256: digest
      })
    })
  } catch (err) {
    // 旧后端没有 presign 接口时回退到服务端代理上传
    if (err instanceof ApiError && (err.status === 404 || err.status === 405)) {
      return proxyUpload(file)
    }
    throw err
  }
  if (presign.mode === 'existing' && presign.attachment) return presign.attachment
  if (presign.mode === 'direct' && presign.uploadUrl && presign.token) {
    try {
      const response = await fetch(presign.uploadUrl, {
        method: presign.method ?? 'PUT',
        headers: presign.headers ?? { 'Content-Type': file.type || 'application/octet-stream' },
        body: file
      })
      if (!response.ok) return proxyUpload(file)
    } catch {
      // 对象存储 CORS/网络不可达时回退代理上传
      return proxyUpload(file)
    }
    return request<AttachmentUpload>('/attachments/complete', {
      method: 'POST',
      body: JSON.stringify({ token: presign.token })
    })
  }
  return proxyUpload(file)
}


export function uploadImage(file: File): Promise<{ url: string }> {
  return uploadAttachment(file)
}


export function searchWorkspace(keyword: string): Promise<SearchResponse> {
  const query = new URLSearchParams({ q: keyword })
  return request(`/search?${query.toString()}`)
}
