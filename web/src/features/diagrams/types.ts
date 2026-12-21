


export type DiagramPurpose = 'work' | 'study'


export interface DiagramSummary {
  name: string
  title: string
  project: string | null
  module: string | null
  todos: string[]
  purpose: DiagramPurpose
  updatedAt: string
}


export interface Diagram extends DiagramSummary {
  scene: string
}


export interface DiagramPayload {
  title: string
  scene?: string
  project?: string | null
  module?: string | null
  todos?: string[]
  purpose?: DiagramPurpose
}


export interface DiagramUpdatePayload {
  title?: string
  scene?: string
  project?: string | null
  module?: string | null
  todos?: string[]
  purpose?: DiagramPurpose
}
