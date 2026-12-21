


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
  source: 'USER' | 'AGENT' | 'BUILTIN' | null
  builtin?: boolean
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
  source: 'USER' | 'AGENT' | 'BUILTIN' | null
  builtin?: boolean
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
