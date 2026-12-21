import type { GitCommit } from './types'

// 可见分隔符：@@@GIT-COMMIT@@@ 分提交，@@F@@ 分字段，正文从下一行开始。
// 不用控制字符，避免剪贴板/浏览器把分隔符过滤掉。
const COMMIT_MARKER = '@@@GIT-COMMIT@@@'
const FIELD_MARKER = '@@F@@'
const GIT_LOG_PRETTY =
  `${COMMIT_MARKER}%n%H${FIELD_MARKER}%P${FIELD_MARKER}%an${FIELD_MARKER}%aI` +
  `${FIELD_MARKER}%D${FIELD_MARKER}%s${FIELD_MARKER}%b`
// PowerShell 5.1 的 git | clip 会按 ASCII 重编码，中文变 ?；用 Set-Clipboard 并显式设置 UTF-8。
// cmd 用下面的 GIT_LOG_CMD_COMMAND。
export const GIT_LOG_COMMAND =
  `[Console]::OutputEncoding = [Text.Encoding]::UTF8; git log --all --date=iso-strict --pretty=format:"${GIT_LOG_PRETTY}" | Set-Clipboard`
export const GIT_LOG_CMD_COMMAND =
  `chcp 65001 >nul && git log --all --date=iso-strict --pretty=format:"${GIT_LOG_PRETTY}" | clip`
export const GIT_LOG_FILE_COMMAND =
  `git log --all --date=iso-strict --pretty=format:"${GIT_LOG_PRETTY}" | Out-File -Encoding utf8 git-log.txt`

const HASH_PATTERN = /^[0-9a-fA-F]{7,64}$/
const GRAPH_PREFIX = /^[\s|/\\*_.-]+/
const FIELD_SEP = '\x1f'
const RECORD_SEP = '\x1e'

export interface ParsedGitLog {
  commits: GitCommit[]
  skipped: number
}

function splitFields(line: string): { fields: string[]; separator: string } | null {
  if (line.includes('\t')) return { fields: line.split('\t'), separator: '\t' }
  if (line.includes('|')) return { fields: line.split('|'), separator: '|' }
  return null
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})/

function parseFullLine(line: string): GitCommit | null {
  const split = splitFields(line)
  if (!split || split.fields.length < 4) return null
  const hash = split.fields[0].trim().toLowerCase()
  if (!HASH_PATTERN.test(hash)) return null
  const rawDate = split.fields[3].trim()
  const dateMatch = rawDate.match(ISO_DATE)
  if (!dateMatch) return null
  const authoredAt = dateMatch[0]
  let refs: string[] = []
  let subject = ''
  if (split.fields.length >= 6) {
    refs = split.fields[4]
      .split(',')
      .map((ref) => ref.trim())
      .filter(Boolean)
    subject = split.fields.slice(5).join(split.separator)
  } else if (split.fields.length === 5) {
    // 空 refs 的制表符在复制/折行时丢了，第 5 列就是提交说明
    subject = split.fields[4]
  } else {
    // 日期和提交说明被折行或丢 tab 后粘在一起，按日期前缀切开
    subject = rawDate.slice(authoredAt.length)
  }
  return {
    hash,
    parents: split.fields[1].trim().split(/\s+/).filter(Boolean).map((item) => item.toLowerCase()),
    author: split.fields[2].trim(),
    authoredAt,
    refs,
    subject: subject.trim().slice(0, 500)
  }
}

function parseOneline(line: string): GitCommit | null {
  // 兼容 git log --graph --oneline --decorate 的行，去掉前面的图形字符
  const text = line.replace(GRAPH_PREFIX, '')
  const match = text.match(/^([0-9a-fA-F]{7,64})(?:\s+\(([^)]*)\))?\s*(.*)$/)
  if (!match) return null
  const hash = match[1].toLowerCase()
  if (!HASH_PATTERN.test(hash)) return null
  return {
    hash,
    parents: [],
    author: '',
    authoredAt: '',
    refs: (match[2] ?? '')
      .split(',')
      .map((ref) => ref.trim())
      .filter(Boolean),
    subject: (match[3] ?? '').trim()
  }
}

/**
 * 解析两种常见粘贴格式：
 * 1. 推荐命令输出的 6 列（tab 或 | 分隔，含父提交、作者、ISO 时间、refs）；
 * 2. git log --graph --oneline --decorate 的简易格式（无父提交，只能画单线）。
 */
function sortCommits(commits: GitCommit[]): GitCommit[] {
  return [...commits].sort(
    (a, b) => (b.authoredAt || '').localeCompare(a.authoredAt || '')
  )
}

function parseMarked(text: string): ParsedGitLog {
  const commits = new Map<string, GitCommit>()
  let skipped = 0
  for (const chunk of text.split(COMMIT_MARKER).slice(1)) {
    const body = chunk.replace(/^\r?\n/, '')
    if (!body.trim()) continue
    const lines = body.split(/\r?\n/)
    const fields = lines[0].split(FIELD_MARKER)
    if (fields.length < 6) continue
    const hash = fields[0].trim().toLowerCase()
    if (!HASH_PATTERN.test(hash)) continue
    const dateMatch = fields[3].trim().match(ISO_DATE)
    if (!dateMatch) {
      skipped += 1
      continue
    }
    const authoredAt = dateMatch[0]
    const commit: GitCommit = {
      hash,
      parents: fields[1].trim().split(/\s+/).filter(Boolean).map((item) => item.toLowerCase()),
      author: fields[2].trim(),
      authoredAt,
      refs: fields[4].split(',').map((ref) => ref.trim()).filter(Boolean),
      subject: fields[5].trim().slice(0, 500),
      body: [fields.slice(6).join(FIELD_MARKER), ...lines.slice(1)]
        .join('\n')
        .trim()
        .slice(0, 20000)
    }
    if (!commits.has(hash)) commits.set(hash, commit)
  }
  return { commits: sortCommits([...commits.values()]), skipped }
}

function parseDelimited(text: string): ParsedGitLog {
  const commits = new Map<string, GitCommit>()
  let skipped = 0
  for (const raw of text.split(RECORD_SEP)) {
    const record = raw.replace(/^\r?\n/, '').trimEnd()
    if (!record.trim()) continue
    const fields = record.split(FIELD_SEP)
    if (fields.length < 6) continue
    const hash = fields[0].trim().toLowerCase()
    if (!HASH_PATTERN.test(hash)) continue
    const dateMatch = fields[3].trim().match(ISO_DATE)
    if (!dateMatch) {
      skipped += 1
      continue
    }
    const authoredAt = dateMatch[0]
    const commit: GitCommit = {
      hash,
      parents: fields[1].trim().split(/\s+/).filter(Boolean).map((item) => item.toLowerCase()),
      author: fields[2].trim(),
      authoredAt,
      refs: fields[4].split(',').map((ref) => ref.trim()).filter(Boolean),
      subject: fields[5].trim().slice(0, 500),
      body: (fields[6] ?? '').replace(/\r\n/g, '\n').trim().slice(0, 20000)
    }
    if (!commits.has(hash)) commits.set(hash, commit)
  }
  return { commits: sortCommits([...commits.values()]), skipped }
}

function looksLikeRecordStart(line: string): boolean {
  const text = line.replace(GRAPH_PREFIX, '')
  return /^[0-9a-fA-F]{7,64}(\s|$)/.test(text)
}

function isGraphConnector(line: string): boolean {
  return /^\s*[|\\/*]/.test(line)
}

export function parseGitLog(text: string): ParsedGitLog {
  const clean = text.replace(/^\uFEFF/, '')
  // 新格式用可见标记分隔提交和字段，正文换行不会被当成新提交
  if (clean.includes(COMMIT_MARKER)) return parseMarked(clean)
  // 兼容上一版控制字符格式
  if (clean.includes(RECORD_SEP)) return parseDelimited(clean)
  // 旧格式：终端或剪贴板会把长行折成多行，先把同一提交的续行拼回去
  const records: string[] = []
  for (const raw of clean.split(/\r?\n/)) {
    const line = raw.trimEnd()
    if (!line.trim()) continue
    if (/^(commit |Author:|Date:|Merge:)/.test(line)) continue
    const last = records.length - 1
    if (last >= 0 && records[last].includes('\t') && !looksLikeRecordStart(line)
      && !isGraphConnector(line)) {
      records[last] += line
      continue
    }
    records.push(line)
  }

  const commits = new Map<string, GitCommit>()
  let skipped = 0
  for (const line of records) {
    const parsed = parseFullLine(line) ?? parseOneline(line)
    if (!parsed) {
      if (/[0-9a-fA-F]{7,64}/.test(line)) skipped += 1
      continue
    }
    if (!commits.has(parsed.hash)) commits.set(parsed.hash, parsed)
  }
  return { commits: sortCommits([...commits.values()]), skipped }
}

export interface GitRow {
  commit: GitCommit
  row: number
  lane: number
  color: number
}

export interface GitEdge {
  fromRow: number
  fromLane: number
  toRow: number
  toLane: number
  color: number
}

export interface GitLayout {
  rows: GitRow[]
  edges: GitEdge[]
  laneCount: number
}

// 亮暗模式都能看清的一组非品牌色
export const GIT_LANE_COLORS = [
  '#3b82f6',
  '#16a34a',
  '#d97706',
  '#a855f7',
  '#dc2626',
  '#0891b2',
  '#98989D',
  '#e11d48'
]

export function layoutGitGraph(commits: GitCommit[]): GitLayout {
  const rowByHash = new Map<string, number>()
  commits.forEach((commit, index) => rowByHash.set(commit.hash, index))
  const lanes: (string | null)[] = []
  const rows: GitRow[] = []
  const edges: GitEdge[] = []

  commits.forEach((commit, row) => {
    let lane = lanes.indexOf(commit.hash)
    if (lane < 0) {
      lane = lanes.indexOf(null)
      if (lane < 0) {
        lane = lanes.length
        lanes.push(null)
      }
    }
    lanes[lane] = null
    rows.push({ commit, row, lane, color: lane % GIT_LANE_COLORS.length })

    commit.parents.forEach((parentHash, parentIndex) => {
      const parentRow = rowByHash.get(parentHash)
      if (parentRow === undefined) return
      let parentLane = lanes.indexOf(parentHash)
      if (parentLane < 0) {
        if (parentIndex === 0 && lanes[lane] === null) {
          parentLane = lane
        } else {
          parentLane = lanes.indexOf(null)
          if (parentLane < 0) {
            parentLane = lanes.length
            lanes.push(null)
          }
        }
      }
      lanes[parentLane] = parentHash
      edges.push({
        fromRow: row,
        fromLane: lane,
        toRow: parentRow,
        toLane: parentLane,
        color: parentLane % GIT_LANE_COLORS.length
      })
    })
    while (lanes.length && lanes[lanes.length - 1] === null) lanes.pop()
  })

  const laneCount = Math.max(
    1,
    ...rows.map((row) => row.lane + 1),
    ...edges.map((edge) => Math.max(edge.fromLane, edge.toLane) + 1)
  )
  return { rows, edges, laneCount }
}

export function refLabel(ref: string): string {
  return ref.replace(/^HEAD -> /, '').replace(/^tag: /, '').trim()
}

export function shortHash(hash: string): string {
  return hash.slice(0, 7)
}

export interface GitFilter {
  from?: string
  to?: string
  author?: string
}

export function filterGitCommits(commits: GitCommit[], filter: GitFilter): GitCommit[] {
  const author = (filter.author ?? '').trim().toLowerCase()
  return commits.filter((commit) => {
    const day = commit.authoredAt.slice(0, 10)
    if (filter.from && day < filter.from) return false
    if (filter.to && day > filter.to) return false
    if (author && !commit.author.toLowerCase().includes(author)) return false
    return true
  })
}


const COLLAPSED_PREFIX = 'collapsed:'

/** 折叠后占位行：hash 形如 collapsed:<链首 hash>:<链尾 hash>。 */
export function collapsedChainStart(hash: string): string | null {
  if (!hash.startsWith(COLLAPSED_PREFIX)) return null
  const rest = hash.slice(COLLAPSED_PREFIX.length)
  const index = rest.indexOf(':')
  return index > 0 ? rest.slice(0, index) : null
}

/**
 * 折叠线性历史（类似 PyCharm 的 Collapse Linear Branches）：
 * 把没有分叉、没有分支/标签的连续单线提交收成一行占位，保留链首和链尾。
 * expanded 里记录已展开的链首 hash。
 */
export function collapseLinearChains(
  commits: GitCommit[],
  expanded: Set<string>,
  enabled = true
): GitCommit[] {
  if (!enabled || commits.length < 4) return commits
  const byHash = new Map(commits.map((commit) => [commit.hash, commit]))
  const childCount = new Map<string, number>()
  for (const commit of commits) {
    for (const parent of commit.parents) {
      childCount.set(parent, (childCount.get(parent) ?? 0) + 1)
    }
  }
  const hidden = new Set<string>()
  const kept = new Set<string>()
  const placeholders = new Map<string, GitCommit>()
  for (const commit of commits) {
    if (hidden.has(commit.hash) || kept.has(commit.hash)) continue
    const chain: GitCommit[] = [commit]
    let current = commit
    while (true) {
      if (current.parents.length !== 1) break
      const parent = byHash.get(current.parents[0])
      if (!parent) break
      if ((childCount.get(parent.hash) ?? 0) !== 1) break
      if (current.refs.length || parent.refs.length) break
      if (hidden.has(parent.hash) || kept.has(parent.hash)) break
      chain.push(parent)
      current = parent
    }
    if (chain.length < 4 || expanded.has(commit.hash)) {
      chain.forEach((item) => kept.add(item.hash))
      continue
    }
    const tail = chain[chain.length - 1]
    kept.add(commit.hash)
    kept.add(tail.hash)
    for (let index = 1; index < chain.length - 1; index += 1) {
      hidden.add(chain[index].hash)
    }
    placeholders.set(commit.hash, {
      hash: `${COLLAPSED_PREFIX}${commit.hash}:${tail.hash}`,
      parents: [tail.hash],
      author: '',
      authoredAt: chain[1].authoredAt ?? '',
      subject: `… ${chain.length - 2} 个提交已折叠，点击展开`,
      refs: [],
      files: [],
      repo: commit.repo
    })
  }
  const result: GitCommit[] = []
  for (const commit of commits) {
    if (hidden.has(commit.hash)) continue
    result.push(commit)
    const placeholder = placeholders.get(commit.hash)
    if (placeholder) result.push(placeholder)
  }
  return result
}
