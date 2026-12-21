import { parseJson, stringifyJson } from './json'
import type { JsonNode } from './json'
import { formatLocalDateTime } from './time'

export type UrlEncodeMode = 'component' | 'uri' | 'form'

export type Base64Variant = 'standard' | 'url'

function utf8BytesToBinary(bytes: Uint8Array): string {
  const chunkSize = 0x8000
  let binary = ''
  for (let index = 0; index < bytes.length; index += chunkSize) {
    const chunk = bytes.subarray(index, index + chunkSize)
    binary += String.fromCharCode(...chunk)
  }
  return binary
}

function binaryToUtf8Bytes(binary: string): Uint8Array {
  const bytes = new Uint8Array(binary.length)
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index)
  }
  return bytes
}

export function bytesToBase64(bytes: Uint8Array, variant: Base64Variant = 'standard'): string {
  const encoded = btoa(utf8BytesToBinary(bytes))
  if (variant === 'url') return encoded.replace(/\+/g, '-').replace(/\//g, '_').replace(/=+$/, '')
  return encoded
}

export function base64ToBytes(input: string, variant: Base64Variant = 'standard'): Uint8Array {
  let text = input.replace(/\s+/g, '')
  if (!text) return new Uint8Array(0)
  if (variant === 'url' || /[-_]/.test(text)) {
    text = text.replace(/-/g, '+').replace(/_/g, '/')
  }
  if (!/^[A-Za-z0-9+/]*={0,2}$/.test(text)) {
    throw new Error('不是有效的 Base64 内容：包含非法字符')
  }
  if (text.includes('=')) {
    if (text.length % 4 !== 0) throw new Error('Base64 填充长度不正确')
  } else {
    const remainder = text.length % 4
    if (remainder === 1) throw new Error('Base64 长度不正确')
    if (remainder > 0) text += '='.repeat(4 - remainder)
  }
  let binary: string
  try {
    binary = atob(text)
  } catch {
    throw new Error('Base64 解码失败')
  }
  return binaryToUtf8Bytes(binary)
}

export function encodeBase64Text(text: string, variant: Base64Variant = 'standard'): string {
  return bytesToBase64(new TextEncoder().encode(text), variant)
}

export function decodeBase64Text(text: string, variant: Base64Variant = 'standard'): string {
  const bytes = base64ToBytes(text, variant)
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  } catch {
    throw new Error('解码结果不是有效的 UTF-8 文本')
  }
}

export function bytesToHex(bytes: Uint8Array): string {
  let output = ''
  for (const byte of bytes) output += byte.toString(16).padStart(2, '0')
  return output
}

export function encodeUrlText(text: string, mode: UrlEncodeMode): string {
  try {
    if (mode === 'component') return encodeURIComponent(text)
    if (mode === 'uri') return encodeURI(text)
    return encodeURIComponent(text)
      .replace(/%20/g, '+')
      .replace(/[!'()~]/g, (char) => `%${char.charCodeAt(0).toString(16).toUpperCase()}`)
  } catch {
    throw new Error('包含无法编码的字符（例如孤立的代理项）')
  }
}

export function decodeUrlText(text: string, mode: UrlEncodeMode): string {
  try {
    if (mode === 'form') return decodeURIComponent(text.replace(/\+/g, ' '))
    if (mode === 'uri') return decodeURI(text)
    return decodeURIComponent(text)
  } catch {
    throw new Error('包含无效的百分号编码，无法解码')
  }
}

export interface JwtClaim {
  name: 'exp' | 'iat' | 'nbf'
  seconds: number
  localText: string
  state: 'ok' | 'expired' | 'not-yet'
}

export interface DecodedJwt {
  headerText: string
  payloadText: string
  claims: JwtClaim[]
  expiresInSeconds?: number
}

function decodeBase64UrlSegment(segment: string, label: string): string {
  const bytes = base64ToBytes(segment, 'url')
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  } catch {
    throw new Error(`JWT ${label}不是有效的 UTF-8 文本`)
  }
}

export function decodeJwt(token: string): DecodedJwt {
  const text = token.replace(/\s+/g, '')
  if (!text) throw new Error('请粘贴 JWT')
  const parts = text.split('.')
  if (parts.length !== 3) throw new Error('JWT 应包含 3 段（header.payload.signature）')
  if (!parts[0] || !parts[1]) throw new Error('JWT 的 header 或 payload 为空')
  const headerSource = decodeBase64UrlSegment(parts[0], ' header ')
  const payloadSource = decodeBase64UrlSegment(parts[1], ' payload ')
  const headerNode: JsonNode = parseJson(headerSource)
  const payloadNode: JsonNode = parseJson(payloadSource)
  if (headerNode.kind !== 'object') throw new Error('JWT header 不是一个 JSON 对象')
  const headerText = stringifyJson(headerNode, { indent: 2 })
  const payloadText = stringifyJson(payloadNode, { indent: 2 })

  const nowSeconds = Date.now() / 1000
  const claims: JwtClaim[] = []
  if (payloadNode.kind === 'object') {
    for (const name of ['exp', 'iat', 'nbf'] as const) {
      const entry = payloadNode.entries.find((item) => item.key === name)
      if (!entry || entry.value.kind !== 'number') continue
      const seconds = Number(entry.value.raw)
      if (!Number.isFinite(seconds)) continue
      let state: JwtClaim['state'] = 'ok'
      if (name === 'exp' && seconds <= nowSeconds) state = 'expired'
      if (name === 'nbf' && seconds > nowSeconds) state = 'not-yet'
      claims.push({
        name,
        seconds,
        localText: formatLocalDateTime(seconds * 1000),
        state
      })
    }
    const expEntry = payloadNode.entries.find((item) => item.key === 'exp')
    if (expEntry && expEntry.value.kind === 'number') {
      const seconds = Number(expEntry.value.raw)
      if (Number.isFinite(seconds)) {
        return {
          headerText,
          payloadText,
          claims,
          expiresInSeconds: Math.round(seconds - nowSeconds)
        }
      }
    }
  }
  return { headerText, payloadText, claims }
}
