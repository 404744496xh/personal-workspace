<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import HomeView from './features/home/HomeView.vue'
import TodosView from './features/todos/TodosView.vue'
import ProjectsView from './features/projects/ProjectsView.vue'
import CommandsView from './features/commands/CommandsView.vue'
import ToolboxView from './features/toolbox/ToolboxView.vue'
import ApiView from './features/apis/ApiView.vue'
import NotesView from './features/notes/NotesView.vue'
import NotebookView from './features/notebook/NotebookView.vue'
import ReportsView from './features/reports/ReportsView.vue'
import SettingsView from './features/settings/SettingsView.vue'
import GlobalSearch from './shared/components/GlobalSearch.vue'
import ContextMenu from './shared/components/ContextMenu.vue'
import Toast from './shared/components/Toast.vue'
import NavIcon from './shared/components/NavIcon.vue'
import ThemeToggleButton from './shared/components/ThemeToggleButton.vue'
import Modal from './shared/components/ui/Modal.vue'
import { isContextMenuOpen, useContextMenu } from './shared/contextMenu'
import type { ContextMenuItem } from './shared/contextMenu'
import { useToast } from './shared/lib/toast'
import { copyText } from './shared/utils'
import { clearJsonContext, jsonBridge } from './shared/jsonBridge'
import { setApisTarget, setCommandsTarget, setNotebookTarget, setNotesTarget, setReportTarget, setSearchTarget, setTodosTarget } from './shared/searchTarget'
import type { ApisTarget, CommandsTarget, DiagramsTarget, NotesTarget, TodosTarget } from './shared/searchTarget'
import { scheme, toggleScheme } from './shared/theme'
import { toolsCollapsed } from './shared/collapse'
import {
  NAV_ITEMS,
  NAV_META,
  moveNavItem,
  navDraggingKey,
  navHidden,
  navOrder,
  UTILITY_NAV_KEYS
} from './shared/nav'
import type { NavKey } from './shared/nav'
import type { SearchType } from './shared/types'

type TabKey = 'home' | NavKey
type AuthState = 'ok' | 'unauthorized'

const RELOAD_TAB_KEY = 'workspace:reload-tab'
const ACTIVE_TAB_KEY = 'workspace:active-tab'
const ALL_TABS: TabKey[] = ['home', 'todos', 'projects', 'notebook', 'commands', 'apis', 'toolbox', 'notes', 'reports']
const tab = ref<TabKey>(takeReloadTab())
// 各模块首次访问后保持挂载，切到别的模块再回来不丢筛选、搜索词、滚动位置和已打开的内容
const mountedTabs = ref(new Set<TabKey>([tab.value]))
// 显式跳转（搜索、关联链接等）需要重置目标模块并应用新目标时，递增对应模块的版本号
const viewKeys = ref<Record<TabKey, number>>(
  Object.fromEntries(ALL_TABS.map((key) => [key, 0])) as Record<TabKey, number>
)
const scrollPositions: Partial<Record<TabKey, number>> = {}
function bumpViewKey(key: TabKey): void {
  viewKeys.value[key] += 1
  scrollPositions[key] = 0
}
watch(tab, (value, previous) => {
  if (previous && previous !== value) scrollPositions[previous] = window.scrollY
  rememberActiveTab(value)
  mountedTabs.value.add(value)
  if (previous === 'toolbox' && value !== 'toolbox' && jsonBridge.context) {
    clearJsonContext()
  }
  void nextTick(() => {
    if (tab.value === value) window.scrollTo({ top: scrollPositions[value] ?? 0 })
  })
}, { immediate: true })
watch(() => jsonBridge.openToolboxNonce, () => {
  if (jsonBridge.context) tab.value = 'toolbox'
})
watch(() => jsonBridge.openApiNonce, () => {
  tab.value = 'apis'
})
const settingsOpen = ref(false)
const settingsCategory = ref('')
const mobileSearchOpen = ref(false)
const shortcutPanelOpen = ref(false)
const SIDEBAR_KEY = 'workspace:sidebar-hidden'
const sidebarHidden = ref(localStorage.getItem(SIDEBAR_KEY) === '1')
const wideLayout = computed(() => tab.value === 'apis' || tab.value === 'toolbox' || tab.value === 'notes' || tab.value === 'notebook')
const rootElement = document.getElementById('workspace-app')
const collapseShortcutLabel = rootElement?.dataset.collapseShortcut?.trim() || 'z+d+v'
const quickTodoShortcutLabel = rootElement?.dataset.quickTodoShortcut?.trim() || 'n+t'
const searchShortcutLabel = rootElement?.dataset.searchShortcut?.trim() || 's+s'
const prevNavShortcutLabel = rootElement?.dataset.prevNavShortcut?.trim() || '['
const nextNavShortcutLabel = rootElement?.dataset.nextNavShortcut?.trim() || ']'
const initialUsername = rootElement?.dataset.username?.trim() ?? ''
const initialDisplayName = rootElement?.dataset.displayName?.trim() ?? ''
const initialAvatar = rootElement?.dataset.avatar?.trim() ?? ''
const me = ref<{ username: string } | null>(initialUsername ? { username: initialUsername } : null)
const displayName = ref(initialDisplayName || initialUsername)
const avatar = ref(initialAvatar)
const avatarFailed = ref(false)
const authState = ref<AuthState>(initialUsername ? 'ok' : 'unauthorized')
const loginUrl = '/login?redirect_uri=' + encodeURIComponent('/workspace')

const RELOAD_GUARD_KEY = 'workspace:unauthorized-reload-at'
const KEEP_ALIVE_MS = 5 * 60 * 1000
let keepAliveTimer: ReturnType<typeof setInterval> | undefined
let recoveringUnauthorized = false

function isTabKey(value: string | null): value is TabKey {
  return value === 'home' || NAV_ITEMS.some((item) => item.key === value)
}

function rememberActiveTab(value: TabKey): void {
  try {
    sessionStorage.setItem(ACTIVE_TAB_KEY, value)
  } catch {
    // 隐私模式可能拒绝写入；不影响当前会话内切换
  }
}

function takeReloadTab(): TabKey {
  const reload = sessionStorage.getItem(RELOAD_TAB_KEY)
  sessionStorage.removeItem(RELOAD_TAB_KEY)
  if (isTabKey(reload)) return reload
  // 旧版「图」标签已并入「文档」
  if (reload === 'diagrams') return 'notes'
  // 新窗口打开的项目 Wiki：直接落到项目页，由 ProjectsView 打开 Wiki 面板
  if (new URLSearchParams(window.location.search).get('wiki')) return 'projects'
  // 普通刷新时留在当前页面，不跳回概览
  const active = sessionStorage.getItem(ACTIVE_TAB_KEY)
  if (isTabKey(active)) return active
  if (active === 'diagrams') return 'notes'
  return 'home'
}

function keepSessionAlive(): void {
  if (authState.value !== 'ok') return
  // 走需要登录的接口，保持服务端会话活跃
  fetch('/api/v1/projects?size=1', {
    credentials: 'same-origin',
    headers: { Accept: 'application/json' }
  }).catch(() => {})
}

interface ShortcutConfig {
  ctrl: boolean
  shift: boolean
  alt: boolean
  meta: boolean
  keys: string[]
}

function parseShortcut(raw: string, fallback: string): ShortcutConfig {
  const tokens = raw.toLowerCase().split('+').map((token) => token.trim()).filter(Boolean)
  const config: ShortcutConfig = { ctrl: false, shift: false, alt: false, meta: false, keys: [] }
  for (const token of tokens) {
    if (token === 'ctrl' || token === 'control') config.ctrl = true
    else if (token === 'shift') config.shift = true
    else if (token === 'alt' || token === 'option') config.alt = true
    else if (token === 'meta' || token === 'cmd' || token === 'command') config.meta = true
    else config.keys.push(token)
  }
  if (!config.keys.length) {
    config.keys = fallback.toLowerCase().split('+').map((token) => token.trim()).filter(Boolean)
  }
  return config
}

interface ShortcutBinding {
  config: ShortcutConfig
  action: () => void
  progress: number
  timer?: ReturnType<typeof setTimeout>
}

function isEditableTarget(target: EventTarget | null): boolean {
  const element = target as HTMLElement | null
  if (!element) return false
  return element.tagName === 'INPUT' || element.tagName === 'TEXTAREA'
    || element.tagName === 'SELECT' || element.isContentEditable
}

function hasModifiers(config: ShortcutConfig): boolean {
  return config.ctrl || config.shift || config.alt || config.meta
}

function resetBinding(binding: ShortcutBinding): void {
  binding.progress = 0
  if (binding.timer) window.clearTimeout(binding.timer)
}

function resetShortcut(): void {
  for (const binding of shortcutBindings) resetBinding(binding)
}

function toggleCollapseAll(): void {
  const collapsed = !(sidebarHidden.value && toolsCollapsed.value)
  sidebarHidden.value = collapsed
  localStorage.setItem(SIDEBAR_KEY, collapsed ? '1' : '0')
  toolsCollapsed.value = collapsed
}

function openQuickTodo(): void {
  setTodosTarget({ create: true })
  tab.value = 'todos'
  bumpViewKey('todos')
}

function isNarrowScreen(): boolean {
  return window.matchMedia('(max-width: 1023px)').matches
}

function focusGlobalSearch(): void {
  if (isNarrowScreen()) {
    mobileSearchOpen.value = true
    void nextTick(() => window.dispatchEvent(new CustomEvent('workspace:focus-search')))
    return
  }
  if (sidebarHidden.value) {
    sidebarHidden.value = false
    localStorage.setItem(SIDEBAR_KEY, '0')
  }
  void nextTick(() => window.dispatchEvent(new CustomEvent('workspace:focus-search')))
}

function focusPageSearch(): void {
  const candidates = Array.from(
    document.querySelectorAll<HTMLInputElement>(
      'main input.ws-search, main input[type="search"], main input[aria-label*="搜索"]'
    )
  )
  const target = candidates.find((el) => el.offsetParent !== null && !el.disabled && !el.readOnly)
  if (target) {
    target.focus()
    target.select()
    return
  }
  focusGlobalSearch()
}

function createBinding(config: ShortcutConfig, action: () => void): ShortcutBinding {
  return { config, action, progress: 0 }
}

const shortcutBindings: ShortcutBinding[] = [
  createBinding(parseShortcut(rootElement?.dataset.collapseShortcut ?? '', 'z+d+v'), toggleCollapseAll),
  createBinding(parseShortcut(rootElement?.dataset.quickTodoShortcut ?? '', 'n+t'), openQuickTodo),
  createBinding(parseShortcut(rootElement?.dataset.searchShortcut ?? '', 's+s'), focusGlobalSearch),
  createBinding(parseShortcut('ctrl+k', 'ctrl+k'), focusGlobalSearch),
  createBinding(parseShortcut('meta+k', 'meta+k'), focusGlobalSearch),
  createBinding(parseShortcut(rootElement?.dataset.prevNavShortcut ?? '', '['), () => selectAdjacentNav(-1)),
  createBinding(parseShortcut(rootElement?.dataset.nextNavShortcut ?? '', ']'), () => selectAdjacentNav(1)),
  createBinding(parseShortcut('/', '/'), focusPageSearch)
]

function onShortcutKeydown(event: KeyboardEvent): void {
  if (event.repeat) return
  // 右键菜单打开期间键盘只由菜单处理，避免单键快捷键或组合键穿透到页面
  if (isContextMenuOpen()) {
    resetShortcut()
    return
  }
  if (isEditableTarget(event.target)) {
    resetShortcut()
    return
  }
  if ((event.key === '?' || event.key === '？') && !event.ctrlKey && !event.metaKey && !event.altKey) {
    event.preventDefault()
    resetShortcut()
    shortcutPanelOpen.value = true
    return
  }
  const key = event.key.toLowerCase()
  for (const binding of shortcutBindings) {
    const config = binding.config
    if (hasModifiers(config)) {
      if (config.keys.length !== 1) continue
      if (event.ctrlKey !== config.ctrl || event.shiftKey !== config.shift
        || event.altKey !== config.alt || event.metaKey !== config.meta) {
        continue
      }
      if (key === config.keys[0]) {
        event.preventDefault()
        resetBinding(binding)
        binding.action()
      }
      continue
    }
    if (event.ctrlKey || event.metaKey || event.altKey) continue
    if (key === config.keys[binding.progress]) {
      binding.progress += 1
      if (binding.progress === config.keys.length) {
        resetBinding(binding)
        event.preventDefault()
        binding.action()
        return
      }
    } else {
      binding.progress = key === config.keys[0] ? 1 : 0
    }
    if (binding.timer) window.clearTimeout(binding.timer)
    if (binding.progress > 0) {
      binding.timer = window.setTimeout(() => resetBinding(binding), 1500)
    }
  }
}

onMounted(() => {
  window.addEventListener('keydown', onShortcutKeydown, true)
  window.addEventListener('contextmenu', onGlobalContextMenu)
  document.addEventListener('visibilitychange', keepSessionAlive)
  keepAliveTimer = window.setInterval(keepSessionAlive, KEEP_ALIVE_MS)
})
onBeforeUnmount(() => {
  resetShortcut()
  window.removeEventListener('keydown', onShortcutKeydown, true)
  window.removeEventListener('contextmenu', onGlobalContextMenu)
  document.removeEventListener('visibilitychange', keepSessionAlive)
  if (keepAliveTimer) window.clearInterval(keepAliveTimer)
})

const userInitial = computed(() => (displayName.value || me.value?.username || '?')
  .slice(0, 1).toUpperCase())

function openSettings(category = ''): void {
  settingsCategory.value = category
  settingsOpen.value = true
}

function onProfileUpdated(profile: { username: string; displayName: string; avatar: string }): void {
  if (profile.displayName) displayName.value = profile.displayName
  avatar.value = profile.avatar
  avatarFailed.value = false
}

const visibleNavItems = computed(() => navOrder.value
  .filter((key) => !navHidden.value.includes(key))
  .map((key) => NAV_META[key]))

const utilityNavItems = computed(() => UTILITY_NAV_KEYS.map((key) => NAV_META[key]))

function selectAdjacentNav(delta: -1 | 1): void {
  const cycle: TabKey[] = [
    ...visibleNavItems.value.map((item) => item.key),
    ...utilityNavItems.value.map((item) => item.key)
  ]
  if (!cycle.length) return
  const current = cycle.indexOf(tab.value)
  // 首页或当前模块不在侧栏里时，按方向落到首尾；其余情况循环切换
  const next = current < 0
    ? (delta > 0 ? 0 : cycle.length - 1)
    : (current + delta + cycle.length) % cycle.length
  tab.value = cycle[next]
}

watch([tab, navHidden], () => {
  // 当前所在模块被隐藏时退回概览，避免停留在侧栏里看不到的页面
  if (tab.value !== 'home' && navHidden.value.includes(tab.value)) tab.value = 'home'
}, { immediate: true })

function onNavDragStart(key: NavKey, event: DragEvent): void {
  navDraggingKey.value = key
  if (event.dataTransfer) {
    event.dataTransfer.effectAllowed = 'move'
    event.dataTransfer.setData('text/plain', key)
  }
}

function onNavDragOver(key: NavKey, event: DragEvent): void {
  const dragging = navDraggingKey.value
  if (!dragging) return
  event.preventDefault()
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'move'
  if (dragging === key) return
  const from = navOrder.value.indexOf(dragging)
  const to = navOrder.value.indexOf(key)
  if (from < 0 || to < 0) return
  moveNavItem(from, to)
}

function onNavDragEnd(): void {
  navDraggingKey.value = null
}

const current = computed(() => {
  if (tab.value === 'home') return { label: '概览', subtitle: '日历与待办一览' }
  return NAV_META[tab.value] ?? NAV_ITEMS[0]
})
const themeAction = computed(() => scheme.value === 'dark' ? '切换到浅色模式' : '切换到深色模式')

const { menu: globalMenu, open: openGlobalMenu } = useContextMenu()
const { toast: globalToast, show: showGlobalToast } = useToast()

type EditableElement = HTMLInputElement | HTMLTextAreaElement | HTMLElement

interface EditableSnapshot {
  element: EditableElement
  start: number | null
  end: number | null
  range: Range | null
}

let editableSnapshot: EditableSnapshot | null = null

function editableHost(target: EventTarget | null): EditableElement | null {
  const element = target instanceof Element ? target : null
  if (!element) return null
  const field = element.closest('input, textarea')
  if (field instanceof HTMLInputElement) {
    if (['checkbox', 'radio', 'button', 'submit', 'reset', 'file', 'color', 'range'].includes(field.type)) return null
    return field.readOnly || field.disabled ? null : field
  }
  if (field instanceof HTMLTextAreaElement) {
    return field.readOnly || field.disabled ? null : field
  }
  const editable = element.closest(
    '[contenteditable=""], [contenteditable="true"], [contenteditable="plaintext-only"]')
  return editable instanceof HTMLElement ? editable : null
}

function captureEditable(host: EditableElement): EditableSnapshot {
  if (host instanceof HTMLInputElement || host instanceof HTMLTextAreaElement) {
    return { element: host, start: host.selectionStart, end: host.selectionEnd, range: null }
  }
  const selection = window.getSelection()
  const range = selection && selection.rangeCount > 0
    ? selection.getRangeAt(0).cloneRange()
    : null
  return { element: host, start: null, end: null, range }
}

function hasEditableSelection(snapshot: EditableSnapshot): boolean {
  if (snapshot.element instanceof HTMLInputElement || snapshot.element instanceof HTMLTextAreaElement) {
    return snapshot.start != null && snapshot.end != null && snapshot.start !== snapshot.end
  }
  return Boolean(snapshot.range && !snapshot.range.collapsed)
}

function restoreEditable(snapshot: EditableSnapshot): void {
  snapshot.element.focus({ preventScroll: true })
  if (snapshot.element instanceof HTMLInputElement || snapshot.element instanceof HTMLTextAreaElement) {
    if (snapshot.start != null && snapshot.end != null) {
      snapshot.element.setSelectionRange(snapshot.start, snapshot.end)
    }
    return
  }
  if (snapshot.range) {
    const selection = window.getSelection()
    selection?.removeAllRanges()
    selection?.addRange(snapshot.range)
  }
}

function runEditCommand(command: 'undo' | 'redo' | 'cut' | 'copy' | 'selectAll'): void {
  const snapshot = editableSnapshot
  if (!snapshot) return
  restoreEditable(snapshot)
  document.execCommand(command)
}

async function pasteEditable(): Promise<void> {
  const snapshot = editableSnapshot
  if (!snapshot) return
  if (!navigator.clipboard?.readText) {
    showGlobalToast('当前浏览器不支持读取剪贴板，请按 Ctrl+V 粘贴')
    return
  }
  try {
    const text = await navigator.clipboard.readText()
    restoreEditable(snapshot)
    if (!document.execCommand('insertText', false, text)) {
      showGlobalToast('粘贴失败，请按 Ctrl+V 粘贴')
    }
  } catch {
    showGlobalToast('无法读取剪贴板，请按 Ctrl+V 粘贴')
  }
}

const IS_MAC = typeof navigator !== 'undefined'
  && /Mac|iPhone|iPad|iPod/i.test(`${navigator.platform ?? ''} ${navigator.userAgent ?? ''}`)
const MOD_KEY = IS_MAC ? '⌘' : 'Ctrl+'

function editableMenuItems(snapshot: EditableSnapshot): ContextMenuItem[] {
  const selected = hasEditableSelection(snapshot)
  return [
    { label: '撤销', icon: 'restore', hint: `${MOD_KEY}Z`, onSelect: () => runEditCommand('undo') },
    { label: '重做', icon: 'redo', hint: IS_MAC ? '⇧⌘Z' : 'Ctrl+Y', onSelect: () => runEditCommand('redo') },
    { divider: true, label: '' },
    { label: '剪切', icon: 'cut', hint: `${MOD_KEY}X`, disabled: !selected, onSelect: () => runEditCommand('cut') },
    { label: '复制', icon: 'copy', hint: `${MOD_KEY}C`, disabled: !selected, onSelect: () => runEditCommand('copy') },
    { label: '粘贴', icon: 'paste', hint: `${MOD_KEY}V`, onSelect: () => void pasteEditable() },
    { label: '全选', icon: 'select', hint: `${MOD_KEY}A`, onSelect: () => runEditCommand('selectAll') }
  ]
}

function copyWithFeedback(text: string, success: string): void {
  void copyText(text).then((ok) => showGlobalToast(ok ? success : '复制失败'))
}

function onGlobalContextMenu(event: MouseEvent): void {
  if (event.defaultPrevented) return
  if (!rootElement || !(event.target instanceof Node) || !rootElement.contains(event.target)) return
  editableSnapshot = null
  const host = editableHost(event.target)
  if (host) {
    editableSnapshot = captureEditable(host)
    openGlobalMenu(event, editableMenuItems(editableSnapshot))
    return
  }
  const items: ContextMenuItem[] = []
  if (tab.value !== 'home') {
    items.push({ label: '回到首屏', icon: 'home', onSelect: () => { tab.value = 'home' } })
  }
  items.push({ label: '新建待办', icon: 'plus', onSelect: openQuickTodo })
  items.push({ label: '全局搜索', icon: 'search', onSelect: focusGlobalSearch })
  const selection = window.getSelection()?.toString().trim() ?? ''
  const anchor = event.target instanceof Element ? event.target.closest('a') : null
  if (selection || anchor) items.push({ divider: true, label: '' })
  if (selection) {
    items.push({
      label: '复制选中文本',
      icon: 'text',
      onSelect: () => copyWithFeedback(selection, '已复制选中文本')
    })
  }
  if (anchor instanceof HTMLAnchorElement && anchor.href) {
    const href = anchor.href
    items.push({ label: '在新窗口打开', icon: 'open', onSelect: () => window.open(href, '_blank', 'noopener') })
    items.push({ label: '复制链接地址', icon: 'link', onSelect: () => copyWithFeedback(href, '已复制链接地址') })
  }
  items.push({ divider: true, label: '' })
  items.push({ label: '刷新页面', icon: 'refresh', onSelect: () => window.location.reload() })
  items.push({
    label: '回到顶部',
    icon: 'top',
    disabled: window.scrollY <= 0,
    onSelect: () => window.scrollTo({ top: 0, behavior: 'smooth' })
  })
  items.push({ label: '复制页面链接', icon: 'link', onSelect: () => copyWithFeedback(window.location.href, '已复制页面链接') })
  items.push({ divider: true, label: '' })
  items.push({
    label: themeAction.value,
    icon: scheme.value === 'dark' ? 'sun' : 'moon',
    onSelect: toggleScheme
  })
  openGlobalMenu(event, items)
}

const SEARCH_TAB: Record<SearchType, TabKey> = {
  todo: 'todos',
  project: 'projects',
  command: 'commands',
  note: 'notes',
  diagram: 'notes',
  api: 'apis'
}

function onUnauthorized(): void {
  // 会话过期时整页刷新一次，重新触发登录态检查
  if (!recoveringUnauthorized) {
    recoveringUnauthorized = true
    const last = Number(sessionStorage.getItem(RELOAD_GUARD_KEY) ?? '0')
    if (Date.now() - last > 60_000) {
      sessionStorage.setItem(RELOAD_GUARD_KEY, String(Date.now()))
      sessionStorage.setItem(RELOAD_TAB_KEY, tab.value)
      window.location.reload()
      return
    }
  }
  me.value = null
  authState.value = 'unauthorized'
}

function onSearchSelect(type: SearchType, title: string, name: string, purpose?: string | null): void {
  if ((type === 'note' || type === 'diagram') && purpose === 'study') {
    setNotebookTarget({ kind: type, name })
    tab.value = 'notebook'
    bumpViewKey('notebook')
    return
  }
  if (type === 'diagram') {
    setSearchTarget(title)
    onOpenNotes({ kind: 'diagram' })
    return
  }
  if (type === 'api') {
    onOpenApis({ requestName: name, keyword: title })
    return
  }
  const targetTab = SEARCH_TAB[type]
  tab.value = targetTab
  setSearchTarget(title)
  bumpViewKey(targetTab)
}

function toggleMobileSearch(): void {
  mobileSearchOpen.value = !mobileSearchOpen.value
  if (mobileSearchOpen.value) {
    void nextTick(() => window.dispatchEvent(new CustomEvent('workspace:focus-search')))
  }
}

function onMobileSearchSelect(type: SearchType, title: string, name: string, purpose?: string | null): void {
  mobileSearchOpen.value = false
  onSearchSelect(type, title, name, purpose)
}

function onOpenNotes(target: NotesTarget): void {
  setNotesTarget(target)
  tab.value = 'notes'
  bumpViewKey('notes')
}

function onOpenDiagrams(target: DiagramsTarget = {}): void {
  const notesTarget: NotesTarget = {
    project: target.project,
    module: target.module,
    todo: target.todo,
    diagramName: target.diagramName,
    kind: 'diagram'
  }
  if (target.create) notesTarget.createDiagram = true
  onOpenNotes(notesTarget)
}

function onOpenReports(noteName: string): void {
  setReportTarget(noteName)
  tab.value = 'reports'
  bumpViewKey('reports')
}

function onOpenTodos(target: TodosTarget): void {
  setTodosTarget(target)
  tab.value = 'todos'
  bumpViewKey('todos')
}

function onOpenApis(target: ApisTarget): void {
  setApisTarget(target)
  tab.value = 'apis'
  bumpViewKey('apis')
}

function onOpenCommands(target: CommandsTarget): void {
  setCommandsTarget(target)
  tab.value = 'commands'
  bumpViewKey('commands')
}

function onHomeOpenProjects(title?: string): void {
  if (title) setSearchTarget(title)
  tab.value = 'projects'
  bumpViewKey('projects')
}

function toggleSidebar(): void {
  sidebarHidden.value = !sidebarHidden.value
  localStorage.setItem(SIDEBAR_KEY, sidebarHidden.value ? '1' : '0')
  // 从折叠态展开侧栏时，一并恢复被快捷键收起的工具区
  if (!sidebarHidden.value) toolsCollapsed.value = false
}
</script>

<template>
  <div
    class="ws-root min-h-[560px] bg-[#fafafa] p-3 text-[#18181b] transition-colors duration-300 ease-[var(--ws-ease)] sm:p-6 lg:p-8 dark:bg-[#0a0a0a] dark:text-[#ededed]"
  >
    <div
      class="ws-shell mx-auto grid grid-cols-1 gap-4 lg:gap-6"
      :class="[
        sidebarHidden ? 'lg:grid-cols-[56px_minmax(0,1fr)]' : 'lg:grid-cols-[208px_minmax(0,1fr)]',
        wideLayout ? 'max-w-[1680px]' : 'max-w-[1360px]'
      ]"
    >
      <aside
        class="ws-sidebar relative z-30 flex flex-col gap-3 rounded-xl border border-black/[0.08] bg-white p-3 shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-white/10 dark:bg-[#111111] lg:sticky lg:top-8 lg:h-[calc(100dvh-4rem)] lg:gap-4"
        :class="sidebarHidden ? 'lg:items-center lg:gap-2 lg:px-2' : ''"
      >
        <div
          class="ws-brand flex items-center gap-2 px-1 py-0.5 lg:gap-2.5 lg:px-2 lg:py-1.5"
          :class="sidebarHidden ? 'lg:flex-col lg:gap-1.5 lg:px-0' : ''"
        >
          <button
            type="button"
            class="ws-brand-home -ml-1 flex min-w-0 items-center gap-2.5 rounded-lg px-1 py-0.5 text-left transition-colors duration-150 hover:bg-black/[0.05] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20 dark:hover:bg-white/[0.08]"
            :class="sidebarHidden ? 'lg:ml-0 lg:justify-center' : ''"
            aria-label="回到首屏"
            title="回到首屏"
            @click="tab = 'home'"
          >
            <span
              class="ws-logo flex h-7 w-7 shrink-0 items-center justify-center rounded-[8px] bg-[#18181b] text-white dark:bg-[#ededed] dark:text-[#0a0a0a]"
              aria-hidden="true"
            >
              <svg class="h-[15px] w-[15px]" viewBox="0 0 24 24" fill="none">
                <path
                  d="M5.5 12.5l4.2 4.2L18.5 7.5"
                  stroke="currentColor"
                  stroke-width="2.4"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </span>
            <div v-if="!sidebarHidden" class="hidden flex-col leading-tight lg:flex">
              <strong class="text-[14px] font-semibold tracking-[-0.01em]">个人工作台</strong>
              <small
                class="text-[11px] font-medium uppercase tracking-[0.08em] text-[#52525b] dark:text-[#a1a1a1]"
              >Workspace</small>
            </div>
          </button>
          <span class="min-w-0 truncate text-[14px] font-semibold lg:hidden">{{ current.label }}</span>
          <div class="ml-auto flex items-center gap-0.5 lg:hidden">
            <button
              type="button"
              class="ws-icon-btn"
              aria-label="全局搜索"
              title="全局搜索"
              :aria-expanded="mobileSearchOpen"
              @click="toggleMobileSearch"
            >
              <NavIcon name="search" class="h-[18px] w-[18px]" />
            </button>
            <button
              v-for="item in utilityNavItems"
              :key="item.key"
              type="button"
              class="ws-icon-btn"
              :class="tab === item.key ? 'is-active' : ''"
              :aria-label="item.label"
              :title="`${item.label} · ${item.subtitle}`"
              @click="tab = item.key"
            >
              <NavIcon :name="item.key" class="h-[18px] w-[18px]" />
            </button>
            <button
              type="button"
              class="ws-icon-btn ws-settings-toggle"
              aria-label="打开设置"
              title="设置"
              @click="openSettings()"
            >
              <NavIcon name="settings" class="h-[18px] w-[18px]" />
            </button>
            <ThemeToggleButton />
          </div>
          <button
            v-if="!sidebarHidden"
            type="button"
            class="ws-sidebar-toggle ml-auto hidden h-8 w-8 items-center justify-center rounded-full text-[#52525b] transition-colors duration-150 hover:bg-black/[0.05] hover:text-[#18181b] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20 lg:inline-flex dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
            aria-label="折叠导航"
            title="折叠导航"
            @click="toggleSidebar"
          >
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M8.5 4L4.5 8l4 4M12 4L8 8l4 4"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>
          <button
            v-else
            type="button"
            class="ws-sidebar-toggle hidden h-8 w-8 items-center justify-center rounded-full text-[#52525b] transition-colors duration-150 hover:bg-black/[0.05] hover:text-[#18181b] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20 lg:inline-flex dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
            aria-label="展开导航"
            title="展开导航"
            @click="toggleSidebar"
          >
            <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path
                d="M4 4l4 4-4 4M8 4l4 4-4 4"
                stroke="currentColor"
                stroke-width="1.4"
                stroke-linecap="round"
                stroke-linejoin="round"
              />
            </svg>
          </button>
        </div>

        <div v-if="!sidebarHidden" class="ws-page-context hidden min-w-0 px-2 lg:block">
          <h1 class="truncate text-[20px] font-semibold leading-tight tracking-[-0.02em]">{{ current.label }}</h1>
          <p class="ws-subtitle mt-1 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
            {{ current.subtitle }}
          </p>
        </div>

        <nav
          class="ws-nav flex gap-1 overflow-x-auto lg:min-h-0 lg:flex-1 lg:flex-col lg:overflow-x-hidden lg:overflow-y-auto"
          :class="sidebarHidden ? 'lg:items-center' : ''"
          aria-label="工作台导航"
        >
          <button
            v-for="item in visibleNavItems"
            :key="item.key"
            type="button"
            draggable="true"
            class="ws-nav-item inline-flex h-9 shrink-0 cursor-grab items-center gap-2 rounded-lg px-3 text-[13px] font-medium transition-colors duration-200 ease-[var(--ws-ease)] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20 active:cursor-grabbing"
            :class="[tab === item.key
              ? 'bg-[#e9e9ec] text-[#18181b] font-semibold dark:bg-white/[0.14] dark:text-[#ededed]'
              : 'text-[#52525b] hover:bg-black/[0.04] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]',
            navDraggingKey === item.key ? 'opacity-45' : '',
            sidebarHidden ? 'lg:h-10 lg:w-10 lg:shrink-0 lg:justify-center lg:gap-0 lg:p-0' : '']"
            :aria-current="tab === item.key ? 'page' : undefined"
            :title="sidebarHidden ? `${item.label} · ${item.subtitle}` : `${item.subtitle}（拖动调整顺序）`"
            @click="tab = item.key"
            @dragstart="onNavDragStart(item.key, $event)"
            @dragover="onNavDragOver(item.key, $event)"
            @drop.prevent
            @dragend="onNavDragEnd"
          >
            <NavIcon
              :name="item.key"
              class="h-4 w-4 shrink-0"
              :class="tab === item.key ? 'opacity-100' : 'opacity-65'"
            />
            <span :class="sidebarHidden ? 'lg:sr-only' : ''">{{ item.label }}</span>
          </button>
        </nav>

        <div v-if="mobileSearchOpen" class="min-w-0 lg:hidden">
          <GlobalSearch
            v-if="authState === 'ok'"
            @select="onMobileSearchSelect"
            @unauthorized="onUnauthorized"
          />
        </div>

        <div
          class="ws-sidebar-tools mt-auto hidden flex-col gap-2 lg:flex"
          :class="sidebarHidden ? 'items-center' : ''"
        >
          <template v-if="!sidebarHidden">
            <GlobalSearch
              v-if="authState === 'ok'"
              @select="onSearchSelect"
              @unauthorized="onUnauthorized"
            />
            <div
              class="ws-sidebar-footer flex flex-col gap-1.5 border-t border-black/[0.06] px-1 pt-2 text-[12px] dark:border-white/[0.08]"
            >
              <button
                type="button"
                class="ws-user flex min-w-0 w-full items-center gap-2 rounded-[8px] px-1 py-1 text-left transition-colors hover:bg-black/[0.04] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20 dark:hover:bg-white/[0.06]"
                :title="me?.username ?? ''"
                aria-label="打开账号设置"
                @click="openSettings('account')"
              >
                <img
                  v-if="avatar && !avatarFailed"
                  :src="avatar"
                  alt=""
                  class="h-6 w-6 shrink-0 rounded-full object-cover"
                  @error="avatarFailed = true"
                >
                <span
                  v-else
                  class="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-black/[0.06] text-[11px] font-semibold text-[#18181b] dark:bg-white/[0.10] dark:text-[#ededed]"
                >
                  {{ userInitial }}
                </span>
                <span class="truncate font-medium text-[#18181b] dark:text-[#ededed]">
                  {{ displayName || me?.username || '…' }}
                </span>
              </button>
              <div class="ws-sidebar-actions grid grid-cols-3 items-center gap-1 rounded-xl bg-black/[0.035] p-1 dark:bg-white/[0.055]">
                <button
                  type="button"
                  class="ws-icon-btn ws-settings-toggle"
                  aria-label="打开设置"
                  title="设置"
                  @click="openSettings()"
                >
                  <NavIcon name="settings" class="h-[18px] w-[18px]" />
                </button>
                <ThemeToggleButton />
                <button
                  v-for="item in utilityNavItems"
                  :key="item.key"
                  type="button"
                  class="ws-icon-btn"
                  :class="tab === item.key ? 'is-active' : ''"
                  :aria-label="item.label"
                  :title="`${item.label} · ${item.subtitle}`"
                  @click="tab = item.key"
                >
                  <NavIcon :name="item.key" class="h-[18px] w-[18px]" />
                </button>
              </div>
            </div>
          </template>
          <div v-else class="flex flex-col items-center gap-1">
            <button
              type="button"
              class="ws-icon-btn"
              aria-label="全局搜索"
              title="全局搜索"
              @click="focusGlobalSearch"
            >
              <NavIcon name="search" class="h-[18px] w-[18px]" />
            </button>
            <div class="ws-sidebar-actions ws-sidebar-actions--column flex flex-col items-center gap-1 rounded-xl bg-black/[0.035] p-1 dark:bg-white/[0.055]">
              <button
                type="button"
                class="ws-icon-btn ws-settings-toggle"
                aria-label="打开设置"
                title="设置"
                @click="openSettings()"
              >
                <NavIcon name="settings" class="h-[18px] w-[18px]" />
              </button>
              <ThemeToggleButton />
              <button
                v-for="item in utilityNavItems"
                :key="item.key"
                type="button"
                class="ws-icon-btn"
                :class="tab === item.key ? 'is-active' : ''"
                :aria-label="item.label"
                :title="`${item.label} · ${item.subtitle}`"
                @click="tab = item.key"
              >
                <NavIcon :name="item.key" class="h-[18px] w-[18px]" />
              </button>
            </div>
          </div>
        </div>
      </aside>

      <main class="ws-main min-w-0">
        <section
          v-if="authState === 'unauthorized'"
          class="ws-state flex flex-col items-center justify-center gap-3 rounded-xl border border-black/[0.08] bg-white px-6 py-16 text-center dark:border-white/10 dark:bg-[#111111]"
        >
          <p class="ws-state-title text-[15px] font-semibold">请先登录</p>
          <p class="ws-muted max-w-[360px] text-[13px] text-[#52525b] dark:text-[#a1a1a1]">
            登录后即可访问自己的待办、项目、命令与文档。
          </p>
          <a
            class="ws-btn inline-flex min-h-11 items-center justify-center rounded-full bg-[#18181b] px-4 text-[13px] font-medium text-white transition-colors duration-200 ease-[var(--ws-ease)] hover:bg-[#27272a] dark:bg-[#ededed] dark:text-[#0a0a0a] dark:hover:bg-[#d4d4d8]"
            :href="loginUrl"
          >去登录</a>
        </section>

        <template v-if="authState === 'ok'">
          <HomeView
            v-if="mountedTabs.has('home')"
            v-show="tab === 'home'"
            :active="tab === 'home'"
            @unauthorized="onUnauthorized"
            @open-todos="onOpenTodos"
            @open-projects="onHomeOpenProjects"
            @open-notes="onOpenNotes"
            @open-reports="onOpenReports"
          />
          <TodosView
            v-if="mountedTabs.has('todos')"
            v-show="tab === 'todos'"
            :key="viewKeys.todos"
            :active="tab === 'todos'"
            @unauthorized="onUnauthorized"
            @open-notes="onOpenNotes"
            @open-diagrams="onOpenDiagrams"
            @open-reports="onOpenReports"
          />
          <ProjectsView
            v-if="mountedTabs.has('projects')"
            v-show="tab === 'projects'"
            :key="viewKeys.projects"
            :active="tab === 'projects'"
            @unauthorized="onUnauthorized"
            @open-notes="onOpenNotes"
            @open-todos="onOpenTodos"
            @open-commands="onOpenCommands"
            @open-apis="onOpenApis"
            @open-diagrams="onOpenDiagrams"
            @open-reports="onOpenReports"
          />
          <CommandsView
            v-if="mountedTabs.has('commands')"
            v-show="tab === 'commands'"
            :key="viewKeys.commands"
            :active="tab === 'commands'"
            @unauthorized="onUnauthorized"
          />
          <NotesView
            v-if="mountedTabs.has('notes')"
            v-show="tab === 'notes'"
            :key="viewKeys.notes"
            :active="tab === 'notes'"
            @unauthorized="onUnauthorized"
            @open-projects="onHomeOpenProjects"
            @open-todos="onOpenTodos"
          />
          <ReportsView
            v-if="mountedTabs.has('reports')"
            v-show="tab === 'reports'"
            :key="viewKeys.reports"
            :active="tab === 'reports'"
            @unauthorized="onUnauthorized"
          />
          <ApiView
            v-if="mountedTabs.has('apis')"
            v-show="tab === 'apis'"
            :key="viewKeys.apis"
            :active="tab === 'apis'"
            @unauthorized="onUnauthorized"
          />
          <ToolboxView
            v-if="mountedTabs.has('toolbox')"
            v-show="tab === 'toolbox'"
          />
          <NotebookView
            v-if="mountedTabs.has('notebook')"
            v-show="tab === 'notebook'"
            :key="viewKeys.notebook"
            :active="tab === 'notebook'"
            @unauthorized="onUnauthorized"
          />
        </template>

      </main>
    </div>

    <ContextMenu
      v-if="globalMenu.open"
      :x="globalMenu.x"
      :y="globalMenu.y"
      :items="globalMenu.items"
      @close="globalMenu.open = false"
    />
    <SettingsView
      v-if="settingsOpen"
      :initial-category="settingsCategory"
      @close="settingsOpen = false"
      @unauthorized="onUnauthorized; settingsOpen = false"
      @profile-updated="onProfileUpdated"
    />

    <Modal v-if="shortcutPanelOpen" title="快捷键" @close="shortcutPanelOpen = false">
      <div class="flex flex-col gap-2 text-[13px]">
        <div class="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.05]">
          <span>全局搜索</span>
          <span class="flex items-center gap-1.5 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
            <kbd class="rounded border border-black/[0.08] bg-white px-1.5 py-0.5 text-[11px] font-medium text-[#18181b] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed]">{{ searchShortcutLabel }}</kbd>
            <span>或</span>
            <kbd class="rounded border border-black/[0.08] bg-white px-1.5 py-0.5 text-[11px] font-medium text-[#18181b] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed]">Ctrl / Cmd + K</kbd>
          </span>
        </div>
        <div class="flex items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.05]">
          <span>聚焦当前页搜索</span>
          <kbd class="rounded border border-black/[0.08] bg-white px-1.5 py-0.5 text-[11px] font-medium text-[#18181b] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed]">/</kbd>
        </div>
        <div class="flex items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.05]">
          <span>新建待办</span>
          <kbd class="rounded border border-black/[0.08] bg-white px-1.5 py-0.5 text-[11px] font-medium text-[#18181b] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed]">{{ quickTodoShortcutLabel }}</kbd>
        </div>
        <div class="flex items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.05]">
          <span>折叠 / 展开全部</span>
          <kbd class="rounded border border-black/[0.08] bg-white px-1.5 py-0.5 text-[11px] font-medium text-[#18181b] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed]">{{ collapseShortcutLabel }}</kbd>
        </div>
        <div class="flex items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.05]">
          <span>切换到上一个 / 下一个模块</span>
          <span class="flex items-center gap-1.5 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
            <kbd class="rounded border border-black/[0.08] bg-white px-1.5 py-0.5 text-[11px] font-medium text-[#18181b] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed]">{{ prevNavShortcutLabel }}</kbd>
            <kbd class="rounded border border-black/[0.08] bg-white px-1.5 py-0.5 text-[11px] font-medium text-[#18181b] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed]">{{ nextNavShortcutLabel }}</kbd>
          </span>
        </div>
        <div class="flex items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.05]">
          <span>快捷键面板</span>
          <kbd class="rounded border border-black/[0.08] bg-white px-1.5 py-0.5 text-[11px] font-medium text-[#18181b] dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed]">?</kbd>
        </div>
      </div>
      <p class="mt-4 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
        焦点不在输入框或编辑器时生效；全局搜索、新建待办、折叠全部和模块切换可在「设置 → 快捷键」中修改。
      </p>
    </Modal>

    <Toast :message="globalToast" />
  </div>
</template>
