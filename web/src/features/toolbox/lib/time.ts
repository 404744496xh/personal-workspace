export type TimestampUnit = 's' | 'ms'

function pad(value: number, length = 2): string {
  return String(value).padStart(length, '0')
}

export function formatLocalDateTime(input: Date | number): string {
  const date = typeof input === 'number' ? new Date(input) : input
  if (Number.isNaN(date.getTime())) return ''
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())} `
    + `${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}

export function formatUtcDateTime(input: Date | number): string {
  const date = typeof input === 'number' ? new Date(input) : input
  if (Number.isNaN(date.getTime())) return ''
  return `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())} `
    + `${pad(date.getUTCHours())}:${pad(date.getUTCMinutes())}:${pad(date.getUTCSeconds())}`
}

export interface ParsedTimestamp {
  date: Date
  ms: number
  unit: TimestampUnit
}

export function parseTimestampToDate(text: string): ParsedTimestamp {
  const trimmed = text.trim()
  if (!/^-?\d+$/.test(trimmed)) {
    throw new Error('请输入纯数字时间戳（10 位秒级或 13 位毫秒级）')
  }
  const digits = trimmed.replace('-', '').replace(/^0+(?=\d)/, '').length
  if (digits > 13) throw new Error('时间戳位数过多，支持 10 位秒级或 13 位毫秒级')
  const unit: TimestampUnit = digits <= 10 ? 's' : 'ms'
  const ms = unit === 's' ? Number(trimmed) * 1000 : Number(trimmed)
  if (!Number.isFinite(ms)) throw new Error('时间戳无法解析')
  const date = new Date(ms)
  if (Number.isNaN(date.getTime())) throw new Error('时间戳超出可显示范围')
  const year = date.getFullYear()
  if (year < 1 || year > 9999) throw new Error('时间戳超出可显示范围')
  return { date, ms, unit }
}

export function timestampFromMs(ms: number, unit: TimestampUnit): string {
  if (unit === 'ms') return String(Math.trunc(ms))
  return String(Math.floor(ms / 1000))
}

export function localDateTimeInputToMs(value: string): number {
  const match = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2})(?::(\d{2}))?$/.exec(value.trim())
  if (!match) throw new Error('请选择有效的本地日期时间')
  const [, yearText, monthText, dayText, hourText, minuteText, secondText] = match
  const year = Number(yearText)
  const month = Number(monthText)
  const day = Number(dayText)
  const hour = Number(hourText)
  const minute = Number(minuteText)
  const second = Number(secondText ?? '0')
  const date = new Date(year, month - 1, day, hour, minute, second)
  if (
    date.getFullYear() !== year
    || date.getMonth() !== month - 1
    || date.getDate() !== day
    || date.getHours() !== hour
    || date.getMinutes() !== minute
    || date.getSeconds() !== second
  ) {
    throw new Error('日期时间不存在，请检查年月日与时分秒')
  }
  return date.getTime()
}
