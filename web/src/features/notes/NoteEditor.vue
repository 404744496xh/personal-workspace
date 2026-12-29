<script setup lang="ts">
import type Vditor from 'vditor'
import 'vditor/dist/index.css'
import { computed, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, watch } from 'vue'
import type { Note, NotePayload, NoteTemplate } from './types'
import type { Project } from '../projects/types'
import type { Todo } from '../todos/types'
import { copyText, messageOf } from '../../shared/utils'
import { uploadAttachment } from '../../shared/api'
import { aiEditNote } from './api'
import { applyMermaidTheme } from './mermaidTheme'
import { ExcalidrawEmbedRenderer, buildExcalidrawFence } from './excalidrawEmbeds'
import DiagramPickerDialog from '../diagrams/DiagramPickerDialog.vue'
import type { DiagramPurpose } from '../diagrams/types'
import { loadVditor, VDITOR_CDN, VDITOR_CONTENT_THEME, type VditorCtor } from '../../shared/vditor'
import { isContextMenuOpen, useContextMenu } from '../../shared/contextMenu'
import Button from '../../shared/components/ui/Button.vue'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import ContextMenu from '../../shared/components/ContextMenu.vue'
import NotePropsDialog from './NotePropsDialog.vue'
import Modal from '../../shared/components/ui/Modal.vue'

const props = defineProps<{
  note: Note | null
  projects: Project[]
  todos: Todo[]
  templates: NoteTemplate[]
  saving: boolean
  summaryBusy?: boolean
  persist: (payload: NotePayload) => Promise<boolean>
  defaultProject?: string
  defaultModule?: string
  defaultTodo?: string
  diagramVersion?: number
  closeOnSave?: boolean
  diagramPurpose?: DiagramPurpose
  localMode?: boolean
  active?: boolean
}>()

const emit = defineEmits<{
  close: []
  manageTemplates: []
  summary: [payload: { title: string; content: string }]
  openDiagram: [name: string]
}>()

const studyNote = computed(() => props.localMode || props.note?.purpose === 'study')
const title = ref(props.note?.title ?? '')
const content = ref(props.note?.content ?? '')
const project = ref(props.note?.project ?? props.defaultProject ?? '')
const projectModulesOf = (projectName: string) =>
  props.projects.find((item) => item.name === projectName)?.modules ?? []
const initialModule = props.note
  ? props.note.module ?? ''
  : props.defaultProject
    ? props.defaultModule ?? ''
    : ''
const module = ref(
  initialModule && projectModulesOf(project.value).includes(initialModule) ? initialModule : ''
)
const selectedTodos = ref<Set<string>>(
  new Set(props.note?.todos ?? (props.defaultTodo ? [props.defaultTodo] : []))
)

const editorEl = ref<HTMLDivElement>()
const hostEl = ref<HTMLDivElement>()
const vditor = shallowRef<Vditor>()
const findOpen = ref(false)
const findText = ref('')
const replaceText = ref('')
const findIndex = ref(0)
const findTotal = ref(0)
const findInput = ref<HTMLInputElement | null>(null)
const propsOpen = ref(false)
const aiEditOpen = ref(false)
const aiInstruction = ref('')
const aiEditing = ref(false)
const aiPreview = ref<string | null>(null)
const aiError = ref('')
const confirmDiscard = ref(false)
const localError = ref('')
const uploading = ref(0)
const ready = ref(false)
const pickerOpen = ref(false)
const { menu: editorMenu, open: openEditorMenu } = useContextMenu()
const { menu: blockMenu, open: openBlockMenu } = useContextMenu()
const embedRenderer = new ExcalidrawEmbedRenderer({
  onOpenDiagram: (name) => emit('openDiagram', name),
  purpose: props.diagramPurpose ?? 'work'
})
let savedEditorRange: Range | null = null

function openAiEdit(): void {
  aiInstruction.value = ''
  aiPreview.value = null
  aiError.value = ''
  aiEditOpen.value = true
}

async function runAiEdit(): Promise<void> {
  const instruction = aiInstruction.value.trim()
  if (!instruction || aiEditing.value) return
  const current = ready.value ? (vditor.value?.getValue() ?? content.value) : content.value
  if (!current.trim()) return
  aiEditing.value = true
  aiError.value = ''
  try {
    const result = await aiEditNote({
      title: title.value.trim() || undefined,
      content: current,
      instruction,
      note: props.note?.name
    })
    aiPreview.value = result.content
  } catch (error) {
    aiError.value = messageOf(error)
  } finally {
    aiEditing.value = false
  }
}

function applyAiEdit(): void {
  const next = aiPreview.value
  if (!next) return
  content.value = next
  if (ready.value) vditor.value?.setValue(next)
  aiEditOpen.value = false
  aiPreview.value = null
  aiInstruction.value = ''
}

// 块左侧的「+ / 拖拽柄」：悬停显示，+ 插块，拖拽或菜单调整顺序
const GUTTER_WIDTH = 48
const gutterBlock = shallowRef<HTMLElement | null>(null)
const gutterPos = ref({ left: 0, top: 0 })
const dropLine = ref<{ top: number; left: number; width: number } | null>(null)
let draggingBlock: HTMLElement | null = null
let dropTarget: { block: HTMLElement; after: boolean } | null = null
let gutterTimer: number | undefined
let dragStart: { x: number; y: number } | null = null
let dragActive = false
let suppressHandleClick = false

// 大纲折叠偏好跨次打开保留；默认收起成右侧细轨，鼠标悬停/点击展开
const OUTLINE_KEY = 'personal-workspace:outline-hidden-v2'
const outlineHidden = ref(localStorage.getItem(OUTLINE_KEY) !== '0')
const outlineAvailable = ref(false)
const panelOpen = ref(false)
const outlineFlyout = ref(false)
const headings = ref<{ level: number; text: string; id: string }[]>([])
let outlineTimer: number | undefined
let flyoutTimer: number | undefined
let inlineHtmlTimer: number | undefined

function snapshotOf(payload: NotePayload): string {
  return JSON.stringify({
    title: payload.title,
    content: payload.content,
    project: payload.project ?? '',
    module: payload.module ?? '',
    todos: [...(payload.todos ?? [])].sort()
  })
}

function snapshot(): string {
  return JSON.stringify({
    title: title.value.trim(),
    content: content.value,
    project: project.value,
    module: project.value ? module.value.trim() : '',
    todos: [...selectedTodos.value].sort()
  })
}

const baseline = ref(snapshot())
const dirty = computed(() => snapshot() !== baseline.value)
const autoStatus = ref('')
let autoTimer: ReturnType<typeof setTimeout> | undefined
let editSeq = 0

const projectTitle = computed(
  () => props.projects.find((item) => item.name === project.value)?.title ?? ''
)
const propsSummary = computed(() => {
  const parts: string[] = []
  if (project.value) parts.push(projectTitle.value || '原项目已删除')
  if (module.value) parts.push(module.value)
  if (selectedTodos.value.size) parts.push(`待办 ${selectedTodos.value.size}`)
  return parts
})

function isDark(): boolean {
  return document.getElementById('workspace-app')?.getAttribute('data-ws-theme') === 'dark'
}

interface MermaidApi {
  initialize(options: Record<string, unknown>): void
  render(id: string, text: string): Promise<{ svg: string }>
}

// 深浅色切换后 mermaid 配色要重算；配置与配色由 applyMermaidTheme 的包装注入
async function rerenderDiagrams(): Promise<void> {
  const root = editorEl.value
  const mermaid = (window as unknown as { mermaid?: MermaidApi }).mermaid
  if (!root || !mermaid) return
  mermaid.initialize({})
  const codes = root.querySelectorAll<HTMLElement>('pre.vditor-ir__marker--pre > code.language-mermaid')
  for (const code of codes) {
    const preview = code
      .closest('[data-type="code-block"]')
      ?.querySelector<HTMLElement>('pre.vditor-ir__preview > .language-mermaid')
    if (!preview || preview.getAttribute('data-processed') !== 'true') continue
    const source = code.textContent?.trim()
    if (!source) continue
    try {
      const { svg } = await mermaid.render(`mermaid${Math.random().toString(36).slice(2)}`, source)
      preview.innerHTML = svg
    } catch {
      // 保留 Vditor 原有的错误提示
    }
  }
}

// Vditor 渲染大纲时会重写标题 id，因此必须在渲染之后读取标题列表
function collectHeadings(): void {
  const instance = vditor.value
  if (!instance) return
  instance.vditor.outline.render(instance.vditor)
  const items = instance.vditor.outline.element.querySelectorAll<HTMLElement>('[data-target-id]')
  const list: { level: number; text: string; id: string }[] = []
  items.forEach((item) => {
    const id = item.getAttribute('data-target-id') || ''
    const heading = document.getElementById(id)
    if (!heading) return
    list.push({
      level: Math.min(4, Math.max(1, Number(heading.tagName.charAt(1)) || 1)),
      text: (item.textContent || '').trim(),
      id
    })
  })
  headings.value = list
  outlineAvailable.value = list.length > 0
}

function applyOutline(): void {
  const instance = vditor.value
  if (!instance) return
  instance.vditor.outline.toggle(
    instance.vditor,
    !outlineHidden.value && outlineAvailable.value,
    false
  )
  // 窄屏下 Vditor 会拒绝展开面板，此时一律用折叠轨道
  panelOpen.value = instance.vditor.outline.element.style.display !== 'none'
}

function syncOutline(): void {
  collectHeadings()
  applyOutline()
}

function scrollToHeading(id: string): void {
  const heading = document.getElementById(id)
  // Vditor 只设置 .vditor-ir 的 scrollTop，而真正的滚动容器是内部的 .vditor-reset
  const scroller = editorEl.value?.querySelector<HTMLElement>('.vditor-ir .vditor-reset')
  if (!heading || !scroller) return
  const delta = heading.getBoundingClientRect().top - scroller.getBoundingClientRect().top
  scroller.scrollTo({ top: scroller.scrollTop + delta, behavior: 'smooth' })
}

function onOutlineClick(event: MouseEvent): void {
  const item = (event.target as HTMLElement).closest?.('[data-target-id]')
  const id = item?.getAttribute('data-target-id')
  if (!id) return
  event.preventDefault()
  event.stopPropagation()
  scrollToHeading(id)
}

function setOutlineHidden(hidden: boolean): void {
  outlineHidden.value = hidden
  if (hidden) hideFlyout()
}

function showFlyout(): void {
  window.clearTimeout(flyoutTimer)
  outlineFlyout.value = true
}

function hideFlyout(): void {
  window.clearTimeout(flyoutTimer)
  flyoutTimer = window.setTimeout(() => {
    outlineFlyout.value = false
  }, 160)
}

function jump(index: number): void {
  const heading = headings.value[index]
  if (heading) scrollToHeading(heading.id)
}

// lute 在 IR 模式下只给 html-block 生成预览，行内的空元素（<img> 等）会被压成
// 0 尺寸的 marker，编辑器里什么都不显示。这里补一个 data-render 预览节点：
// lute 回读 Markdown 时会整棵跳过带 data-render 的元素，因此不影响源码。
const INLINE_TAGS: Record<string, string[]> = {
  img: ['src', 'alt', 'title', 'width', 'height', 'loading'],
  hr: [],
  br: [],
  wbr: []
}

function isSafeUrl(value: string): boolean {
  const url = value.trim().toLowerCase()
  if (url.startsWith('data:')) return url.startsWith('data:image/')
  return !/^(javascript|vbscript|file):/.test(url)
}

function renderInlineHtml(): void {
  const root = editorEl.value?.querySelector<HTMLElement>('.vditor-ir')
  if (!root) return
  const selection = window.getSelection()
  root.querySelectorAll<HTMLElement>('[data-type="html-inline"]').forEach((node) => {
    if (node.querySelector('.vditor-ir__preview')) return
    // 正在编辑的节点不插入，避免抢走光标
    if (selection?.anchorNode && node.contains(selection.anchorNode)) return
    const source = node.querySelector('code')?.textContent?.trim() ?? ''
    const matched = /^<([a-zA-Z][\w-]*)\b([^>]*)\/?>$/.exec(source)
    if (!matched) return
    const tag = matched[1].toLowerCase()
    const allowed = INLINE_TAGS[tag]
    if (!allowed) return
    const element = document.createElement(tag)
    const attrs = /([a-zA-Z-]+)\s*=\s*(?:"([^"]*)"|'([^']*)')/g
    let attr: RegExpExecArray | null
    while ((attr = attrs.exec(matched[2]))) {
      const name = attr[1].toLowerCase()
      const value = attr[3] ?? attr[2] ?? ''
      if (!allowed.includes(name)) continue
      if (name === 'src' && !isSafeUrl(value)) return
      element.setAttribute(name, value)
    }
    const preview = document.createElement('span')
    preview.className = 'vditor-ir__preview'
    preview.setAttribute('data-render', '1')
    preview.setAttribute('contenteditable', 'false')
    preview.appendChild(element)
    node.appendChild(preview)
  })
}

function scheduleInlineHtml(): void {
  window.clearTimeout(inlineHtmlTimer)
  inlineHtmlTimer = window.setTimeout(renderInlineHtml, 0)
}

function scheduleOutline(): void {
  window.clearTimeout(outlineTimer)
  outlineTimer = window.setTimeout(syncOutline, 350)
}

function applyTheme(): void {
  const dark = isDark()
  vditor.value?.setTheme(
    dark ? 'dark' : 'classic',
    dark ? 'dark' : 'light',
    dark ? 'github-dark' : 'github',
    VDITOR_CONTENT_THEME
  )
  void rerenderDiagrams()
}

function focusEditor(): void {
  vditor.value?.focus()
}

function useTemplate(template: string): void {
  content.value = template
  autoStatus.value = ''
  vditor.value?.setValue(template)
  vditor.value?.focus()
  scheduleInlineHtml()
  scheduleOutline()
}

interface FindNode {
  node: Text
  start: number
  end: number
}

interface FindMatch {
  start: number
  end: number
}

interface HighlightRegistryLike {
  set(name: string, value: unknown): void
  delete(name: string): void
}

interface HighlightCtor {
  new (...ranges: Range[]): unknown
}

const FIND_ALL = 'ws-note-find-all'
const FIND_CURRENT = 'ws-note-find-current'
let findNodes: FindNode[] = []
let findMatches: FindMatch[] = []
let findTimer: number | undefined

const findCountLabel = computed(() => {
  if (!findText.value) return ''
  if (!findTotal.value) return '无匹配'
  return `${findIndex.value + 1}/${findTotal.value}`
})

function highlightRegistry(): HighlightRegistryLike | null {
  return (window.CSS as unknown as { highlights?: HighlightRegistryLike })?.highlights ?? null
}

function highlightCtor(): HighlightCtor | null {
  return (window as unknown as { Highlight?: HighlightCtor }).Highlight ?? null
}

function clearFindHighlights(): void {
  const registry = highlightRegistry()
  registry?.delete(FIND_ALL)
  registry?.delete(FIND_CURRENT)
}

function findRange(match: FindMatch): Range | null {
  const start = pointAt(match.start)
  const end = pointAt(match.end)
  if (!start || !end) return null
  const range = document.createRange()
  range.setStart(start.node, start.offset)
  range.setEnd(end.node, end.offset)
  return range
}

function pointAt(offset: number): { node: Text; offset: number } | null {
  for (const item of findNodes) {
    if (offset < item.end || offset === item.end) {
      return { node: item.node, offset: Math.min(Math.max(offset - item.start, 0), item.end - item.start) }
    }
  }
  return null
}

function scrollMatchIntoView(range: Range): void {
  const scroller = editorReset()
  if (!scroller) return
  const rect = range.getBoundingClientRect()
  if (!rect.width && !rect.height) return
  const box = scroller.getBoundingClientRect()
  if (rect.top < box.top + 24 || rect.bottom > box.bottom - 24) {
    scroller.scrollTo({
      top: scroller.scrollTop + rect.top - box.top - box.height / 3,
      behavior: 'smooth'
    })
  }
}

function paintFind(scroll: boolean): void {
  clearFindHighlights()
  const current = findMatches[findIndex.value]
  if (!current) return
  const range = findRange(current)
  if (!range) return
  const registry = highlightRegistry()
  const Ctor = highlightCtor()
  if (registry && Ctor) {
    const ranges = findMatches
      .map((match) => findRange(match))
      .filter((item): item is Range => item !== null)
    if (ranges.length) registry.set(FIND_ALL, new Ctor(...ranges))
    registry.set(FIND_CURRENT, new Ctor(range))
  } else {
    const selection = window.getSelection()
    selection?.removeAllRanges()
    selection?.addRange(range)
  }
  if (scroll) scrollMatchIntoView(range)
}

function rebuildFind(keepIndex = true, scroll = false): void {
  findNodes = []
  findMatches = []
  const needle = findText.value
  const root = editorReset()
  if (!root || !needle) {
    findTotal.value = 0
    findIndex.value = 0
    clearFindHighlights()
    return
  }
  const walker = document.createTreeWalker(root, NodeFilter.SHOW_TEXT, {
    acceptNode(node) {
      const parent = node.parentElement
      if (!parent || !node.nodeValue) return NodeFilter.FILTER_REJECT
      // 预览节点是同一段内容的二次渲染，参与查找会导致重复命中
      if (parent.closest('.vditor-ir__preview')) return NodeFilter.FILTER_REJECT
      return NodeFilter.FILTER_ACCEPT
    }
  })
  let text = ''
  let offset = 0
  let node = walker.nextNode()
  while (node) {
    const value = node.nodeValue ?? ''
    if (value) {
      findNodes.push({ node: node as Text, start: offset, end: offset + value.length })
      text += value
      offset += value.length
    }
    node = walker.nextNode()
  }
  const haystack = text.toLowerCase()
  const lower = needle.toLowerCase()
  let from = 0
  while (from <= haystack.length) {
    const at = haystack.indexOf(lower, from)
    if (at < 0) break
    findMatches.push({ start: at, end: at + lower.length })
    from = at + Math.max(1, lower.length)
  }
  findTotal.value = findMatches.length
  if (!keepIndex || findIndex.value >= findMatches.length) findIndex.value = 0
  paintFind(scroll)
}

function scheduleFindRefresh(keepIndex = true): void {
  window.clearTimeout(findTimer)
  findTimer = window.setTimeout(() => rebuildFind(keepIndex), 80)
}

function openFind(): void {
  if (!ready.value) return
  const selected = vditor.value?.getSelection()?.trim() ?? ''
  if (selected && !selected.includes('\n')) findText.value = selected
  findOpen.value = true
  void nextTick(() => {
    rebuildFind(false, true)
    findInput.value?.focus()
    findInput.value?.select()
  })
}

function closeFind(): void {
  findOpen.value = false
  window.clearTimeout(findTimer)
  clearFindHighlights()
  vditor.value?.focus()
}

function toggleFind(): void {
  if (findOpen.value) closeFind()
  else openFind()
}

function stepFind(delta: number): void {
  if (!findTotal.value) rebuildFind()
  if (!findTotal.value) return
  findIndex.value = (findIndex.value + delta + findTotal.value) % findTotal.value
  paintFind(true)
}

function findNext(): void {
  stepFind(1)
}

function findPrev(): void {
  stepFind(-1)
}

function replaceCurrent(): void {
  rebuildFind(true)
  const match = findMatches[findIndex.value]
  const range = match ? findRange(match) : null
  const editor = vditor.value
  if (!range || !editor) return
  editor.focus()
  const selection = window.getSelection()
  selection?.removeAllRanges()
  selection?.addRange(range)
  document.execCommand('insertText', false, replaceText.value)
  window.setTimeout(() => {
    rebuildFind(true, true)
    findInput.value?.focus()
  }, 60)
}

function escapeRegExp(value: string): string {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

function replaceAll(): void {
  const editor = vditor.value
  if (!editor || !findText.value) return
  const pattern = new RegExp(escapeRegExp(findText.value), 'gi')
  const source = editor.getValue()
  const total = source.match(pattern)?.length ?? 0
  if (!total) {
    rebuildFind()
    return
  }
  const next = source.replace(pattern, () => replaceText.value)
  content.value = next
  editor.setValue(next)
  scheduleInlineHtml()
  scheduleOutline()
  findIndex.value = 0
  window.setTimeout(() => rebuildFind(false, true), 60)
  editor.tip(`已全部替换 ${total} 处`)
}

function runToolbarAction(name: string): void {
  vditor.value?.focus()
  vditor.value?.vditor.toolbar?.elements?.[name]
    ?.querySelector<HTMLElement>('button')?.click()
}

function editorReset(): HTMLElement | null {
  return editorEl.value?.querySelector<HTMLElement>('.vditor-ir .vditor-reset') ?? null
}

function topBlockOf(node: Node | null): HTMLElement | null {
  const reset = editorReset()
  if (!reset || !node) return null
  let element: Element | null = node instanceof Element ? node : node.parentElement
  while (element && element.parentElement !== reset) element = element.parentElement
  return element instanceof HTMLElement && element.parentElement === reset ? element : null
}

function positionGutter(block: HTMLElement): void {
  const host = hostEl.value
  if (!host) return
  const hostRect = host.getBoundingClientRect()
  const rect = block.getBoundingClientRect()
  if (rect.bottom < hostRect.top + 2 || rect.top > hostRect.bottom - 2) {
    gutterBlock.value = null
    return
  }
  // 标题左侧还有 Vditor 自绘的 H1/H2 标记（负 margin），手柄要让开它
  const headingMarker = /^H[1-6]$/.test(block.tagName) ? 32 : 0
  const left = rect.left - hostRect.left - GUTTER_WIDTH - 6 - headingMarker
  if (left < 4) {
    gutterBlock.value = null
    return
  }
  gutterPos.value = {
    left,
    top: Math.max(2, rect.top - hostRect.top + 2)
  }
}

function cancelGutterHide(): void {
  window.clearTimeout(gutterTimer)
}

function scheduleGutterHide(): void {
  cancelGutterHide()
  gutterTimer = window.setTimeout(() => {
    if (!draggingBlock) gutterBlock.value = null
  }, 220)
}

function hideGutterNow(): void {
  cancelGutterHide()
  gutterBlock.value = null
}

function onEditorMouseMove(event: MouseEvent): void {
  if (draggingBlock) return
  const target = event.target as HTMLElement | null
  if (target?.closest?.('.ws-block-gutter')) {
    cancelGutterHide()
    return
  }
  const block = topBlockOf(target)
  if (!block) {
    scheduleGutterHide()
    return
  }
  cancelGutterHide()
  gutterBlock.value = block
  positionGutter(block)
}

function setBlockCaret(block: HTMLElement, edge: 'start' | 'end'): void {
  vditor.value?.focus()
  const range = document.createRange()
  range.selectNodeContents(block)
  range.collapse(edge === 'start')
  const selection = window.getSelection()
  selection?.removeAllRanges()
  selection?.addRange(range)
}

function caretRangeAt(event: MouseEvent): Range | null {
  const doc = document as Document & {
    caretRangeFromPoint?: (x: number, y: number) => Range | null
    caretPositionFromPoint?: (x: number, y: number) => { offsetNode: Node; offset: number } | null
  }
  if (doc.caretRangeFromPoint) return doc.caretRangeFromPoint(event.clientX, event.clientY)
  const position = doc.caretPositionFromPoint?.(event.clientX, event.clientY)
  if (!position) return null
  const range = document.createRange()
  range.setStart(position.offsetNode, position.offset)
  range.collapse(true)
  return range
}

// 直接移动/删除块后，借 Vditor 自己的 preventInput 通道同步 markdown、撤销栈与自动保存
function syncDomChange(): void {
  const internal = vditor.value?.vditor
  if (!internal?.ir) return
  internal.ir.preventInput = true
  internal.ir.element.dispatchEvent(new InputEvent('input', {
    bubbles: true,
    inputType: 'insertReorderedContent'
  }))
}

type InsertKind = 'paragraph' | 'heading' | 'list' | 'check' | 'quote' | 'code' | 'table' | 'line'

function insertBlock(block: HTMLElement, kind: InsertKind): void {
  hideGutterNow()
  setBlockCaret(block, 'end')
  runToolbarAction('insert-after')
  if (kind === 'paragraph') return
  if (kind === 'heading') {
    vditor.value?.vditor.toolbar?.elements?.headings
      ?.querySelector<HTMLElement>('[data-tag="h2"]')?.click()
    return
  }
  runToolbarAction(kind)
}

function insertAtBlock(block: HTMLElement, before: boolean): void {
  hideGutterNow()
  setBlockCaret(block, before ? 'start' : 'end')
  runToolbarAction(before ? 'insert-before' : 'insert-after')
}

function captureEditorRange(): void {
  const root = editorReset()
  if (!root) {
    savedEditorRange = null
    return
  }
  const selection = window.getSelection()
  let range: Range | null = null
  if (selection && selection.rangeCount > 0) {
    const candidate = selection.getRangeAt(0)
    if (root.contains(candidate.commonAncestorContainer)) range = candidate.cloneRange()
  }
  if (!range) {
    const remembered = vditor.value?.vditor.ir?.range
    if (remembered && root.contains(remembered.commonAncestorContainer)) {
      range = remembered.cloneRange()
    }
  }
  savedEditorRange = range
}

function restoreEditorRange(): void {
  const root = editorReset()
  if (!root) return
  vditor.value?.focus()
  if (!savedEditorRange) return
  if (root.contains(savedEditorRange.commonAncestorContainer)) {
    const selection = window.getSelection()
    selection?.removeAllRanges()
    selection?.addRange(savedEditorRange)
  }
  savedEditorRange = null
}

function openDiagramPickerAtCaret(): void {
  captureEditorRange()
  pickerOpen.value = true
}

function insertDiagramAfter(block: HTMLElement): void {
  hideGutterNow()
  setBlockCaret(block, 'end')
  runToolbarAction('insert-after')
  captureEditorRange()
  pickerOpen.value = true
}

function insertExcalidrawSource(source: string): void {
  pickerOpen.value = false
  if (!vditor.value) return
  restoreEditorRange()
  vditor.value.insertMD(buildExcalidrawFence(source))
  scheduleOutline()
  scheduleInlineHtml()
  window.setTimeout(() => {
    if (editorEl.value) embedRenderer.rerenderAll(editorEl.value)
  }, 0)
}

function pickDiagram(diagram: { name: string }): void {
  insertExcalidrawSource(diagram.name)
}

function moveBlock(block: HTMLElement, direction: -1 | 1): void {
  const sibling = direction < 0 ? block.previousElementSibling : block.nextElementSibling
  if (!(sibling instanceof HTMLElement)) return
  if (direction < 0) sibling.before(block)
  else sibling.after(block)
  syncDomChange()
  hideGutterNow()
}

function deleteBlock(block: HTMLElement): void {
  const reset = editorReset()
  if (!reset) return
  const following = block.nextElementSibling instanceof HTMLElement ? block.nextElementSibling : null
  const preceding = block.previousElementSibling instanceof HTMLElement ? block.previousElementSibling : null
  block.remove()
  if (!reset.children.length) reset.insertAdjacentHTML('beforeend', '<p data-block="0"><br></p>')
  syncDomChange()
  if (following) setBlockCaret(following, 'start')
  else if (preceding) setBlockCaret(preceding, 'end')
  hideGutterNow()
}

async function copyBlock(block: HTMLElement): Promise<void> {
  const markdown = vditor.value?.vditor.lute.VditorIRDOM2Md(block.outerHTML).trim()
  if (markdown && await copyText(markdown)) vditor.value?.tip('已复制块 Markdown')
  hideGutterNow()
}

function anchorAt(event: MouseEvent): MouseEvent {
  const rect = (event.currentTarget as HTMLElement | null)?.getBoundingClientRect()
  if (!rect) return event
  return new MouseEvent('click', {
    clientX: rect.right + 6,
    clientY: rect.bottom + 4,
    bubbles: true,
    cancelable: true
  })
}

function onPlusClick(event: MouseEvent): void {
  const block = gutterBlock.value
  if (!block) return
  hideGutterNow()
  openBlockMenu(anchorAt(event), [
    { label: '段落', icon: 'text', onSelect: () => insertBlock(block, 'paragraph') },
    { label: '二级标题', icon: 'title', onSelect: () => insertBlock(block, 'heading') },
    { label: '无序列表', icon: 'list', onSelect: () => insertBlock(block, 'list') },
    { label: '任务列表', icon: 'check', onSelect: () => insertBlock(block, 'check') },
    { label: '引用', icon: 'quote', onSelect: () => insertBlock(block, 'quote') },
    { label: '代码块', icon: 'code', onSelect: () => insertBlock(block, 'code') },
    { label: '表格', icon: 'table', onSelect: () => insertBlock(block, 'table') },
    { label: 'Excalidraw 图', icon: 'diagram', onSelect: () => insertDiagramAfter(block) },
    { label: '分隔线', icon: 'dismiss', onSelect: () => insertBlock(block, 'line') }
  ])
}

function onHandleClick(event: MouseEvent): void {
  const block = gutterBlock.value
  if (!block || draggingBlock || suppressHandleClick) {
    suppressHandleClick = false
    return
  }
  hideGutterNow()
  openBlockMenu(anchorAt(event), [
    { label: '上方插入段落', icon: 'top', onSelect: () => insertAtBlock(block, true) },
    { label: '下方插入段落', icon: 'plus', onSelect: () => insertAtBlock(block, false) },
    { divider: true, label: '' },
    { label: '复制块', icon: 'copy', onSelect: () => void copyBlock(block) },
    {
      label: '上移',
      icon: 'top',
      disabled: !block.previousElementSibling,
      onSelect: () => moveBlock(block, -1)
    },
    {
      label: '下移',
      icon: 'move',
      disabled: !block.nextElementSibling,
      onSelect: () => moveBlock(block, 1)
    },
    { divider: true, label: '' },
    { label: '删除块', icon: 'trash', danger: true, onSelect: () => deleteBlock(block) }
  ])
}

function updateDropTarget(target: HTMLElement, clientY: number): void {
  const host = hostEl.value
  if (!host) return
  const rect = target.getBoundingClientRect()
  const after = clientY > rect.top + rect.height / 2
  dropTarget = { block: target, after }
  const hostRect = host.getBoundingClientRect()
  dropLine.value = {
    top: (after ? rect.bottom : rect.top) - hostRect.top,
    left: rect.left - hostRect.left,
    width: rect.width
  }
}

function onHandleMouseDown(event: MouseEvent): void {
  if (event.button !== 0) return
  const block = gutterBlock.value
  if (!block) return
  event.preventDefault()
  dragStart = { x: event.clientX, y: event.clientY }
  dragActive = false
  draggingBlock = block
  window.addEventListener('mousemove', onDragMouseMove)
  window.addEventListener('mouseup', onDragMouseUp)
}

function onDragMouseMove(event: MouseEvent): void {
  if (!draggingBlock || !dragStart) return
  if (!dragActive) {
    if (Math.hypot(event.clientX - dragStart.x, event.clientY - dragStart.y) < 4) return
    dragActive = true
    draggingBlock.classList.add('ws-block-dragging')
    hideGutterNow()
  }
  const target = topBlockOf(document.elementFromPoint(event.clientX, event.clientY))
  if (!target) {
    dropLine.value = null
    dropTarget = null
    return
  }
  updateDropTarget(target, event.clientY)
}

function onDragMouseUp(): void {
  window.removeEventListener('mousemove', onDragMouseMove)
  window.removeEventListener('mouseup', onDragMouseUp)
  const source = draggingBlock
  const target = dropTarget
  const moved = dragActive
  dragStart = null
  dragActive = false
  if (moved && source && target && target.block !== source) {
    const noop = (target.after && target.block.nextElementSibling === source)
      || (!target.after && target.block.previousElementSibling === source)
    if (!noop) {
      if (target.after) target.block.after(source)
      else target.block.before(source)
      syncDomChange()
    }
  }
  cleanupDrag()
  if (moved) {
    suppressHandleClick = true
    window.setTimeout(() => { suppressHandleClick = false }, 0)
    hideGutterNow()
  }
}

function cleanupDrag(): void {
  draggingBlock?.classList.remove('ws-block-dragging')
  draggingBlock = null
  dropTarget = null
  dropLine.value = null
}

function onEditorScroll(): void {
  if (gutterBlock.value) positionGutter(gutterBlock.value)
}

function onEditorContextMenu(event: MouseEvent): void {
  const reset = editorReset()
  if (!reset || !(event.target instanceof Node) || !reset.contains(event.target)) return
  // 没有选区时把光标落到右键位置，保证菜单里的格式与插入动作有明确作用点
  const selection = window.getSelection()
  if (selection && (selection.rangeCount === 0 || selection.isCollapsed)) {
    const range = caretRangeAt(event)
    if (range && reset.contains(range.startContainer)) {
      selection.removeAllRanges()
      selection.addRange(range)
    }
  }
  captureEditorRange()
  hideGutterNow()
  openEditorMenu(event, [
    { label: '粗体', icon: 'bold', onSelect: () => runToolbarAction('bold') },
    { label: '斜体', icon: 'italic', onSelect: () => runToolbarAction('italic') },
    { label: '删除线', icon: 'strike', onSelect: () => runToolbarAction('strike') },
    { label: '行内代码', icon: 'code', onSelect: () => runToolbarAction('inline-code') },
    { label: '链接', icon: 'link', onSelect: () => runToolbarAction('link') },
    { divider: true, label: '' },
    { label: '引用', icon: 'quote', onSelect: () => runToolbarAction('quote') },
    { label: '无序列表', icon: 'list', onSelect: () => runToolbarAction('list') },
    { label: '有序列表', icon: 'ordered-list', onSelect: () => runToolbarAction('ordered-list') },
    { label: '任务列表', icon: 'check', onSelect: () => runToolbarAction('check') },
    { label: '代码块', icon: 'code', onSelect: () => runToolbarAction('code') },
    { label: '表格', icon: 'table', onSelect: () => runToolbarAction('table') },
    { label: 'Excalidraw 图', icon: 'diagram', onSelect: () => openDiagramPickerAtCaret() },
    { divider: true, label: '' },
    { label: '上方插入段落', icon: 'top', onSelect: () => runToolbarAction('insert-before') },
    { label: '下方插入段落', icon: 'plus', onSelect: () => runToolbarAction('insert-after') },
    { divider: true, label: '' },
    { label: '撤销', icon: 'restore', onSelect: () => runToolbarAction('undo') },
    { label: '重做', icon: 'redo', onSelect: () => runToolbarAction('redo') }
  ])
}

async function handleUpload(files: File[]): Promise<string | null> {
  for (const file of files) {
    uploading.value += 1
    try {
      // 站点附件对 SVG 的 MIME 支持不一致，且内联 SVG 有脚本风险，统一栅格化成 PNG
      let upload = file
      if (file.type === 'image/svg+xml' || /\.svg$/i.test(file.name)) {
        const png = await rasterizeSvg(await file.text(), file.name || 'pasted.svg')
        if (!png) return 'SVG 图片解析失败，请导出为 PNG 后重试'
        upload = png
      }
      const uploaded = await uploadAttachment(upload)
      const label = upload.name.replace(/[[\]]/g, '')
      // 图片用 Markdown 图片语法，其他附件用链接；两者都会落到附件表，后续可做 RAG
      const syntax = uploaded.contentType.startsWith('image/')
        ? `![${label}](${uploaded.url})\n`
        : `[${label}](${uploaded.url})\n`
      vditor.value?.insertValue(syntax)
    } catch (err) {
      return messageOf(err)
    } finally {
      uploading.value -= 1
    }
  }
  return null
}

async function rasterizeSvg(markup: string, name: string): Promise<File | null> {
  const openTag = /<svg\b[^>]*>/i.exec(markup)?.[0]
  if (!openTag) return null
  const viewBox = /viewBox="([\d.]+)\s+([\d.]+)\s+([\d.]+)\s+([\d.]+)"/i.exec(openTag)
  const width = Number(viewBox?.[3]) || 800
  const height = Number(viewBox?.[4]) || 600
  let attrs = ''
  if (!/\swidth\s*=/.test(openTag)) attrs += ` width="${width}"`
  if (!/\sheight\s*=/.test(openTag)) attrs += ` height="${height}"`
  const sized = attrs ? markup.replace(openTag, openTag.replace('<svg', `<svg${attrs}`)) : markup
  const blob = new Blob([sized], { type: 'image/svg+xml' })
  const objectUrl = URL.createObjectURL(blob)
  try {
    const image = await new Promise<HTMLImageElement>((resolve, reject) => {
      const element = new Image()
      element.onload = () => resolve(element)
      element.onerror = () => reject(new Error('svg load failed'))
      element.src = objectUrl
    })
    const sourceWidth = image.naturalWidth || width
    const sourceHeight = image.naturalHeight || height
    const scale = Math.min(2, Math.max(1, 1400 / Math.max(sourceWidth, sourceHeight)))
    const canvas = document.createElement('canvas')
    canvas.width = Math.round(sourceWidth * scale)
    canvas.height = Math.round(sourceHeight * scale)
    canvas.getContext('2d')?.drawImage(image, 0, 0, canvas.width, canvas.height)
    const png = await new Promise<Blob | null>((resolve) => canvas.toBlob(resolve, 'image/png'))
    if (!png) return null
    return new File([png], name.replace(/\.svg$/i, '') + '.png', { type: 'image/png' })
  } catch {
    return null
  } finally {
    URL.revokeObjectURL(objectUrl)
  }
}

async function dataUriFile(src: string, index: number): Promise<File | null> {
  try {
    const blob = await (await fetch(src)).blob()
    const ext = blob.type === 'image/svg+xml'
      ? 'svg' : (blob.type.split('/')[1] || 'png')
    return new File([blob], `pasted-${index + 1}.${ext}`, { type: blob.type })
  } catch {
    return null
  }
}

// 富文本来源的 SVG 可能以 data URI 或内联标记出现，Vditor 的 HTML 分支会把它丢成 ![]()
function dataImageUris(html: string): string[] {
  if (!html) return []
  const doc = new DOMParser().parseFromString(html, 'text/html')
  return [...doc.querySelectorAll('img[src]')]
    .map((img) => img.getAttribute('src') ?? '')
    .filter((src) => src.startsWith('data:image/'))
}

function inlineSvgMarkup(html: string): string | null {
  if (!html) return null
  const svg = new DOMParser().parseFromString(html, 'text/html').querySelector('svg')
  return svg ? svg.outerHTML : null
}

// Vditor 粘贴时只要剪贴板带 HTML 就优先走 HTML 分支、忽略图片文件，
// 富文本来源（网页复制图片、部分截图工具）会因此插入 ![]() 或失效的外链。
// 判定必须同步完成，否则 Vditor 的内联监听会先一步把 HTML 插进编辑器。
async function onEditorPaste(event: ClipboardEvent): Promise<void> {
  if (props.localMode) return
  const data = event.clipboardData
  if (!data) return
  const files = [...data.files].filter(
    (file) => file.type.startsWith('image/') || /\.svg$/i.test(file.name))
  let uris: string[] = []
  let markup: string | null = null
  if (!files.length) {
    uris = dataImageUris(data.getData('text/html'))
    if (!uris.length) {
      markup = inlineSvgMarkup(data.getData('text/html'))
      const plain = data.getData('text/plain').trim()
      if (!markup && /^<svg[\s>]/i.test(plain)) markup = plain
    }
    if (!uris.length && !markup) return
  }
  event.preventDefault()
  event.stopPropagation()
  let targets = files
  if (!targets.length) {
    if (markup) {
      targets = [new File([markup], 'pasted.svg', { type: 'image/svg+xml' })]
    } else {
      const loaded = await Promise.all(uris.map((src, index) => dataUriFile(src, index)))
      targets = loaded.filter((file): file is File => file !== null)
    }
  }
  if (!targets.length) {
    vditor.value?.tip('剪贴板图片解析失败')
    return
  }
  const error = await handleUpload(targets)
  if (error) vditor.value?.tip(error)
}

interface EditorPayload extends NotePayload {
  title: string
}

function buildPayload(): EditorPayload | null {
  // Vditor 的 input 回调有约 400ms 防抖，落盘前先同步取值
  if (ready.value) content.value = vditor.value?.getValue() ?? content.value
  const titleValue = title.value.trim()
  if (!titleValue) return null
  return {
    title: titleValue,
    content: content.value,
    tags: studyNote.value ? [] : props.note?.tags ?? [],
    project: studyNote.value ? null : project.value || null,
    module: studyNote.value ? null : project.value ? module.value.trim() || null : null,
    todos: studyNote.value ? [] : [...selectedTodos.value],
    purpose: props.note?.purpose ?? 'work'
  }
}

function markAutoSaved(): void {
  autoStatus.value = `已自动保存 ${new Date().toLocaleTimeString('zh-CN', {
    hour: '2-digit',
    minute: '2-digit'
  })}`
}

function scheduleAutoSave(): void {
  if (!ready.value) return
  editSeq += 1
  autoStatus.value = ''
  window.clearTimeout(autoTimer)
  autoTimer = window.setTimeout(() => {
    void autoSave(editSeq)
  }, 900)
}

async function autoSave(seq: number): Promise<void> {
  window.clearTimeout(autoTimer)
  if (!ready.value || props.saving || !dirty.value) return
  const payload = buildPayload()
  if (!payload) return
  const savedSnapshot = snapshotOf(payload)
  if (await props.persist(payload)) {
    baseline.value = savedSnapshot
    markAutoSaved()
    // 保存期间又有新输入时，再排一次；失败则等用户下次输入，避免无休止重试
    if (editSeq !== seq && dirty.value) scheduleAutoSave()
  }
}

async function requestClose(): Promise<void> {
  if (props.saving) return
  window.clearTimeout(autoTimer)
  if (ready.value) content.value = vditor.value?.getValue() ?? content.value
  if (!dirty.value) {
    emit('close')
    return
  }
  const payload = buildPayload()
  if (!payload) {
    confirmDiscard.value = true
    return
  }
  if (await props.persist(payload)) emit('close')
}

async function flushPending(): Promise<boolean> {
  if (props.saving) return false
  window.clearTimeout(autoTimer)
  if (ready.value) content.value = vditor.value?.getValue() ?? content.value
  if (!dirty.value) return true
  const payload = buildPayload()
  if (!payload) {
    localError.value = '请输入文档标题'
    return false
  }
  localError.value = ''
  const savedSnapshot = snapshotOf(payload)
  if (await props.persist(payload)) {
    baseline.value = savedSnapshot
    return true
  }
  return false
}

defineExpose({ requestClose, flushPending, submit })

function discardAndClose(): void {
  confirmDiscard.value = false
  emit('close')
}

async function submit(): Promise<void> {
  if (props.saving || !ready.value) return
  if (!title.value.trim()) {
    localError.value = '请输入文档标题'
    return
  }
  localError.value = ''
  window.clearTimeout(autoTimer)
  const payload = buildPayload()
  if (!payload) return
  if (await props.persist(payload)) {
    if (props.closeOnSave !== false) emit('close')
  }
}

function applyProps(value: { project: string; module: string; todos: string[] }): void {
  project.value = value.project
  module.value = value.module
  selectedTodos.value = new Set(value.todos)
  propsOpen.value = false
}

function onWindowKeydown(event: KeyboardEvent): void {
  if (props.active === false) return
  if (isContextMenuOpen()) return
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'f') {
    event.preventDefault()
    if (findOpen.value) {
      findInput.value?.focus()
      findInput.value?.select()
    } else {
      openFind()
    }
    return
  }
  if (event.key === 'Escape' && findOpen.value) {
    event.preventDefault()
    closeFind()
    return
  }
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
    event.preventDefault()
    submit()
  }
}

let themeObserver: MutationObserver | undefined

onMounted(async () => {
  if (!editorEl.value) return
  applyMermaidTheme()
  const dark = isDark()
  let VditorCtor: VditorCtor
  try {
    VditorCtor = await loadVditor()
  } catch (error) {
    localError.value = messageOf(error)
    return
  }
  if (!editorEl.value) return
  vditor.value = new VditorCtor(editorEl.value, {
    cdn: VDITOR_CDN,
    mode: 'ir',
    value: content.value,
    height: '100%',
    placeholder: '开始记录…',
    lang: 'zh_CN',
    icon: 'ant',
    theme: dark ? 'dark' : 'classic',
    cache: { enable: false },
    toolbar: [
      'headings',
      'bold',
      'italic',
      'strike',
      'link',
      'upload',
      '|',
      'list',
      'ordered-list',
      'check',
      'quote',
      '|',
      'inline-code',
      'code',
      'line',
      'table',
      '|',
      'undo',
      'redo',
      // 仅由块手柄/右键调用，界面上通过 CSS 隐藏
      'insert-before',
      'insert-after'
    ],
    toolbarConfig: { hide: false, pin: false },
    outline: { enable: true, position: 'right' },
    customRenders: [{
      language: 'excalidraw',
      render: (element: HTMLElement) => {
        embedRenderer.renderElement(element)
      }
    }],
    preview: {
      maxWidth: 800,
      theme: {
        current: dark ? 'dark' : 'light',
        path: VDITOR_CONTENT_THEME
      },
      hljs: { style: dark ? 'github-dark' : 'github', lineNumber: false }
    },
    upload: {
      accept: 'image/*',
      // Vditor 的 handler 类型把 Promise<string|null> 拆成两个 Promise 联合，
      // 运行时两者等价：返回 null 表示成功、字符串表示错误文案。
      handler: handleUpload as unknown as (files: File[]) => string | Promise<string> | Promise<null> | null
    },
    input: (value) => {
      content.value = value
      scheduleInlineHtml()
      scheduleOutline()
    },
    after: () => {
      ready.value = true
      const instance = vditor.value
      if (instance) {
        syncOutline()
        scheduleInlineHtml()
        instance.vditor.outline.element.addEventListener('click', onOutlineClick, true)
      }
      vditor.value?.focus()
    }
  })

  window.addEventListener('keydown', onWindowKeydown, true)
  editorEl.value?.addEventListener('paste', onEditorPaste, true)
  editorEl.value?.addEventListener('contextmenu', onEditorContextMenu)
  editorEl.value?.addEventListener('scroll', onEditorScroll, true)
  const root = document.getElementById('workspace-app')
  if (root) {
    themeObserver = new MutationObserver(applyTheme)
    themeObserver.observe(root, { attributes: true, attributeFilter: ['data-ws-theme'] })
  }
})

watch(outlineHidden, (hidden) => {
  localStorage.setItem(OUTLINE_KEY, hidden ? '1' : '0')
  applyOutline()
})

watch(findText, () => {
  if (!findOpen.value) return
  findIndex.value = 0
  scheduleFindRefresh(false)
})
watch(content, () => {
  if (findOpen.value) scheduleFindRefresh(true)
})
watch([title, content, project, module, selectedTodos], scheduleAutoSave, { deep: true })
watch(ready, (value) => {
  if (value) scheduleAutoSave()
})
watch(() => props.diagramVersion, () => {
  if (editorEl.value) embedRenderer.rerenderAll(editorEl.value)
})

onBeforeUnmount(() => {
  window.clearTimeout(autoTimer)
  window.clearTimeout(outlineTimer)
  window.clearTimeout(flyoutTimer)
  window.clearTimeout(inlineHtmlTimer)
  window.clearTimeout(gutterTimer)
  window.clearTimeout(findTimer)
  clearFindHighlights()
  window.removeEventListener('keydown', onWindowKeydown, true)
  editorEl.value?.removeEventListener('paste', onEditorPaste, true)
  editorEl.value?.removeEventListener('contextmenu', onEditorContextMenu)
  editorEl.value?.removeEventListener('scroll', onEditorScroll, true)
  window.removeEventListener('mousemove', onDragMouseMove)
  window.removeEventListener('mouseup', onDragMouseUp)
  themeObserver?.disconnect()
  vditor.value?.destroy()
  vditor.value = undefined
})
</script>

<template>
  <div
    class="ws-note-editor flex min-h-[520px] flex-col overflow-hidden rounded-xl border border-black/[0.08] bg-white shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-white/[0.08] dark:bg-[#111111]"
  >
    <header
      class="ws-note-editor-bar flex flex-wrap items-center gap-2 border-b border-black/[0.06] px-3 py-2 dark:border-white/[0.08]"
    >
      <Button variant="ghost" size="sm" @click="requestClose">
        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path
            d="M10 3L5.5 8l4.5 5"
            stroke="currentColor"
            stroke-width="1.5"
            stroke-linecap="round"
            stroke-linejoin="round"
          />
        </svg>
        返回
      </Button>

      <button
        v-if="!studyNote"
        type="button"
        class="ws-note-props flex min-h-9 min-w-0 flex-wrap items-center gap-1.5 rounded-full px-3 text-left text-[12px] text-[#52525b] transition-colors duration-150 hover:bg-black/[0.04] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]"
        title="编辑项目、标签与待办"
        aria-label="编辑文档属性"
        @click="propsOpen = true"
      >
        <template v-if="propsSummary.length">
          <span
            v-for="(item, index) in propsSummary"
            :key="index"
            class="rounded-full bg-black/[0.05] px-2 py-0.5 font-medium dark:bg-white/[0.08]"
          >{{ item }}</span>
        </template>
        <span v-else>添加项目 / 标签 / 待办</span>
        <svg class="h-3.5 w-3.5 shrink-0 opacity-40" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path
            d="M10.8 2.6a1.4 1.4 0 012 2L5 12.4l-2.6.6.6-2.6 7.8-7.8z"
            stroke="currentColor"
            stroke-width="1.4"
            stroke-linejoin="round"
          />
        </svg>
      </button>

      <div class="ml-auto flex items-center gap-2">
        <span v-if="uploading" class="text-[12px] font-medium text-[#18181b] dark:text-[#ededed]" role="status">
          图片上传中…
        </span>
        <span v-else-if="autoStatus" class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]" role="status">
          {{ autoStatus }}
        </span>
        <Button
          variant="ghost"
          size="sm"
          class="ws-note-find"
          :disabled="!ready"
          title="查找替换 (Ctrl+F)"
          @click="toggleFind"
        >
          <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <circle cx="7" cy="7" r="4.2" stroke="currentColor" stroke-width="1.4" />
            <path d="M10.2 10.2L13.5 13.5" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
          </svg>
          查找
        </Button>
        <Button
          v-if="!localMode"
          variant="ghost"
          size="sm"
          class="ws-note-insert-diagram"
          :disabled="!ready"
          title="插入 Excalidraw 图"
          @mousedown.prevent
          @click="openDiagramPickerAtCaret"
        >插入图</Button>
        <Button
          v-if="!localMode"
          variant="ghost"
          size="sm"
          class="ws-note-ai-edit"
          :disabled="!content.trim() || aiEditing"
          title="让 AI 按你的修改意见改写正文"
          @click="openAiEdit"
        >AI 修改</Button>
        <Button
          v-if="!localMode"
          variant="ghost"
          size="sm"
          class="ws-note-summary"
          :disabled="summaryBusy || !content.trim()"
          @click="emit('summary', { title: title.trim(), content })"
        >{{ summaryBusy ? '摘要生成中…' : 'AI 摘要' }}</Button>
        <Button
          variant="primary"
          size="sm"
          :disabled="saving || uploading > 0 || !ready"
          @click="submit"
        >{{ saving ? '保存中…' : '保存' }}</Button>
      </div>
    </header>

    <h2
      v-if="localMode"
      class="ws-note-editor-title w-full px-6 pb-2 pt-4 text-[26px] font-semibold tracking-[-0.02em] text-[#18181b] dark:text-[#ededed]"
    >{{ title || props.note?.title }}</h2>
    <input
      v-else
      v-model="title"
      class="ws-note-editor-title w-full border-0 bg-transparent px-6 pb-2 pt-4 text-[26px] font-semibold tracking-[-0.02em] text-[#18181b] outline-none placeholder:text-black/25 dark:text-[#ededed] dark:placeholder:text-white/25"
      maxlength="200"
      autocomplete="off"
      placeholder="文档标题"
      aria-label="文档标题"
      @keydown.enter.prevent="focusEditor"
    />

    <p
      v-if="localError"
      class="mx-6 mb-2 rounded-lg bg-[#dc2626]/[0.08] px-3 py-2 text-[12px] text-[#dc2626]"
      role="alert"
    >{{ localError }}</p>

    <div
      v-if="ready && !note && !content.trim()"
      class="ws-note-templates mx-6 mb-2 flex flex-wrap items-center gap-2 rounded-xl bg-black/[0.03] px-3 py-2 dark:bg-white/[0.05]"
    >
      <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">从模板开始</span>
      <Button
        v-for="item in templates"
        :key="item.name"
        variant="secondary"
        size="sm"
        class="ws-note-template"
        @click="useTemplate(item.content)"
      >{{ item.name }}</Button>
      <Button
        variant="ghost"
        size="sm"
        class="ws-note-templates-manage ml-auto"
        @click="emit('manageTemplates')"
      >{{ templates.length ? '管理' : '新建模板' }}</Button>
    </div>

    <div
      ref="hostEl"
      class="relative min-h-0 flex-1"
      @mousemove="onEditorMouseMove"
      @mouseleave="scheduleGutterHide"
    >
      <div ref="editorEl" class="h-full"></div>

      <div
        v-if="findOpen"
        class="ws-find-replace absolute right-3 top-3 z-30 w-[340px] max-w-[calc(100%-1.5rem)] rounded-[14px] border border-black/[0.08] bg-white/95 p-2 shadow-[0_10px_30px_rgba(0,0,0,0.16)] dark:border-white/[0.12] dark:bg-[#111111]/95"
        role="search"
        aria-label="查找替换"
        @mousemove.stop
      >
        <div class="flex items-center gap-1">
          <input
            ref="findInput"
            v-model="findText"
            class="ws-find-input h-8 min-w-0 flex-1 rounded-lg bg-black/[0.05] px-2.5 text-[12px] text-[#18181b] outline-none placeholder:text-black/30 focus-visible:ring-[3px] focus-visible:ring-black/20 dark:bg-white/[0.08] dark:text-[#ededed] dark:placeholder:text-white/30"
            type="text"
            placeholder="查找"
            aria-label="查找内容"
            autocomplete="off"
            @keydown.enter.exact.prevent="findNext"
            @keydown.shift.enter.exact.prevent="findPrev"
            @keydown.esc.prevent="closeFind"
          />
          <span class="ws-find-count w-12 shrink-0 text-center text-[11px] tabular-nums text-[#a1a1aa] dark:text-[#a1a1a1]">{{ findCountLabel }}</span>
          <button
            type="button"
            class="ws-find-prev inline-flex h-8 w-7 shrink-0 items-center justify-center rounded-lg text-[#52525b] transition-colors hover:bg-black/[0.06] disabled:opacity-35 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
            :disabled="!findTotal"
            title="上一个 (Shift+Enter)"
            aria-label="上一个匹配"
            @click="findPrev"
          >
            <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M4 10l4-4 4 4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </button>
          <button
            type="button"
            class="ws-find-next inline-flex h-8 w-7 shrink-0 items-center justify-center rounded-lg text-[#52525b] transition-colors hover:bg-black/[0.06] disabled:opacity-35 dark:text-[#a1a1a1] dark:hover:bg-white/[0.08]"
            :disabled="!findTotal"
            title="下一个 (Enter)"
            aria-label="下一个匹配"
            @click="findNext"
          >
            <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M4 6l4 4 4-4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
          </button>
          <button
            type="button"
            class="ws-find-close inline-flex h-8 w-7 shrink-0 items-center justify-center rounded-lg text-[#a1a1aa] transition-colors hover:bg-black/[0.06] hover:text-[#18181b] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
            title="关闭 (Esc)"
            aria-label="关闭查找替换"
            @click="closeFind"
          >
            <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
              <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
          </button>
        </div>
        <div class="mt-1.5 flex items-center gap-1.5">
          <input
            v-model="replaceText"
            class="ws-replace-input h-8 min-w-0 flex-1 rounded-lg bg-black/[0.05] px-2.5 text-[12px] text-[#18181b] outline-none placeholder:text-black/30 focus-visible:ring-[3px] focus-visible:ring-black/20 dark:bg-white/[0.08] dark:text-[#ededed] dark:placeholder:text-white/30"
            type="text"
            placeholder="替换为"
            aria-label="替换内容"
            autocomplete="off"
            @keydown.enter.prevent="replaceCurrent"
            @keydown.esc.prevent="closeFind"
          />
          <button
            type="button"
            class="ws-find-replace-one inline-flex h-8 shrink-0 items-center rounded-lg px-2 text-[12px] font-medium text-[#18181b] transition-colors hover:bg-black/[0.05] disabled:opacity-35 dark:text-[#ededed] dark:hover:bg-[#ededed]/[0.14]"
            :disabled="!findTotal"
            @click="replaceCurrent"
          >替换</button>
          <button
            type="button"
            class="ws-find-replace-all inline-flex h-8 shrink-0 items-center rounded-lg px-2 text-[12px] font-medium text-[#18181b] transition-colors hover:bg-black/[0.05] disabled:opacity-35 dark:text-[#ededed] dark:hover:bg-[#ededed]/[0.14]"
            :disabled="!findTotal"
            @click="replaceAll"
          >全部替换</button>
        </div>
      </div>

      <div
        v-if="gutterBlock"
        class="ws-block-gutter"
        :style="{ left: `${gutterPos.left}px`, top: `${gutterPos.top}px`, width: `${GUTTER_WIDTH}px` }"
        @mouseenter="cancelGutterHide"
      >
        <button
          type="button"
          class="ws-block-gutter__btn"
          title="在下方插入内容"
          aria-label="在下方插入内容"
          @mousedown.prevent
          @click="onPlusClick"
        >
          <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M8 3v10M3 8h10" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" />
          </svg>
        </button>
        <button
          type="button"
          class="ws-block-gutter__btn ws-block-gutter__handle"
          title="拖动排序 / 块操作"
          aria-label="块操作"
          @mousedown="onHandleMouseDown"
          @click="onHandleClick"
        >
          <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="currentColor" aria-hidden="true">
            <circle cx="5.5" cy="4" r="1.1" />
            <circle cx="10.5" cy="4" r="1.1" />
            <circle cx="5.5" cy="8" r="1.1" />
            <circle cx="10.5" cy="8" r="1.1" />
            <circle cx="5.5" cy="12" r="1.1" />
            <circle cx="10.5" cy="12" r="1.1" />
          </svg>
        </button>
      </div>

      <div
        v-if="dropLine"
        class="ws-block-drop-line"
        :style="{ top: `${dropLine.top}px`, left: `${dropLine.left}px`, width: `${dropLine.width}px` }"
      ></div>

      <template v-if="outlineAvailable">
        <button
          v-if="!outlineHidden && panelOpen"
          class="ws-outline-arrow"
          title="折叠大纲"
          aria-label="折叠大纲"
          @click="setOutlineHidden(true)"
        >
          ›
        </button>

        <div
          v-else
          class="ws-outline-rail"
          @mouseenter="showFlyout"
          @mouseleave="hideFlyout"
        >
          <button
            class="ws-outline-rail__expand"
            title="展开大纲"
            aria-label="展开大纲"
            @click="setOutlineHidden(false)"
          >
            ‹
          </button>
          <button
            v-for="(heading, index) in headings.slice(0, 14)"
            :key="`dash-${index}`"
            class="ws-outline-dash"
            :class="`is-h${heading.level}`"
            :title="heading.text"
            @click="jump(index)"
          ></button>

          <div v-if="outlineFlyout" class="ws-outline-flyout">
            <div class="ws-outline-flyout__head">大纲</div>
            <button
              v-for="(heading, index) in headings"
              :key="`item-${index}`"
              class="ws-outline-flyout__item"
              :class="`is-h${heading.level}`"
              @click="jump(index)"
            >
              {{ heading.text }}
            </button>
          </div>
        </div>
      </template>
    </div>
  </div>

  <Modal
    v-if="aiEditOpen"
    title="AI 修改文档"
    class="ws-note-ai-dialog"
    @close="aiEditOpen = false"
  >
    <div v-if="!aiPreview" class="flex flex-col gap-3">
      <p class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
        描述你想怎么改，例如「压缩到 500 字」「把第二节改成表格」「统一成更正式的语气」。AI 只改正文，不改标题和属性。
      </p>
      <textarea
        v-model="aiInstruction"
        class="min-h-28 w-full resize-y rounded-xl border border-black/[0.08] bg-white/70 px-3 py-2 text-[13px] leading-relaxed text-[#18181b] outline-none transition-colors focus:border-black/20 dark:border-white/10 dark:bg-white/[0.04] dark:text-[#ededed]"
        placeholder="例如：把风险部分改成表格，并补充测试验证结果"
        maxlength="2000"
      ></textarea>
      <p v-if="aiError" class="text-[12px] text-[#dc2626]" role="alert">{{ aiError }}</p>
      <div class="flex justify-end gap-2">
        <Button variant="ghost" size="sm" :disabled="aiEditing" @click="aiEditOpen = false">取消</Button>
        <Button
          variant="primary"
          size="sm"
          :disabled="aiEditing || !aiInstruction.trim()"
          @click="runAiEdit"
        >{{ aiEditing ? 'AI 修改中…' : '生成修改' }}</Button>
      </div>
    </div>
    <div v-else class="flex flex-col gap-3">
      <p class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
        下面是修改后的正文，应用后会替换编辑器内容；不满意可以返回重新提意见。
      </p>
      <pre class="max-h-[52vh] overflow-auto whitespace-pre-wrap rounded-xl border border-black/[0.06] bg-black/[0.03] p-3 text-[12px] leading-relaxed text-[#18181b] dark:border-white/[0.08] dark:bg-white/[0.04] dark:text-[#ededed]">{{ aiPreview }}</pre>
      <p v-if="aiError" class="text-[12px] text-[#dc2626]" role="alert">{{ aiError }}</p>
      <div class="flex justify-end gap-2">
        <Button variant="ghost" size="sm" @click="aiPreview = null">返回修改</Button>
        <Button variant="primary" size="sm" @click="applyAiEdit">应用修改</Button>
      </div>
    </div>
  </Modal>

  <DiagramPickerDialog
    v-if="pickerOpen"
    :projects="projects"
    :purpose="diagramPurpose ?? 'work'"
    @select="pickDiagram"
    @insert-raw="insertExcalidrawSource"
    @close="pickerOpen = false"
  />

  <NotePropsDialog
    v-if="propsOpen && !studyNote"
    :project="project"
    :module="module"
    :todos="[...selectedTodos]"
    :projects="projects"
    :todo-list="todos"
    @apply="applyProps"
    @close="propsOpen = false"
  />

  <ConfirmDialog
    v-if="confirmDiscard"
    title="放弃新文档"
    message="新文档还没有标题，无法自动保存，确定放弃？"
    confirm-text="放弃"
    @confirm="discardAndClose"
    @close="confirmDiscard = false"
  />

  <ContextMenu
    v-if="editorMenu.open"
    :x="editorMenu.x"
    :y="editorMenu.y"
    :items="editorMenu.items"
    @close="editorMenu.open = false"
  />

  <ContextMenu
    v-if="blockMenu.open"
    :x="blockMenu.x"
    :y="blockMenu.y"
    :items="blockMenu.items"
    @close="blockMenu.open = false"
  />
</template>
