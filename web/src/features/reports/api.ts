import { pageRequest } from '../../shared/api'
import type { ReportDefaults, ReportPayload, ReportResult } from './types'


export function generateReport(payload: ReportPayload): Promise<ReportResult> {
  return pageRequest('/workspace/api/report-v6', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}


export function getReportDefaults(): Promise<ReportDefaults> {
  return pageRequest('/workspace/api/report-defaults')
}
