import { reactive } from 'vue'

export type ContextMenuIcon =
  | 'edit' | 'check' | 'restore' | 'dismiss' | 'note' | 'copy' | 'title'
  | 'move' | 'trash' | 'plus' | 'rename' | 'expand' | 'collapse' | 'filter'
  | 'folder' | 'module' | 'open' | 'calendar' | 'checklist' | 'home' | 'refresh'
  | 'top' | 'search' | 'link' | 'sun' | 'moon' | 'text' | 'close' | 'paste'
  | 'archive' | 'clock' | 'redo' | 'cut' | 'select' | 'pin' | 'download' | 'sparkle'
  | 'bold' | 'italic' | 'strike' | 'code' | 'quote' | 'table' | 'list' | 'ordered-list'
  | 'diagram' | 'api' | 'git' | 'wiki' | 'skill'
  | 'priority-high' | 'priority-medium' | 'priority-low'

export interface ContextMenuItem {
  label: string
  icon?: ContextMenuIcon
  onSelect?: () => void
  disabled?: boolean
  danger?: boolean
  divider?: boolean
  /** 当前是否选中；出现时菜单项按可勾选菜单项渲染，右侧显示勾选标记 */
  checked?: boolean
  /** 右侧灰色提示，用于快捷键等辅助信息 */
  hint?: string
}

export interface ContextMenuState {
  open: boolean
  x: number
  y: number
  items: ContextMenuItem[]
}

/** 去掉首尾和连续的分隔线，避免条件拼装菜单时出现多余分隔线 */
export function normalizeContextMenuItems(items: ContextMenuItem[]): ContextMenuItem[] {
  const result: ContextMenuItem[] = []
  for (const item of items) {
    if (item.divider) {
      if (!result.length || result[result.length - 1].divider) continue
      result.push(item)
      continue
    }
    result.push(item)
  }
  while (result.length && result[result.length - 1].divider) result.pop()
  return result
}

let menuSeq = 0

export function nextContextMenuId(): string {
  menuSeq += 1
  return `ws-context-menu-${menuSeq}`
}

export function isContextMenuOpen(): boolean {
  return typeof document !== 'undefined' && document.querySelector('.ws-context-menu') !== null
}

export function useContextMenu() {
  const menu = reactive<ContextMenuState>({
    open: false,
    x: 0,
    y: 0,
    items: []
  })

  function open(event: MouseEvent, items: ContextMenuItem[]): void {
    event.preventDefault()
    event.stopPropagation()
    const normalized = normalizeContextMenuItems(items)
    if (!normalized.length) {
      menu.open = false
      return
    }
    menu.items = normalized
    menu.x = event.clientX
    menu.y = event.clientY
    menu.open = true
  }

  function close(): void {
    menu.open = false
  }

  return { menu, open, close }
}
