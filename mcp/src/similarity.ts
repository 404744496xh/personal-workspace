// 标题相似度只做「提醒」用，不做硬判重：中文短标题上字符二元组的 Dice 系数
// 足够识别措辞差异，且不引入分词或向量依赖。

export const SIMILARITY_THRESHOLD = 0.5

export function normalizeTitle(value: string): string {
  return value.toLowerCase().replace(/[\s\p{P}\p{S}]+/gu, '')
}

function bigrams(value: string): Set<string> {
  const chars = Array.from(value)
  const out = new Set<string>()
  if (chars.length === 1) {
    out.add(chars[0])
    return out
  }
  for (let i = 0; i < chars.length - 1; i += 1) {
    out.add(chars[i] + chars[i + 1])
  }
  return out
}

export function titleSimilarity(a: string, b: string): number {
  const left = normalizeTitle(a)
  const right = normalizeTitle(b)
  if (!left || !right) return 0
  if (left === right) return 1
  // 二元组对短标题太少，包含关系更可靠；太短的词包含关系容易误报，所以限 4 字以上
  if (left.length >= 4 && right.length >= 4
    && (left.includes(right) || right.includes(left))) {
    return 1
  }
  const x = bigrams(left)
  const y = bigrams(right)
  if (x.size === 0 || y.size === 0) return 0
  let common = 0
  for (const gram of x) {
    if (y.has(gram)) common += 1
  }
  return (2 * common) / (x.size + y.size)
}
