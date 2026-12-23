export const TEXT_DIFF_MAX_LINES = 5000
export const TEXT_DIFF_MAX_CHARS = 1024 * 1024

export type DiffLineType = 'same' | 'added' | 'removed'

export interface DiffSegment {
  text: string
  changed: boolean
}

export interface DiffLine {
  type: DiffLineType
  text: string
  oldNo?: number
  newNo?: number
  /** 行内词/字级差异片段，仅在成对改写的行上存在 */
  segments?: DiffSegment[]
}

export interface TextDiffResult {
  lines: DiffLine[]
  additions: number
  deletions: number
  approximate: boolean
}

export function splitLines(text: string): string[] {
  if (!text) return []
  const normalized = text.replace(/\r\n?/g, '\n')
  const body = normalized.endsWith('\n') ? normalized.slice(0, -1) : normalized
  return body.split('\n')
}

function diffMiddle(
  leftLines: string[],
  rightLines: string[],
  oldStart: number,
  newStart: number
): { lines: DiffLine[]; approximate: boolean } {
  const m = leftLines.length
  const n = rightLines.length
  if (!m && !n) return { lines: [], approximate: false }
  if (!m) {
    return {
      lines: rightLines.map((text, index) => ({ type: 'added', text, newNo: newStart + index })),
      approximate: false
    }
  }
  if (!n) {
    return {
      lines: leftLines.map((text, index) => ({ type: 'removed', text, oldNo: oldStart + index })),
      approximate: false
    }
  }
  if (m * n > 4_000_000) {
    const lines: DiffLine[] = []
    leftLines.forEach((text, index) => lines.push({ type: 'removed', text, oldNo: oldStart + index }))
    rightLines.forEach((text, index) => lines.push({ type: 'added', text, newNo: newStart + index }))
    return { lines, approximate: true }
  }
  const width = n + 1
  const dp = new Uint16Array((m + 1) * width)
  for (let i = m - 1; i >= 0; i -= 1) {
    for (let j = n - 1; j >= 0; j -= 1) {
      if (leftLines[i] === rightLines[j]) {
        dp[i * width + j] = dp[(i + 1) * width + j + 1] + 1
      } else {
        const down = dp[(i + 1) * width + j]
        const right = dp[i * width + j + 1]
        dp[i * width + j] = down >= right ? down : right
      }
    }
  }
  const lines: DiffLine[] = []
  let i = 0
  let j = 0
  while (i < m && j < n) {
    if (leftLines[i] === rightLines[j]) {
      lines.push({ type: 'same', text: leftLines[i], oldNo: oldStart + i, newNo: newStart + j })
      i += 1
      j += 1
    } else if (dp[(i + 1) * width + j] >= dp[i * width + j + 1]) {
      lines.push({ type: 'removed', text: leftLines[i], oldNo: oldStart + i })
      i += 1
    } else {
      lines.push({ type: 'added', text: rightLines[j], newNo: newStart + j })
      j += 1
    }
  }
  while (i < m) {
    lines.push({ type: 'removed', text: leftLines[i], oldNo: oldStart + i })
    i += 1
  }
  while (j < n) {
    lines.push({ type: 'added', text: rightLines[j], newNo: newStart + j })
    j += 1
  }
  return { lines, approximate: false }
}

const INLINE_MAX_CHARS = 4000
const INLINE_MAX_TOKENS = 2000
const INLINE_MAX_PRODUCT = 250_000

function pushSegment(segments: DiffSegment[], text: string, changed: boolean): void {
  if (!text) return
  const last = segments[segments.length - 1]
  if (last && last.changed === changed) last.text += text
  else segments.push({ text, changed })
}

function tokenizeInline(text: string): string[] {
  // 中文按字、连续字母数字按词、空白与标点按段，兼顾中英文行内比对
  return text.match(/\p{Script=Han}|[\p{L}\p{N}_]+|\s+|[^\p{L}\p{N}_\s]/gu) ?? []
}

function diffInline(
  oldText: string,
  newText: string
): { oldSegments: DiffSegment[]; newSegments: DiffSegment[] } | null {
  if (oldText.length > INLINE_MAX_CHARS || newText.length > INLINE_MAX_CHARS) return null
  const left = tokenizeInline(oldText)
  const right = tokenizeInline(newText)
  if (!left.length && !right.length) return null
  if (left.length > INLINE_MAX_TOKENS || right.length > INLINE_MAX_TOKENS) return null
  if (left.length * right.length > INLINE_MAX_PRODUCT) return null
  const m = left.length
  const n = right.length
  const width = n + 1
  const dp = new Uint16Array((m + 1) * width)
  for (let i = m - 1; i >= 0; i -= 1) {
    for (let j = n - 1; j >= 0; j -= 1) {
      if (left[i] === right[j]) {
        dp[i * width + j] = dp[(i + 1) * width + j + 1] + 1
      } else {
        const down = dp[(i + 1) * width + j]
        const other = dp[i * width + j + 1]
        dp[i * width + j] = down >= other ? down : other
      }
    }
  }
  const oldSegments: DiffSegment[] = []
  const newSegments: DiffSegment[] = []
  let i = 0
  let j = 0
  while (i < m && j < n) {
    if (left[i] === right[j]) {
      pushSegment(oldSegments, left[i], false)
      pushSegment(newSegments, right[j], false)
      i += 1
      j += 1
    } else if (dp[(i + 1) * width + j] >= dp[i * width + j + 1]) {
      pushSegment(oldSegments, left[i], true)
      i += 1
    } else {
      pushSegment(newSegments, right[j], true)
      j += 1
    }
  }
  while (i < m) {
    pushSegment(oldSegments, left[i], true)
    i += 1
  }
  while (j < n) {
    pushSegment(newSegments, right[j], true)
    j += 1
  }
  return { oldSegments, newSegments }
}

function annotateInline(lines: DiffLine[]): void {
  let start = 0
  while (start < lines.length) {
    if (lines[start].type === 'same') {
      start += 1
      continue
    }
    let end = start
    while (end < lines.length && lines[end].type !== 'same') end += 1
    const removed = lines.slice(start, end).filter((line) => line.type === 'removed')
    const added = lines.slice(start, end).filter((line) => line.type === 'added')
    // 删增行数一致时按顺序配对做行内比对；数量不一致宁可整行高亮也不要做错位配对
    if (removed.length === added.length) {
      for (let index = 0; index < removed.length; index += 1) {
        const inline = diffInline(removed[index].text, added[index].text)
        if (!inline) continue
        removed[index].segments = inline.oldSegments
        added[index].segments = inline.newSegments
      }
    }
    start = end
  }
}

export function diffLines(leftText: string, rightText: string): TextDiffResult {
  if (leftText.length > TEXT_DIFF_MAX_CHARS || rightText.length > TEXT_DIFF_MAX_CHARS) {
    throw new Error('单侧文本超过 1 MB 上限')
  }
  const left = splitLines(leftText)
  const right = splitLines(rightText)
  if (left.length > TEXT_DIFF_MAX_LINES || right.length > TEXT_DIFF_MAX_LINES) {
    throw new Error(`单侧文本超过 ${TEXT_DIFF_MAX_LINES} 行上限`)
  }
  let prefix = 0
  while (prefix < left.length && prefix < right.length && left[prefix] === right[prefix]) prefix += 1
  let suffix = 0
  while (
    suffix < left.length - prefix
    && suffix < right.length - prefix
    && left[left.length - 1 - suffix] === right[right.length - 1 - suffix]
  ) {
    suffix += 1
  }
  const lines: DiffLine[] = []
  for (let index = 0; index < prefix; index += 1) {
    lines.push({ type: 'same', text: left[index], oldNo: index + 1, newNo: index + 1 })
  }
  const middle = diffMiddle(
    left.slice(prefix, left.length - suffix),
    right.slice(prefix, right.length - suffix),
    prefix + 1,
    prefix + 1
  )
  lines.push(...middle.lines)
  for (let index = 0; index < suffix; index += 1) {
    const leftIndex = left.length - suffix + index
    const rightIndex = right.length - suffix + index
    lines.push({ type: 'same', text: left[leftIndex], oldNo: leftIndex + 1, newNo: rightIndex + 1 })
  }
  annotateInline(lines)
  let additions = 0
  let deletions = 0
  for (const line of lines) {
    if (line.type === 'added') additions += 1
    else if (line.type === 'removed') deletions += 1
  }
  return { lines, additions, deletions, approximate: middle.approximate }
}

export interface TidyOptions {
  trimLines: boolean
  removeEmptyLines: boolean
  dedupe: boolean
  sort: 'none' | 'asc' | 'desc'
  reverse: boolean
}

export function tidyText(text: string, options: TidyOptions): string {
  if (!text) return ''
  let lines = text.replace(/\r\n?/g, '\n').split('\n')
  if (options.trimLines) lines = lines.map((line) => line.trim())
  if (options.removeEmptyLines) lines = lines.filter((line) => line.trim() !== '')
  if (options.dedupe) {
    const seen = new Set<string>()
    lines = lines.filter((line) => {
      if (seen.has(line)) return false
      seen.add(line)
      return true
    })
  }
  if (options.sort !== 'none') {
    const direction = options.sort === 'asc' ? 1 : -1
    lines = lines.slice().sort((left, right) => direction * left.localeCompare(right, 'zh-CN'))
  }
  if (options.reverse) lines = lines.slice().reverse()
  return lines.join('\n')
}

export interface TextStats {
  lines: number
  nonEmptyLines: number
  characters: number
  words: number
  chineseCharacters: number
  utf8Bytes: number
}

export function textStats(text: string): TextStats {
  if (!text) {
    return { lines: 0, nonEmptyLines: 0, characters: 0, words: 0, chineseCharacters: 0, utf8Bytes: 0 }
  }
  const lines = text.replace(/\r\n?/g, '\n').split('\n')
  const chinese = text.match(/[\u3400-\u9fff]/g)
  return {
    lines: lines.length,
    nonEmptyLines: lines.filter((line) => line.trim() !== '').length,
    characters: [...text].length,
    words: text.split(/\s+/).filter(Boolean).length,
    chineseCharacters: chinese ? chinese.length : 0,
    utf8Bytes: new TextEncoder().encode(text).length
  }
}

export interface NamingConversions {
  camelCase: string
  pascalCase: string
  snakeCase: string
  kebabCase: string
  constantCase: string
  dotCase: string
  spaceCase: string
}

function capitalize(word: string): string {
  if (!word) return word
  return `${word.charAt(0).toUpperCase()}${word.slice(1).toLowerCase()}`
}

export function splitIdentifierWords(input: string): string[] {
  const spaced = input
    .replace(/([a-z0-9])([A-Z])/g, '$1 $2')
    .replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2')
    .replace(/[^A-Za-z0-9\u3400-\u9fff]+/g, ' ')
    .trim()
  if (!spaced) return []
  return spaced.split(/\s+/).filter(Boolean)
}

export function convertNaming(input: string): NamingConversions {
  const words = splitIdentifierWords(input).map((word) => word.toLowerCase())
  if (!words.length) {
    return {
      camelCase: '',
      pascalCase: '',
      snakeCase: '',
      kebabCase: '',
      constantCase: '',
      dotCase: '',
      spaceCase: ''
    }
  }
  const capitalized = words.map(capitalize)
  return {
    camelCase: `${words[0]}${capitalized.slice(1).join('')}`,
    pascalCase: capitalized.join(''),
    snakeCase: words.join('_'),
    kebabCase: words.join('-'),
    constantCase: words.map((word) => word.toUpperCase()).join('_'),
    dotCase: words.join('.'),
    spaceCase: words.join(' ')
  }
}
