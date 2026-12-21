import { request } from '../../shared/api'
import type { Diagram, DiagramPayload, DiagramPurpose, DiagramSummary, DiagramUpdatePayload } from './types'


export function listDiagrams(
  params: { keyword?: string; project?: string; module?: string; todo?: string; purpose?: DiagramPurpose } = {}
): Promise<DiagramSummary[]> {
  const search = new URLSearchParams()
  if (params.keyword?.trim()) search.set('keyword', params.keyword.trim())
  if (params.project) search.set('project', params.project)
  if (params.module) search.set('module', params.module)
  if (params.todo) search.set('todo', params.todo)
  if (params.purpose) search.set('purpose', params.purpose)
  const query = search.toString()
  return request(query ? `/diagrams?${query}` : '/diagrams')
}


export function getDiagram(name: string): Promise<Diagram> {
  return request(`/diagrams/${encodeURIComponent(name)}`)
}


export function createDiagram(payload: DiagramPayload): Promise<Diagram> {
  return request('/diagrams', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}


export function updateDiagram(
  name: string,
  payload: DiagramUpdatePayload
): Promise<Diagram> {
  return request(`/diagrams/${encodeURIComponent(name)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}


export function deleteDiagram(name: string): Promise<void> {
  return request(`/diagrams/${encodeURIComponent(name)}?confirm=true`, {
    method: 'DELETE'
  })
}
