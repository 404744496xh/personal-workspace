import type { NoteSummary } from './types'
import { isReportDocument, reportKindOf, type ReportKind } from '../../shared/reportDocs'

export interface RelatedNotesResult {
  // 唯一命中的普通文档，直接打开
  noteName?: string
  // 报告不进文档页，命中报告时交给「报告」模块打开最新一篇
  reportName?: string
}

// 与后端生成报告时自动关联待办的标题保持一致
const REPORT_TODO_KINDS: Record<string, ReportKind> = {
  写周报: 'week',
  周报: 'week',
  写月报: 'month',
  月报: 'month',
  年终总结: 'year',
  写年终总结: 'year',
  年终述职: 'year'
}

function latest(notes: NoteSummary[]): NoteSummary | undefined {
  return [...notes].sort((left, right) =>
    (right.updatedAt ?? '').localeCompare(left.updatedAt ?? ''))[0]
}

/**
 * 「查看关联文档」的落地页解析：报告文档不在文档页展示，命中报告时改走报告模块；
 * 报告待办（年终总结 / 写月报等）没有显式关联时，回落到同类型最新的一篇报告。
 */
export function resolveRelatedNotes(
  allNotes: NoteSummary[],
  matched: NoteSummary[],
  todoTitle = ''
): RelatedNotesResult {
  const docs = matched.filter((note) => !isReportDocument(note.title))
  if (docs.length === 1) return { noteName: docs[0].name }
  // 多篇普通文档交给文档页的「关联待办 / 项目」筛选，由用户自己挑
  if (docs.length > 1) return {}

  const reports = matched.filter((note) => isReportDocument(note.title))
  const kind = REPORT_TODO_KINDS[todoTitle.trim()]
  const candidates = reports.length
    ? reports
    : kind
      ? allNotes.filter((note) => isReportDocument(note.title) && reportKindOf(note.title) === kind)
      : []
  const report = latest(candidates)
  return report ? { reportName: report.name } : {}
}
