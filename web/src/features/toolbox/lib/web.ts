export interface UrlQueryParam {
  key: string
  value: string
}

export interface ParsedUrlParts {
  protocol: string
  username: string
  password: string
  hostname: string
  port: string
  origin: string
  pathname: string
  hash: string
  params: UrlQueryParam[]
}

export function parseUrlForTool(input: string): ParsedUrlParts {
  const trimmed = input.trim()
  if (!trimmed) throw new Error('请输入 URL')
  let url: URL
  try {
    url = new URL(trimmed)
  } catch {
    throw new Error('不是有效的 URL，请输入包含协议的完整地址（例如 https://example.com/path?a=1）')
  }
  return {
    protocol: url.protocol,
    username: decodeURIComponent(url.username),
    password: decodeURIComponent(url.password),
    hostname: url.hostname,
    port: url.port,
    origin: url.origin,
    pathname: url.pathname,
    hash: url.hash,
    params: [...url.searchParams.entries()].map(([key, value]) => ({ key, value }))
  }
}

export function buildUrlWithParams(input: string, params: UrlQueryParam[]): string {
  let url: URL
  try {
    url = new URL(input.trim())
  } catch {
    throw new Error('不是有效的 URL')
  }
  const search = new URLSearchParams()
  for (const param of params) search.append(param.key, param.value)
  const query = search.toString()
  url.search = query ? `?${query}` : ''
  return url.href
}

export interface Rgb {
  r: number
  g: number
  b: number
}

export interface Hsl {
  h: number
  s: number
  l: number
}

function clamp(value: number, min: number, max: number): number {
  return Math.min(max, Math.max(min, value))
}

export function parseHexColor(input: string): Rgb {
  const text = input.trim().replace(/^#/, '')
  if (!/^[0-9a-fA-F]+$/.test(text)) throw new Error('HEX 颜色只能包含 0-9 和 a-f')
  if (text.length === 3) {
    return {
      r: Number.parseInt(text[0] + text[0], 16),
      g: Number.parseInt(text[1] + text[1], 16),
      b: Number.parseInt(text[2] + text[2], 16)
    }
  }
  if (text.length === 6) {
    return {
      r: Number.parseInt(text.slice(0, 2), 16),
      g: Number.parseInt(text.slice(2, 4), 16),
      b: Number.parseInt(text.slice(4, 6), 16)
    }
  }
  throw new Error('HEX 颜色支持 3 位或 6 位十六进制')
}

export function rgbToHex(rgb: Rgb): string {
  const toHex = (value: number): string => clamp(Math.round(value), 0, 255).toString(16).padStart(2, '0')
  return `#${toHex(rgb.r)}${toHex(rgb.g)}${toHex(rgb.b)}`
}

export function rgbToCss(rgb: Rgb): string {
  return `rgb(${Math.round(rgb.r)}, ${Math.round(rgb.g)}, ${Math.round(rgb.b)})`
}

export function rgbToHsl(rgb: Rgb): Hsl {
  const r = clamp(rgb.r, 0, 255) / 255
  const g = clamp(rgb.g, 0, 255) / 255
  const b = clamp(rgb.b, 0, 255) / 255
  const max = Math.max(r, g, b)
  const min = Math.min(r, g, b)
  const lightness = (max + min) / 2
  if (max === min) return { h: 0, s: 0, l: lightness * 100 }
  const delta = max - min
  const saturation = lightness > 0.5 ? delta / (2 - max - min) : delta / (max + min)
  let hue: number
  if (max === r) hue = ((g - b) / delta + (g < b ? 6 : 0)) / 6
  else if (max === g) hue = ((b - r) / delta + 2) / 6
  else hue = ((r - g) / delta + 4) / 6
  return { h: hue * 360, s: saturation * 100, l: lightness * 100 }
}

export function hslToRgb(hsl: Hsl): Rgb {
  const hue = ((hsl.h % 360) + 360) % 360 / 360
  const saturation = clamp(hsl.s, 0, 100) / 100
  const lightness = clamp(hsl.l, 0, 100) / 100
  if (saturation === 0) {
    const value = Math.round(lightness * 255)
    return { r: value, g: value, b: value }
  }
  const q = lightness < 0.5
    ? lightness * (1 + saturation)
    : lightness + saturation - lightness * saturation
  const p = 2 * lightness - q
  const hueToChannel = (t: number): number => {
    let value = t
    if (value < 0) value += 1
    if (value > 1) value -= 1
    if (value < 1 / 6) return p + (q - p) * 6 * value
    if (value < 1 / 2) return q
    if (value < 2 / 3) return p + (q - p) * (2 / 3 - value) * 6
    return p
  }
  return {
    r: Math.round(hueToChannel(hue + 1 / 3) * 255),
    g: Math.round(hueToChannel(hue) * 255),
    b: Math.round(hueToChannel(hue - 1 / 3) * 255)
  }
}

export function hslToCss(hsl: Hsl): string {
  return `hsl(${Math.round(hsl.h)}, ${Math.round(hsl.s)}%, ${Math.round(hsl.l)}%)`
}

export function relativeLuminance(rgb: Rgb): number {
  const channel = (value: number): number => {
    const normalized = clamp(value, 0, 255) / 255
    return normalized <= 0.04045 ? normalized / 12.92 : ((normalized + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * channel(rgb.r) + 0.7152 * channel(rgb.g) + 0.0722 * channel(rgb.b)
}

export function contrastRatio(left: Rgb, right: Rgb): number {
  const l1 = relativeLuminance(left)
  const l2 = relativeLuminance(right)
  const lighter = Math.max(l1, l2)
  const darker = Math.min(l1, l2)
  return (lighter + 0.05) / (darker + 0.05)
}
