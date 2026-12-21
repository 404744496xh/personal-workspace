// 保险箱解锁后的数据密钥只放在当前页面的 JS 内存里：
// 刷新、关闭标签或点「锁定」即失效，不落 localStorage/sessionStorage。
// 上一版曾把密钥存在 localStorage 里，这里保留读取/清理函数用于一次性迁移。

const LEGACY_KEY_PREFIX = 'workspace:vault-key:'

function currentUsername(): string {
  return document.getElementById('workspace-app')?.dataset.username?.trim() || 'default'
}

let session: { username: string; rawBase64: string } | null = null

export function readVaultSession(): string | null {
  if (!session || session.username !== currentUsername()) return null
  return session.rawBase64
}

export function saveVaultSession(rawBase64: string): void {
  session = { username: currentUsername(), rawBase64 }
}

export function clearVaultSession(): void {
  session = null
}

/** 读取上一版无密码模式遗留在 localStorage 的密钥，供设置主密码时迁移。 */
export function readLegacyLocalKey(): string | null {
  try {
    const value = localStorage.getItem(LEGACY_KEY_PREFIX + currentUsername())
    return value && value.trim() ? value.trim() : null
  } catch {
    return null
  }
}

export function clearLegacyLocalKey(): void {
  try {
    localStorage.removeItem(LEGACY_KEY_PREFIX + currentUsername())
  } catch {
    // 隐私模式可能禁止访问 localStorage
  }
}
