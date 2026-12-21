export interface ColumnSelectionState {
  anchorLine: number
  anchorColumn: number
  focusLine: number
  focusColumn: number
}

export interface ColumnRange {
  startLine: number
  endLine: number
  startColumn: number
  endColumn: number
}

export interface ColumnEditResult {
  text: string
  selection: ColumnSelectionState | null
}

export function normalizeColumnSelection(selection: ColumnSelectionState): ColumnRange {
  return {
    startLine: Math.min(selection.anchorLine, selection.focusLine),
    endLine: Math.max(selection.anchorLine, selection.focusLine),
    startColumn: Math.min(selection.anchorColumn, selection.focusColumn),
    endColumn: Math.max(selection.anchorColumn, selection.focusColumn)
  }
}

function nextBoundary(line: string, index: number): number {
  if (index >= line.length) return line.length
  const code = line.charCodeAt(index)
  if (code >= 0xd800 && code <= 0xdbff && index + 1 < line.length) {
    const low = line.charCodeAt(index + 1)
    if (low >= 0xdc00 && low <= 0xdfff) return index + 2
  }
  return index + 1
}

function previousBoundary(line: string, index: number): number {
  if (index <= 0) return 0
  const code = line.charCodeAt(index - 1)
  if (code >= 0xdc00 && code <= 0xdfff && index - 2 >= 0) {
    const high = line.charCodeAt(index - 2)
    if (high >= 0xd800 && high <= 0xdbff) return index - 2
  }
  return index - 1
}

// 列位置统一按 UTF-16 下标处理，但不能落在代理对中间，否则 slice 会把 emoji 切坏。
function clampColumn(line: string, column: number): number {
  const clamped = Math.max(0, Math.min(column, line.length))
  if (clamped > 0 && clamped < line.length) {
    const code = line.charCodeAt(clamped)
    const previous = line.charCodeAt(clamped - 1)
    if (previous >= 0xd800 && previous <= 0xdbff && code >= 0xdc00 && code <= 0xdfff) return clamped - 1
  }
  return clamped
}

export function extractColumnText(text: string, selection: ColumnSelectionState): string {
  const { startLine, endLine, startColumn, endColumn } = normalizeColumnSelection(selection)
  const lines = text.split('\n')
  const parts: string[] = []
  for (let lineIndex = startLine; lineIndex <= endLine; lineIndex += 1) {
    const line = lines[lineIndex] ?? ''
    const start = clampColumn(line, startColumn)
    const end = Math.max(start, clampColumn(line, endColumn))
    parts.push(line.slice(start, end))
  }
  return parts.join('\n')
}

export function replaceColumnText(
  text: string,
  selection: ColumnSelectionState,
  replacement: string
): ColumnEditResult {
  const { startLine, endLine, startColumn, endColumn } = normalizeColumnSelection(selection)
  const lines = text.split('\n')
  const normalizedReplacement = replacement.replace(/\r\n?/g, '\n')
  const replacementLines = normalizedReplacement === '' ? [] : normalizedReplacement.split('\n')
  const insertedLength = replacementLines[0]?.length ?? 0
  const uniformLength = replacementLines.every((line) => line.length === insertedLength)
  for (let lineIndex = startLine; lineIndex <= endLine; lineIndex += 1) {
    const line = lines[lineIndex] ?? ''
    const start = clampColumn(line, startColumn)
    const end = Math.max(start, clampColumn(line, endColumn))
    let insert = ''
    if (replacementLines.length === 1) insert = replacementLines[0]
    else if (replacementLines.length > 1) insert = replacementLines[lineIndex - startLine] ?? ''
    lines[lineIndex] = line.slice(0, start) + insert + line.slice(end)
  }
  const nextColumn = uniformLength ? startColumn + insertedLength : startColumn
  return {
    text: lines.join('\n'),
    selection: { anchorLine: startLine, anchorColumn: nextColumn, focusLine: endLine, focusColumn: nextColumn }
  }
}

export function deleteColumnCharacter(
  text: string,
  selection: ColumnSelectionState,
  direction: 'backward' | 'forward'
): ColumnEditResult {
  const { startLine, endLine, startColumn, endColumn } = normalizeColumnSelection(selection)
  if (startColumn !== endColumn) return replaceColumnText(text, selection, '')
  const lines = text.split('\n')
  for (let lineIndex = startLine; lineIndex <= endLine; lineIndex += 1) {
    const line = lines[lineIndex] ?? ''
    const position = clampColumn(line, startColumn)
    if (direction === 'backward') {
      const previous = previousBoundary(line, position)
      if (previous < position) lines[lineIndex] = line.slice(0, previous) + line.slice(position)
    } else {
      const next = nextBoundary(line, position)
      if (next > position) lines[lineIndex] = line.slice(0, position) + line.slice(next)
    }
  }
  const nextColumn = direction === 'backward' && startColumn > 0 ? startColumn - 1 : startColumn
  return {
    text: lines.join('\n'),
    selection: { anchorLine: startLine, anchorColumn: nextColumn, focusLine: endLine, focusColumn: nextColumn }
  }
}
