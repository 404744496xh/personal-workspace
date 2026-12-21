export interface AvatarPreset {
  key: string
  label: string
  url: string
}

const COLORS = [
  '#ef4444',
  '#f97316',
  '#f59e0b',
  '#84cc16',
  '#10b981',
  '#14b8a6',
  '#06b6d4',
  '#3b82f6',
  '#6366f1',
  '#8b5cf6',
  '#d946ef',
  '#ec4899'
]

const MASKS = [
  ['11011', '11011', '11111', '01110', '00100'],
  ['10101', '11111', '10101', '11111', '10101'],
  ['01110', '11111', '11111', '11111', '01110'],
  ['11011', '10101', '10101', '11111', '01110'],
  ['11111', '10001', '10101', '10001', '11111'],
  ['01010', '11111', '01010', '11111', '01010'],
  ['11011', '01110', '00100', '01110', '11011'],
  ['10101', '10101', '11111', '01010', '00100'],
  ['01110', '10101', '01110', '01010', '11011'],
  ['10001', '11011', '11111', '01110', '00100'],
  ['11111', '01110', '00100', '01110', '11111'],
  ['10101', '10101', '01010', '10101', '10101']
]

function svgAvatar(color: string, rows: string[]): string {
  const cells: string[] = []
  rows.forEach((row, y) => {
    for (let x = 0; x < 5; x += 1) {
      if (row[x] !== '1') continue
      cells.push(
        `<rect x="${12 + x * 8}" y="${12 + y * 8}" width="8" height="8" rx="2.5"/>`
      )
    }
  })
  return (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">'
    + `<rect width="64" height="64" rx="32" fill="${color}"/>`
    + `<g fill="#ffffff" fill-opacity="0.92">${cells.join('')}</g></svg>`
  )
}

function toDataUrl(svg: string): string {
  return `data:image/svg+xml;base64,${btoa(svg)}`
}

export const AVATAR_PRESETS: AvatarPreset[] = COLORS.map((color, index) => ({
  key: `preset-${index + 1}`,
  label: `预设头像 ${index + 1}`,
  url: toDataUrl(svgAvatar(color, MASKS[index]))
}))
