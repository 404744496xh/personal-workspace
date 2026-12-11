import type { GitCommit } from './types'

export const GIT_LOG_COMMAND =
  'git log --all --date=iso-strict --pretty=format:"%H%x09%P%x09%an%x09%aI%x09%D%x09%s"'

const HASH_PATTERN = /^[0-9a-fA-F]{7,64}$/
const GRAPH_PREFIX = /^[\s|/\\*_.-]+/

export interface ParsedGitLog {
  commits: GitCommit[]
  skipped: number
}

function splitFields(line: string): { fields: string[]; separator: string } | null {
  if (line.includes('\t')) return { fields: line.split('\t'), separator: '\t' }
  if (line.includes('|')) return { fields: line.split('|'), separator: '|' }
  return null
}

function parseFullLine(line: string): GitCommit | null {
  const split = splitFields(line)
  if (!split || split.fields.length < 6) return null
  const hash = split.fields[0].trim().toLowerCase()
  if (!HASH_PATTERN.test(hash)) return null
  const authoredAt = split.fields[3].trim()
  if (!authoredAt) return null
  const refs = split.fields[4]
    .split(',')
    .map((ref) => ref.trim())
    .filter(Boolean)
  return {
    hash,
    parents: split.fields[1].trim().split(/\s+/).filter(Boolean).map((item) => item.toLowerCase()),
    author: split.fields[2].trim(),
    authoredAt,
    refs,
    subject: split.fields.slice(5).join(split.separator).trim()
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
export function parseGitLog(text: string): ParsedGitLog {
  const commits = new Map<string, GitCommit>()
  let skipped = 0
  for (const raw of text.split(/\r?\n/)) {
    const line = raw.trimEnd()
    if (!line.trim()) continue
    if (/^(commit |Author:|Date:|Merge:)/.test(line)) continue
    const parsed = parseFullLine(line) ?? parseOneline(line)
    if (!parsed) {
      if (/[0-9a-fA-F]{7,64}/.test(line)) skipped += 1
      continue
    }
    if (!commits.has(parsed.hash)) commits.set(parsed.hash, parsed)
  }
  return {
    commits: [...commits.values()].sort((a, b) => b.authoredAt.localeCompare(a.authoredAt)),
    skipped
  }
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
  '#0A84FF',
  '#30D158',
  '#FF9F0A',
  '#BF5AF2',
  '#FF453A',
  '#40C8E0',
  '#98989D',
  '#FF375F'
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
