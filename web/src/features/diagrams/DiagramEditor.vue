<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import NotePropsDialog from '../notes/NotePropsDialog.vue'
import ExcalidrawCanvas from './ExcalidrawCanvas.vue'
import { createDiagram, updateDiagram } from './api'
import type { Diagram, DiagramPurpose, DiagramSummary } from './types'
import type { Project } from '../projects/types'
import type { Todo } from '../todos/types'
import { scheme } from '../../shared/theme'
import { useToast } from '../../shared/lib/toast'

const props = defineProps<{
  diagram: Diagram | null
  projects: Project[]
  todos: Todo[]
  defaultProject?: string
  defaultModule?: string
  defaultTodo?: string
  embedded?: boolean
  purpose?: DiagramPurpose
  active?: boolean
}>()

const emit = defineEmits<{
  close: []
  saved: [diagram: DiagramSummary]
}>()

const { show } = useToast()
const canvas = ref<InstanceType<typeof ExcalidrawCanvas> | null>(null)
const title = ref(props.diagram?.title ?? '')
const name = ref(props.diagram?.name ?? null)
const scene = ref(props.diagram?.scene ?? '')
const project = ref(props.diagram?.project ?? props.defaultProject ?? '')
const defaultModule = props.defaultProject && props.defaultModule
  && (props.projects.find((item) => item.name === props.defaultProject)?.modules ?? [])
    .includes(props.defaultModule)
  ? props.defaultModule
  : ''
const module = ref(props.diagram?.module ?? defaultModule)
const selectedTodos = ref<string[]>(
  props.diagram?.todos ?? (props.defaultTodo ? [props.defaultTodo] : [])
)
const propsOpen = ref(false)
const saving = ref(false)
const savedAt = ref<string | null>(null)
const error = ref('')
const dirty = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)

let saveTimer: number | undefined

const studyDiagram = computed(() => props.diagram?.purpose === 'study' || props.purpose === 'study')
const projectTitle = computed(
  () => props.projects.find((item) => item.name === project.value)?.title ?? ''
)
const moduleOptions = computed(
  () => props.projects.find((item) => item.name === project.value)?.modules ?? []
)
const statusText = computed(() => {
  if (saving.value) return '保存中…'
  if (error.value) return '保存失败'
  if (dirty.value) return '有未保存修改'
  return savedAt.value ? `已保存 ${savedAt.value}` : props.diagram ? '已加载' : '尚未保存'
})

function nowLabel(): string {
  const date = new Date()
  return `${String(date.getHours()).padStart(2, '0')}:${String(date.getMinutes()).padStart(2, '0')}`
}

function onChange(): void {
  dirty.value = true
  scheduleSave()
}

function scheduleSave(): void {
  if (saveTimer) window.clearTimeout(saveTimer)
  saveTimer = window.setTimeout(() => {
    void save()
  }, 800)
}

async function save(): Promise<void> {
  if (saveTimer) {
    window.clearTimeout(saveTimer)
    saveTimer = undefined
  }
  if (!dirty.value || !canvas.value) return
  if (!title.value.trim()) title.value = '未命名图'
  saving.value = true
  error.value = ''
  try {
    const nextScene = await canvas.value.exportScene()
    const payload = {
      title: title.value.trim(),
      scene: nextScene,
      project: studyDiagram.value ? null : project.value || null,
      module: studyDiagram.value ? null : project.value ? module.value.trim() || null : null,
      todos: studyDiagram.value ? [] : selectedTodos.value,
      purpose: props.diagram?.purpose ?? props.purpose ?? 'work'
    }
    let saved: Diagram
    if (name.value) {
      saved = await updateDiagram(name.value, payload)
    } else {
      saved = await createDiagram(payload)
      name.value = saved.name
    }
    scene.value = nextScene
    dirty.value = false
    savedAt.value = nowLabel()
    emit('saved', saved)
  } catch (err) {
    error.value = err instanceof Error ? err.message : String(err)
    show(`保存失败：${error.value}`)
  } finally {
    saving.value = false
  }
}

async function close(): Promise<void> {
  if (dirty.value) {
    await save()
    // 保存失败时留在编辑器里，避免静默丢掉改动
    if (dirty.value) return
  }
  emit('close')
}

function isDirty(): boolean {
  return dirty.value
}

defineExpose({ save, close, isDirty })

function applyProps(value: { project: string; module: string; todos: string[] }): void {
  project.value = value.project
  module.value = value.module
  selectedTodos.value = value.todos
  propsOpen.value = false
  dirty.value = true
  void save()
}

async function exportFile(): Promise<void> {
  if (!canvas.value) return
  const raw = await canvas.value.exportScene()
  const blob = new Blob([raw], { type: 'application/json' })
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = `${(title.value.trim() || '未命名图').replace(/[\\/:*?"<>|]/g, '-')}.excalidraw`
  link.click()
  URL.revokeObjectURL(url)
}

function pickFile(): void {
  fileInput.value?.click()
}

async function onFile(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file || !canvas.value) return
  try {
    const text = await file.text()
    const parsed = JSON.parse(text)
    if (!Array.isArray(parsed.elements)) throw new Error('不是 .excalidraw 文件')
    await canvas.value.importScene(text)
    if (!title.value.trim() && typeof parsed.title === 'string') {
      title.value = parsed.title
    }
    dirty.value = true
    await save()
    show('已导入图')
  } catch (err) {
    show(`导入失败：${err instanceof Error ? err.message : String(err)}`)
  }
}

function onKeydown(event: KeyboardEvent): void {
  if (props.active === false) return
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
    event.preventDefault()
    void save()
  }
  if (event.key === 'Escape' && !propsOpen.value) {
    void close()
  }
}

watch(title, () => {
  dirty.value = true
  scheduleSave()
})
watch([project, module, selectedTodos], () => {
  if (project.value && module.value && !moduleOptions.value.includes(module.value)) {
    module.value = ''
  }
  dirty.value = true
  scheduleSave()
})
watch(
  project,
  () => {
    if (module.value && !moduleOptions.value.includes(module.value)) module.value = ''
  }
)

window.addEventListener('keydown', onKeydown)
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKeydown)
  if (saveTimer) window.clearTimeout(saveTimer)
})
</script>

<template>
  <div
    class="flex flex-col"
    :class="props.embedded
      ? 'notebook-diagram-editor relative flex flex-1 flex-col overflow-hidden rounded-xl border border-black/[0.08] bg-white dark:border-white/[0.08] dark:bg-[#111111]'
      : 'fixed inset-0 z-[900] bg-white dark:bg-[#0a0a0a]'"
  >
    <header
      class="flex flex-wrap items-center gap-2 border-b border-black/[0.08] px-3 py-2 dark:border-white/[0.08]"
    >
      <Button variant="ghost" size="sm" @click="close">
        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M10 3L5.5 8l4.5 5" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" />
        </svg>
        返回
      </Button>

      <Input
        v-model="title"
        class="min-w-[160px] max-w-[320px] flex-1"
        maxlength="200"
        placeholder="给这张图起个名字"
        aria-label="图标题"
      />

      <button
        v-if="!studyDiagram"
        type="button"
        class="flex min-h-9 items-center gap-1.5 rounded-full px-3 text-[12px] text-[#52525b] transition-colors hover:bg-black/[0.04] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]"
        title="编辑项目、标签与待办"
        @click="propsOpen = true"
      >
        <svg class="h-3.5 w-3.5" viewBox="0 0 16 16" fill="none" aria-hidden="true">
          <path d="M2.5 4.5h11M2.5 8h7M2.5 11.5h9" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" />
        </svg>
        <span v-if="projectTitle" class="max-w-[160px] truncate">
          {{ projectTitle }}<template v-if="module"> / {{ module }}</template>
        </span>
        <span v-else>关联</span>
        <span v-if="selectedTodos.length" class="text-[#a1a1aa]">· {{ selectedTodos.length }} 个待办</span>
      </button>

      <span
        class="text-[11px]"
        :class="error ? 'text-[#dc2626]' : 'text-[#a1a1aa] dark:text-[#a1a1a1]'"
      >{{ statusText }}</span>

      <div class="ml-auto flex items-center gap-1">
        <input
          ref="fileInput"
          type="file"
          accept=".excalidraw,application/json"
          class="hidden"
          @change="onFile"
        />
        <Button variant="ghost" size="sm" @click="pickFile">导入</Button>
        <Button variant="ghost" size="sm" @click="exportFile">导出</Button>
        <Button variant="secondary" size="sm" :disabled="saving" @click="save">
          保存
        </Button>
      </div>
    </header>

    <div class="relative min-h-0 flex-1">
      <ExcalidrawCanvas
        ref="canvas"
        :scene="scene"
        :theme="scheme"
        @change="onChange"
      />
    </div>

    <NotePropsDialog
      v-if="propsOpen && !studyDiagram"
      heading="图属性"
      :project="project"
      :module="module"
      :todos="selectedTodos"
      :projects="projects"
      :todo-list="props.todos"
      @apply="applyProps"
      @close="propsOpen = false"
    />
  </div>
</template>
