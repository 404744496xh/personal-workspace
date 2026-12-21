export type JsonTokenType = 'plain' | 'punct' | 'key' | 'string' | 'number' | 'literal' | 'bracket'

export interface JsonHighlightToken {
  start: number
  end: number
  text: string
  type: JsonTokenType
  depth?: number
}

export interface JsonHighlightAnalysis {
  tokens: JsonHighlightToken[]
  pairs: Map<number, number>
  highlighted: boolean
}

export const JSON_HIGHLIGHT_LIMIT = 150_000

const PLAIN_CLASS = 'text-[#18181b] dark:text-[#ededed]'
const KEY_CLASS = 'font-medium text-[#18181b] dark:text-[#fafafa]'
const STRING_CLASS = 'text-[#15803d] dark:text-[#4ade80]'
const NUMBER_CLASS = 'text-[#b45309] dark:text-[#fbbf24]'
const LITERAL_CLASS = 'text-[#7c3aed] dark:text-[#c4b5fd]'
const PUNCT_CLASS = 'text-[#71717a] dark:text-[#a1a1a1]'
const BRACKET_CLASSES = [
  'text-[#a16207] dark:text-[#facc15]',
  'text-[#0e7490] dark:text-[#67e8f9]',
  'text-[#7e22ce] dark:text-[#d8b4fe]',
  'text-[#71717a] dark:text-[#a1a1a1]'
]
const BRACKET_MATCH_CLASS = 'rounded-[2px] bg-[#fde68a]/70 text-[#92400e] dark:bg-[#facc15]/25 dark:text-[#fde68a]'

export function jsonTokenClass(token: JsonHighlightToken, matched = false): string {
  if (token.type === 'bracket') {
    if (matched) return BRACKET_MATCH_CLASS
    return BRACKET_CLASSES[(token.depth ?? 0) % BRACKET_CLASSES.length]
  }
  switch (token.type) {
    case 'key':
      return KEY_CLASS
    case 'string':
      return STRING_CLASS
    case 'number':
      return NUMBER_CLASS
    case 'literal':
      return LITERAL_CLASS
    case 'punct':
      return PUNCT_CLASS
    default:
      return PLAIN_CLASS
  }
}

function matchBracket(open: string, close: string): boolean {
  return (open === '{' && close === '}') || (open === '[' && close === ']')
}

export function analyzeJsonSource(source: string): JsonHighlightAnalysis {
  const pairs = new Map<number, number>()
  if (!source) return { tokens: [], pairs, highlighted: true }
  if (source.length > JSON_HIGHLIGHT_LIMIT) {
    return {
      tokens: [{ start: 0, end: source.length, text: source, type: 'plain' }],
      pairs,
      highlighted: false
    }
  }
  const tokens: JsonHighlightToken[] = []
  const stack: { char: string; offset: number; depth: number }[] = []
  let index = 0
  const length = source.length

  const push = (type: JsonTokenType, start: number, end: number, depth?: number): void => {
    if (end <= start) return
    if (type === 'plain') {
      const last = tokens[tokens.length - 1]
      if (last && last.type === 'plain' && last.end === start) {
        last.end = end
        last.text += source.slice(start, end)
        return
      }
    }
    tokens.push({ start, end, text: source.slice(start, end), type, depth })
  }

  while (index < length) {
    const ch = source[index]
    if (ch === ' ' || ch === '\t' || ch === '\n' || ch === '\r') {
      const start = index
      while (index < length && (source[index] === ' ' || source[index] === '\t' || source[index] === '\n' || source[index] === '\r')) {
        index += 1
      }
      push('plain', start, index)
      continue
    }
    if (ch === '"') {
      const start = index
      let cursor = index + 1
      while (cursor < length) {
        const current = source[cursor]
        if (current === '\\') {
          cursor = Math.min(length, cursor + 2)
          continue
        }
        if (current === '"') {
          cursor += 1
          break
        }
        if (current === '\n') break
        cursor += 1
      }
      let lookahead = cursor
      while (lookahead < length && /\s/.test(source[lookahead])) lookahead += 1
      const isKey = source[lookahead] === ':'
      push(isKey ? 'key' : 'string', start, cursor)
      index = cursor
      continue
    }
    if (ch === '{' || ch === '[') {
      const depth = Math.min(3, stack.length)
      stack.push({ char: ch, offset: index, depth })
      push('bracket', index, index + 1, depth)
      index += 1
      continue
    }
    if (ch === '}' || ch === ']') {
      const top = stack[stack.length - 1]
      let depth = Math.min(3, Math.max(0, stack.length - 1))
      if (top && matchBracket(top.char, ch)) {
        stack.pop()
        depth = top.depth
        pairs.set(top.offset, index)
        pairs.set(index, top.offset)
      }
      push('bracket', index, index + 1, depth)
      index += 1
      continue
    }
    if (ch === ':' || ch === ',') {
      push('punct', index, index + 1)
      index += 1
      continue
    }
    if (ch === '-' || (ch >= '0' && ch <= '9')) {
      const match = /^-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?/.exec(source.slice(index, index + 64))
      if (match) {
        push('number', index, index + match[0].length)
        index += match[0].length
        continue
      }
    }
    if (ch === 't' || ch === 'f' || ch === 'n') {
      const match = /^(?:true|false|null)(?![A-Za-z0-9_])/.exec(source.slice(index, index + 8))
      if (match) {
        push('literal', index, index + match[0].length)
        index += match[0].length
        continue
      }
    }
    push('plain', index, index + 1)
    index += 1
  }

  return { tokens, pairs, highlighted: true }
}
