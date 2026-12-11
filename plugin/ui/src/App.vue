<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref } from 'vue'
import HomeView from './views/HomeView.vue'
import TodosView from './views/TodosView.vue'
import ProjectsView from './views/ProjectsView.vue'
import CommandsView from './views/CommandsView.vue'
import NotesView from './views/NotesView.vue'
import SkillsView from './views/SkillsView.vue'
import ReportsView from './views/ReportsView.vue'
import SettingsView from './views/SettingsView.vue'
import GlobalSearch from './components/GlobalSearch.vue'
import ContextMenu from './components/ContextMenu.vue'
import Toast from './components/Toast.vue'
import { useContextMenu } from './contextMenu'
import type { ContextMenuItem } from './contextMenu'
import { useToast } from './lib/toast'
import { copyText } from './utils'
import { setCommandsTarget, setNotesTarget, setReportTarget, setSearchTarget, setTodosTarget } from './searchTarget'
import type { CommandsTarget, NotesTarget, TodosTarget } from './searchTarget'
import { scheme, toggleScheme } from './theme'
import { toolsCollapsed } from './collapse'
import type { SearchType } from './types'

type TabKey = 'home' | 'todos' | 'projects' | 'commands' | 'notes' | 'skills' | 'reports'
type AuthState = 'ok' | 'unauthorized'

interface NavItem {
  key: TabKey
  label: string
  subtitle: string
}

const navItems: NavItem[] = [
  { key: 'todos', label: '待办', subtitle: '按项目与标签整理待办' },
  { key: 'projects', label: '项目', subtitle: '项目状态、标签与关联链接' },
  { key: 'commands', label: '命令', subtitle: '常用命令一键复制' },
  { key: 'notes', label: '文档', subtitle: 'Markdown 文档与关联项目待办' },
  { key: 'skills', label: 'Skill', subtitle: 'Skill 包与项目 AGENTS.md' },
  { key: 'reports', label: '报告', subtitle: '周报、月报与年终总结' }
]

const tab = ref<TabKey>(takeReloadTab())
const viewKey = ref(0)
const settingsOpen = ref(false)
const settingsCategory = ref('')
const SIDEBAR_KEY = 'workspace:sidebar-hidden'
const sidebarHidden = ref(localStorage.getItem(SIDEBAR_KEY) === '1')
const rootElement = document.getElementById('workspace-app')
const initialUsername = rootElement?.dataset.username?.trim() ?? ''
const initialDisplayName = rootElement?.dataset.displayName?.trim() ?? ''
const initialAvatar = rootElement?.dataset.avatar?.trim() ?? ''
const me = ref<{ username: string } | null>(initialUsername ? { username: initialUsername } : null)
const displayName = ref(initialDisplayName || initialUsername)
const avatar = ref(initialAvatar)
const avatarFailed = ref(false)
const authState = ref<AuthState>(initialUsername ? 'ok' : 'unauthorized')
const loginUrl = '/login?redirect_uri=' + encodeURIComponent('/workspace')

const RELOAD_TAB_KEY = 'workspace:reload-tab'
const RELOAD_GUARD_KEY = 'workspace:unauthorized-reload-at'
const KEEP_ALIVE_MS = 5 * 60 * 1000
let keepAliveTimer: ReturnType<typeof setInterval> | undefined
let recoveringUnauthorized = false

function isTabKey(value: string | null): value is TabKey {
  return value === 'home' || navItems.some((item) => item.key === value)
}

function takeReloadTab(): TabKey {
  const value = sessionStorage.getItem(RELOAD_TAB_KEY)
  sessionStorage.removeItem(RELOAD_TAB_KEY)
  return isTabKey(value) ? value : 'home'
}

function keepSessionAlive(): void {
  if (authState.value !== 'ok') return
  // 走需要登录的接口，才会刷新 Halo 的会话有效期
  fetch('/apis/api.workspace.halo.run/v1alpha1/projects?size=1', {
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
  viewKey.value += 1
}

function focusGlobalSearch(): void {
  if (sidebarHidden.value) {
    sidebarHidden.value = false
    localStorage.setItem(SIDEBAR_KEY, '0')
    void nextTick(() => window.dispatchEvent(new CustomEvent('workspace:focus-search')))
    return
  }
  window.dispatchEvent(new CustomEvent('workspace:focus-search'))
}

function createBinding(config: ShortcutConfig, action: () => void): ShortcutBinding {
  return { config, action, progress: 0 }
}

const shortcutBindings: ShortcutBinding[] = [
  createBinding(parseShortcut(rootElement?.dataset.collapseShortcut ?? '', 'z+d+v'), toggleCollapseAll),
  createBinding(parseShortcut(rootElement?.dataset.quickTodoShortcut ?? '', 'n+t'), openQuickTodo),
  createBinding(parseShortcut(rootElement?.dataset.searchShortcut ?? '', 's+s'), focusGlobalSearch)
]

function onShortcutKeydown(event: KeyboardEvent): void {
  if (event.repeat) return
  if (isEditableTarget(event.target)) {
    resetShortcut()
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

const current = computed(() => {
  if (tab.value === 'home') return { label: '概览', subtitle: '日历与待办一览' }
  return navItems.find((item) => item.key === tab.value) ?? navItems[0]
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

function editableMenuItems(snapshot: EditableSnapshot): ContextMenuItem[] {
  const selected = hasEditableSelection(snapshot)
  return [
    { label: '撤销', icon: 'restore', onSelect: () => runEditCommand('undo') },
    { label: '重做', icon: 'redo', onSelect: () => runEditCommand('redo') },
    { divider: true, label: '' },
    { label: '剪切', icon: 'cut', disabled: !selected, onSelect: () => runEditCommand('cut') },
    { label: '复制', icon: 'copy', disabled: !selected, onSelect: () => runEditCommand('copy') },
    { label: '粘贴', icon: 'paste', onSelect: () => void pasteEditable() },
    { label: '全选', icon: 'select', onSelect: () => runEditCommand('selectAll') }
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
  note: 'notes'
}

function onUnauthorized(): void {
  // 会话过期时整页重新请求可让 Halo 凭 remember-me 恢复登录，等价于用户手动刷新一次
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

function onSearchSelect(type: SearchType, title: string): void {
  tab.value = SEARCH_TAB[type]
  setSearchTarget(title)
  viewKey.value += 1
}

function onOpenNotes(target: NotesTarget): void {
  setNotesTarget(target)
  tab.value = 'notes'
  viewKey.value += 1
}

function onOpenReports(noteName: string): void {
  setReportTarget(noteName)
  tab.value = 'reports'
  viewKey.value += 1
}

function onOpenTodos(target: TodosTarget): void {
  setTodosTarget(target)
  tab.value = 'todos'
  viewKey.value += 1
}

function onOpenCommands(target: CommandsTarget): void {
  setCommandsTarget(target)
  tab.value = 'commands'
  viewKey.value += 1
}

function onHomeOpenProjects(title?: string): void {
  if (title) setSearchTarget(title)
  tab.value = 'projects'
  viewKey.value += 1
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
    class="ws-root min-h-[560px] bg-[#f5f5f7] p-3 text-[#1d1d1f] transition-colors duration-300 ease-[var(--ws-ease)] sm:p-6 lg:p-8 dark:bg-[#0b0b0c] dark:text-[#f5f5f7]"
  >
    <div
      class="ws-shell mx-auto grid max-w-[1360px] grid-cols-1 gap-4 lg:gap-6"
      :class="sidebarHidden ? 'lg:grid-cols-1' : 'lg:grid-cols-[208px_minmax(0,1fr)]'"
    >
      <aside
        class="ws-sidebar relative z-30 flex-col gap-4 rounded-[18px] border border-white/20 bg-white/[0.72] p-3 shadow-[0_4px_24px_rgba(0,0,0,0.08)] backdrop-blur-xl saturate-[180%] dark:border-white/10 dark:bg-[#1c1c1e]/70 lg:sticky lg:top-6 lg:h-[calc(100vh-3rem)]"
        :class="sidebarHidden ? 'flex lg:hidden' : 'flex'"
      >
        <div class="ws-brand flex items-center gap-2.5 px-2 py-1.5">
          <button
            type="button"
            class="ws-brand-home -ml-1 flex min-w-0 items-center gap-2.5 rounded-lg px-1 py-0.5 text-left transition-colors duration-150 hover:bg-black/[0.05] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:hover:bg-white/[0.08]"
            aria-label="回到首屏"
            title="回到首屏"
            @click="tab = 'home'"
          >
            <span
              class="ws-logo flex h-7 w-7 shrink-0 items-center justify-center overflow-hidden rounded-[8px] shadow-[0_2px_6px_rgba(0,122,255,0.28)]"
              aria-hidden="true"
            >
              <svg class="h-full w-full" viewBox="0 0 512 512" fill="none">
                <defs>
                  <linearGradient
                    id="ws-logo-gradient"
                    x1="0"
                    y1="0"
                    x2="512"
                    y2="512"
                    gradientUnits="userSpaceOnUse"
                  >
                    <stop stop-color="#5AC8FA" />
                    <stop offset="0.55" stop-color="#007AFF" />
                    <stop offset="1" stop-color="#0A5BD3" />
                  </linearGradient>
                </defs>
                <rect width="512" height="512" rx="120" fill="url(#ws-logo-gradient)" />
                <rect x="82" y="52" width="260" height="320" rx="50" fill="#fff" opacity="0.38" />
                <rect x="170" y="140" width="260" height="320" rx="50" fill="#fff" opacity="0.2" />
                <rect x="126" y="96" width="260" height="320" rx="50" fill="#fff" />
                <path
                  d="M180 260 L230 312 L332 208"
                  stroke="#007AFF"
                  stroke-width="40"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                />
              </svg>
            </span>
            <div class="flex flex-col leading-tight">
              <strong class="text-[14px] font-semibold tracking-[-0.01em]">个人工作台</strong>
              <small
                class="text-[11px] font-medium uppercase tracking-[0.08em] text-[#6e6e73] dark:text-[#98989d]"
              >Workspace</small>
            </div>
          </button>
          <button
            type="button"
            class="ws-sidebar-toggle ml-auto hidden h-8 w-8 items-center justify-center rounded-full text-[#6e6e73] transition-colors duration-150 hover:bg-black/[0.05] hover:text-[#1d1d1f] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 lg:inline-flex dark:text-[#98989d] dark:hover:bg-white/[0.08] dark:hover:text-[#f5f5f7]"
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
        </div>

        <div class="ws-page-context min-w-0 px-2">
          <h1 class="truncate text-[20px] font-semibold leading-tight tracking-[-0.02em]">{{ current.label }}</h1>
          <p class="ws-subtitle mt-1 text-[12px] leading-relaxed text-[#6e6e73] dark:text-[#98989d]">
            {{ current.subtitle }}
          </p>
        </div>

        <nav class="ws-nav flex gap-1 overflow-x-auto lg:flex-col" aria-label="工作台导航">
          <button
            v-for="item in navItems"
            :key="item.key"
            type="button"
            class="ws-nav-item inline-flex min-h-11 shrink-0 items-center gap-2 rounded-full px-3 text-[13px] font-medium transition-colors duration-200 ease-[var(--ws-ease)] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25"
            :class="tab === item.key
              ? 'bg-[#e9e9ec] text-[#1d1d1f] font-semibold dark:bg-white/[0.14] dark:text-[#f5f5f7]'
              : 'text-[#6e6e73] hover:bg-black/[0.04] hover:text-[#1d1d1f] dark:text-[#98989d] dark:hover:bg-white/[0.06] dark:hover:text-[#f5f5f7]'"
            :aria-current="tab === item.key ? 'page' : undefined"
            @click="tab = item.key"
          >
            {{ item.label }}
          </button>
        </nav>

        <div class="ws-sidebar-tools mt-auto flex flex-col gap-2">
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
              class="ws-user flex min-w-0 w-full items-center gap-2 rounded-[8px] px-1 py-1 text-left transition-colors hover:bg-black/[0.04] focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-[#007AFF]/25 dark:hover:bg-white/[0.06]"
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
                class="grid h-6 w-6 shrink-0 place-items-center rounded-full bg-[#007AFF]/[0.12] text-[11px] font-semibold text-[#007AFF] dark:bg-[#0A84FF]/[0.18] dark:text-[#64B5FF]"
              >
                {{ userInitial }}
              </span>
              <span class="truncate font-medium text-[#1d1d1f] dark:text-[#f5f5f7]">
                {{ displayName || me?.username || '…' }}
              </span>
            </button>
            <div class="flex items-center gap-0.5">
              <button
                type="button"
                class="ws-icon-btn ws-settings-toggle"
                aria-label="打开设置"
                title="设置"
                @click="openSettings()"
              >
                <svg class="h-[18px] w-[18px]" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="1.6"
                    stroke="currentColor"
                    d="M9.594 3.94c.09-.542.56-.94 1.11-.94h2.593c.55 0 1.02.398 1.11.94l.213 1.281c.063.374.313.686.645.87.074.04.147.083.22.127.325.196.72.257 1.075.124l1.217-.456a1.125 1.125 0 0 1 1.37.49l1.296 2.247a1.125 1.125 0 0 1-.26 1.431l-1.003.827c-.293.241-.438.613-.43.992a7.723 7.723 0 0 1 0 .255c-.008.378.137.75.43.991l1.004.827c.424.35.534.955.26 1.43l-1.298 2.247a1.125 1.125 0 0 1-1.369.491l-1.217-.456c-.355-.133-.75-.072-1.076.124a6.47 6.47 0 0 1-.22.128c-.331.183-.581.495-.644.869l-.213 1.281c-.09.543-.56.94-1.11.94h-2.594c-.55 0-1.019-.398-1.11-.94l-.213-1.281c-.062-.374-.312-.686-.644-.87a6.52 6.52 0 0 1-.22-.127c-.325-.196-.72-.257-1.076-.124l-1.217.456a1.125 1.125 0 0 1-1.369-.49l-1.297-2.247a1.125 1.125 0 0 1 .26-1.431l1.004-.827c.292-.24.437-.613.43-.991a6.932 6.932 0 0 1 0-.255c.007-.38-.138-.751-.43-.992l-1.004-.827a1.125 1.125 0 0 1-.26-1.43l1.297-2.247a1.125 1.125 0 0 1 1.37-.491l1.216.456c.356.133.751.072 1.076-.124.072-.044.146-.086.22-.128.332-.183.582-.495.644-.869l.214-1.28Z"
                  />
                  <path
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    stroke-width="1.6"
                    stroke="currentColor"
                    d="M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0Z"
                  />
                </svg>
              </button>
              <button
                type="button"
                class="ws-icon-btn ws-theme-toggle"
                :aria-label="themeAction"
                :title="themeAction"
                @click="toggleScheme"
              >
                <svg v-if="scheme === 'dark'" class="h-[18px] w-[18px]" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path
                    d="M12 3v2.2M12 18.8V21M3 12h2.2M18.8 12H21M5.6 5.6l1.6 1.6M16.8 16.8l1.6 1.6M5.6 18.4l1.6-1.6M16.8 7.2l1.6-1.6"
                    stroke="currentColor"
                    stroke-width="1.6"
                    stroke-linecap="round"
                  />
                  <circle cx="12" cy="12" r="3.2" stroke="currentColor" stroke-width="1.6" />
                </svg>
                <svg v-else class="h-[18px] w-[18px]" viewBox="0 0 24 24" fill="none" aria-hidden="true">
                  <path
                    d="M20 14.4A8 8 0 1 1 9.6 4a6.4 6.4 0 0 0 10.4 10.4Z"
                    stroke="currentColor"
                    stroke-width="1.6"
                    stroke-linejoin="round"
                  />
                </svg>
              </button>
              <span class="mx-1 h-4 w-px bg-black/[0.08] dark:bg-white/[0.10]" aria-hidden="true"></span>
              <a
                class="ws-link ml-auto rounded-full px-2 py-1 font-medium text-[#007AFF] transition-colors duration-150 hover:bg-[#007AFF]/[0.08] dark:text-[#64B5FF] dark:hover:bg-[#0A84FF]/[0.12]"
                href="/"
              >返回站点</a>
            </div>
          </div>
        </div>
      </aside>

      <main class="ws-main min-w-0">
        <section
          v-if="authState === 'unauthorized'"
          class="ws-state flex flex-col items-center justify-center gap-3 rounded-[18px] border border-white/20 bg-white/[0.72] px-6 py-16 text-center backdrop-blur-xl saturate-[180%] dark:border-white/10 dark:bg-[#1c1c1e]/70"
        >
          <p class="ws-state-title text-[15px] font-semibold">请先登录</p>
          <p class="ws-muted max-w-[360px] text-[13px] text-[#6e6e73] dark:text-[#98989d]">
            登录后即可访问自己的待办、项目、命令与文档。
          </p>
          <a
            class="ws-btn inline-flex min-h-11 items-center justify-center rounded-full bg-[#007AFF] px-4 text-[13px] font-medium text-white transition-colors duration-200 ease-[var(--ws-ease)] hover:bg-[#0071EB] dark:bg-[#0A84FF] dark:hover:bg-[#2E96FF]"
            :href="loginUrl"
          >去登录</a>
        </section>

        <HomeView
          v-else-if="tab === 'home'"
          @unauthorized="onUnauthorized"
          @open-todos="onOpenTodos"
          @open-projects="onHomeOpenProjects"
          @open-notes="onOpenNotes"
          @open-reports="onOpenReports"
        />
        <TodosView
          v-else-if="tab === 'todos'"
          :key="viewKey"
          @unauthorized="onUnauthorized"
          @open-notes="onOpenNotes"
          @open-reports="onOpenReports"
        />
        <ProjectsView
          v-else-if="tab === 'projects'"
          :key="viewKey"
          @unauthorized="onUnauthorized"
          @open-notes="onOpenNotes"
          @open-todos="onOpenTodos"
          @open-commands="onOpenCommands"
          @open-reports="onOpenReports"
        />
        <CommandsView
          v-else-if="tab === 'commands'"
          :key="viewKey"
          @unauthorized="onUnauthorized"
        />
        <NotesView
          v-else-if="tab === 'notes'"
          :key="viewKey"
          @unauthorized="onUnauthorized"
          @open-projects="onHomeOpenProjects"
          @open-todos="onOpenTodos"
        />
        <SkillsView
          v-else-if="tab === 'skills'"
          :key="viewKey"
          @unauthorized="onUnauthorized"
        />
        <ReportsView
          v-else-if="tab === 'reports'"
          :key="viewKey"
          @unauthorized="onUnauthorized"
        />

      </main>
    </div>

    <button
      v-if="sidebarHidden"
      type="button"
      class="ws-sidebar-expand-rail hidden lg:inline-flex"
      aria-label="展开导航"
      title="展开导航"
      @click="toggleSidebar"
    >
      »
    </button>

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

    <Toast :message="globalToast" />
  </div>
</template>
