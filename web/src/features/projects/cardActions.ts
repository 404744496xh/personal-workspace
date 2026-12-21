import { ref } from 'vue'

// 项目卡片右上角的快捷操作：顺序、启用项都落 localStorage；卡片最多直接显示 6 个；删除按钮始终固定在最后，不参与配置
export type ProjectCardActionKey =
  | 'todos'
  | 'notes'
  | 'commands'
  | 'api'
  | 'agents'
  | 'wiki'
  | 'git'

export interface ProjectCardActionMeta {
  key: ProjectCardActionKey
  label: string
  subtitle: string
}

export const MAX_PROJECT_CARD_BUTTONS = 6

export const PROJECT_CARD_ACTIONS: ProjectCardActionMeta[] = [
  { key: 'todos', label: '去待办', subtitle: '查看该项目的待办' },
  { key: 'notes', label: '去文档', subtitle: '查看关联文档' },
  { key: 'commands', label: '去命令', subtitle: '查看关联命令' },
  { key: 'api', label: 'API 调试', subtitle: '查看该项目保存的 API 请求' },
  { key: 'agents', label: 'AGENTS.md', subtitle: '编辑项目 AGENTS.md' },
  { key: 'wiki', label: '项目 Wiki', subtitle: '查看项目架构与业务 Wiki' },
  { key: 'git', label: 'Git 历史', subtitle: '查看项目 Git 提交历史' }
]

// 默认按当前使用习惯排：Wiki、Git 历史、AGENTS、API 调试、命令、待办、文档
const DEFAULT_ORDER: ProjectCardActionKey[] = [
  'wiki', 'git', 'agents', 'api', 'commands', 'todos', 'notes'
]
const STORAGE_KEY = 'workspace:project-card-actions'
const LAYOUT_VERSION = 2

function isActionKey(value: unknown): value is ProjectCardActionKey {
  return typeof value === 'string' && DEFAULT_ORDER.includes(value as ProjectCardActionKey)
}

function normalizeOrder(raw: unknown): ProjectCardActionKey[] {
  const order: ProjectCardActionKey[] = []
  if (Array.isArray(raw)) {
    for (const value of raw) {
      if (isActionKey(value) && !order.includes(value)) order.push(value)
    }
  }
  for (const key of DEFAULT_ORDER) {
    if (order.includes(key)) continue
    if (key === 'api') {
      const after = order.indexOf('commands')
      order.splice(after >= 0 ? after + 1 : 0, 0, key)
    } else {
      order.push(key)
    }
  }
  return order
}

function normalizeEnabled(raw: unknown): ProjectCardActionKey[] {
  if (!Array.isArray(raw)) return [...DEFAULT_ORDER]
  const enabled: ProjectCardActionKey[] = []
  for (const value of raw) {
    if (isActionKey(value) && !enabled.includes(value)) enabled.push(value)
  }
  return enabled
}

function loadLayout(): { order: ProjectCardActionKey[]; enabled: ProjectCardActionKey[] } {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null') as
      { order?: unknown; enabled?: unknown; version?: unknown } | null
    const enabled = normalizeEnabled(parsed?.enabled)
    // v1 布局没有 API 按钮，升级时默认补上一次，后续用户手动隐藏不再恢复
    if (parsed && parsed.version !== LAYOUT_VERSION && !enabled.includes('api')) {
      enabled.push('api')
    }
    return {
      order: normalizeOrder(parsed?.order),
      enabled
    }
  } catch {
    return { order: [...DEFAULT_ORDER], enabled: [...DEFAULT_ORDER] }
  }
}

const initial = loadLayout()

export const projectCardOrder = ref<ProjectCardActionKey[]>(initial.order)
export const projectCardEnabled = ref<ProjectCardActionKey[]>(initial.enabled)

function persist(): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({
      version: LAYOUT_VERSION,
      order: projectCardOrder.value,
      enabled: projectCardEnabled.value
    }))
  } catch {
    // 隐私模式可能拒绝写入，内存中的配置仍生效
  }
}

export function isProjectCardActionEnabled(key: ProjectCardActionKey): boolean {
  return projectCardEnabled.value.includes(key)
}

export function moveProjectCardAction(key: ProjectCardActionKey, delta: -1 | 1): void {
  const order = [...projectCardOrder.value]
  const from = order.indexOf(key)
  const to = from + delta
  if (from < 0 || to < 0 || to >= order.length) return
  const [moved] = order.splice(from, 1)
  order.splice(to, 0, moved)
  projectCardOrder.value = order
  persist()
}

export function setProjectCardActionEnabled(key: ProjectCardActionKey, enabled: boolean): void {
  const current = projectCardEnabled.value
  if (enabled) {
    if (current.includes(key)) return
    projectCardEnabled.value = [...current, key]
  } else {
    if (!current.includes(key)) return
    projectCardEnabled.value = current.filter((item) => item !== key)
  }
  persist()
}

export function resetProjectCardActions(): void {
  projectCardOrder.value = [...DEFAULT_ORDER]
  projectCardEnabled.value = [...DEFAULT_ORDER]
  persist()
}
