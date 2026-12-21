export type RepoPlatform = 'github' | 'gitlab' | 'gitee' | 'bitbucket' | 'other'

export interface RepoPlatformMeta {
  value: RepoPlatform
  label: string
}

export const REPO_PLATFORMS: RepoPlatformMeta[] = [
  { value: 'github', label: 'GitHub' },
  { value: 'gitlab', label: 'GitLab' },
  { value: 'gitee', label: 'Gitee' },
  { value: 'bitbucket', label: 'Bitbucket' },
  { value: 'other', label: '其他' }
]

/** 从 https / ssh / scp 形式的仓库地址里识别平台。 */
export function detectPlatform(url: string): RepoPlatform {
  const value = (url || '').trim().toLowerCase()
  if (!value) return 'other'
  let host = ''
  if (value.includes('://')) {
    try {
      host = new URL(value).hostname
    } catch {
      host = ''
    }
  } else if (value.startsWith('git@') || /^[^@\s]+@[^:\s]+:/.test(value)) {
    host = value.split('@')[1]?.split(':')[0] ?? ''
  }
  if (!host) {
    host = value.split(/[/:]/)[0]
  }
  if (host.includes('github')) return 'github'
  if (host.includes('gitlab')) return 'gitlab'
  if (host.includes('gitee')) return 'gitee'
  if (host.includes('bitbucket')) return 'bitbucket'
  return 'other'
}

export function platformLabel(platform: RepoPlatform | null | undefined): string {
  return REPO_PLATFORMS.find((item) => item.value === platform)?.label ?? '其他'
}

/** 仓库地址能否在浏览器里打开：ssh 形式转成 https。 */
export function repoHref(url: string | null | undefined): string | null {
  const value = (url || '').trim()
  if (!value) return null
  if (/^https?:\/\//i.test(value)) return value
  const ssh = value.match(/^git@([^:]+):(.+?)(?:\.git)?$/)
  if (ssh) return `https://${ssh[1]}/${ssh[2]}`
  const sshUrl = value.match(/^ssh:\/\/git@([^/]+)\/(.+?)(?:\.git)?$/)
  if (sshUrl) return `https://${sshUrl[1]}/${sshUrl[2]}`
  return null
}
