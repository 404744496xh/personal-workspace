export interface VaultHeader {
  kdf: string
  iterations: number
  salt: string
  wrappedKey: string
  keyVersion: number
  updatedAt: string
}

export interface VaultItemRecord {
  id: string
  ciphertext: string
  revision: number
  createdAt: string
  updatedAt: string
}

export interface VaultState {
  initialized: boolean
  vault: VaultHeader | null
  items: VaultItemRecord[]
}

export interface VaultCategory {
  id: string
  name: string
}

export interface VaultField {
  id: string
  label: string
  value: string
  secret: boolean
  multiline?: boolean
}

export type VaultItemType =
  | 'login'
  | 'api_key'
  | 'ssh'
  | 'database'
  | 'server'
  | 'payment'
  | 'recovery'
  | 'custom'

export interface VaultMetaPayload {
  v: 1
  kind: 'meta'
  categories: VaultCategory[]
}

export interface VaultItemPayload {
  v: 1
  kind: 'item'
  type: VaultItemType
  title: string
  categoryId: string | null
  favorite: boolean
  fields: VaultField[]
  notes: string
  createdAt: string
  updatedAt: string
}

export type VaultPayload = VaultMetaPayload | VaultItemPayload

export interface VaultEntry {
  id: string
  revision: number
  createdAt: string
  updatedAt: string
  payload: VaultItemPayload
}

export interface VaultMetaRecord {
  id: string
  revision: number
  payload: VaultMetaPayload
}

export interface VaultKeyPayload {
  kdf: string
  iterations: number
  salt: string
  wrappedKey: string
  keyVersion: number
}

export interface VaultBackup {
  format: 'workspace-vault'
  version: 1
  exportedAt: string
  vault: VaultHeader
  items: VaultItemRecord[]
  /** 数据密钥的 base64；新版备份自带，恢复时无需再输入密码。旧版备份没有这个字段。 */
  key?: string
}
