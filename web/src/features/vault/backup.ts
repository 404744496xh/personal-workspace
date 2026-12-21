import type { VaultBackup, VaultHeader, VaultItemRecord } from './types'

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function parseHeader(value: unknown): VaultHeader {
  if (!isRecord(value)) throw new Error('备份文件缺少保险箱密钥信息')
  const { kdf, iterations, salt, wrappedKey, keyVersion, updatedAt } = value
  if (
    typeof kdf !== 'string'
    || typeof iterations !== 'number'
    || typeof salt !== 'string'
    || typeof wrappedKey !== 'string'
    || typeof keyVersion !== 'number'
  ) {
    throw new Error('备份文件的保险箱密钥信息不完整')
  }
  return {
    kdf,
    iterations,
    salt,
    wrappedKey,
    keyVersion,
    updatedAt: typeof updatedAt === 'string' ? updatedAt : ''
  }
}

function parseItem(value: unknown): VaultItemRecord {
  if (!isRecord(value)) throw new Error('备份文件包含无法识别的条目')
  const { id, ciphertext, revision, createdAt, updatedAt } = value
  if (
    typeof id !== 'string'
    || typeof ciphertext !== 'string'
    || typeof revision !== 'number'
  ) {
    throw new Error('备份文件的条目格式不正确')
  }
  return {
    id,
    ciphertext,
    revision,
    createdAt: typeof createdAt === 'string' ? createdAt : '',
    updatedAt: typeof updatedAt === 'string' ? updatedAt : ''
  }
}

export function parseVaultBackup(text: string): VaultBackup {
  let data: unknown
  try {
    data = JSON.parse(text)
  } catch {
    throw new Error('备份文件不是合法的 JSON')
  }
  if (!isRecord(data) || data.format !== 'workspace-vault' || data.version !== 1) {
    throw new Error('不是工作台保险箱的加密备份文件')
  }
  if (!Array.isArray(data.items)) throw new Error('备份文件缺少条目列表')
  const backup: VaultBackup = {
    format: 'workspace-vault',
    version: 1,
    exportedAt: typeof data.exportedAt === 'string' ? data.exportedAt : '',
    vault: parseHeader(data.vault),
    items: data.items.map(parseItem)
  }
  if (typeof data.key === 'string' && data.key.trim()) backup.key = data.key.trim()
  return backup
}

export function backupFileName(): string {
  const now = new Date()
  const pad = (value: number): string => String(value).padStart(2, '0')
  return `workspace-vault-${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}.json`
}

export function downloadVaultBackup(backup: VaultBackup): void {
  const blob = new Blob([JSON.stringify(backup, null, 2)], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const anchor = document.createElement('a')
  anchor.href = url
  anchor.download = backupFileName()
  document.body.appendChild(anchor)
  anchor.click()
  anchor.remove()
  URL.revokeObjectURL(url)
}
