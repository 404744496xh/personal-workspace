<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { ApiError } from '../../shared/api'
import { deleteNote, generateNoteSummary, getNote, listNoteTemplates, listNotes, updateNote } from '../notes/api'
import { listProjects } from '../projects/api'
import { listTodos } from '../todos/api'
import type { Note, NotePayload, NoteSummary, NoteTemplate } from '../notes/types'
import type { Project } from '../projects/types'
import type { Todo } from '../todos/types'
import { copyText, excerpt, formatDateTime, messageOf } from '../../shared/utils'
import { isReportDocument, reportKindOf, reportPeriodOf, type ReportKind, type ReportPeriod } from '../../shared/reportDocs'
import { readCache, writeCache } from '../../shared/cache'
import { takeReportTarget } from '../../shared/searchTarget'
import { useToast } from '../../shared/lib/toast'
import { useContextMenu } from '../../shared/contextMenu'
import type { ContextMenuItem } from '../../shared/contextMenu'
import { loadVditor } from '../../shared/vditor'
import { DEFAULT_NOTE_TEMPLATES } from '../notes/noteTemplates'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import DateInput from '../../shared/components/ui/DateInput.vue'
import NoteEditor from '../notes/NoteEditor.vue'
import NoteTemplatesDialog from '../notes/NoteTemplatesDialog.vue'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import ContextMenu from '../../shared/components/ContextMenu.vue'
import Toast from '../../shared/components/Toast.vue'

const emit = defineEmits<{ unauthorized: [] }>()
const props = withDefaults(defineProps<{ active?: boolean }>(), { active: true })
const initialReportName = takeReportTarget()

interface ReportItem {
  note: NoteSummary
  kind: ReportKind
  label: string
  year: number
  period: ReportPeriod | null
}

const KIND_META: Record<ReportKind, { label: string; badge: string; dot: string }> = {
  week: {
    label: '周报',
    badge: 'bg-black/[0.06] text-[#18181b] dark:bg-white/[0.10] dark:text-[#ededed]',
    dot: 'bg-[#18181b] dark:bg-[#ededed]'
  },
  month: {
    label: '月报',
    badge: 'bg-[#a855f7]/[0.12] text-[#8944AB] dark:bg-[#a855f7]/[0.16] dark:text-[#a855f7]',
    dot: 'bg-[#a855f7] dark:bg-[#a855f7]'
  },
  year: {
    label: '年终总结',
    badge: 'bg-[#d97706]/[0.12] text-[#C77700] dark:bg-[#fbbf24]/[0.16] dark:text-[#f59e0b]',
    dot: 'bg-[#d97706]'
  },
  other: {
    label: '报告',
    badge: 'bg-black/[0.06] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]',
    dot: 'bg-[#a1a1aa] dark:bg-[#a1a1a1]'
  }
}

const cachedNotes = readCache<NoteSummary[]>('notes')
const cachedProjects = readCache<Project[]>('projects')
const cachedTodos = readCache<{ items: Todo[]; total: number }>('todos')

const notes = ref<NoteSummary[]>(cachedNotes ?? [])
const loading = ref(!cachedNotes)
const error = ref('')
const keyword = ref('')
const kindFilter = ref<'all' | ReportKind>('all')
const rangeStart = ref('')
const rangeEnd = ref('')

const projects = ref<Project[]>(cachedProjects ?? [])
const todos = ref<Todo[]>(cachedTodos?.items ?? [])
const templates = ref<NoteTemplate[]>(DEFAULT_NOTE_TEMPLATES.map((template) => ({ ...template })))
const metaLoaded = ref(false)

const editorOpen = ref(false)
const editing = ref<Note | null>(null)
const saving = ref(false)
const openingName = ref<string | null>(null)
const summaryBusy = ref<string | null>(null)
const pendingDelete = ref<NoteSummary | null>(null)
const templatesOpen = ref(false)
const { toast, show } = useToast()
const { menu: contextMenu, open: openContextMenu } = useContextMenu()

// 悬停预取正文，点击时直接出编辑器
const prefetched = new Map<string, Promise<Note>>()

function prefetch(name: string): Promise<Note> {
  let task = prefetched.get(name)
  if (!task) {
    task = getNote(name)
    task.catch(() => prefetched.delete(name))
    prefetched.set(name, task)
  }
  return task
}

function kindOf(title: string): ReportKind {
  return reportKindOf(title)
}

const reports = computed<ReportItem[]>(() => notes.value
  .filter((note) => isReportDocument(note.title))
  .map((note) => {
    const kind = kindOf(note.title)
    const yearMatch = note.title.match(/\d{4}/)
    const year = yearMatch
      ? Number(yearMatch[0])
      : new Date(note.updatedAt).getFullYear()
    return { note, kind, label: KIND_META[kind].label, year, period: reportPeriodOf(note.title) }
  })
  .sort((left, right) => (right.note.updatedAt ?? '').localeCompare(left.note.updatedAt ?? '')))

const filteredReports = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  const start = rangeStart.value
  const end = rangeEnd.value
  return reports.value.filter((item) => {
    if (kindFilter.value !== 'all' && item.kind !== kindFilter.value) return false
    if (start && end) {
      const itemStart = item.period?.start ?? item.note.updatedAt?.slice(0, 10) ?? ''
      const itemEnd = item.period?.end ?? itemStart
      if (!itemStart || itemEnd < start || itemStart > end) return false
    }
    if (!term) return true
    return `${item.note.title} ${item.note.summary ?? ''} ${item.note.excerpt}`
      .toLowerCase().includes(term)
  })
})

function isoDate(date: Date): string {
  const year = date.getFullYear()
  const month = String(date.getMonth() + 1).padStart(2, '0')
  const day = String(date.getDate()).padStart(2, '0')
  return `${year}-${month}-${day}`
}

function setThisMonth(): void {
  const now = new Date()
  const start = new Date(now.getFullYear(), now.getMonth(), 1)
  const end = new Date(now.getFullYear(), now.getMonth() + 1, 0)
  rangeStart.value = isoDate(start)
  rangeEnd.value = isoDate(end)
}

function setLastMonth(): void {
  const now = new Date()
  const start = new Date(now.getFullYear(), now.getMonth() - 1, 1)
  const end = new Date(now.getFullYear(), now.getMonth(), 0)
  rangeStart.value = isoDate(start)
  rangeEnd.value = isoDate(end)
}

function setThisYear(): void {
  const year = new Date().getFullYear()
  rangeStart.value = `${year}-01-01`
  rangeEnd.value = `${year}-12-31`
}

function clearTimeRange(): void {
  rangeStart.value = ''
  rangeEnd.value = ''
}

function clearAllFilters(): void {
  keyword.value = ''
  kindFilter.value = 'all'
  clearTimeRange()
}

const groups = computed(() => {
  const map = new Map<number, ReportItem[]>()
  for (const item of filteredReports.value) {
    const list = map.get(item.year) ?? []
    list.push(item)
    map.set(item.year, list)
  }
  return [...map.entries()]
    .sort((left, right) => right[0] - left[0])
    .map(([year, items]) => ({ year, items }))
})

const kindOptions: { value: 'all' | ReportKind; label: string }[] = [
  { value: 'all', label: '全部' },
  { value: 'week', label: '周报' },
  { value: 'month', label: '月报' },
  { value: 'year', label: '年终总结' }
]

function handleError(err: unknown): void {
  if (err instanceof ApiError && err.status === 401) {
    emit('unauthorized')
    return
  }
  show(messageOf(err))
}

async function load(): Promise<void> {
  loading.value = notes.value.length === 0
  error.value = ''
  try {
    notes.value = await listNotes()
    writeCache('notes', notes.value)
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    error.value = messageOf(err)
  } finally {
    loading.value = false
  }
}

async function ensureMeta(): Promise<void> {
  const tasks: Promise<unknown>[] = []
  if (!projects.value.length) {
    tasks.push(listProjects().then((value) => {
      projects.value = value
      writeCache('projects', value)
    }).catch(() => undefined))
  }
  if (!todos.value.length) {
    tasks.push(listTodos({ size: 200 }).then((value) => {
      todos.value = value.items
      writeCache('todos', value)
    }).catch(() => undefined))
  }
  if (!metaLoaded.value) {
    metaLoaded.value = true
    tasks.push(listNoteTemplates().then((value) => {
      if (value.templates?.length) templates.value = value.templates
    }).catch(() => undefined))
  }
  await Promise.all(tasks)
}

function sanitizeNote(note: Note): Note {
  const project = note.project
    ? projects.value.find((item) => item.name === note.project)
    : undefined
  return {
    ...note,
    module: note.module && project?.modules.includes(note.module) ? note.module : null,
    todos: note.todos.filter((name) => todos.value.some((todo) => todo.name === name))
  }
}

async function openReport(item: ReportItem): Promise<void> {
  if (openingName.value || editorOpen.value) return
  openingName.value = item.note.name
  try {
    const [full] = await Promise.all([prefetch(item.note.name), ensureMeta()])
    editing.value = sanitizeNote(full)
    editorOpen.value = true
  } catch (err) {
    prefetched.delete(item.note.name)
    handleError(err)
  } finally {
    openingName.value = null
  }
}

function onCardEnter(item: ReportItem): void {
  if (!editorOpen.value) void prefetch(item.note.name).catch(() => undefined)
}

function closeEditor(): void {
  if (saving.value) return
  editorOpen.value = false
  editing.value = null
}

function toSummary(note: Note): NoteSummary {
  return {
    name: note.name,
    title: note.title,
    excerpt: excerpt(note.content, 220),
    summary: note.summary,
    tags: note.tags,
    project: note.project,
    module: note.module,
    todos: note.todos,
    purpose: note.purpose ?? 'work',
    updatedAt: note.updatedAt
  }
}

async function persist(payload: NotePayload): Promise<boolean> {
  const note = editing.value
  if (!note || saving.value) return false
  saving.value = true
  try {
    const updated = await updateNote(note.name, payload)
    editing.value = updated
    prefetched.set(updated.name, Promise.resolve(updated))
    const summary = toSummary(updated)
    const index = notes.value.findIndex((item) => item.name === updated.name)
    if (index >= 0) notes.value[index] = summary
    writeCache('notes', notes.value)
    show('已保存报告')
    return true
  } catch (err) {
    handleError(err)
    return false
  } finally {
    saving.value = false
  }
}

async function onSummary(payload: { title: string; content: string }): Promise<void> {
  const note = editing.value
  if (!note || summaryBusy.value) return
  summaryBusy.value = note.name
  try {
    const result = await generateNoteSummary({
      title: payload.title || note.title,
      content: payload.content,
      note: note.name
    })
    notes.value = notes.value.map((item) =>
      item.name === note.name ? { ...item, summary: result.summary } : item)
    if (editing.value?.name === note.name) {
      editing.value = { ...editing.value, summary: result.summary }
    }
    writeCache('notes', notes.value)
    show('已生成 AI 摘要')
  } catch (err) {
    handleError(err)
  } finally {
    summaryBusy.value = null
  }
}

function applyTemplates(value: NoteTemplate[]): void {
  templates.value = value
}

function askDelete(note: NoteSummary): void {
  pendingDelete.value = note
}

async function removeConfirmed(): Promise<void> {
  const note = pendingDelete.value
  if (!note) return
  pendingDelete.value = null
  try {
    await deleteNote(note.name)
    notes.value = notes.value.filter((item) => item.name !== note.name)
    prefetched.delete(note.name)
    if (editing.value?.name === note.name) closeEditor()
    writeCache('notes', notes.value)
    show('已删除报告')
  } catch (err) {
    handleError(err)
  }
}

function openCardMenu(event: MouseEvent, item: ReportItem): void {
  const items: ContextMenuItem[] = [
    { label: '打开', icon: 'edit', onSelect: () => void openReport(item) },
    {
      label: '复制标题',
      icon: 'title',
      onSelect: () => {
        void copyText(item.note.title).then((ok) => show(ok ? '已复制标题' : '复制失败'))
      }
    }
  ]
  if (item.note.excerpt) {
    items.push({
      label: '复制摘要',
      icon: 'copy',
      onSelect: () => {
        void copyText(item.note.excerpt).then((ok) => show(ok ? '已复制摘要' : '复制失败'))
      }
    })
  }
  items.push(
    { divider: true, label: '' },
    { label: '删除报告', icon: 'trash', danger: true, onSelect: () => askDelete(item.note) }
  )
  openContextMenu(event, items)
}

onMounted(async () => {
  await load()
  if (initialReportName) {
    const item = reports.value.find((report) => report.note.name === initialReportName)
    if (item) void openReport(item)
  }
  // 空闲时预加载编辑器脚本，首次打开报告更快
  const idle = (window as unknown as {
    requestIdleCallback?: (callback: () => void) => number
  }).requestIdleCallback
  if (idle) idle(() => void loadVditor().catch(() => undefined))
  else window.setTimeout(() => void loadVditor().catch(() => undefined), 1200)
})

onUnmounted(() => {
  prefetched.clear()
})

watch(() => props.active, (active) => {
  if (active) void load()
})
</script>

<template>
  <div class="ws-reports">
    <template v-if="!editorOpen">
    <div class="ws-toolbar mb-4 flex flex-wrap items-center gap-2">
      <div class="relative min-w-[180px] flex-1 sm:max-w-[320px]">
        <Input v-model="keyword" class="ws-search pl-10" placeholder="搜索报告标题或摘要" />
        <svg
          class="pointer-events-none absolute left-3.5 top-1/2 h-4 w-4 -translate-y-1/2 text-black/30 dark:text-white/30"
          viewBox="0 0 16 16"
          fill="none"
          aria-hidden="true"
        >
          <circle cx="7" cy="7" r="4.5" stroke="currentColor" stroke-width="1.5" />
          <path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
        </svg>
      </div>
      <div class="flex flex-wrap gap-1">
        <button
          v-for="option in kindOptions"
          :key="option.value"
          type="button"
          class="min-h-9 rounded-full px-3 text-[12px] font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20"
          :class="kindFilter === option.value
            ? 'bg-[#18181b] text-white dark:bg-[#ededed] dark:text-[#0a0a0a]'
            : 'bg-black/[0.04] text-[#52525b] hover:bg-black/[0.07] dark:bg-white/[0.06] dark:text-[#a1a1a1] dark:hover:bg-white/[0.10]'"
          @click="kindFilter = option.value"
        >{{ option.label }}</button>
      </div>
      <Button variant="ghost" size="sm" class="ml-auto" :disabled="loading" @click="load">
        {{ loading ? '加载中…' : '刷新' }}
      </Button>
    </div>

    <div class="ws-toolbar mb-4 flex flex-wrap items-center gap-2">
      <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">时间</span>
      <div class="flex flex-wrap gap-1">
        <button
          type="button"
          class="min-h-9 rounded-full px-3 text-[12px] font-medium transition-colors duration-150 focus-visible:outline-none focus-visible:ring-[3px] focus-visible:ring-black/20"
          :class="!rangeStart && !rangeEnd
            ? 'bg-[#18181b] text-white dark:bg-[#ededed] dark:text-[#0a0a0a]'
            : 'bg-black/[0.04] text-[#52525b] hover:bg-black/[0.07] dark:bg-white/[0.06] dark:text-[#a1a1a1] dark:hover:bg-white/[0.10]'"
          @click="clearTimeRange"
        >全部</button>
        <button
          type="button"
          class="min-h-9 rounded-full px-3 text-[12px] font-medium bg-black/[0.04] text-[#52525b] transition-colors hover:bg-black/[0.07] dark:bg-white/[0.06] dark:text-[#a1a1a1] dark:hover:bg-white/[0.10]"
          @click="setThisMonth"
        >本月</button>
        <button
          type="button"
          class="min-h-9 rounded-full px-3 text-[12px] font-medium bg-black/[0.04] text-[#52525b] transition-colors hover:bg-black/[0.07] dark:bg-white/[0.06] dark:text-[#a1a1a1] dark:hover:bg-white/[0.10]"
          @click="setLastMonth"
        >上月</button>
        <button
          type="button"
          class="min-h-9 rounded-full px-3 text-[12px] font-medium bg-black/[0.04] text-[#52525b] transition-colors hover:bg-black/[0.07] dark:bg-white/[0.06] dark:text-[#a1a1a1] dark:hover:bg-white/[0.10]"
          @click="setThisYear"
        >今年</button>
      </div>
      <DateInput v-model="rangeStart" class="w-[140px]" aria-label="开始日期" />
      <span class="text-[12px] text-[#a1a1aa]">至</span>
      <DateInput v-model="rangeEnd" class="w-[140px]" aria-label="结束日期" />
      <button
        v-if="rangeStart || rangeEnd"
        type="button"
        class="text-[12px] font-medium text-[#18181b] hover:underline dark:text-[#ededed]"
        @click="clearTimeRange"
      >清除时间</button>
    </div>

    <section
      v-if="error"
      class="ws-state flex flex-col items-center gap-2 rounded-xl border border-black/[0.08] bg-white px-6 py-12 text-center dark:border-white/[0.08] dark:bg-[#111111]"
    >
      <p class="text-[15px] font-semibold">加载失败</p>
      <p class="text-[13px] text-[#52525b] dark:text-[#a1a1a1]">{{ error }}</p>
      <Button class="mt-2" @click="load">重试</Button>
    </section>

    <div v-else-if="loading" class="ws-skeleton flex flex-col gap-3" aria-label="正在加载">
      <div class="h-32 animate-pulse rounded-xl bg-black/[0.05] dark:bg-white/[0.06]"></div>
      <div class="h-32 animate-pulse rounded-xl bg-black/[0.05] dark:bg-white/[0.06]"></div>
    </div>

    <section
      v-else-if="!groups.length"
      class="ws-state flex flex-col items-center gap-2 rounded-xl border border-black/[0.08] bg-white px-6 py-12 text-center dark:border-white/[0.08] dark:bg-[#111111]/50"
    >
      <p class="text-[15px] font-semibold">{{ reports.length ? '没有匹配的报告' : '还没有报告' }}</p>
      <p class="text-[13px] text-[#52525b] dark:text-[#a1a1a1]">
        {{ reports.length
          ? '换个关键词、类型或时间范围试试'
          : '在概览页日历右上角点「AI 周报 / AI 月报 / AI 年终总结」生成' }}
      </p>
      <Button v-if="reports.length" class="mt-2" @click="clearAllFilters">清除筛选</Button>
    </section>

    <div v-else class="flex flex-col gap-6">
      <section v-for="group in groups" :key="group.year" class="ws-report-group">
        <header class="mb-2 flex items-center gap-2">
          <h3 class="text-[13px] font-semibold">{{ group.year }} 年</h3>
          <span class="rounded-full bg-black/[0.05] px-2 py-0.5 text-[10px] font-medium tabular-nums text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]">{{ group.items.length }}</span>
        </header>
        <div class="grid grid-cols-1 gap-4 md:grid-cols-2">
          <article
            v-for="item in group.items"
            :key="item.note.name"
            class="ws-report-card group relative cursor-pointer rounded-xl border border-black/[0.08] bg-white p-5 shadow-[0_1px_2px_rgba(0,0,0,0.04)] transition-colors duration-200 ease-[var(--ws-ease)] hover:bg-white dark:border-white/[0.08] dark:bg-[#111111] dark:hover:bg-[#111111]/85"
            :class="openingName === item.note.name ? 'opacity-60' : ''"
            :aria-label="`打开报告 ${item.note.title}`"
            :aria-busy="openingName === item.note.name"
            @mouseenter="onCardEnter(item)"
            @click="void openReport(item)"
            @contextmenu.prevent.stop="openCardMenu($event, item)"
          >
            <div class="flex flex-wrap items-center gap-2 pr-8">
              <span class="inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-[10px] font-medium" :class="KIND_META[item.kind].badge">
                <i class="h-1.5 w-1.5 rounded-full" :class="KIND_META[item.kind].dot" aria-hidden="true"></i>
                {{ KIND_META[item.kind].label }}
              </span>
              <span class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
                更新于 {{ formatDateTime(item.note.updatedAt) }}
              </span>
            </div>
            <button
              type="button"
              class="ws-report-delete absolute right-3 top-3 inline-flex h-8 w-8 items-center justify-center rounded-full text-[#52525b] opacity-100 transition-opacity duration-150 hover:bg-[#dc2626]/10 hover:text-[#b91c1c] focus-visible:opacity-100 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#dc2626]/30 md:opacity-0 md:group-hover:opacity-100 dark:text-[#a1a1a1] dark:hover:bg-[#dc2626]/15 dark:hover:text-[#f87171]"
              :aria-label="`删除报告 ${item.note.title}`"
              title="删除报告"
              @click.stop="askDelete(item.note)"
            >
              <svg viewBox="0 0 16 16" class="h-4 w-4" fill="none" aria-hidden="true">
                <path d="M3 4.5h10M6.5 4.5V3h3v1.5M4.5 4.5l.6 8h5.8l.6-8" stroke="currentColor" stroke-width="1.3" stroke-linecap="round" stroke-linejoin="round" />
              </svg>
            </button>
            <h4 class="mt-2 truncate text-[15px] font-semibold">{{ item.note.title }}</h4>
            <p class="mt-1 line-clamp-3 min-h-[54px] text-[13px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
              {{ openingName === item.note.name
                ? '打开中…'
                : item.note.summary || item.note.excerpt || '空白报告' }}
            </p>
          </article>
        </div>
      </section>
    </div>
    </template>

    <NoteEditor
      v-else
      :note="editing"
      :projects="projects"
      :todos="todos"
      :templates="templates"
      :saving="saving"
      :summary-busy="summaryBusy !== null"
      :persist="persist"
      :active="props.active"
      hide-article
      @close="closeEditor"
      @manage-templates="templatesOpen = true"
      @summary="onSummary"
    />

    <NoteTemplatesDialog
      v-if="templatesOpen"
      :templates="templates"
      @close="templatesOpen = false"
      @change="applyTemplates"
    />

    <ConfirmDialog
      v-if="pendingDelete"
      title="删除报告"
      :message="`确定删除《${pendingDelete.title}》？删除后不可恢复。`"
      confirm-text="删除"
      @confirm="removeConfirmed"
      @close="pendingDelete = null"
    />

    <ContextMenu
      v-if="contextMenu.open"
      :x="contextMenu.x"
      :y="contextMenu.y"
      :items="contextMenu.items"
      @close="contextMenu.open = false"
    />

    <Toast :message="toast" />
  </div>
</template>
