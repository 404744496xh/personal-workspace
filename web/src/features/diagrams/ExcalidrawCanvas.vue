<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import type { ExcalidrawImperativeAPI } from '@excalidraw/excalidraw/types'
import type { BinaryFiles } from '@excalidraw/excalidraw/types'
import type { ExcalidrawElement } from '@excalidraw/excalidraw/element/types'
import type { Root } from 'react-dom/client'

const props = defineProps<{
  scene: string
  theme: 'light' | 'dark'
}>()

const emit = defineEmits<{
  change: []
}>()

const host = ref<HTMLDivElement | null>(null)
let api: ExcalidrawImperativeAPI | null = null
let root: Root | null = null
// 初始渲染也会触发 onChange，只有用户真正操作过才算改动
let interacted = false

function markInteracted(): void {
  interacted = true
}

function parseScene(): {
  elements: readonly ExcalidrawElement[]
  appState: Record<string, unknown>
  files: BinaryFiles
} {
  try {
    const data = JSON.parse(props.scene || '{}')
    return {
      elements: Array.isArray(data.elements) ? data.elements : [],
      // 只保留和展示相关的状态，避免把编辑器内部临时字段带回来
      appState: {
        viewBackgroundColor: data.appState?.viewBackgroundColor,
        gridSize: data.appState?.gridSize,
        currentItemStrokeColor: data.appState?.currentItemStrokeColor
      },
      files: data.files && typeof data.files === 'object' ? data.files : {}
    }
  } catch {
    return { elements: [], appState: {}, files: {} }
  }
}

async function exportScene(): Promise<string> {
  if (!api) return props.scene
  const [{ serializeAsJSON }] = await Promise.all([
    import('@excalidraw/excalidraw')
  ])
  return serializeAsJSON(api.getSceneElements(), api.getAppState(), api.getFiles(), 'database')
}

async function importScene(raw: string): Promise<void> {
  if (!api) return
  const [{ restore }] = await Promise.all([import('@excalidraw/excalidraw')])
  const parsed = JSON.parse(raw)
  const restored = restore(parsed, null, null)
  api.updateScene({ elements: restored.elements, appState: restored.appState })
  if (restored.files && Object.keys(restored.files).length) {
    api.addFiles(Object.values(restored.files))
  }
  api.scrollToContent(restored.elements, { fitToContent: true })
  emit('change')
}

defineExpose({ exportScene, importScene })

onMounted(async () => {
  if (!host.value) return
  const [{ createElement }, { createRoot }, { Excalidraw }] = await Promise.all([
    import('react'),
    import('react-dom/client'),
    import('@excalidraw/excalidraw')
  ])
  await import('@excalidraw/excalidraw/index.css')

  const initial = parseScene()
  root = createRoot(host.value)
  root.render(
    createElement(Excalidraw as never, {
      initialData: {
        elements: initial.elements,
        appState: initial.appState,
        files: initial.files,
        scrollToContent: true
      },
      theme: props.theme,
      langCode: 'zh-CN',
      UIOptions: {
        canvasActions: {
          loadScene: false,
          saveToActiveFile: false,
          export: false,
          saveAsImage: false
        }
      },
      excalidrawAPI: (value: ExcalidrawImperativeAPI) => {
        api = value
      },
      onChange: () => {
        if (interacted) emit('change')
      }
    } as never)
  )

  host.value.addEventListener('pointerdown', markInteracted, true)
  host.value.addEventListener('keydown', markInteracted, true)
})

watch(
  () => props.theme,
  (theme) => {
    api?.updateScene({ appState: { theme } })
  }
)

onBeforeUnmount(() => {
  api = null
  root?.unmount()
  root = null
})
</script>

<template>
  <div ref="host" class="h-full w-full"></div>
</template>
