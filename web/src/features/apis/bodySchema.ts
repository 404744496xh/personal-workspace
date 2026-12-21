import type { ApiDocField } from './types'

export type BodyPath = Array<string | number>

export interface BodySchemaField {
  name: string
  type: string
  required: boolean
  description: string
  default: string
  enum: string[]
  example: string
  children: BodySchemaField[]
  extra?: boolean
}

export function blankSchemaField(name: string): BodySchemaField {
  return {
    name,
    type: '',
    required: false,
    description: '',
    default: '',
    enum: [],
    example: '',
    children: []
  }
}

function applyMeta(target: BodySchemaField, field: ApiDocField): void {
  target.type = field.type || target.type
  target.required = Boolean(field.required)
  target.description = field.description || target.description
  target.default = field.default || target.default
  target.enum = field.enum?.length ? field.enum.slice() : target.enum
  target.example = field.example || target.example
}

export function buildBodySchema(fields: ApiDocField[] | undefined): BodySchemaField[] {
  const roots: BodySchemaField[] = []
  for (const field of fields ?? []) {
    if (!field.name) continue
    const segments = field.name.split('.').filter(Boolean)
    let list = roots
    segments.forEach((segment, index) => {
      const isArray = segment.endsWith('[]')
      const name = isArray ? segment.slice(0, -2) : segment
      if (!name) return
      let node = list.find((item) => item.name === name)
      if (!node) {
        node = blankSchemaField(name)
        list.push(node)
      }
      if (index === segments.length - 1) applyMeta(node, field)
      list = node.children
    })
  }
  return roots
}

export function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

export interface MissingBodyField {
  key: string
  label: string
}

function isEmptyBodyValue(value: unknown): boolean {
  if (value === undefined || value === null) return true
  if (typeof value === 'string') return value.trim() === ''
  return false
}

function formatBodyPath(path: string[]): string {
  let result = ''
  for (const segment of path) {
    if (/^\d+$/.test(segment)) {
      result += `[${segment}]`
    } else {
      result += result ? `.${segment}` : segment
    }
  }
  return result
}

function collectMissingBodyFields(
  value: Record<string, unknown>,
  nodes: BodySchemaField[],
  parentPath: string[],
  out: MissingBodyField[]
): void {
  for (const node of nodes) {
    const path = [...parentPath, node.name]
    const fieldValue = value[node.name]
    if (node.required && isEmptyBodyValue(fieldValue)) {
      out.push({ key: path.join('.'), label: formatBodyPath(path) })
    }
    if (fieldValue === undefined || fieldValue === null || !node.children.length) continue
    if (Array.isArray(fieldValue)) {
      fieldValue.forEach((item, index) => {
        if (isPlainObject(item)) {
          collectMissingBodyFields(item, node.children, [...path, String(index)], out)
        }
      })
    } else if (isPlainObject(fieldValue)) {
      collectMissingBodyFields(fieldValue, node.children, path, out)
    }
  }
}

export function missingRequiredBodyFields(
  root: unknown,
  fields: ApiDocField[] | undefined
): MissingBodyField[] {
  if (!isPlainObject(root)) return []
  const out: MissingBodyField[] = []
  collectMissingBodyFields(root, buildBodySchema(fields), [], out)
  return out
}

export function inferType(value: unknown): string {
  if (Array.isArray(value)) return 'array'
  if (isPlainObject(value)) return 'object'
  if (typeof value === 'boolean') return 'boolean'
  if (typeof value === 'number') return Number.isInteger(value) ? 'integer' : 'number'
  if (typeof value === 'string') return 'string'
  return 'auto'
}

export function nodeFromValue(name: string, value: unknown, depth = 0): BodySchemaField {
  const node = blankSchemaField(name)
  node.extra = true
  if (Array.isArray(value)) {
    const objects = value.filter(isPlainObject).slice(0, 10)
    if (objects.length) {
      node.type = 'array<object>'
      const keys: string[] = []
      for (const item of objects) {
        for (const key of Object.keys(item)) {
          if (!keys.includes(key)) keys.push(key)
        }
      }
      if (depth < 4) {
        node.children = keys.map((key) => {
          const sample = objects.find((item) => key in item)?.[key]
          return nodeFromValue(key, sample, depth + 1)
        })
      }
      return node
    }
    const sample = value.find((item) => item !== null && item !== undefined)
    node.type = sample === undefined ? 'array<auto>' : `array<${inferType(sample)}>`
    return node
  }
  if (isPlainObject(value)) {
    node.type = 'object'
    if (depth < 4) {
      node.children = Object.keys(value).map((key) => nodeFromValue(key, value[key], depth + 1))
    }
    return node
  }
  node.type = inferType(value)
  return node
}

export function arrayInnerType(type: string): string {
  const match = /^array<(.+)>$/i.exec(type.trim())
  return match ? match[1].trim() : 'auto'
}

export function getAtPath(root: unknown, path: BodyPath): unknown {
  let current: unknown = root
  for (const key of path) {
    if (current === null || typeof current !== 'object') return undefined
    current = (current as Record<string | number, unknown>)[key]
  }
  return current
}

export function setAtPath(root: Record<string, unknown>, path: BodyPath, value: unknown): void {
  if (!path.length) return
  let current: Record<string | number, unknown> = root
  for (let index = 0; index < path.length - 1; index += 1) {
    const key = path[index]
    const nextKey = path[index + 1]
    const existing = current[key]
    if (existing === null || typeof existing !== 'object') {
      current[key] = typeof nextKey === 'number' ? [] : {}
    }
    current = current[key] as Record<string | number, unknown>
  }
  current[path[path.length - 1]] = value
}

export function deleteAtPath(root: Record<string, unknown>, path: BodyPath): void {
  if (!path.length) return
  const stack: Array<{ parent: Record<string | number, unknown>; key: string | number }> = []
  let current: Record<string | number, unknown> = root
  for (let index = 0; index < path.length - 1; index += 1) {
    const key = path[index]
    const existing = current[key]
    if (existing === null || typeof existing !== 'object') return
    stack.push({ parent: current, key })
    current = existing as Record<string | number, unknown>
  }
  const last = path[path.length - 1]
  if (Array.isArray(current) && typeof last === 'number') {
    current.splice(last, 1)
  } else {
    delete current[last]
  }
  while (stack.length) {
    const entry = stack.pop()
    if (!entry) break
    if (Array.isArray(entry.parent)) break
    const child = entry.parent[entry.key]
    if (isPlainObject(child) && Object.keys(child).length === 0) {
      delete entry.parent[entry.key]
    } else {
      break
    }
  }
}
