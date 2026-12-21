import { API_BASE, request } from '../../shared/api'
import type { WikiGenerateMode, WikiJob, WikiPageSummary, WikiStatus } from './types'


export function listProjectWiki(name: string): Promise<WikiPageSummary[]> {
  return request(`/projects/${encodeURIComponent(name)}/wiki`)
}


export function deleteProjectWiki(name: string, slug: string): Promise<void> {
  return request(
    `/projects/${encodeURIComponent(name)}/wiki/${encodeURIComponent(slug)}?confirm=true`,
    { method: 'DELETE' }
  )
}


export function projectWikiRawUrl(name: string, slug: string): string {
  return `${API_BASE}/projects/${encodeURIComponent(name)}/wiki/${encodeURIComponent(slug)}/raw`
}


export function generateProjectWiki(
  name: string,
  repoId?: string | null,
  mode: WikiGenerateMode = 'full'
): Promise<WikiJob> {
  return request(`/projects/${encodeURIComponent(name)}/wiki/generate`, {
    method: 'POST',
    body: JSON.stringify({ repoId: repoId || null, mode })
  })
}


export function getProjectWikiStatus(name: string, repoId?: string | null): Promise<WikiStatus> {
  const query = repoId ? `?repo=${encodeURIComponent(repoId)}` : ''
  return request(`/projects/${encodeURIComponent(name)}/wiki/status${query}`)
}


export function getLatestWikiJob(name: string): Promise<WikiJob | null> {
  return request(`/projects/${encodeURIComponent(name)}/wiki/jobs/latest`)
}


export function cancelProjectWikiJob(name: string, jobId: string): Promise<WikiJob> {
  return request(
    `/projects/${encodeURIComponent(name)}/wiki/jobs/${encodeURIComponent(jobId)}/cancel`,
    { method: 'POST' }
  )
}


export function retryFailedProjectWikiJob(name: string, jobId: string): Promise<WikiJob> {
  return request(
    `/projects/${encodeURIComponent(name)}/wiki/jobs/${encodeURIComponent(jobId)}/retry-failed`,
    { method: 'POST' }
  )
}
