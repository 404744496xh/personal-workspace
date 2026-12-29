<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import Button from '../../shared/components/ui/Button.vue'
import ExcalidrawCanvas from '../diagrams/ExcalidrawCanvas.vue'
import { scheme } from '../../shared/theme'
import { messageOf } from '../../shared/utils'

const props = defineProps<{
  fileName: string
  title: string
  scene: string
  save: (scene: string) => Promise<boolean>
  active?: boolean
}>()

const emit = defineEmits<{ close: [] }>()

const canvas = ref<InstanceType<typeof ExcalidrawCanvas> | null>(null)
const dirty = ref(false)
const saving = ref(false)
const error = ref('')
const savedAt = ref('')
let timer: number | undefined

const statusText = computed(() => {
  if (saving.value) return '保存中…'
  if (error.value) return `保存失败：${error.value}`
  if (dirty.value) return '有未保存修改'
  return savedAt.value ? `已保存 ${savedAt.value}` : '已加载'
})

function schedule(): void {
  window.clearTimeout(timer)
  timer = window.setTimeout(() => {
    void saveNow()
  }, 900)
}

function onChange(): void {
  dirty.value = true
  error.value = ''
  schedule()
}

async function saveNow(): Promise<boolean> {
  window.clearTimeout(timer)
  timer = undefined
  if (!dirty.value || !canvas.value) return true
  if (saving.value) return false
  saving.value = true
  error.value = ''
  try {
    const nextScene = await canvas.value.exportScene()
    const ok = await props.save(nextScene)
    if (!ok) {
      error.value = '写入文件失败'
      return false
    }
    dirty.value = false
    savedAt.value = new Date().toLocaleTimeString('zh-CN', {
      hour: '2-digit',
      minute: '2-digit'
    })
    return true
  } catch (err) {
    error.value = messageOf(err)
    return false
  } finally {
    saving.value = false
  }
}

function isDirty(): boolean {
  return dirty.value
}

async function requestClose(): Promise<void> {
  if (dirty.value) {
    const ok = await saveNow()
    if (!ok || dirty.value) return
  }
  emit('close')
}

function onKeydown(event: KeyboardEvent): void {
  if (props.active === false) return
  if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
    event.preventDefault()
    void saveNow()
  }
}

defineExpose({ save: saveNow, isDirty })

onMounted(() => {
  window.addEventListener('keydown', onKeydown)
})

onBeforeUnmount(() => {
  window.clearTimeout(timer)
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <div
    class="local-diagram-editor relative flex min-h-0 flex-1 flex-col overflow-hidden rounded-xl border border-black/[0.08] bg-white dark:border-white/[0.08] dark:bg-[#111111]"
  >
    <header
      class="flex flex-wrap items-center gap-2 border-b border-black/[0.06] px-3 py-2 dark:border-white/[0.08]"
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
      <span class="min-w-0 truncate text-[13px] font-semibold" :title="fileName">{{ fileName }}</span>
      <span
        class="text-[11px]"
        :class="error ? 'text-[#dc2626]' : 'text-[#71717a] dark:text-[#a1a1a1]'"
        role="status"
      >{{ statusText }}</span>
      <div class="ml-auto flex items-center gap-1.5">
        <Button variant="primary" size="sm" :disabled="saving" @click="saveNow">
          {{ saving ? '保存中…' : '保存' }}
        </Button>
      </div>
    </header>
    <div class="relative min-h-0 flex-1">
      <ExcalidrawCanvas ref="canvas" :scene="scene" :theme="scheme" @change="onChange" />
    </div>
  </div>
</template>
