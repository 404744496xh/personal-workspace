export type JsonNode =
  | { kind: 'object'; entries: JsonEntry[]; start: number; end: number }
  | { kind: 'array'; items: JsonNode[]; start: number; end: number }
  | { kind: 'string'; value: string; raw: string; start: number; end: number }
  | { kind: 'number'; raw: string; start: number; end: number }
  | { kind: 'boolean'; value: boolean; start: number; end: number }
  | { kind: 'null'; start: number; end: number }

export interface JsonEntry {
  key: string
  rawKey: string
  keyStart: number
  keyEnd: number
  value: JsonNode
}

export type JsonPathSegment = string | number

export const JSON_MAX_INPUT_CHARS = 5 * 1024 * 1024
export const JSON_PATH_MAX_INPUT_CHARS = 1024 * 1024
export const JSON_PATH_MAX_RESULTS = 10000
export const JSON_TREE_MAX_NODES = 100000

export class JsonSyntaxError extends Error {
  line: number
  column: number
  offset: number

  constructor(message: string, line: number, column: number, offset: number) {
    super(message)
    this.name = 'JsonSyntaxError'
    this.line = line
    this.column = column
    this.offset = offset
  }
}

function positionAt(source: string, offset: number): { line: number; column: number } {
  let line = 1
  let lineStart = 0
  const limit = Math.min(offset, source.length)
  for (let index = 0; index < limit; index += 1) {
    if (source[index] === '\n') {
      line += 1
      lineStart = index + 1
    }
  }
  return { line, column: offset - lineStart + 1 }
}

const MAX_DEPTH = 512

class JsonParser {
  private index = 0
  private depth = 0

  constructor(private readonly source: string) {}

  parse(): JsonNode {
    this.skipWhitespace()
    if (this.index >= this.source.length) this.fail('请输入 JSON 内容')
    const node = this.parseValue()
    this.skipWhitespace()
    if (this.index < this.source.length) this.fail('JSON 结束后还有多余内容')
    return node
  }

  private fail(message: string, offset = this.index): never {
    const { line, column } = positionAt(this.source, offset)
    throw new JsonSyntaxError(message, line, column, offset)
  }

  private skipWhitespace(): void {
    while (this.index < this.source.length) {
      const code = this.source.charCodeAt(this.index)
      if (code === 0x20 || code === 0x09 || code === 0x0a || code === 0x0d) {
        this.index += 1
      } else {
        break
      }
    }
  }

  private expect(char: string, message: string): void {
    if (this.source[this.index] !== char) this.fail(message)
    this.index += 1
  }

  private parseValue(): JsonNode {
    if (this.depth >= MAX_DEPTH) this.fail(`JSON 嵌套层级超过 ${MAX_DEPTH} 层`)
    const start = this.index
    const ch = this.source[this.index]
    if (ch === '{') return this.parseObject(start)
    if (ch === '[') return this.parseArray(start)
    if (ch === '"') {
      const parsed = this.parseString()
      return { kind: 'string', value: parsed.value, raw: parsed.raw, start, end: this.index }
    }
    if (ch === '-' || (ch !== undefined && ch >= '0' && ch <= '9')) return this.parseNumber(start)
    if (this.source.startsWith('true', this.index)) {
      this.index += 4
      return { kind: 'boolean', value: true, start, end: this.index }
    }
    if (this.source.startsWith('false', this.index)) {
      this.index += 5
      return { kind: 'boolean', value: false, start, end: this.index }
    }
    if (this.source.startsWith('null', this.index)) {
      this.index += 4
      return { kind: 'null', start, end: this.index }
    }
    if (this.index >= this.source.length) this.fail('JSON 内容不完整')
    this.fail(`无法识别的字符 ${JSON.stringify(ch)}`)
  }

  private parseObject(start: number): JsonNode {
    this.depth += 1
    this.index += 1
    const entries: JsonEntry[] = []
    this.skipWhitespace()
    if (this.source[this.index] === '}') {
      this.index += 1
      this.depth -= 1
      return { kind: 'object', entries, start, end: this.index }
    }
    while (true) {
      this.skipWhitespace()
      if (this.source[this.index] !== '"') this.fail('对象的键必须是双引号字符串')
      const keyStart = this.index
      const key = this.parseString()
      const keyEnd = this.index
      this.skipWhitespace()
      this.expect(':', '对象的键后面应为冒号')
      this.skipWhitespace()
      const value = this.parseValue()
      entries.push({ key: key.value, rawKey: key.raw, keyStart, keyEnd, value })
      this.skipWhitespace()
      const next = this.source[this.index]
      if (next === ',') {
        this.index += 1
        this.skipWhitespace()
        if (this.source[this.index] === '}') this.fail('对象末尾不能有多余的逗号')
        continue
      }
      if (next === '}') {
        this.index += 1
        break
      }
      this.fail('对象中应为逗号或 }')
    }
    this.depth -= 1
    return { kind: 'object', entries, start, end: this.index }
  }

  private parseArray(start: number): JsonNode {
    this.depth += 1
    this.index += 1
    const items: JsonNode[] = []
    this.skipWhitespace()
    if (this.source[this.index] === ']') {
      this.index += 1
      this.depth -= 1
      return { kind: 'array', items, start, end: this.index }
    }
    while (true) {
      this.skipWhitespace()
      items.push(this.parseValue())
      this.skipWhitespace()
      const next = this.source[this.index]
      if (next === ',') {
        this.index += 1
        this.skipWhitespace()
        if (this.source[this.index] === ']') this.fail('数组末尾不能有多余的逗号')
        continue
      }
      if (next === ']') {
        this.index += 1
        break
      }
      this.fail('数组中应为逗号或 ]')
    }
    this.depth -= 1
    return { kind: 'array', items, start, end: this.index }
  }

  private parseString(): { value: string; raw: string } {
    const start = this.index
    if (this.source[this.index] !== '"') this.fail('此处应为字符串')
    this.index += 1
    let value = ''
    let segmentStart = this.index
    while (this.index < this.source.length) {
      const ch = this.source[this.index]
      if (ch === '"') {
        value += this.source.slice(segmentStart, this.index)
        this.index += 1
        return { value, raw: this.source.slice(start, this.index) }
      }
      if (ch === '\\') {
        value += this.source.slice(segmentStart, this.index)
        const escapeStart = this.index
        this.index += 1
        if (this.index >= this.source.length) this.fail('字符串转义没有结束', escapeStart)
        const escaped = this.source[this.index]
        this.index += 1
        switch (escaped) {
          case '"':
            value += '"'
            break
          case '\\':
            value += '\\'
            break
          case '/':
            value += '/'
            break
          case 'b':
            value += '\b'
            break
          case 'f':
            value += '\f'
            break
          case 'n':
            value += '\n'
            break
          case 'r':
            value += '\r'
            break
          case 't':
            value += '\t'
            break
          case 'u': {
            const hex = this.source.slice(this.index, this.index + 4)
            if (!/^[0-9a-fA-F]{4}$/.test(hex)) this.fail('\\u 后面应为 4 位十六进制数', escapeStart)
            value += String.fromCharCode(Number.parseInt(hex, 16))
            this.index += 4
            break
          }
          default:
            this.fail(`无效的转义字符 \\${escaped}`, escapeStart)
        }
        segmentStart = this.index
        continue
      }
      if (ch.charCodeAt(0) < 0x20) this.fail('字符串中包含未转义的控制字符')
      this.index += 1
    }
    this.fail('字符串缺少结束引号', start)
  }

  private parseNumber(start: number): JsonNode {
    if (this.source[this.index] === '-') this.index += 1
    const first = this.source[this.index]
    if (first === '0') {
      this.index += 1
      const next = this.source[this.index]
      if (next !== undefined && next >= '0' && next <= '9') this.fail('数字不能以多余的 0 开头', start)
    } else if (first !== undefined && first >= '1' && first <= '9') {
      while (this.index < this.source.length) {
        const ch = this.source[this.index]
        if (ch >= '0' && ch <= '9') this.index += 1
        else break
      }
    } else {
      this.fail('数字格式不正确', start)
    }
    if (this.source[this.index] === '.') {
      this.index += 1
      if (!(this.source[this.index] >= '0' && this.source[this.index] <= '9')) {
        this.fail('小数点后应为数字', start)
      }
      while (this.index < this.source.length) {
        const ch = this.source[this.index]
        if (ch >= '0' && ch <= '9') this.index += 1
        else break
      }
    }
    const exp = this.source[this.index]
    if (exp === 'e' || exp === 'E') {
      this.index += 1
      const sign = this.source[this.index]
      if (sign === '+' || sign === '-') this.index += 1
      if (!(this.source[this.index] >= '0' && this.source[this.index] <= '9')) {
        this.fail('指数部分应为数字', start)
      }
      while (this.index < this.source.length) {
        const ch = this.source[this.index]
        if (ch >= '0' && ch <= '9') this.index += 1
        else break
      }
    }
    return { kind: 'number', raw: this.source.slice(start, this.index), start, end: this.index }
  }
}

export function parseJson(source: string): JsonNode {
  if (source.length > JSON_MAX_INPUT_CHARS) {
    throw new Error('JSON 输入过大（上限约 5 MB）')
  }
  return new JsonParser(source).parse()
}

export interface JsonFormatOptions {
  indent?: number | string
  sortKeys?: boolean
}

function compareKeys(left: string, right: string): number {
  if (left < right) return -1
  if (left > right) return 1
  return 0
}

function indentation(options: JsonFormatOptions): string {
  const indent = options.indent ?? 2
  if (typeof indent === 'string') return indent
  return ' '.repeat(Math.max(0, Math.min(10, indent)))
}

export function stringifyJson(node: JsonNode, options: JsonFormatOptions = {}): string {
  const unit = indentation(options)
  const sortKeys = Boolean(options.sortKeys)

  function serialize(current: JsonNode, depth: number): string {
    switch (current.kind) {
      case 'string':
        return current.raw
      case 'number':
        return current.raw
      case 'boolean':
        return current.value ? 'true' : 'false'
      case 'null':
        return 'null'
      case 'array': {
        if (!current.items.length) return '[]'
        const children = current.items.map((item) => serialize(item, depth + 1))
        if (!unit) return `[${children.join(',')}]`
        const pad = unit.repeat(depth + 1)
        return `[\n${children.map((child) => `${pad}${child}`).join(',\n')}\n${unit.repeat(depth)}]`
      }
      case 'object': {
        if (!current.entries.length) return '{}'
        const entries = sortKeys
          ? current.entries.slice().sort((left, right) => compareKeys(left.key, right.key))
          : current.entries
        if (!unit) {
          return `{${entries.map((entry) => `${entry.rawKey}:${serialize(entry.value, depth + 1)}`).join(',')}}`
        }
        const pad = unit.repeat(depth + 1)
        const lines = entries.map((entry) => `${pad}${entry.rawKey}: ${serialize(entry.value, depth + 1)}`)
        return `{\n${lines.join(',\n')}\n${unit.repeat(depth)}}`
      }
    }
  }

  return serialize(node, 0)
}

export function prettyJson(source: string, options: JsonFormatOptions = {}): string {
  return stringifyJson(parseJson(source), options)
}

export function minifyJson(source: string): string {
  return stringifyJson(parseJson(source), { indent: '' })
}

export function escapeJsonString(text: string): string {
  return JSON.stringify(text).slice(1, -1)
}

export function unescapeJsonString(text: string): string {
  const trimmed = text.trim()
  const body = trimmed.length >= 2 && trimmed.startsWith('"') && trimmed.endsWith('"')
    ? trimmed.slice(1, -1)
    : text
  try {
    const parsed: unknown = JSON.parse(`"${body}"`)
    if (typeof parsed !== 'string') throw new Error('not string')
    return parsed
  } catch {
    throw new Error('不是有效的转义字符串：包含无法识别的转义或未转义的引号')
  }
}

export function formatJsonPath(segments: JsonPathSegment[]): string {
  let path = '$'
  for (const segment of segments) {
    if (typeof segment === 'number') {
      path += `[${segment}]`
      continue
    }
    if (/^[A-Za-z_$][A-Za-z0-9_$]*$/.test(segment)) {
      path += `.${segment}`
    } else {
      path += `[${JSON.stringify(segment)}]`
    }
  }
  return path
}

export function countJsonNodes(root: JsonNode): number {
  let count = 0
  const stack: JsonNode[] = [root]
  while (stack.length) {
    const node = stack.pop() as JsonNode
    count += 1
    if (node.kind === 'object') {
      for (const entry of node.entries) stack.push(entry.value)
    } else if (node.kind === 'array') {
      for (const item of node.items) stack.push(item)
    }
  }
  return count
}

export function nodePreview(node: JsonNode, maxLength = 80): string {
  let text: string
  switch (node.kind) {
    case 'object':
      text = `{…} ${node.entries.length} 项`
      break
    case 'array':
      text = `[…] ${node.items.length} 项`
      break
    case 'string':
      text = node.raw
      break
    case 'number':
      text = node.raw
      break
    case 'boolean':
      text = node.value ? 'true' : 'false'
      break
    case 'null':
      text = 'null'
      break
  }
  if (text.length > maxLength) return `${text.slice(0, maxLength)}…`
  return text
}

export function nodeToCompactJson(node: JsonNode): string {
  return stringifyJson(node, { indent: '' })
}

export function resolveJsonNodeByPath(root: JsonNode, path: JsonPathSegment[]): JsonNode | null {
  let current: JsonNode = root
  for (const segment of path) {
    if (typeof segment === 'number') {
      if (current.kind !== 'array' || segment < 0 || segment >= current.items.length) return null
      current = current.items[segment]
    } else {
      if (current.kind !== 'object') return null
      const entry = current.entries.find((item) => item.key === segment)
      if (!entry) return null
      current = entry.value
    }
  }
  return current
}

export function findJsonLocationAtOffset(root: JsonNode, offset: number): { path: JsonPathSegment[]; node: JsonNode } {
  let current: JsonNode = root
  const path: JsonPathSegment[] = []
  while (true) {
    if (offset < current.start || offset > current.end) {
      return { path, node: current }
    }
    if (current.kind === 'object') {
      let matched = false
      for (const entry of current.entries) {
        if (offset >= entry.keyStart && offset <= entry.value.start) {
          return { path: [...path, entry.key], node: entry.value }
        }
        if (offset >= entry.value.start && offset <= entry.value.end) {
          path.push(entry.key)
          current = entry.value
          matched = true
          break
        }
      }
      if (!matched) return { path, node: current }
    } else if (current.kind === 'array') {
      let matched = false
      for (let index = 0; index < current.items.length; index += 1) {
        const item = current.items[index]
        if (offset >= item.start && offset <= item.end) {
          path.push(index)
          current = item
          matched = true
          break
        }
      }
      if (!matched) return { path, node: current }
    } else {
      return { path, node: current }
    }
  }
}

export interface JsonTreeSearchMatch {
  path: JsonPathSegment[]
  key?: string
  node: JsonNode
}

export interface JsonTreeSearchResult {
  matches: JsonTreeSearchMatch[]
  total: number
}

export function searchJsonTree(
  root: JsonNode,
  query: string,
  limit = 200
): JsonTreeSearchResult {
  const needle = query.trim().toLowerCase()
  const matches: JsonTreeSearchMatch[] = []
  if (!needle) return { matches, total: 0 }
  const pathQuery = needle.startsWith('$')
  let total = 0
  const stack: { node: JsonNode; path: JsonPathSegment[]; key?: string }[] = [{ node: root, path: [] }]
  while (stack.length && total < 100000) {
    const current = stack.pop() as { node: JsonNode; path: JsonPathSegment[]; key?: string }
    const node = current.node
    let hit = false
    if (pathQuery) {
      hit = formatJsonPath(current.path).toLowerCase() === needle
    } else {
      const keyHit = current.key !== undefined && current.key.toLowerCase().includes(needle)
      let valueHit = false
      if (node.kind === 'string') valueHit = node.value.toLowerCase().includes(needle)
      else if (node.kind === 'number' || node.kind === 'boolean') {
        valueHit = nodePreview(node).toLowerCase().includes(needle)
      }
      hit = keyHit || valueHit
    }
    if (hit) {
      total += 1
      if (matches.length < limit) {
        matches.push({ path: current.path, key: current.key, node })
      }
    }
    if (node.kind === 'object') {
      for (let index = node.entries.length - 1; index >= 0; index -= 1) {
        const entry = node.entries[index]
        stack.push({
          node: entry.value,
          path: [...current.path, entry.key],
          key: entry.key
        })
      }
    } else if (node.kind === 'array') {
      for (let index = node.items.length - 1; index >= 0; index -= 1) {
        stack.push({
          node: node.items[index],
          path: [...current.path, index]
        })
      }
    }
  }
  return { matches, total }
}

export type JsonDiffType = 'added' | 'removed' | 'changed'

export interface JsonDiffItem {
  type: JsonDiffType
  path: JsonPathSegment[]
  oldText?: string
  newText?: string
}

function canonicalNumber(raw: string): string {
  let text = raw
  let sign = ''
  if (text.startsWith('-')) {
    sign = '-'
    text = text.slice(1)
  }
  let exponent = 0
  const expIndex = text.search(/[eE]/)
  if (expIndex >= 0) {
    exponent = Number(text.slice(expIndex + 1)) || 0
    text = text.slice(0, expIndex)
  }
  const dotIndex = text.indexOf('.')
  let digits = dotIndex >= 0 ? `${text.slice(0, dotIndex)}${text.slice(dotIndex + 1)}` : text
  const fractionLength = dotIndex >= 0 ? text.length - dotIndex - 1 : 0
  digits = digits.replace(/^0+/, '')
  if (!digits) return '0'
  exponent -= fractionLength
  const trimmed = digits.replace(/0+$/, '')
  exponent += digits.length - trimmed.length
  digits = trimmed
  return `${sign}${digits}e${exponent}`
}

export interface JsonDiffOptions {
  ignoreArrayOrder?: boolean
  ignoreFields?: string[]
}

export function diffJson(left: JsonNode, right: JsonNode, options: JsonDiffOptions = {}): JsonDiffItem[] {
  const ignoreOrder = Boolean(options.ignoreArrayOrder)
  const ignoreFields = new Set((options.ignoreFields ?? []).map((field) => field.trim()).filter(Boolean))
  const items: JsonDiffItem[] = []

  function signature(node: JsonNode): string {
    switch (node.kind) {
      case 'string':
        return `s:${JSON.stringify(node.value)}`
      case 'number':
        return `n:${canonicalNumber(node.raw)}`
      case 'boolean':
        return `b:${node.value}`
      case 'null':
        return 'null'
      case 'array': {
        const children = node.items.map(signature)
        if (ignoreOrder) children.sort()
        return `[${children.join(',')}]`
      }
      case 'object': {
        const map = new Map<string, string>()
        for (const entry of node.entries) {
          if (ignoreFields.has(entry.key)) continue
          map.set(entry.key, signature(entry.value))
        }
        const keys = [...map.keys()].sort(compareKeys)
        return `{${keys.map((key) => `${JSON.stringify(key)}:${map.get(key)}`).join(',')}}`
      }
    }
  }

  function record(type: JsonDiffType, path: JsonPathSegment[], oldNode?: JsonNode, newNode?: JsonNode): void {
    items.push({
      type,
      path,
      oldText: oldNode ? nodeToCompactJson(oldNode) : undefined,
      newText: newNode ? nodeToCompactJson(newNode) : undefined
    })
  }

  function walk(oldNode: JsonNode, newNode: JsonNode, path: JsonPathSegment[]): void {
    if (oldNode.kind !== newNode.kind) {
      record('changed', path, oldNode, newNode)
      return
    }
    switch (oldNode.kind) {
      case 'object': {
        const nextNode = newNode as Extract<JsonNode, { kind: 'object' }>
        const oldMap = new Map<string, JsonNode>()
        for (const entry of oldNode.entries) {
          if (!ignoreFields.has(entry.key)) oldMap.set(entry.key, entry.value)
        }
        const newMap = new Map<string, JsonNode>()
        for (const entry of nextNode.entries) {
          if (!ignoreFields.has(entry.key)) newMap.set(entry.key, entry.value)
        }
        const seen = new Set<string>()
        for (const [key, value] of oldMap) {
          seen.add(key)
          if (!newMap.has(key)) {
            record('removed', [...path, key], value)
          } else {
            walk(value, newMap.get(key) as JsonNode, [...path, key])
          }
        }
        for (const [key, value] of newMap) {
          if (!seen.has(key)) record('added', [...path, key], undefined, value)
        }
        return
      }
      case 'array': {
        const nextNode = newNode as Extract<JsonNode, { kind: 'array' }>
        if (ignoreOrder) {
          const nextSignatures = nextNode.items.map(signature)
          const matched = new Array<boolean>(nextNode.items.length).fill(false)
          for (let index = 0; index < oldNode.items.length; index += 1) {
            const oldItem = oldNode.items[index]
            const currentSignature = signature(oldItem)
            const matchIndex = nextSignatures.findIndex(
              (candidate, newIndex) => !matched[newIndex] && candidate === currentSignature
            )
            if (matchIndex >= 0) matched[matchIndex] = true
            else record('removed', [...path, index], oldItem)
          }
          for (let index = 0; index < nextNode.items.length; index += 1) {
            if (!matched[index]) record('added', [...path, index], undefined, nextNode.items[index])
          }
          return
        }
        const max = Math.max(oldNode.items.length, nextNode.items.length)
        for (let index = 0; index < max; index += 1) {
          if (index >= oldNode.items.length) {
            record('added', [...path, index], undefined, nextNode.items[index])
          } else if (index >= nextNode.items.length) {
            record('removed', [...path, index], oldNode.items[index], undefined)
          } else {
            walk(oldNode.items[index], nextNode.items[index], [...path, index])
          }
        }
        return
      }
      case 'string': {
        const nextNode = newNode as Extract<JsonNode, { kind: 'string' }>
        if (oldNode.value !== nextNode.value) record('changed', path, oldNode, newNode)
        return
      }
      case 'number': {
        const nextNode = newNode as Extract<JsonNode, { kind: 'number' }>
        if (canonicalNumber(oldNode.raw) !== canonicalNumber(nextNode.raw)) {
          record('changed', path, oldNode, newNode)
        }
        return
      }
      case 'boolean': {
        const nextNode = newNode as Extract<JsonNode, { kind: 'boolean' }>
        if (oldNode.value !== nextNode.value) record('changed', path, oldNode, newNode)
        return
      }
      case 'null':
        return
    }
  }

  walk(left, right, [])
  return items
}

type PathSelector =
  | { type: 'key'; key: string }
  | { type: 'index'; index: number }
  | { type: 'wildcard' }

interface PathStep {
  recursive: boolean
  selectors: PathSelector[]
}

export interface JsonPathResult {
  path: JsonPathSegment[]
  node: JsonNode
}

function readQuoted(text: string, start: number): { value: string; next: number } {
  const quote = text[start]
  let index = start + 1
  let value = ''
  while (index < text.length) {
    const ch = text[index]
    if (ch === quote) return { value, next: index + 1 }
    if (ch === '\\') {
      index += 1
      if (index >= text.length) break
      const escaped = text[index]
      index += 1
      switch (escaped) {
        case 'n':
          value += '\n'
          break
        case 'r':
          value += '\r'
          break
        case 't':
          value += '\t'
          break
        case 'b':
          value += '\b'
          break
        case 'f':
          value += '\f'
          break
        case 'u': {
          const hex = text.slice(index, index + 4)
          if (!/^[0-9a-fA-F]{4}$/.test(hex)) throw new Error('JSONPath 字符串中的 \\u 转义无效')
          value += String.fromCharCode(Number.parseInt(hex, 16))
          index += 4
          break
        }
        default:
          value += escaped
      }
      continue
    }
    value += ch
    index += 1
  }
  throw new Error('JSONPath 字符串没有结束引号')
}

function parseBracketSelectors(content: string): PathSelector[] {
  const selectors: PathSelector[] = []
  let index = 0
  while (index < content.length) {
    while (index < content.length && /\s/.test(content[index])) index += 1
    if (index >= content.length) break
    const ch = content[index]
    if (ch === '*' && content.slice(index + 1).trim() === '') {
      selectors.push({ type: 'wildcard' })
      index += 1
    } else if (ch === '"' || ch === "'") {
      const parsed = readQuoted(content, index)
      selectors.push({ type: 'key', key: parsed.value })
      index = parsed.next
    } else if (/[-0-9]/.test(ch)) {
      const match = /^-?\d+/.exec(content.slice(index))
      if (!match) throw new Error(`不支持的 JSONPath 选择器：${content}`)
      const value = Number(match[0])
      if (!Number.isInteger(value) || value < 0) {
        throw new Error('JSONPath 数组下标必须是非负整数')
      }
      selectors.push({ type: 'index', index: value })
      index += match[0].length
    } else if (ch === '?') {
      throw new Error('暂不支持 JSONPath 过滤表达式（?()）')
    } else {
      throw new Error(`不支持的 JSONPath 选择器：${content.trim()}`)
    }
    while (index < content.length && /\s/.test(content[index])) index += 1
    if (index < content.length) {
      if (content[index] !== ',') throw new Error(`不支持的 JSONPath 语法：${content}`)
      index += 1
    }
  }
  if (!selectors.length) throw new Error('JSONPath 方括号内不能为空')
  return selectors
}

function parseJsonPath(expression: string): PathStep[] {
  const text = expression.trim()
  if (!text.startsWith('$')) throw new Error('JSONPath 必须以 $ 开头')
  const steps: PathStep[] = []
  let index = 1
  while (index < text.length) {
    const ch = text[index]
    if (ch === '.') {
      if (text[index + 1] === '.') {
        index += 2
        if (index >= text.length) throw new Error('JSONPath 的 .. 后面缺少名称')
        const next = text[index]
        if (next === '*') {
          steps.push({ recursive: true, selectors: [{ type: 'wildcard' }] })
          index += 1
        } else if (next === '[') {
          const close = findBracketEnd(text, index)
          steps.push({ recursive: true, selectors: parseBracketSelectors(text.slice(index + 1, close)) })
          index = close + 1
        } else {
          const name = readMemberName(text, index)
          if (!name.value) throw new Error('JSONPath 的 .. 后面缺少名称')
          steps.push({ recursive: true, selectors: [{ type: 'key', key: name.value }] })
          index = name.next
        }
        continue
      }
      index += 1
      if (index >= text.length) throw new Error('JSONPath 的 . 后面缺少名称')
      if (text[index] === '*') {
        steps.push({ recursive: false, selectors: [{ type: 'wildcard' }] })
        index += 1
        continue
      }
      const name = readMemberName(text, index)
      if (!name.value) throw new Error('JSONPath 的 . 后面缺少名称')
      steps.push({ recursive: false, selectors: [{ type: 'key', key: name.value }] })
      index = name.next
      continue
    }
    if (ch === '[') {
      const close = findBracketEnd(text, index)
      steps.push({ recursive: false, selectors: parseBracketSelectors(text.slice(index + 1, close)) })
      index = close + 1
      continue
    }
    throw new Error(`JSONPath 在位置 ${index + 1} 处无法识别，应以 . 或 [ 连接`)
  }
  return steps
}

function findBracketEnd(text: string, start: number): number {
  let index = start + 1
  let quote = ''
  while (index < text.length) {
    const ch = text[index]
    if (quote) {
      if (ch === '\\') index += 2
      else {
        if (ch === quote) quote = ''
        index += 1
      }
      continue
    }
    if (ch === '"' || ch === "'") {
      quote = ch
      index += 1
      continue
    }
    if (ch === ']') return index
    index += 1
  }
  throw new Error('JSONPath 的 [ 缺少匹配的 ]')
}

function readMemberName(text: string, start: number): { value: string; next: number } {
  let index = start
  while (index < text.length && !'.[] \t\n\r'.includes(text[index])) index += 1
  return { value: text.slice(start, index), next: index }
}

function applySelector(
  node: JsonNode,
  path: JsonPathSegment[],
  selector: PathSelector,
  results: JsonPathResult[],
  max: number
): void {
  const push = (childPath: JsonPathSegment[], child: JsonNode): void => {
    if (results.length >= max) {
      throw new Error(`结果超过 ${max} 条上限，请缩小查询范围`)
    }
    results.push({ path: childPath, node: child })
  }
  if (selector.type === 'key') {
    if (node.kind !== 'object') return
    for (const entry of node.entries) {
      if (entry.key === selector.key) push([...path, entry.key], entry.value)
    }
    return
  }
  if (selector.type === 'index') {
    if (node.kind !== 'array') return
    if (selector.index < node.items.length) push([...path, selector.index], node.items[selector.index])
    return
  }
  if (node.kind === 'object') {
    for (const entry of node.entries) push([...path, entry.key], entry.value)
  } else if (node.kind === 'array') {
    for (let index = 0; index < node.items.length; index += 1) {
      push([...path, index], node.items[index])
    }
  }
}

function descendants(root: JsonNode): { path: JsonPathSegment[]; node: JsonNode }[] {
  const out: { path: JsonPathSegment[]; node: JsonNode }[] = []
  const stack: { path: JsonPathSegment[]; node: JsonNode }[] = [{ path: [], node: root }]
  while (stack.length) {
    const current = stack.pop() as { path: JsonPathSegment[]; node: JsonNode }
    out.push(current)
    if (current.node.kind === 'object') {
      for (let index = current.node.entries.length - 1; index >= 0; index -= 1) {
        const entry = current.node.entries[index]
        stack.push({ path: [...current.path, entry.key], node: entry.value })
      }
    } else if (current.node.kind === 'array') {
      for (let index = current.node.items.length - 1; index >= 0; index -= 1) {
        stack.push({ path: [...current.path, index], node: current.node.items[index] })
      }
    }
  }
  return out
}

export function queryJsonPath(
  root: JsonNode,
  expression: string,
  maxResults = JSON_PATH_MAX_RESULTS
): JsonPathResult[] {
  const steps = parseJsonPath(expression)
  let results: JsonPathResult[] = [{ path: [], node: root }]
  for (const step of steps) {
    const next: JsonPathResult[] = []
    if (step.recursive) {
      for (const current of results) {
        for (const candidate of descendants(current.node)) {
          for (const selector of step.selectors) {
            applySelector(
              candidate.node,
              [...current.path, ...candidate.path],
              selector,
              next,
              maxResults
            )
          }
        }
      }
    } else {
      for (const current of results) {
        for (const selector of step.selectors) {
          applySelector(current.node, current.path, selector, next, maxResults)
        }
      }
    }
    results = next
    if (!results.length) break
  }
  return results
}
