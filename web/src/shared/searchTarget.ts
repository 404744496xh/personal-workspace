let pending = ''

export function setSearchTarget(value: string): void {
  pending = value
}

export function takeSearchTarget(): string {
  const value = pending
  pending = ''
  return value
}

export interface NotesTarget {
  project?: string
  module?: string
  todo?: string
  noteName?: string
  diagramName?: string
  kind?: 'note' | 'diagram'
  create?: boolean
  createDiagram?: boolean
  includeProjectTodos?: boolean
}

let pendingNotes: NotesTarget | null = null

export function setNotesTarget(value: NotesTarget): void {
  pendingNotes = value
}

export function takeNotesTarget(): NotesTarget | null {
  const value = pendingNotes
  pendingNotes = null
  return value
}

let pendingReport: string | null = null

export function setReportTarget(noteName: string): void {
  pendingReport = noteName
}

export function takeReportTarget(): string | null {
  const value = pendingReport
  pendingReport = null
  return value
}

export type DueFilter = 'overdue' | 'today' | 'soon'

export interface TodosTarget {
  project?: string
  module?: string
  status?: 'ALL' | 'OPEN' | 'DONE' | 'DISMISSED'
  source?: 'ALL' | 'USER' | 'AGENT'
  // 配合 status 'ALL' 时连不用处理一起显示，用于日历「新增」分组跳转，用户改状态后自动失效
  anyStatus?: boolean
  urgent?: boolean
  due?: DueFilter
  todo?: string
  create?: boolean
  createdAt?: string
  createdOn?: string
  createdFrom?: string
  createdTo?: string
  completedOn?: string
  completedFrom?: string
  completedTo?: string
  dismissedOn?: string
  dismissedFrom?: string
  dismissedTo?: string
  // 日历分组里含已归档项目的条目时放开隐藏，保证跳过去条数和弹窗一致
  showFinished?: boolean
}

let pendingTodos: TodosTarget | null = null

export function setTodosTarget(value: TodosTarget): void {
  pendingTodos = value
}

export function takeTodosTarget(): TodosTarget | null {
  const value = pendingTodos
  pendingTodos = null
  return value
}

export interface CommandsTarget {
  project: string
}

export interface ApisTarget {
  project?: string
  requestName?: string
  keyword?: string
}

let pendingApis: ApisTarget | null = null

export function setApisTarget(value: ApisTarget): void {
  pendingApis = value
}

export function takeApisTarget(): ApisTarget | null {
  const value = pendingApis
  pendingApis = null
  return value
}

export interface NotebookTarget {
  kind?: 'note' | 'diagram'
  name?: string
}

let pendingNotebook: NotebookTarget | null = null

export function setNotebookTarget(value: NotebookTarget): void {
  pendingNotebook = value
}

export function takeNotebookTarget(): NotebookTarget | null {
  const value = pendingNotebook
  pendingNotebook = null
  return value
}

export interface DiagramsTarget {
  project?: string
  module?: string
  todo?: string
  diagramName?: string
  create?: boolean
}

let pendingDiagrams: DiagramsTarget | null = null

export function setDiagramsTarget(value: DiagramsTarget): void {
  pendingDiagrams = value
}

export function takeDiagramsTarget(): DiagramsTarget | null {
  const value = pendingDiagrams
  pendingDiagrams = null
  return value
}
let pendingCommands: CommandsTarget | null = null

export function setCommandsTarget(value: CommandsTarget): void {
  pendingCommands = value
}

export function takeCommandsTarget(): CommandsTarget | null {
  const value = pendingCommands
  pendingCommands = null
  return value
}
