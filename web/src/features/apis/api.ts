import { request } from '../../shared/api'
import type {
  ApiAiChatMessage,
  ApiAiChatResponse,
  ApiAiContext,
  ApiHistoryDetail,
  ApiHistorySummary,
  ApiRequest,
  ApiRequestPayload,
  ApiRequestSummary,
  ApiResponse,
  ApiSendPayload,
  SwaggerImportPayload,
  SwaggerImportResult
} from './types'


export function listApis(
  params: { keyword?: string; project?: string } = {}
): Promise<ApiRequestSummary[]> {
  const search = new URLSearchParams()
  if (params.keyword?.trim()) search.set('keyword', params.keyword.trim())
  if (params.project) search.set('project', params.project)
  const query = search.toString()
  return request(query ? `/apis?${query}` : '/apis')
}


export function getApi(name: string): Promise<ApiRequest> {
  return request(`/apis/${encodeURIComponent(name)}`)
}


export function createApi(payload: ApiRequestPayload): Promise<ApiRequest> {
  return request('/apis', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}


export function updateApi(name: string, payload: ApiRequestPayload): Promise<ApiRequest> {
  return request(`/apis/${encodeURIComponent(name)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}


export function deleteApi(name: string): Promise<void> {
  return request(`/apis/${encodeURIComponent(name)}?confirm=true`, {
    method: 'DELETE'
  })
}


export function sendApi(payload: ApiSendPayload): Promise<ApiResponse> {
  return request('/apis/send', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}


export function importSwagger(payload: SwaggerImportPayload): Promise<SwaggerImportResult> {
  return request('/apis/swagger/import', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}


export function listHistory(
  params: { keyword?: string; project?: string; limit?: number } = {}
): Promise<ApiHistorySummary[]> {
  const search = new URLSearchParams()
  if (params.keyword?.trim()) search.set('keyword', params.keyword.trim())
  if (params.project) search.set('project', params.project)
  if (params.limit) search.set('limit', String(params.limit))
  const query = search.toString()
  return request(query ? `/apis/history?${query}` : '/apis/history')
}


export function getHistory(name: string): Promise<ApiHistoryDetail> {
  return request(`/apis/history/${encodeURIComponent(name)}`)
}


export function deleteHistory(name: string): Promise<void> {
  return request(`/apis/history/${encodeURIComponent(name)}?confirm=true`, {
    method: 'DELETE'
  })
}


export function clearHistory(): Promise<void> {
  return request('/apis/history?confirm=true', { method: 'DELETE' })
}


export function chatApiAssistant(payload: {
  messages: ApiAiChatMessage[]
  context: ApiAiContext
}): Promise<ApiAiChatResponse> {
  return request('/apis/ai/chat', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}
