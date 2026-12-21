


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
