import type { VaultField, VaultItemType } from './types'

export interface FieldTemplate {
  label: string
  secret: boolean
  multiline?: boolean
  placeholder?: string
}

export interface ItemTypeTemplate {
  type: VaultItemType
  label: string
  fields: FieldTemplate[]
}

export const ITEM_TYPES: ItemTypeTemplate[] = [
  {
    type: 'login',
    label: '登录密码',
    fields: [
      { label: '用户名', secret: false },
      { label: '密码', secret: true },
      { label: '网址', secret: false, placeholder: 'https://' }
    ]
  },
  {
    type: 'api_key',
    label: 'API Key',
    fields: [
      { label: '服务商', secret: false },
      { label: 'Key', secret: true },
      { label: '安全密钥 / Secret', secret: true },
      { label: '接口地址', secret: false, placeholder: 'https://' }
    ]
  },
  {
    type: 'ssh',
    label: 'SSH 密钥',
    fields: [
      { label: '主机', secret: false },
      { label: '用户名', secret: false },
      { label: '端口', secret: false, placeholder: '22' },
      { label: '私钥', secret: true, multiline: true },
      { label: '密钥口令', secret: true }
    ]
  },
  {
    type: 'database',
    label: '数据库',
    fields: [
      { label: '类型', secret: false, placeholder: 'PostgreSQL' },
      { label: '主机', secret: false },
      { label: '端口', secret: false },
      { label: '数据库', secret: false },
      { label: '用户名', secret: false },
      { label: '密码', secret: true },
      { label: '连接串', secret: true, multiline: true }
    ]
  },
  {
    type: 'server',
    label: '服务器',
    fields: [
      { label: '主机', secret: false },
      { label: '端口', secret: false, placeholder: '22' },
      { label: '用户名', secret: false },
      { label: '密码', secret: true }
    ]
  },
  {
    type: 'payment',
    label: '支付 / 银行卡',
    fields: [
      { label: '银行 / 机构', secret: false },
      { label: '卡号', secret: true },
      { label: '持卡人', secret: false },
      { label: '有效期', secret: false },
      { label: 'CVV', secret: true }
    ]
  },
  {
    type: 'recovery',
    label: '恢复码',
    fields: [
      { label: '服务 / 账号', secret: false },
      { label: '恢复码', secret: true, multiline: true }
    ]
  },
  {
    type: 'custom',
    label: '自定义',
    fields: [{ label: '内容', secret: true, multiline: true }]
  }
]

export interface ProviderPreset {
  label: string
  title: string
  fields: FieldTemplate[]
}

const apiAddress: FieldTemplate = {
  label: '接口地址',
  secret: false,
  placeholder: 'https://'
}

export const API_PROVIDERS: ProviderPreset[] = [
  {
    label: 'OpenAI',
    title: 'OpenAI API Key',
    fields: [
      { label: '服务商', secret: false },
      { label: 'Key', secret: true },
      apiAddress
    ]
  },
  {
    label: 'Anthropic',
    title: 'Anthropic API Key',
    fields: [
      { label: '服务商', secret: false },
      { label: 'Key', secret: true },
      apiAddress
    ]
  },
  {
    label: 'Google Gemini',
    title: 'Gemini API Key',
    fields: [
      { label: '服务商', secret: false },
      { label: 'Key', secret: true },
      apiAddress
    ]
  },
  {
    label: 'DeepSeek',
    title: 'DeepSeek API Key',
    fields: [
      { label: '服务商', secret: false },
      { label: 'Key', secret: true },
      apiAddress
    ]
  },
  {
    label: '通义千问',
    title: '通义千问 API Key',
    fields: [
      { label: '服务商', secret: false },
      { label: 'Key', secret: true },
      apiAddress
    ]
  },
  {
    label: '高德地图',
    title: '高德地图 Web 服务',
    fields: [
      { label: '服务商', secret: false },
      { label: 'Key', secret: true },
      { label: '安全密钥', secret: true },
      { label: '用途', secret: false }
    ]
  },
  {
    label: 'GitHub',
    title: 'GitHub Token',
    fields: [
      { label: '服务商', secret: false },
      { label: 'Token', secret: true },
      { label: '权限范围', secret: false }
    ]
  },
  {
    label: '微信支付',
    title: '微信支付商户配置',
    fields: [
      { label: '服务商', secret: false },
      { label: 'AppID', secret: false },
      { label: 'AppSecret', secret: true },
      { label: '商户号', secret: false },
      { label: 'APIv3 密钥', secret: true }
    ]
  },
  {
    label: '支付宝',
    title: '支付宝开放平台配置',
    fields: [
      { label: '服务商', secret: false },
      { label: 'AppID', secret: false },
      { label: '应用私钥', secret: true, multiline: true },
      { label: '支付宝公钥', secret: false, multiline: true }
    ]
  }
]

export function typeLabel(type: VaultItemType): string {
  return ITEM_TYPES.find((item) => item.type === type)?.label ?? '自定义'
}

export function templateFields(type: VaultItemType): VaultField[] {
  const template = ITEM_TYPES.find((item) => item.type === type) ?? ITEM_TYPES[ITEM_TYPES.length - 1]
  return template.fields.map((field) => ({
    id: crypto.randomUUID(),
    label: field.label,
    value: '',
    secret: field.secret,
    multiline: field.multiline ?? false
  }))
}

export function fieldsFromTemplates(fields: FieldTemplate[], values: Record<string, string> = {}): VaultField[] {
  return fields.map((field) => ({
    id: crypto.randomUUID(),
    label: field.label,
    value: values[field.label] ?? '',
    secret: field.secret,
    multiline: field.multiline ?? false
  }))
}
