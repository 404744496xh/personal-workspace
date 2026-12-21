import { API_METHODS, blankAuth } from './helpers'
import type {
  ApiAuthConfig,
  ApiBodyType,
  ApiFormField,
  ApiKeyValue,
  ApiMethod
} from './types'

export interface ParsedCurl {
  method: ApiMethod
  url: string
  params: ApiKeyValue[]
  headers: ApiKeyValue[]
  bodyType: ApiBodyType
  body: string
  formFields: ApiFormField[]
  auth: ApiAuthConfig
}

const FLAGS_WITHOUT_VALUE = new Set([
  '-s', '--silent', '-S', '--show-error', '-L', '--location', '-k', '--insecure',
  '-i', '--include', '-v', '--verbose', '--compressed', '-f', '--fail', '-G', '--get',
  '--http1.1', '--http2', '-4', '-6', '--globoff', '-N', '--no-buffer'
])

const FLAGS_TO_SKIP_VALUE = new Set([
  '-o', '--output', '-w', '--write-out', '-m', '--max-time', '--connect-timeout',
  '-x', '--proxy', '--cert', '--key', '-c', '--cookie-jar', '--cacert', '--resolve',
  '--retry', '--retry-delay', '--limit-rate', '-T', '--upload-file', '--interface',
  '--keepalive-time', '--trace', '--trace-ascii', '--stderr'
])

function tokenize(input: string): string[] {
  const text = input.replace(/\\\r?\n/g, ' ').trim()
  const tokens: string[] = []
  let current = ''
  let quote: '"' | "'" | null = null
  let started = false
  for (let index = 0; index < text.length; index += 1) {
    const char = text[index]
    if (quote === "'") {
      if (char === "'") quote = null
      else current += char
      started = true
      continue
    }
    if (quote === '"') {
      if (char === '"') quote = null
      else if (char === '\\' && index + 1 < text.length) {
        index += 1
        current += text[index]
      } else {
        current += char
      }
      started = true
      continue
    }
    if (char === "'" || char === '"') {
      quote = char
      started = true
      continue
    }
    if (char === '\\' && index + 1 < text.length) {
      index += 1
      current += text[index]
      started = true
      continue
    }
    if (/\s/.test(char)) {
      if (started) {
        tokens.push(current)
        current = ''
        started = false
      }
      continue
    }
    current += char
    started = true
  }
  if (started) tokens.push(current)
  return tokens
}

function parseHeaderLine(line: string): { key: string; value: string } | null {
  const index = line.indexOf(':')
  if (index <= 0) return null
  const key = line.slice(0, index).trim()
  if (!key) return null
  return { key, value: line.slice(index + 1).trim() }
}

function decodeQueryComponent(value: string): string {
  try {
    return decodeURIComponent(value.replace(/\+/g, ' '))
  } catch {
    return value
  }
}

function splitQuery(raw: string): { url: string; params: ApiKeyValue[] } {
  const hashIndex = raw.indexOf('#')
  const withoutHash = hashIndex >= 0 ? raw.slice(0, hashIndex) : raw
  const queryIndex = withoutHash.indexOf('?')
  if (queryIndex < 0) return { url: withoutHash, params: [] }
  const base = withoutHash.slice(0, queryIndex)
  const query = withoutHash.slice(queryIndex + 1)
  const params: ApiKeyValue[] = []
  for (const part of query.split('&')) {
    if (!part) continue
    const eq = part.indexOf('=')
    const key = eq >= 0 ? part.slice(0, eq) : part
    const value = eq >= 0 ? part.slice(eq + 1) : ''
    params.push({
      key: decodeQueryComponent(key),
      value: decodeQueryComponent(value),
      enabled: true
    })
  }
  return { url: base, params }
}

function looksLikeJson(text: string): boolean {
  const trimmed = text.trim()
  if (!(trimmed.startsWith('{') || trimmed.startsWith('['))) return false
  try {
    JSON.parse(trimmed)
    return true
  } catch {
    return false
  }
}

export function parseCurl(input: string): ParsedCurl {
  const tokens = tokenize(input)
  if (!tokens.length || !tokens[0].toLowerCase().includes('curl')) {
    throw new Error('请输入以 curl 开头的 cURL 命令')
  }
  let requestMethod = ''
  let url = ''
  let userPass = ''
  let forceJson = false
  let forceGet = false
  const headers: ApiKeyValue[] = []
  const bodyParts: string[] = []
  const formParts: string[] = []

  function addHeader(line: string): void {
    const header = parseHeaderLine(line)
    if (header) headers.push({ key: header.key, value: header.value, enabled: true })
  }

  for (let index = 1; index < tokens.length; index += 1) {
    let token = tokens[index]
    if (!token) continue
    let inlineValue: string | null = null
    if (token.startsWith('--') && token.includes('=')) {
      const eq = token.indexOf('=')
      inlineValue = token.slice(eq + 1)
      token = token.slice(0, eq)
    }
    const readValue = (): string => {
      if (inlineValue !== null) return inlineValue
      index += 1
      return tokens[index] ?? ''
    }
    switch (token) {
      case '-X':
      case '--request':
        requestMethod = readValue()
        break
      case '--url':
        url = readValue()
        break
      case '-H':
      case '--header':
        addHeader(readValue())
        break
      case '-d':
      case '--data':
      case '--data-raw':
      case '--data-ascii':
      case '--data-binary':
      case '--data-urlencode':
        bodyParts.push(readValue())
        break
      case '--json':
        forceJson = true
        bodyParts.push(readValue())
        break
      case '-F':
      case '--form':
      case '--form-string':
        formParts.push(readValue())
        break
      case '-u':
      case '--user':
        userPass = readValue()
        break
      case '-b':
      case '--cookie':
        addHeader(`Cookie: ${readValue()}`)
        break
      case '-A':
      case '--user-agent':
        addHeader(`User-Agent: ${readValue()}`)
        break
      case '-e':
      case '--referer':
        addHeader(`Referer: ${readValue()}`)
        break
      case '-G':
      case '--get':
        forceGet = true
        break
      default:
        if (FLAGS_WITHOUT_VALUE.has(token)) break
        if (FLAGS_TO_SKIP_VALUE.has(token)) {
          if (inlineValue === null) index += 1
          break
        }
        if (token.startsWith('-')) break
        if (!url) url = token
        break
    }
  }

  if (!url.trim()) throw new Error('没有在 cURL 里找到请求 URL')

  const contentType = headers.find((item) => item.key.toLowerCase() === 'content-type')?.value ?? ''
  let bodyType: ApiBodyType = 'none'
  let body = ''
  const formFields: ApiFormField[] = []
  if (formParts.length) {
    bodyType = 'form-data'
    for (const raw of formParts) {
      const eq = raw.indexOf('=')
      const key = (eq >= 0 ? raw.slice(0, eq) : raw).trim()
      let value = eq >= 0 ? raw.slice(eq + 1) : ''
      let kind: 'text' | 'file' = 'text'
      if (value.startsWith('@') || value.startsWith('<')) {
        kind = 'file'
        const path = value.slice(1).split(';')[0].trim()
        value = path.split(/[\\/]/).pop() || path
      } else if (value.startsWith('=')) {
        value = value.slice(1)
      }
      if (!key && !value) continue
      formFields.push({ key, value, enabled: true, kind })
    }
  } else if (bodyParts.length) {
    body = bodyParts.join('&')
    if (forceJson || /json/i.test(contentType) || looksLikeJson(body)) {
      bodyType = 'json'
    } else {
      bodyType = 'text'
    }
  }

  let method: ApiMethod = 'GET'
  if (requestMethod.trim()) {
    const normalized = requestMethod.trim().toUpperCase()
    if (!(API_METHODS as string[]).includes(normalized)) {
      throw new Error(`不支持的请求方法：${requestMethod.trim()}`)
    }
    method = normalized as ApiMethod
  } else if (forceGet) {
    method = 'GET'
  } else if (bodyType !== 'none') {
    method = 'POST'
  }

  let auth = blankAuth()
  const authIndex = headers.findIndex((item) => item.key.toLowerCase() === 'authorization')
  if (authIndex >= 0) {
    const match = /^Bearer\s+(.+)$/i.exec(headers[authIndex].value)
    if (match && !userPass) {
      auth = { ...blankAuth(), type: 'bearer', token: match[1].trim() }
      headers.splice(authIndex, 1)
    }
  }
  if (userPass) {
    const semicolon = userPass.indexOf(':')
    auth = {
      ...blankAuth(),
      type: 'basic',
      username: semicolon >= 0 ? userPass.slice(0, semicolon) : userPass,
      password: semicolon >= 0 ? userPass.slice(semicolon + 1) : ''
    }
  }

  const split = splitQuery(url.trim())
  return {
    method,
    url: split.url,
    params: split.params,
    headers,
    bodyType,
    body,
    formFields,
    auth
  }
}
