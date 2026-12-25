import { defineAsyncComponent, type Component } from 'vue'

export type ToolCategoryId = 'json' | 'encoding' | 'generate' | 'text' | 'dev'

export interface ToolCategory {
  id: ToolCategoryId
  label: string
}

export interface ToolDefinition {
  id: string
  name: string
  category: ToolCategoryId
  description: string
  keywords: string[]
  component: Component
  badge?: string
  badgeShort?: string
}

export const categories: ToolCategory[] = [
  { id: 'json', label: 'JSON' },
  { id: 'encoding', label: '编码与安全' },
  { id: 'generate', label: '生成' },
  { id: 'text', label: '文本' },
  { id: 'dev', label: '开发' }
]

export const tools: ToolDefinition[] = [
  {
    id: 'json-workbench',
    name: 'JSON 工作台',
    category: 'json',
    description: '原地格式化、压缩、键排序、修复/提取与转义，支持行号编辑器、路径搜索定位、表格/JSONPath 视图及 TypeScript、Zod、CSV、YAML、.env 转换。',
    keywords: ['json', 'format', 'formatting', 'minify', 'validate', 'pretty', 'tree', 'table', 'jsonpath', 'typescript', 'zod', 'csv', 'yaml', 'env', 'repair', 'extract', '格式化', '校验', '压缩', '树', '表格', '修复', '提取', '转换'],
    component: defineAsyncComponent(() => import('./tools/JsonWorkbenchTool.vue'))
  },
  {
    id: 'json-diff',
    name: 'JSON 对比',
    category: 'json',
    description: '对比两段 JSON 的新增、删除与修改，默认忽略对象键顺序，支持忽略数组顺序与按字段名忽略；保留大整数。',
    keywords: ['json', 'diff', 'compare', 'patch', 'ignore', 'order', 'fields', '对比', '差异', '比较', '忽略顺序', '忽略字段'],
    component: defineAsyncComponent(() => import('./tools/JsonDiffTool.vue'))
  },
  {
    id: 'base64',
    name: 'Base64 编解码',
    category: 'encoding',
    description: 'UTF-8 安全的 Base64 编码与解码，支持 Base64URL。',
    keywords: ['base64', 'base64url', 'encode', 'decode', '编码', '解码'],
    component: defineAsyncComponent(() => import('./tools/Base64Tool.vue'))
  },
  {
    id: 'url-codec',
    name: 'URL 编解码',
    category: 'encoding',
    description: '按 URL 组件、完整 URL 或表单值三种规则编码与解码。',
    keywords: ['url', 'uri', 'encode', 'decode', 'percent', 'encoding', '编码', '解码', '百分号'],
    component: defineAsyncComponent(() => import('./tools/UrlCodecTool.vue'))
  },
  {
    id: 'jwt',
    name: 'JWT 解码',
    category: 'encoding',
    description: '解析 JWT 的 header 与 payload，并检查 exp、iat、nbf 时间；只解码，不验证签名。',
    keywords: ['jwt', 'token', 'decode', 'bearer', 'json web token', '解码', '令牌'],
    component: defineAsyncComponent(() => import('./tools/JwtTool.vue'))
  },
  {
    id: 'hash',
    name: '哈希 / HMAC',
    category: 'encoding',
    description: '计算文本的 SHA-1 / SHA-256 / SHA-384 / SHA-512 摘要，可选 HMAC 密钥。',
    keywords: ['hash', 'sha', 'sha256', 'hmac', 'digest', '哈希', '摘要', '校验'],
    component: defineAsyncComponent(() => import('./tools/HashTool.vue'))
  },
  {
    id: 'rsa-keypair',
    name: 'RSA 密钥生成',
    category: 'encoding',
    description: '在浏览器本地生成 RSA 公私钥对，支持 OpenSSH（ssh-keygen / GitHub SSH）与 PEM（PKCS#8 / SPKI / PKCS#1）格式，2048 / 3072 / 4096 位。',
    keywords: ['rsa', 'ssh', 'ssh-keygen', 'github', 'id_rsa', 'id_rsa.pub', 'authorized_keys', 'key', 'keypair', 'public', 'private', 'pem', 'pkcs8', 'pkcs1', 'openssl', 'genrsa', '密钥', '公钥', '私钥', '生成'],
    component: defineAsyncComponent(() => import('./tools/RsaTool.vue'))
  },
  {
    id: 'uuid',
    name: 'UUID 生成',
    category: 'generate',
    description: '生成符合 RFC 4122 的 UUID v4，可批量生成并调整大小写。',
    keywords: ['uuid', 'guid', 'random', 'id', '生成'],
    component: defineAsyncComponent(() => import('./tools/UuidTool.vue'))
  },
  {
    id: 'password',
    name: '随机密码',
    category: 'generate',
    description: '使用加密安全随机数生成密码，可配置长度、字符集与排除易混淆字符。',
    keywords: ['password', 'random', 'secret', 'key', '密码', '随机', '生成'],
    component: defineAsyncComponent(() => import('./tools/PasswordTool.vue'))
  },
  {
    id: 'text-diff',
    name: '文本 Diff',
    category: 'text',
    description: '按行对比两段文本，标出新增、删除行与行号。',
    keywords: ['diff', 'text', 'compare', 'patch', '文本', '对比', '差异'],
    component: defineAsyncComponent(() => import('./tools/TextDiffTool.vue'))
  },
  {
    id: 'regex',
    name: '正则测试',
    category: 'text',
    description: '实时测试 JavaScript 正则表达式，展示匹配位置、分组与高亮；带执行超时保护。',
    keywords: ['regex', 'regexp', 'regular expression', 'match', 'test', '正则', '匹配'],
    component: defineAsyncComponent(() => import('./tools/RegexTool.vue'))
  },
  {
    id: 'text-tidy',
    name: '文本整理',
    category: 'text',
    description: '去重、排序、去空行、去除行首尾空白与反转行，并统计行数、字符数和字节数；支持按住 Alt+Shift 按列选择编辑。',
    keywords: ['text', 'dedupe', 'sort', 'lines', 'clean', 'stats', 'column', '去重', '排序', '统计', '列选择'],
    component: defineAsyncComponent(() => import('./tools/TextTidyTool.vue'))
  },
  {
    id: 'naming',
    name: '命名转换',
    category: 'text',
    description: '在 camelCase、snake_case、kebab-case 等常见命名风格之间转换。',
    keywords: ['case', 'naming', 'camel', 'snake', 'kebab', 'pascal', '命名', '大小写'],
    component: defineAsyncComponent(() => import('./tools/NamingTool.vue'))
  },
  {
    id: 'screenshot-ocr',
    name: '截图 OCR',
    category: 'text',
    description: '截取屏幕、粘贴或选择截图，识别其中的中英文文字；使用本机 Windows OCR，不上传云端。',
    keywords: ['ocr', 'screenshot', 'image', 'recognize', 'text', '截图', '识别', '文字识别', '图片转文字'],
    badge: '本机 Windows OCR · 不上传云端',
    badgeShort: '本机 OCR',
    component: defineAsyncComponent(() => import('./tools/ScreenshotOcrTool.vue'))
  },
  {
    id: 'timestamp',
    name: '时间戳转换',
    category: 'dev',
    description: 'Unix 秒 / 毫秒与本地、UTC 时间互转，自动识别时间戳单位。',
    keywords: ['timestamp', 'unix', 'time', 'date', 'epoch', '时间', '时间戳', '日期'],
    component: defineAsyncComponent(() => import('./tools/TimestampTool.vue'))
  },
  {
    id: 'url-parser',
    name: 'URL 解析器',
    category: 'dev',
    description: '拆解 URL 的协议、主机、路径、hash 与查询参数，可编辑参数后重组。',
    keywords: ['url', 'parse', 'query', 'params', 'uri', '解析', '参数'],
    component: defineAsyncComponent(() => import('./tools/UrlParserTool.vue'))
  },
  {
    id: 'color',
    name: '颜色转换',
    category: 'dev',
    description: 'HEX、RGB、HSL 互转，预览颜色并检查与黑白的对比度。',
    keywords: ['color', 'hex', 'rgb', 'hsl', 'contrast', '颜色', '配色', '对比度'],
    component: defineAsyncComponent(() => import('./tools/ColorTool.vue'))
  }
]

export function findTool(id: string | null | undefined): ToolDefinition | undefined {
  if (!id) return undefined
  return tools.find((tool) => tool.id === id)
}

export function categoryLabel(id: ToolCategoryId): string {
  return categories.find((category) => category.id === id)?.label ?? id
}
