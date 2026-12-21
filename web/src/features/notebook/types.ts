export type NotebookItemKind = 'note' | 'diagram'


export interface NotebookFolder {
  id: string
  title: string
  parentId: string | null
  position: number
}


export type NotebookPurpose = 'work' | 'study'


export interface NotebookItem {
  kind: NotebookItemKind
  name: string
  title: string
  folderId: string | null
  project: string | null
  module: string | null
  tags: string[]
  todos: string[]
  summary: string | null
  excerpt: string | null
  updatedAt: string
}


export interface NotebookTree {
  folders: NotebookFolder[]
  items: NotebookItem[]
}


export interface NotebookImportResult {
  foldersCreated: number
  notesImported: number
  diagramsImported: number
  imagesImported: number
  ignoredFiles: number
  warnings: string[]
}
