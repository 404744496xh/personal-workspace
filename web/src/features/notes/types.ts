


export type NotePurpose = 'work' | 'study'


export interface Note {
  name: string
  title: string
  content: string
  summary: string | null
  tags: string[]
  project: string | null
  module: string | null
  todos: string[]
  purpose: NotePurpose
  updatedAt: string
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
  purpose: NotePurpose
  updatedAt: string
}


export interface NotePayload {
  title: string
  content: string
  summary?: string | null
  tags?: string[]
  project?: string | null
  module?: string | null
  todos?: string[]
  purpose?: NotePurpose
}


export interface NoteTemplate {
  name: string
  content: string
}


export interface NoteTemplateResponse {
  templates: NoteTemplate[] | null
}


export interface AiEditResult {
  content: string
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
