import type { RecordSource } from '../../shared/types'
import type { ProjectStatus } from './projectStatus'


export interface ProjectStatusChange {
  status: ProjectStatus
  startedAt: string | null
}


export interface ProjectRepo {
  id: string
  name: string
  platform: 'github' | 'gitlab' | 'gitee' | 'bitbucket' | 'other' | null
  url: string | null
  branch: string | null
  /** 仅独立服务使用：本机仓库目录 */
  localPath?: string | null
}


export interface ProjectEnvironmentVariable {
  key: string
  value: string
}


export interface EnvironmentAutoLoginConfig {
  enabled: boolean
  loginUrl: string
  loginBody: string
  tokenPath: string
  refreshUrl: string
  refreshBody: string
  refreshTokenPath: string
}


export interface EnvironmentAuthConfig {
  type: 'none' | 'bearer' | 'basic' | 'apiKey'
  token: string
  username: string
  password: string
  key: string
  value: string
  location: 'header' | 'query'
  autoLogin: EnvironmentAutoLoginConfig | null
}


export interface ProjectEnvironment {
  name: string
  url: string
  variables?: ProjectEnvironmentVariable[]
  auth?: EnvironmentAuthConfig
}


export interface Project {
  name: string
  title: string
  modules: string[]
  status: ProjectStatus
  note: string | null
  environments: ProjectEnvironment[]
  swaggerUrl?: string | null
  repos?: ProjectRepo[]
  tags: string[]
  statusHistory?: ProjectStatusChange[]
  source?: RecordSource | null
  reportExcluded?: boolean
}


export interface ProjectPayload {
  title: string
  modules: string[]
  status?: ProjectStatus
  statusHistory?: { status: ProjectStatus; startedAt: string }[]
  note?: string | null
  environments?: ProjectEnvironment[]
  swaggerUrl?: string | null
  repos?: ProjectRepo[]
  tags?: string[]
  reportExcluded?: boolean
}


export interface GitFile {
  path: string
  status: string
  oldPath?: string | null
}


export interface GitBranch {
  name: string
  remote: boolean
  current: boolean
  tip: string
  ahead: number
  behind: number
}


export interface GitCommit {
  hash: string
  parents: string[]
  author: string
  authoredAt: string
  subject: string
  body?: string
  refs: string[]
  /** 提交所属仓库 id；旧数据为空串 */
  repo?: string
  files?: GitFile[]
}


export interface GitRepoSummary {
  id: string
  name: string
  platform: string | null
  url: string | null
  branch: string | null
  localPath?: string | null
  importedAt: string | null
  commitCount: number
  branches?: GitBranch[]
}


export interface LocalSyncResult {
  agents: boolean
  skills: { slug: string; title: string }[]
  warnings: string[]
  root: string
}


export interface GitHistory {
  project: string
  importedAt: string | null
  commits: GitCommit[]
  repos: GitRepoSummary[]
}


export interface ProjectAgents {
  project: string
  content: string
  updatedAt: string | null}
