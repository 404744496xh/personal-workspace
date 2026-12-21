


export type WikiPageKind = 'overview' | 'domain' | 'flow' | 'state' | 'module' | 'data' | 'schema'


export interface WikiPageSummary {
  name: string
  project: string
  slug: string
  title: string
  kind: WikiPageKind
  module: string | null
  summary: string | null
  repo: string | null
  revision: string | null
  generatedAt: string
  updatedAt: string
}


export interface WikiPage extends WikiPageSummary {
  html: string
}


export interface WikiJobPage {
  slug: string
  title: string
  status: 'done' | 'failed'
  error?: string
  saved?: string
}


export interface WikiJob {
  id: string
  project: string
  status: 'queued' | 'running' | 'done' | 'failed' | 'cancelled'
  stage: string
  done: number
  total: number
  current: string | null
  pages: WikiJobPage[]
  error: string
  startedAt: string
  updatedAt: string
}

export type WikiGenerateMode = 'full' | 'incremental'

export interface WikiStatus {
  project: string
  repo: string
  currentRevision: string | null
  wikiRevision: string | null
  stale: boolean
  dirty: boolean
  changedFiles: string[]
  changedCount: number
  reason: 'stale' | 'up_to_date' | 'no_pages' | 'not_git' | 'no_baseline' | 'diff_unavailable'
  hasPages: boolean
  pageCount: number
}
