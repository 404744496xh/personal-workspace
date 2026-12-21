import { request } from '../../shared/api'
import type {
  GitCommit,
  GitHistory,
  LocalSyncResult,
  Project,
  ProjectAgents,
  ProjectPayload
} from './types'


export function listProjects(): Promise<Project[]> {
  return request('/projects')
}


export function createProject(payload: ProjectPayload): Promise<Project> {
  return request('/projects', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}


export function updateProject(name: string, payload: ProjectPayload): Promise<Project> {
  return request(`/projects/${encodeURIComponent(name)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}


export function renameModule(name: string, from: string, to: string): Promise<Project> {
  return request(`/projects/${encodeURIComponent(name)}/modules/rename`, {
    method: 'PUT',
    body: JSON.stringify({ from, to })
  })
}


export function deleteProject(name: string): Promise<void> {
  return request(`/projects/${encodeURIComponent(name)}?confirm=true`, {
    method: 'DELETE'
  })
}


export function getProjectAgents(name: string): Promise<ProjectAgents> {
  return request(`/projects/${encodeURIComponent(name)}/agents`)
}


export function saveProjectAgents(name: string, content: string): Promise<ProjectAgents> {
  return request(`/projects/${encodeURIComponent(name)}/agents`, {
    method: 'PUT',
    body: JSON.stringify({ content })
  })
}


function repoQuery(repo?: string | null): string {
  return repo ? `?repo=${encodeURIComponent(repo)}` : ''
}


export function getProjectGit(name: string, repo?: string | null): Promise<GitHistory> {
  return request(`/projects/${encodeURIComponent(name)}/git${repoQuery(repo)}`)
}


export function getProjectGitCommit(
  name: string,
  hash: string,
  repo?: string | null
): Promise<GitCommit> {
  return request(
    `/projects/${encodeURIComponent(name)}/git/${encodeURIComponent(hash)}${repoQuery(repo)}`
  )
}


export function saveProjectGit(
  name: string,
  commits: GitCommit[],
  repo?: string | null
): Promise<GitHistory> {
  return request(`/projects/${encodeURIComponent(name)}/git${repoQuery(repo)}`, {
    method: 'PUT',
    body: JSON.stringify({ commits })
  })
}


export function deleteProjectGit(name: string, repo?: string | null): Promise<void> {
  const query = repo ? `?repo=${encodeURIComponent(repo)}&confirm=true` : '?confirm=true'
  return request(`/projects/${encodeURIComponent(name)}/git${query}`, {
    method: 'DELETE'
  })
}


export function syncProjectLocal(
  name: string,
  repo?: string | null
): Promise<LocalSyncResult> {
  return request(`/projects/${encodeURIComponent(name)}/local-sync`, {
    method: 'POST',
    body: JSON.stringify({ repo: repo ?? '' })
  })
}


export function syncProjectGit(
  name: string,
  repo: string
): Promise<{ repo: string; name: string; commitCount: number; importedAt: string | null }> {
  return request(`/projects/${encodeURIComponent(name)}/git/sync`, {
    method: 'POST',
    body: JSON.stringify({ repo })
  })
}
