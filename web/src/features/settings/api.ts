import { API_BASE, ApiError, fetchWithRetry, pageRequest, request } from '../../shared/api'
import type {
  AiTestResult,
  BackupCounts,
  BackupSnapshot,
  WorkspaceSettings
} from './types'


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


export function listBackupSnapshots(): Promise<BackupSnapshot[]> {
  return request('/backup/snapshots')
}


export function createBackupSnapshot(): Promise<BackupSnapshot> {
  return request('/backup/snapshots', { method: 'POST' })
}


export async function downloadBackupSnapshot(snapshot: BackupSnapshot): Promise<void> {
  const response = await fetchWithRetry(
    `${API_BASE}/backup/snapshots/${encodeURIComponent(snapshot.name)}/download`,
    { credentials: 'same-origin', headers: { Accept: 'application/zip' } }
  )
  if (response.status === 401) {
    throw new ApiError(401, 'UNAUTHORIZED', '请先登录')
  }
  if (!response.ok) {
    let message = `下载失败（HTTP ${response.status}），请稍后重试`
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
  const blob = await response.blob()
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = snapshot.filename
  document.body.appendChild(link)
  link.click()
  document.body.removeChild(link)
  window.setTimeout(() => URL.revokeObjectURL(url), 1000)
}


export function restoreBackupSnapshot(
  name: string,
  options: { replace: boolean; backupFirst: boolean }
): Promise<BackupCounts> {
  const query = new URLSearchParams({
    replace: options.replace ? 'true' : 'false',
    backupFirst: options.backupFirst ? 'true' : 'false'
  })
  return request(
    `/backup/snapshots/${encodeURIComponent(name)}/restore?${query.toString()}`,
    { method: 'POST' }
  )
}


export function deleteBackupSnapshot(name: string): Promise<void> {
  return request(`/backup/snapshots/${encodeURIComponent(name)}?confirm=true`, {
    method: 'DELETE'
  })
}


export interface AuthUser {
  username: string
  displayName: string
  role: 'admin' | 'member'
  avatar?: string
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


export function updateProfile(displayName?: string, avatar?: string): Promise<AuthUser> {
  const payload: { displayName?: string; avatar?: string } = {}
  if (displayName !== undefined) payload.displayName = displayName
  if (avatar !== undefined) payload.avatar = avatar
  return authRequest('/auth/profile', {
    method: 'PATCH',
    body: JSON.stringify(payload)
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


export interface BackupLocalFolderExport {
  blob: Blob
  localFolders: number
  skipped: number
}


export function exportBackupWithLocalFolders(payload: {
  notebookFolder?: string | null
  files: { path: string; file: File }[]
}): Promise<BackupLocalFolderExport> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open('POST', `${API_BASE}/backup/export`)
    xhr.responseType = 'blob'
    const rejectFromErrorBody = (status: number, body: Blob | null): void => {
      const fallback = new ApiError(status, `HTTP_${status}`, '导出失败，请稍后重试')
      if (!body) {
        reject(fallback)
        return
      }
      body.text().then((text) => {
        try {
          const parsed = JSON.parse(text) as { error?: { code?: string; message?: string } }
          reject(new ApiError(
            status,
            parsed.error?.code ?? `HTTP_${status}`,
            parsed.error?.message ?? '导出失败，请稍后重试'
          ))
        } catch {
          reject(fallback)
        }
      }).catch(() => reject(fallback))
    }
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve({
          blob: xhr.response as Blob,
          localFolders: Number(xhr.getResponseHeader('X-Local-Folders') || '0'),
          skipped: Number(xhr.getResponseHeader('X-Local-Folders-Skipped') || '0')
        })
        return
      }
      if (xhr.status === 401) {
        reject(new ApiError(401, 'UNAUTHORIZED', '请先登录'))
        return
      }
      rejectFromErrorBody(xhr.status, xhr.response instanceof Blob ? xhr.response : null)
    }
    xhr.onerror = () => reject(new ApiError(0, 'NETWORK', '网络错误，请稍后重试'))
    xhr.onabort = () => reject(new ApiError(0, 'ABORTED', '导出已取消'))
    const form = new FormData()
    form.append('includeProjectFolders', 'true')
    if (payload.notebookFolder) form.append('notebookFolder', payload.notebookFolder)
    for (const item of payload.files) form.append('localFiles', item.file, item.path)
    xhr.send(form)
  })
}
