import type { ProjectStatus } from './projectStatus'

export type Priority = 'HIGH' | 'MEDIUM' | 'LOW'
export type Recurrence = 'NONE' | 'DAILY' | 'WEEKLY' | 'MONTHLY' | 'YEARLY'
export type RecordSource = 'USER' | 'AGENT'

export interface ProjectStatusChange {
  status: ProjectStatus
  startedAt: string | null
}

export interface Project {
  name: string
  title: string
  modules: string[]
  status: ProjectStatus
  note: string | null
  links: string[]
  tags: string[]
  statusHistory?: ProjectStatusChange[]
  source?: RecordSource | null
  reportExcluded?: boolean
}

export interface Todo {
  name: string
  title: string
  detail: string
  priority: Priority
  project: string | null
  module: string | null
  projectStatus: ProjectStatus | null
  reporter: string | null
  dueDate: string | null
  completed: boolean
  completedAt: string | null
  dismissed: boolean
  dismissedAt: string | null
  pinned: boolean
  recurrence: Recurrence | null
  createdAt: string | null
  source?: RecordSource | null
}

export interface TodoListResponse {
  items: Todo[]
  total: number
  page: number
  size: number
}

export interface TodoPayload {
  title: string
  detail: string
  priority: Priority
  project: string | null
  module: string | null
  reporter?: string | null
  dueDate: string | null
  completed: boolean
  dismissed?: boolean
  pinned?: boolean
  recurrence?: Recurrence | null
  createdAt?: string | null
}

export interface ProjectPayload {
  title: string
  modules: string[]
  status?: ProjectStatus
  statusHistory?: { status: ProjectStatus; startedAt: string }[]
  note?: string | null
  links?: string[]
  tags?: string[]
  reportExcluded?: boolean
}

export interface QuickCmd {
  name: string
  title: string
  command: string
  note: string | null
  category: string | null
  project: string | null
  tags: string[]
}

export interface QuickCmdPayload {
  title: string
  command: string
  note?: string | null
  category?: string | null
  project?: string | null
  tags?: string[]
}

export interface Note {
  name: string
  title: string
  content: string
  summary: string | null
  tags: string[]
  project: string | null
  module: string | null
  todos: string[]
  updatedAt: string
  post: string | null
}

export interface NoteSummary {
  name: string
  title: string
  excerpt: string
  summary: string | null
  tags: string[]
  project: string | null
  module: string | null
  todos: string[]
  updatedAt: string
  post?: string | null
}

export interface NotePayload {
  title: string
  content: string
  summary?: string | null
  tags?: string[]
  project?: string | null
  module?: string | null
  todos?: string[]
}

export interface NoteTemplate {
  name: string
  content: string
}

export interface NoteTemplateResponse {
  templates: NoteTemplate[] | null
}

export interface SkillFile {
  path: string
  size: number
  contentType: string
  text: boolean
  content: string
}

export interface SkillSummary {
  name: string
  title: string
  slug: string
  description: string | null
  projects: string[]
  tags: string[]
  fileCount: number
  totalSize: number
  source: 'USER' | 'AGENT' | null
  updatedAt: string
}

export interface Skill {
  name: string
  title: string
  slug: string
  description: string | null
  content: string
  projects: string[]
  tags: string[]
  files: SkillFile[]
  source: 'USER' | 'AGENT' | null
  updatedAt: string
}

export interface SkillImportResult {
  total: number
  imported: SkillSummary[]
  skipped: { slug: string; title: string; reason: string }[]
}

export interface SkillPayload {
  title: string
  slug: string
  description?: string | null
  content?: string
  projects?: string[]
  tags?: string[]
}

export interface ProjectAgents {
  project: string
  content: string
  updatedAt: string | null
}

export interface ReportPayload {
  view: 'month' | 'week' | 'year'
  start: string
  end: string
}

export interface ReportResult {
  title: string
  content: string
  todo?: string | null
}

export interface AiEditResult {
  content: string
}

export type SearchType = 'todo' | 'project' | 'command' | 'note'

export interface SearchHit {
  type: SearchType
  name: string
  title: string
  meta: string
}

export interface SearchResponse {
  q: string
  hits: SearchHit[]
}

export interface AiImportRow {
  project: string
  module: string
  title: string
  detail?: string | null
  createdAt?: string | null
  reporter?: string | null
}

export interface AiImportResponse {
  rows: AiImportRow[]
}

export interface AiTestResult {
  ok: boolean
  model: string
  latencyMs: number
  reply: string
}

export interface ReportDefaults {
  requirements: string
  weekTemplate: string
  monthTemplate: string
  yearTemplate: string
}

export interface WorkspaceSettings {
  collapseShortcut: string
  quickTodoShortcut: string
  searchShortcut: string
  aiBaseUrl: string
  aiModel: string
  aiApiKey: string
  reportOwnerName: string
  reportGroupName: string
  reportRequirements: string
  weekTemplate: string
  monthTemplate: string
  yearTemplate: string
  autoWeeklyEnabled: boolean
  autoWeeklyDay: number
  autoWeeklyTime: string
  autoMonthlyEnabled: boolean
  autoMonthlyDay: number
  autoMonthlyTime: string
  autoYearlyEnabled: boolean
  autoYearlyMonth: number
  autoYearlyDay: number
  autoYearlyTime: string
}

export interface BackupCounts {
  todos: number
  projects: number
  commands: number
  notes: number
  skills: number
  projectAgents: number
}
