// 把保存的 Excalidraw 场景渲染成静态 SVG，供文档内嵌图直接预览
import type { BinaryFiles } from '@excalidraw/excalidraw/types'

interface RestoredScene {
  elements: Array<{ isDeleted?: boolean }>
  appState: Record<string, unknown>
  files?: Record<string, unknown>
}

interface ExcalidrawRenderModule {
  restore: (data: unknown, localAppState: null, localElements: null) => RestoredScene
  exportToSvg: (options: {
    elements: unknown[]
    appState: Record<string, unknown>
    files: BinaryFiles
    exportPadding?: number
  }) => Promise<SVGSVGElement>
}

let modulePromise: Promise<ExcalidrawRenderModule> | null = null

function loadModule(): Promise<ExcalidrawRenderModule> {
  if (!modulePromise) {
    modulePromise = import('@excalidraw/excalidraw').then(
      (module) => module as unknown as ExcalidrawRenderModule
    )
  }
  return modulePromise
}

export function parseSceneJson(scene: string): Record<string, unknown> {
  const parsed: unknown = JSON.parse(scene || '{}')
  if (!parsed || typeof parsed !== 'object' || Array.isArray(parsed)
    || !Array.isArray((parsed as { elements?: unknown }).elements)) {
    throw new Error('不是有效的 Excalidraw 场景')
  }
  return parsed as Record<string, unknown>
}

export async function renderSceneToSvg(scene: string): Promise<SVGSVGElement> {
  const raw = parseSceneJson(scene)
  const module = await loadModule()
  const restored = module.restore(raw, null, null)
  const elements = restored.elements.filter((element) => !element.isDeleted)
  if (!elements.length) throw new Error('图里还没有内容')
  const appState = restored.appState ?? {}
  const background = typeof appState.viewBackgroundColor === 'string'
    && appState.viewBackgroundColor.trim()
    ? appState.viewBackgroundColor
    : '#ffffff'
  const svg = await module.exportToSvg({
    elements,
    appState: {
      exportBackground: true,
      viewBackgroundColor: background,
      exportScale: 1
    },
    files: (restored.files ?? {}) as BinaryFiles,
    exportPadding: 16
  })
  svg.classList.add('ws-excalidraw-svg')
  svg.setAttribute('role', 'img')
  return svg
}
