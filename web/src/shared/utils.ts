import { ApiError } from './api'
import type { Priority } from './types'

const LABELS: Record<Priority, string> = {
  HIGH: '高',
  MEDIUM: '中',
  LOW: '低'
}

const CLASSES: Record<Priority, string> = {
  HIGH: 'text-[#dc2626] bg-[#dc2626]/10 dark:bg-[#dc2626]/20',
  MEDIUM: 'text-[#d97706] bg-[#d97706]/10 dark:bg-[#d97706]/20',
  LOW: 'text-[#8E8E93] bg-[#8E8E93]/10 dark:text-[#98989D] dark:bg-[#98989D]/20'
}

export function messageOf(error: unknown): string {
  if (error instanceof ApiError) return error.message
  if (error instanceof Error) return error.message
  return '请求失败，请稍后重试'
}

export function priorityLabel(priority: string): string {
  return LABELS[priority as Priority] ?? priority
}

export function priorityClass(priority: string): string {
  return CLASSES[priority as Priority] ?? ''
}

export function todayString(): string {
  const now = new Date()
  const month = String(now.getMonth() + 1).padStart(2, '0')
  const day = String(now.getDate()).padStart(2, '0')
  return `${now.getFullYear()}-${month}-${day}`
}

export function addDays(key: string, days: number): string {
  const [year, month, day] = key.split('-').map(Number)
  const date = new Date(year, month - 1, day + days)
  const nextMonth = String(date.getMonth() + 1).padStart(2, '0')
  const nextDay = String(date.getDate()).padStart(2, '0')
  return `${date.getFullYear()}-${nextMonth}-${nextDay}`
}

export function formatDateTime(value: string | null): string {
  if (!value) return ''
  const date = new Date(value)
  if (Number.isNaN(date.getTime())) return value
  const pad = (part: number): string => String(part).padStart(2, '0')
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} `
    + `${pad(date.getHours())}:${pad(date.getMinutes())}`
}

export function formatDate(value: string | null): string {
  return formatDateTime(value).slice(0, 10)
}

export function hostOf(url: string): string {
  try {
    return new URL(url).host
  } catch {
    return url
  }
}

export function safeHref(url: string): string {
  return /^https?:\/\//i.test(url) || url.startsWith('/') ? url : '#'
}

export async function copyText(text: string): Promise<boolean> {
  if (navigator.clipboard?.writeText) {
    try {
      await navigator.clipboard.writeText(text)
      return true
    } catch {
      // Fall through to the legacy path when the async API is unavailable.
    }
  }
  const area = document.createElement('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.opacity = '0'
  document.body.appendChild(area)
  area.select()
  let ok = false
  try {
    ok = document.execCommand('copy')
  } catch {
    ok = false
  }
  document.body.removeChild(area)
  return ok
}

const TABLE_SEPARATOR = /^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$/
const HR_LINE = /^\s*(?:[-*_]\s*){3,}$/
const QUOTE_MARKER = /^\s*(?:>\s*)+/
const HEADING_MARKER = /^\s{0,3}#{1,6}\s+/
const LIST_MARKER = /^\s*(?:[-*+]|\d+\.)\s+/
const INLINE_EMPHASIS = /[*_`~]+/g

export function excerpt(markdown: string, max = 140): string {
  const text = (markdown || '')
    .replace(/```[\s\S]*?```/g, ' ')
    .replace(/<br\s*\/?>/gi, ' ')
    .replace(/<\/?[A-Za-z][^>]*>/g, ' ')
    .replace(/!\[[^\]]*\]\([^)]*\)/g, ' ')
    .replace(/\[([^\]]*)\]\([^)]*\)/g, '$1')
  const lines: string[] = []
  for (const rawLine of text.split(/\r?\n/)) {
    let line = rawLine.trim()
    if (!line || TABLE_SEPARATOR.test(line) || HR_LINE.test(line)) continue
    line = line
      .replace(QUOTE_MARKER, '')
      .replace(HEADING_MARKER, '')
      .replace(LIST_MARKER, '')
      .replace(/\|/g, ' ')
      .replace(INLINE_EMPHASIS, ' ')
    lines.push(line)
  }
  const plain = lines.join(' ').replace(/\s+/g, ' ').trim()
  return plain.length > max ? `${plain.slice(0, max)}…` : plain
}
