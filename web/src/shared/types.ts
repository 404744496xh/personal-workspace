


export type Priority = 'HIGH' | 'MEDIUM' | 'LOW'


export type Recurrence = 'NONE' | 'DAILY' | 'WEEKLY' | 'MONTHLY' | 'YEARLY'


export type RecordSource = 'USER' | 'AGENT'


export type SearchType = 'todo' | 'project' | 'command' | 'note' | 'diagram' | 'api'


export interface SearchHit {
  type: SearchType
  name: string
  title: string
  meta: string
  purpose?: 'work' | 'study' | null
}


export interface SearchResponse {
  q: string
  hits: SearchHit[]
}
