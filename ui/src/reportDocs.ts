export type ReportKind = 'week' | 'month' | 'year' | 'other'

export interface ReportPeriod {
  start: string
  end: string
}

const REPORT_TITLE = /^(?:\d{4} 年 \d{1,2} 月工作月报|\d{4}-\d{2}-\d{2} ~ \d{4}-\d{2}-\d{2} 工作周报|\d{4} (?:年终总结|年终述职)|\d{4} 年工作年报|\d{4} 年 \d{1,2} 月工作回顾|\d{4}-\d{2}-\d{2} ~ \d{4}-\d{2}-\d{2} 工作回顾)$/

export function isReportDocument(title: string): boolean {
  return REPORT_TITLE.test(title.trim())
}

export function reportPeriodOf(title: string): ReportPeriod | null {
  const text = title.trim()
  let match = text.match(/^(\d{4}-\d{2}-\d{2}) ~ (\d{4}-\d{2}-\d{2}) 工作(?:周报|回顾)$/)
  if (match) return { start: match[1], end: match[2] }
  match = text.match(/^(\d{4}) 年 (\d{1,2}) 月工作(?:月报|回顾)$/)
  if (match) {
    const year = Number(match[1])
    const month = Number(match[2])
    const last = new Date(year, month, 0).getDate()
    return {
      start: `${year}-${String(month).padStart(2, '0')}-01`,
      end: `${year}-${String(month).padStart(2, '0')}-${String(last).padStart(2, '0')}`
    }
  }
  match = text.match(/^(\d{4}) (?:年终总结|年终述职|年工作年报)$/)
  if (match) return { start: `${match[1]}-01-01`, end: `${match[1]}-12-31` }
  return null
}

export function reportKindOf(title: string): ReportKind {
  if (title.includes('工作周报')) return 'week'
  if (title.includes('工作月报')) return 'month'
  if (title.includes('年终总结') || title.includes('年终述职') || title.includes('工作年报')) return 'year'
  if (title.includes('工作回顾')) {
    return /^\d{4}-\d{2}-\d{2}/.test(title.trim()) ? 'week' : 'month'
  }
  return 'other'
}
