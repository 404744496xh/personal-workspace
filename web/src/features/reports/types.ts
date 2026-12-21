


export interface ReportPayload {
  view: 'month' | 'week' | 'year'
  start: string
  end: string
  modelId?: string
}


export interface ReportResult {
  title: string
  content: string
  todo?: string | null
}


export interface ReportDefaults {
  requirements: string
  weekTemplate: string
  monthTemplate: string
  yearTemplate: string
}
