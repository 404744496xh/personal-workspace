import { API_BASE, ApiError, fetchWithRetry, request } from '../../shared/api'
import type { NotebookFolder, NotebookImportResult, NotebookTree } from './types'


export function getNotebookTree(): Promise<NotebookTree> {
  return request('/notebook/tree')
}


export function createNotebookFolder(payload: {
  title: string
  parentId?: string | null
}): Promise<NotebookFolder> {
  return request('/notebook/folders', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}


export function updateNotebookFolder(
  id: string,
  payload: { title?: string; parentId?: string | null }
): Promise<NotebookFolder> {
  return request(`/notebook/folders/${encodeURIComponent(id)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}


export function deleteNotebookFolder(id: string): Promise<void> {
  return request(`/notebook/folders/${encodeURIComponent(id)}?confirm=true`, {
    method: 'DELETE'
  })
}


export function moveNotebookItem(
  kind: 'note' | 'diagram',
  name: string,
  folderId: string | null
): Promise<{ kind: 'note' | 'diagram'; name: string; folderId: string | null }> {
  return request(`/notebook/items/${kind}/${encodeURIComponent(name)}`, {
    method: 'PUT',
    body: JSON.stringify({ folderId })
  })
}


export function importNotebookFile(
  file: File,
  folderId?: string | null
): Promise<NotebookImportResult> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    const query = folderId ? `?folderId=${encodeURIComponent(folderId)}` : ''
    xhr.open('POST', `${API_BASE}/notebook/import${query}`)
    xhr.responseType = 'json'
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) {
        resolve(xhr.response as NotebookImportResult)
        return
      }
      const body = xhr.response as { error?: { code?: string; message?: string } } | null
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


async function fetchBlob(path: string, accept: string): Promise<Blob> {
  const response = await fetchWithRetry(`${API_BASE}${path}`, {
    credentials: 'same-origin',
    headers: { Accept: accept }
  })
  if (response.status === 401) {
    throw new ApiError(401, 'UNAUTHORIZED', '请先登录')
  }
  if (!response.ok) {
    let message = `导出失败（HTTP ${response.status}），请稍后重试`
    let code = `HTTP_${response.status}`
    try {
      const body = await response.json()
      if (body?.error?.message) message = body.error.message
      if (body?.error?.code) code = body.error.code
    } catch {
      // Keep the status hint when the response is not JSON.
    }
    throw new ApiError(response.status, code, message)
  }
  return response.blob()
}


export function exportNotebookZip(): Promise<Blob> {
  return fetchBlob('/notebook/export', 'application/zip')
}


export function exportNotebookItem(kind: 'note' | 'diagram', name: string): Promise<Blob> {
  return fetchBlob(
    `/notebook/export/${kind}/${encodeURIComponent(name)}`,
    kind === 'note' ? 'text/markdown' : 'application/json'
  )
}
