import {
  nodeToCompactJson,
  parseJson,
  stringifyJson
} from './json'
import type { JsonEntry, JsonNode } from './json'
import { splitIdentifierWords } from './text'

function cleanJsonText(input: string): string {
  let output = ''
  let index = 0
  const length = input.length
  while (index < length) {
    const ch = input[index]
    if (ch === '/' && input[index + 1] === '/') {
      index += 2
      while (index < length && input[index] !== '\n') index += 1
      continue
    }
    if (ch === '/' && input[index + 1] === '*') {
      index += 2
      while (index < length && !(input[index] === '*' && input[index + 1] === '/')) index += 1
      index = Math.min(length, index + 2)
      continue
    }
    if (ch === '"') {
      output += ch
      index += 1
      while (index < length) {
        const current = input[index]
        output += current
        index += 1
        if (current === '\\') {
          if (index < length) {
            output += input[index]
            index += 1
          }
          continue
        }
        if (current === '"') break
      }
      continue
    }
    if (ch === "'") {
      index += 1
      let value = ''
      while (index < length) {
        const current = input[index]
        if (current === '\\') {
          index += 1
          if (index >= length) break
          const escaped = input[index]
          index += 1
          switch (escaped) {
            case "'":
              value += "'"
              break
            case '"':
              value += '"'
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
            case 'b':
              value += '\b'
              break
            case 'f':
              value += '\f'
              break
            case '\\':
              value += '\\'
              break
            case '/':
              value += '/'
              break
            case 'u': {
              const hex = input.slice(index, index + 4)
              if (/^[0-9a-fA-F]{4}$/.test(hex)) {
                value += String.fromCharCode(Number.parseInt(hex, 16))
                index += 4
              } else {
                value += 'u'
              }
              break
            }
            case '\n':
              break
            default:
              value += escaped
          }
          continue
        }
        if (current === "'") {
          index += 1
          break
        }
        if (current === '\n') break
        value += current
        index += 1
      }
      output += JSON.stringify(value)
      continue
    }
    if (ch === ',') {
      let lookahead = index + 1
      while (lookahead < length && /\s/.test(input[lookahead])) lookahead += 1
      if (input[lookahead] === '}' || input[lookahead] === ']') {
        index += 1
        continue
      }
    }
    output += ch
    index += 1
  }
  return output.replace(/^\uFEFF/, '').trim()
}

function findJsonCandidates(text: string): string[] {
  const candidates: string[] = []
  for (let start = 0; start < text.length && candidates.length < 30; start += 1) {
    const open = text[start]
    if (open !== '{' && open !== '[') continue
    const stack: string[] = [open]
    let index = start + 1
    let inString = ''
    while (index < text.length && stack.length) {
      const ch = text[index]
      if (inString) {
        if (ch === '\\') {
          index += 2
          continue
        }
        if (ch === inString) inString = ''
        index += 1
        continue
      }
      if (ch === '"' || ch === "'") {
        inString = ch
        index += 1
        continue
      }
      if (ch === '{' || ch === '[') {
        stack.push(ch)
      } else if (ch === '}' || ch === ']') {
        const expected = stack[stack.length - 1] === '{' ? '}' : ']'
        if (ch !== expected) break
        stack.pop()
        if (!stack.length) {
          candidates.push(text.slice(start, index + 1))
          break
        }
      }
      index += 1
    }
  }
  return candidates.sort((left, right) => right.length - left.length)
}

function tryParseCleaned(text: string): JsonNode | null {
  try {
    return parseJson(cleanJsonText(text))
  } catch {
    return null
  }
}

function unescapeDoubleQuotes(text: string): string {
  return text.replace(/\\"/g, '"').replace(/\\\\/g, '\\')
}

export function fixAndExtractJson(input: string, indent: string | number = 2): string {
  const trimmed = input.trim()
  if (!trimmed) throw new Error('请输入需要修复或提取的内容')
  let node = tryParseCleaned(trimmed)
  if (!node && trimmed.startsWith('"') && trimmed.endsWith('"')) {
    try {
      const outer = parseJson(trimmed)
      if (outer.kind === 'string') node = tryParseCleaned(outer.value)
    } catch {
      // Ignore and continue with candidate extraction.
    }
  }
  if (!node) {
    const candidates = findJsonCandidates(trimmed)
    for (const candidate of candidates) {
      node = tryParseCleaned(candidate)
      if (!node && /\\"/.test(candidate)) node = tryParseCleaned(unescapeDoubleQuotes(candidate))
      if (node) break
    }
  }
  if (!node) throw new Error('没有找到可解析的 JSON 内容（已尝试去除注释、单引号、尾逗号并提取片段）')
  return stringifyJson(node, { indent })
}

function expandNode(node: JsonNode): { node: JsonNode; count: number } {
  if (node.kind === 'string') {
    const trimmed = node.value.trim()
    if (trimmed.startsWith('{') || trimmed.startsWith('[')) {
      try {
        const nested = parseJson(trimmed)
        const expanded = expandNode(nested)
        return { node: expanded.node, count: expanded.count + 1 }
      } catch {
        return { node, count: 0 }
      }
    }
    return { node, count: 0 }
  }
  if (node.kind === 'object') {
    let count = 0
    let changed = false
    const entries: JsonEntry[] = node.entries.map((entry) => {
      const result = expandNode(entry.value)
      if (result.count > 0) {
        count += result.count
        changed = true
        return { ...entry, value: result.node }
      }
      return entry
    })
    return { node: changed ? { ...node, entries } : node, count }
  }
  if (node.kind === 'array') {
    let count = 0
    let changed = false
    const items = node.items.map((item) => {
      const result = expandNode(item)
      if (result.count > 0) {
        count += result.count
        changed = true
        return result.node
      }
      return item
    })
    return { node: changed ? { ...node, items } : node, count }
  }
  return { node, count: 0 }
}

export function expandNestedJson(source: string, indent: string | number = 2): string {
  const root = parseJson(source)
  const result = expandNode(root)
  if (!result.count) throw new Error('没有找到可展开的嵌套 JSON 字符串（只展开以 { 或 [ 开头的字符串值）')
  return stringifyJson(result.node, { indent })
}

export function escapeJsonAsString(source: string): string {
  return JSON.stringify(source)
}

function toPascalName(input: string, fallback: string): string {
  const words = splitIdentifierWords(input)
  if (!words.length) return fallback
  return words.map((word) => `${word.charAt(0).toUpperCase()}${word.slice(1).toLowerCase()}`).join('')
}

function propertyKey(key: string): string {
  return /^[A-Za-z_$][A-Za-z0-9_$]*$/.test(key) ? key : JSON.stringify(key)
}

function lastEntries(entries: JsonEntry[]): JsonEntry[] {
  const map = new Map<string, JsonEntry>()
  for (const entry of entries) map.set(entry.key, entry)
  return [...map.values()]
}

export function generateTypeScript(root: JsonNode, rootName = 'Root'): string {
  const interfaces: string[] = []
  const usedNames = new Set<string>()

  const uniqueName = (hint: string, fallback: string): string => {
    const base = toPascalName(hint, fallback) || fallback
    let name = base
    let suffix = 2
    while (usedNames.has(name)) {
      name = `${base}${suffix}`
      suffix += 1
    }
    usedNames.add(name)
    return name
  }

  function singularHint(hint: string): string {
  const words = splitIdentifierWords(hint)
  if (!words.length) return 'Item'
  const last = words[words.length - 1]
  const lower = last.toLowerCase()
  if (/ies$/.test(lower) && lower.length > 3) {
    words[words.length - 1] = `${last.slice(0, -3)}y`
    return words.join(' ')
  }
  if (/s$/.test(lower) && !/ss$/.test(lower) && lower.length > 3) {
    words[words.length - 1] = last.slice(0, -1)
    return words.join(' ')
  }
  return `${hint}Item`
}

function typeOf(node: JsonNode, hint: string): string {
    switch (node.kind) {
      case 'string':
        return 'string'
      case 'number':
        return 'number'
      case 'boolean':
        return 'boolean'
      case 'null':
        return 'null'
      case 'array': {
        if (!node.items.length) return 'unknown[]'
        const nonNull = node.items.filter((item) => item.kind !== 'null')
        if (!nonNull.length) return 'null[]'
        const sameContainer = nonNull.every((item) => item.kind === 'object')
          || nonNull.every((item) => item.kind === 'array')
        if (sameContainer) {
          const element = typeOf(nonNull[0], singularHint(hint))
          return `${element.includes(' | ') ? `(${element})` : element}[]`
        }
        const types = [...new Set(nonNull.map((item) => typeOf(item, singularHint(hint))))]
        if (node.items.some((item) => item.kind === 'null')) types.push('null')
        return `${types.length > 1 ? `(${types.join(' | ')})` : types[0]}[]`
      }
      case 'object': {
        const entries = lastEntries(node.entries)
        if (!entries.length) return 'Record<string, unknown>'
        const name = uniqueName(hint, 'Item')
        const lines = entries.map((entry) => `  ${propertyKey(entry.key)}: ${typeOf(entry.value, entry.key)}`)
        interfaces.push(`export interface ${name} {\n${lines.join('\n')}\n}`)
        return name
      }
    }
  }

  let rootType: string
  if (root.kind === 'object' && lastEntries(root.entries).length > 0) {
    usedNames.add(rootName)
    rootType = rootName
    // Reuse the same naming logic but force the root interface name.
    const lines = lastEntries(root.entries).map((entry) => `  ${propertyKey(entry.key)}: ${typeOf(entry.value, entry.key)}`)
    interfaces.push(`export interface ${rootName} {\n${lines.join('\n')}\n}`)
  } else {
    rootType = typeOf(root, rootName)
  }
  const head = root.kind === 'object' && rootType === rootName
    ? ''
    : `export type ${rootName} = ${rootType}\n`
  return `${interfaces.join('\n\n')}${head ? `\n${head}` : ''}`.replace(/^\n+/, '').trimEnd() + '\n'
}

export function generateZodSchema(root: JsonNode): string {
  function zodOf(node: JsonNode): string {
    switch (node.kind) {
      case 'string':
        return 'z.string()'
      case 'number':
        return 'z.number()'
      case 'boolean':
        return 'z.boolean()'
      case 'null':
        return 'z.null()'
      case 'array': {
        if (!node.items.length) return 'z.array(z.unknown())'
        const nonNull = node.items.filter((item) => item.kind !== 'null')
        if (!nonNull.length) return 'z.array(z.null())'
        const candidates = nonNull.every((item) => item.kind === 'object')
          ? [zodOf(nonNull[0])]
          : [...new Set(nonNull.map((item) => zodOf(item)))]
        if (node.items.some((item) => item.kind === 'null')) candidates.push('z.null()')
        const element = candidates.length === 1 ? candidates[0] : `z.union([${candidates.join(', ')}])`
        return `z.array(${element})`
      }
      case 'object': {
        const entries = lastEntries(node.entries)
        if (!entries.length) return 'z.object({})'
        const lines = entries.map((entry) => `  ${propertyKey(entry.key)}: ${zodOf(entry.value)},`)
        return `z.object({\n${lines.join('\n')}\n})`
      }
    }
  }
  return `import { z } from 'zod'\n\nexport const schema = ${zodOf(root)}\n`
}

function primitiveCell(node: JsonNode): string {
  switch (node.kind) {
    case 'string':
      return node.value
    case 'number':
      return node.raw
    case 'boolean':
      return node.value ? 'true' : 'false'
    case 'null':
      return ''
    default:
      return nodeToCompactJson(node)
  }
}

export interface JsonTableData {
  columns: string[]
  rows: string[][]
}

export function buildJsonTable(root: JsonNode): JsonTableData {
  if (root.kind === 'array') {
    if (!root.items.length) return { columns: [], rows: [] }
    if (root.items.every((item) => item.kind === 'object')) {
      const columns: string[] = []
      const seen = new Set<string>()
      for (const item of root.items) {
        if (item.kind !== 'object') continue
        for (const entry of item.entries) {
          if (!seen.has(entry.key)) {
            seen.add(entry.key)
            columns.push(entry.key)
          }
        }
      }
      const rows = root.items.map((item) => {
        const map = new Map<string, JsonNode>()
        if (item.kind === 'object') {
          for (const entry of item.entries) map.set(entry.key, entry.value)
        }
        return columns.map((column) => {
          const value = map.get(column)
          return value ? primitiveCell(value) : ''
        })
      })
      return { columns, rows }
    }
    if (root.items.every((item) => item.kind === 'array')) {
      const width = Math.max(0, ...root.items.map((item) => (item.kind === 'array' ? item.items.length : 0)))
      const columns = Array.from({ length: width }, (_, index) => `列 ${index + 1}`)
      const rows = root.items.map((item) => {
        const cells = item.kind === 'array' ? item.items : []
        return Array.from({ length: width }, (_, index) => (cells[index] ? primitiveCell(cells[index]) : ''))
      })
      return { columns, rows }
    }
    return {
      columns: ['值'],
      rows: root.items.map((item) => [primitiveCell(item)])
    }
  }
  if (root.kind === 'object') {
    return {
      columns: ['字段', '值'],
      rows: root.entries.map((entry) => [entry.key, primitiveCell(entry.value)])
    }
  }
  return { columns: ['值'], rows: [[primitiveCell(root)]] }
}

function csvCell(value: string): string {
  if (/[",\n\r]/.test(value)) return `"${value.replace(/"/g, '""')}"`
  return value
}

export function toCsv(root: JsonNode): string {
  const table = buildJsonTable(root)
  if (!table.columns.length) return ''
  const lines = [table.columns.map(csvCell).join(',')]
  for (const row of table.rows) lines.push(row.map(csvCell).join(','))
  return `${lines.join('\n')}\n`
}

function yamlKey(key: string): string {
  if (/^[A-Za-z_][A-Za-z0-9_.-]*$/.test(key)) return key
  return JSON.stringify(key)
}

function yamlScalar(node: JsonNode): string | null {
  switch (node.kind) {
    case 'string': {
      const value = node.value
      const needsQuote = value === ''
        || /^\s|\s$/.test(value)
        || /[\n\r]/.test(value)
        || /^(true|false|null|yes|no|on|off|~)$/i.test(value)
        || /^[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?$/.test(value)
        || /^[!&*?|>@`"'%#,[\]{}:]/.test(value)
        || value.includes(': ')
        || value.includes(' #')
      return needsQuote ? JSON.stringify(value) : value
    }
    case 'number':
      return node.raw
    case 'boolean':
      return node.value ? 'true' : 'false'
    case 'null':
      return 'null'
    case 'object':
      return node.entries.length ? null : '{}'
    case 'array':
      return node.items.length ? null : '[]'
  }
}

function yamlNode(node: JsonNode, level: number): string {
  const pad = '  '.repeat(level)
  if (node.kind === 'object') {
    const entries = lastEntries(node.entries)
    if (!entries.length) return `${pad}{}`
    return entries.map((entry) => {
      const inline = yamlScalar(entry.value)
      if (inline !== null) return `${pad}${yamlKey(entry.key)}: ${inline}`
      return `${pad}${yamlKey(entry.key)}:\n${yamlNode(entry.value, level + 1)}`
    }).join('\n')
  }
  if (node.kind === 'array') {
    if (!node.items.length) return `${pad}[]`
    return node.items.map((item) => {
      const inline = yamlScalar(item)
      if (inline !== null) return `${pad}- ${inline}`
      return `${pad}-\n${yamlNode(item, level + 1)}`
    }).join('\n')
  }
  return `${pad}${yamlScalar(node) ?? ''}`
}

export function toYaml(root: JsonNode): string {
  return `${yamlNode(root, 0)}\n`
}

function envKey(input: string): string {
  const normalized = input
    .replace(/([a-z0-9])([A-Z])/g, '$1_$2')
    .replace(/[^A-Za-z0-9_]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .toUpperCase()
  return normalized || 'VALUE'
}

function envValue(node: JsonNode): string {
  if (node.kind === 'string') {
    const value = node.value
    if (/^[A-Za-z0-9_./:@+-]+$/.test(value)) return value
    return `"${value.replace(/\\/g, '\\\\').replace(/"/g, '\\"').replace(/\n/g, '\\n').replace(/\r/g, '\\r')}"`
  }
  if (node.kind === 'number') return node.raw
  if (node.kind === 'boolean') return node.value ? 'true' : 'false'
  if (node.kind === 'null') return ''
  return `"${nodeToCompactJson(node).replace(/\\/g, '\\\\').replace(/"/g, '\\"')}"`
}

export function toEnv(root: JsonNode): string {
  if (root.kind !== 'object') throw new Error('导出 .env 需要根节点是 JSON 对象')
  const lines: string[] = []
  const used = new Map<string, number>()
  const visit = (node: JsonNode, prefix: string): void => {
    if (node.kind === 'object') {
      if (!node.entries.length && prefix) addLine(prefix, '{}')
      for (const entry of lastEntries(node.entries)) {
        const key = envKey(entry.key)
        const nextPrefix = prefix ? `${prefix}_${key}` : key
        if (entry.value.kind === 'object') visit(entry.value, nextPrefix)
        else addLine(nextPrefix, envValue(entry.value))
      }
      return
    }
    addLine(prefix || 'VALUE', envValue(node))
  }
  const addLine = (key: string, value: string): void => {
    const count = used.get(key) ?? 0
    used.set(key, count + 1)
    const finalKey = count ? `${key}_${count + 1}` : key
    lines.push(`${finalKey}=${value}`)
  }
  visit(root, '')
  return `${lines.join('\n')}\n`
}
