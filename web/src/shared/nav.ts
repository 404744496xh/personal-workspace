import { ref } from 'vue'

// 侧栏模块的元数据与展示偏好（顺序、隐藏）都放这里，App 和设置页共用一份状态
export type NavKey = 'todos' | 'projects' | 'notebook' | 'commands' | 'apis' | 'toolbox' | 'notes' | 'reports'

export interface NavItemMeta {
  key: NavKey
  label: string
  subtitle: string
}

export const NAV_ITEMS: NavItemMeta[] = [
  { key: 'todos', label: '待办', subtitle: '按项目与标签整理待办' },
  { key: 'projects', label: '项目', subtitle: '项目状态、标签与关联链接' },
  { key: 'notebook', label: '笔记', subtitle: '用文件夹树整理学习笔记与图' },
  { key: 'commands', label: '命令', subtitle: '常用命令一键复制' },
  { key: 'apis', label: 'API', subtitle: '按项目保存和调试 HTTP 请求' },
  { key: 'toolbox', label: '工具箱', subtitle: '开发者常用工具与截图 OCR' },
  { key: 'notes', label: '文档', subtitle: 'Markdown 文档、Excalidraw 图与关联项目待办' },
  { key: 'reports', label: '报告', subtitle: '周报、月报与年终总结' }
]

export const NAV_META: Record<NavKey, NavItemMeta> = Object.fromEntries(
  NAV_ITEMS.map((item) => [item.key, item])
) as Record<NavKey, NavItemMeta>

// 工具箱固定在侧栏底部图标区，不参与可拖动排序
export const UTILITY_NAV_KEYS: NavKey[] = ['toolbox']

const LAYOUT_KEYS: NavKey[] = NAV_ITEMS
  .map((item) => item.key)
  .filter((key) => !UTILITY_NAV_KEYS.includes(key))

const DEFAULT_ORDER: NavKey[] = [...LAYOUT_KEYS]
const STORAGE_KEY = 'workspace:nav-layout'

function isLayoutKey(value: unknown): value is NavKey {
  return typeof value === 'string' && LAYOUT_KEYS.includes(value as NavKey)
}

function normalizeOrder(raw: unknown): NavKey[] {
  const order: NavKey[] = []
  if (Array.isArray(raw)) {
    for (const value of raw) {
      if (isLayoutKey(value) && !order.includes(value)) order.push(value)
    }
  }
  // 新增模块或旧数据缺项时追加到末尾
  for (const key of DEFAULT_ORDER) {
    if (!order.includes(key)) order.push(key)
  }
  return order
}

function normalizeHidden(raw: unknown, order: NavKey[]): NavKey[] {
  if (!Array.isArray(raw)) return []
  const hidden: NavKey[] = []
  for (const value of raw) {
    if (isLayoutKey(value) && !hidden.includes(value)) hidden.push(value)
  }
  // 脏数据把所有模块都隐藏时回到默认可见
  return hidden.length >= order.length ? [] : hidden
}

function loadLayout(): { order: NavKey[]; hidden: NavKey[] } {
  try {
    const parsed = JSON.parse(localStorage.getItem(STORAGE_KEY) ?? 'null') as
      { order?: unknown; hidden?: unknown } | null
    const order = normalizeOrder(parsed?.order)
    return { order, hidden: normalizeHidden(parsed?.hidden, order) }
  } catch {
    return { order: [...DEFAULT_ORDER], hidden: [] }
  }
}

const initial = loadLayout()

export const navOrder = ref<NavKey[]>(initial.order)
export const navHidden = ref<NavKey[]>(initial.hidden)
export const navDraggingKey = ref<NavKey | null>(null)

function persist(): void {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify({
      order: navOrder.value,
      hidden: navHidden.value
    }))
  } catch {
    // 隐私模式可能拒绝写入，内存中的顺序与隐藏仍生效
  }
}

export function moveNavItem(from: number, to: number): void {
  const order = [...navOrder.value]
  if (from < 0 || to < 0 || from >= order.length || to >= order.length || from === to) return
  const [moved] = order.splice(from, 1)
  order.splice(to, 0, moved)
  navOrder.value = order
  persist()
}

export function moveNavByKey(key: NavKey, delta: -1 | 1): void {
  const from = navOrder.value.indexOf(key)
  if (from < 0) return
  moveNavItem(from, from + delta)
}

export function isNavHidden(key: NavKey): boolean {
  return navHidden.value.includes(key)
}

/** 返回 false 表示这次隐藏被拒绝（至少要保留一个可见模块）。 */
export function setNavHidden(key: NavKey, hidden: boolean): boolean {
  const current = navHidden.value
  if (hidden) {
    if (current.includes(key)) return true
    if (current.length >= navOrder.value.length - 1) return false
    navHidden.value = [...current, key]
  } else {
    if (!current.includes(key)) return true
    navHidden.value = current.filter((item) => item !== key)
  }
  persist()
  return true
}

export function resetNavLayout(): void {
  navOrder.value = [...DEFAULT_ORDER]
  navHidden.value = []
  persist()
}
