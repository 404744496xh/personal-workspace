import { API_BASE, request } from '../../shared/api'
import type { Skill, SkillImportResult, SkillPayload, SkillSummary } from './types'


export function listSkills(params: { keyword?: string; project?: string } = {}): Promise<SkillSummary[]> {
  const search = new URLSearchParams()
  if (params.keyword?.trim()) search.set('keyword', params.keyword.trim())
  if (params.project) search.set('project', params.project)
  const query = search.toString()
  return request(query ? `/skills?${query}` : '/skills')
}


export function getSkill(name: string): Promise<Skill> {
  return request(`/skills/${encodeURIComponent(name)}`)
}


export function createSkill(payload: SkillPayload): Promise<Skill> {
  return request('/skills', { method: 'POST', body: JSON.stringify(payload) })
}


export function updateSkill(name: string, payload: SkillPayload): Promise<Skill> {
  return request(`/skills/${encodeURIComponent(name)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}


export function updateSkillProjects(name: string, projects: string[]): Promise<Skill> {
  return request(`/skills/${encodeURIComponent(name)}/projects`, {
    method: 'PUT',
    body: JSON.stringify({ projects })
  })
}


export function deleteSkill(name: string): Promise<void> {
  return request(`/skills/${encodeURIComponent(name)}?confirm=true`, { method: 'DELETE' })
}


export function importSkillZip(file: File, overwrite = false): Promise<SkillImportResult> {
  const form = new FormData()
  form.append('file', file)
  const query = overwrite ? '?overwrite=true' : ''
  return request(`/skills${query}`, { method: 'POST', body: form })
}


export function skillZipUrl(name: string): string {
  return `${API_BASE}/skills/${encodeURIComponent(name)}/download`
}


export function skillFileUrl(name: string, path: string): string {
  return `${API_BASE}/skills/${encodeURIComponent(name)}/file?path=${encodeURIComponent(path)}`
}
