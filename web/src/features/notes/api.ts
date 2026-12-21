import { ApiError, pageRequest, request } from '../../shared/api'
import type {
  AiEditResult,
  AiImportResponse,
  Note,
  NotePayload,
  NotePurpose,
  NoteSummary,
  NoteTemplate,
  NoteTemplateResponse
} from './types'


export function listNotes(keyword?: string, purpose?: NotePurpose): Promise<NoteSummary[]> {
  const search = new URLSearchParams()
  const term = keyword?.trim()
  if (term) search.set('keyword', term)
  if (purpose) search.set('purpose', purpose)
  const query = search.toString()
  return request(query ? `/notes?${query}` : '/notes')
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


export function aiEditNote(payload: {
  title?: string
  content: string
  instruction: string
  note?: string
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




export function deleteNote(name: string): Promise<void> {
  return request(`/notes/${encodeURIComponent(name)}?confirm=true`, {
    method: 'DELETE'
  })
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
  // 页面渲染时注入的 CSRF token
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
