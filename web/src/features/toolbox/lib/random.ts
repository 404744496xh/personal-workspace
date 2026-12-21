function randomBytes(length: number): Uint8Array {
  const bytes = new Uint8Array(length)
  globalThis.crypto.getRandomValues(bytes)
  return bytes
}

export function randomIndex(max: number): number {
  if (max <= 0) throw new Error('可用字符集为空')
  const limit = Math.floor(0x100000000 / max) * max
  const buffer = new Uint32Array(1)
  while (true) {
    globalThis.crypto.getRandomValues(buffer)
    if (buffer[0] < limit) return buffer[0] % max
  }
}

export function generateUuid(uppercase = false): string {
  let value: string
  if (typeof globalThis.crypto.randomUUID === 'function') {
    value = globalThis.crypto.randomUUID()
  } else {
    const bytes = randomBytes(16)
    bytes[6] = (bytes[6] & 0x0f) | 0x40
    bytes[8] = (bytes[8] & 0x3f) | 0x80
    const hex = [...bytes].map((byte) => byte.toString(16).padStart(2, '0')).join('')
    value = `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`
  }
  return uppercase ? value.toUpperCase() : value
}

export function generateUuids(count: number, uppercase = false): string[] {
  const safeCount = Math.max(1, Math.min(200, Math.trunc(count)))
  return Array.from({ length: safeCount }, () => generateUuid(uppercase))
}

export interface PasswordOptions {
  length: number
  uppercase: boolean
  lowercase: boolean
  digits: boolean
  symbols: boolean
  excludeAmbiguous: boolean
}

export const PASSWORD_CHARSETS = {
  uppercase: 'ABCDEFGHIJKLMNOPQRSTUVWXYZ',
  lowercase: 'abcdefghijklmnopqrstuvwxyz',
  digits: '0123456789',
  symbols: '!@#$%^&*()-_=+[]{};:,.?/'
} as const

const AMBIGUOUS = new Set(['I', 'l', '1', 'O', '0', 'o', 'B', '8', 'S', '5', 'Z', '2'])

function pickSet(source: string, excludeAmbiguous: boolean): string {
  if (!excludeAmbiguous) return source
  return [...source].filter((char) => !AMBIGUOUS.has(char)).join('')
}

export function generatePassword(options: PasswordOptions): string {
  const length = Math.max(4, Math.min(128, Math.trunc(options.length)))
  const groups: string[] = []
  if (options.uppercase) groups.push(pickSet(PASSWORD_CHARSETS.uppercase, options.excludeAmbiguous))
  if (options.lowercase) groups.push(pickSet(PASSWORD_CHARSETS.lowercase, options.excludeAmbiguous))
  if (options.digits) groups.push(pickSet(PASSWORD_CHARSETS.digits, options.excludeAmbiguous))
  if (options.symbols) groups.push(pickSet(PASSWORD_CHARSETS.symbols, options.excludeAmbiguous))
  const usable = groups.filter((group) => group.length > 0)
  if (!usable.length) throw new Error('至少选择一种字符类型')
  const pool = usable.join('')
  const chars: string[] = []
  for (const group of usable.slice(0, length)) {
    chars.push(group[randomIndex(group.length)])
  }
  while (chars.length < length) {
    chars.push(pool[randomIndex(pool.length)])
  }
  for (let index = chars.length - 1; index > 0; index -= 1) {
    const swapIndex = randomIndex(index + 1)
    const temporary = chars[index]
    chars[index] = chars[swapIndex]
    chars[swapIndex] = temporary
  }
  return chars.join('')
}

export function generatePasswords(count: number, options: PasswordOptions): string[] {
  const safeCount = Math.max(1, Math.min(100, Math.trunc(count)))
  return Array.from({ length: safeCount }, () => generatePassword(options))
}
