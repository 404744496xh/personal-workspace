


export interface AiTestResult {
  ok: boolean
  model: string
  latencyMs: number
  reply: string
}


export interface AiModelConfig {
  id: string
  name: string
  baseUrl: string
  model: string
  apiKey: string
}


export interface WorkspaceSettings {
  collapseShortcut: string
  quickTodoShortcut: string
  searchShortcut: string
  prevNavShortcut: string
  nextNavShortcut: string
  aiBaseUrl: string
  aiModel: string
  aiApiKey: string
  aiModels?: AiModelConfig[]
  currentModelId?: string
  aiFeatureModels?: Record<string, string>
  reportOwnerName: string
  reportGroupName: string
  reportRequirements: string
  weekTemplate: string
  monthTemplate: string
  yearTemplate: string
  autoWeeklyEnabled: boolean
  autoWeeklyDay: number
  autoWeeklyTime: string
  autoWeeklyTodo: string
  autoMonthlyEnabled: boolean
  autoMonthlyDay: number
  autoMonthlyTime: string
  autoMonthlyTodo: string
  autoYearlyEnabled: boolean
  autoYearlyMonth: number
  autoYearlyDay: number
  autoYearlyTime: string
  autoYearlyTodo: string
  autoBackupEnabled: boolean
  autoBackupTime: string
  autoBackupKeep: number
}


export interface WorkspaceProfile {
  username: string
  displayName: string
  avatar: string
}


export interface BackupCounts {
  todos: number
  projects: number
  commands: number
  notes: number
  diagrams?: number
  skills: number
  projectAgents: number
  projectGit?: number
  wiki?: number
}


export type BackupKind = 'MANUAL' | 'AUTO' | 'PRE_RESTORE'


export interface BackupSnapshot {
  name: string
  filename: string
  kind: BackupKind
  size: number
  counts: BackupCounts
  createdAt: string
}
