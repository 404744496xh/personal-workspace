// 文档中的 Excalidraw 内嵌块：引用已保存的图（按 name 或标题）或直接贴入 .excalidraw JSON
import { ApiError } from '../../shared/api'
import { messageOf } from '../../shared/utils'
import { getDiagram, listDiagrams } from '../diagrams/api'
import { renderSceneToSvg } from '../diagrams/renderScene'
import type { Diagram, DiagramPurpose, DiagramSummary } from '../diagrams/types'

export const EXCALIDRAW_LANGUAGE = 'excalidraw'

const FENCE = '```'

export function buildExcalidrawFence(source: string): string {
  return `${FENCE}${EXCALIDRAW_LANGUAGE}\n${source.trim()}\n${FENCE}\n`
}

interface RenderResult {
  title: string
  svg: SVGSVGElement
  diagramName: string | null
}

export class ExcalidrawEmbedRenderer {
  private cache = new Map<string, Promise<RenderResult>>()
  private diagramIndex: Promise<DiagramSummary[]> | null = null
  private readonly onOpenDiagram: (name: string) => void
  private readonly purpose: DiagramPurpose

  constructor(options: { onOpenDiagram: (name: string) => void; purpose?: DiagramPurpose }) {
    this.onOpenDiagram = options.onOpenDiagram
    this.purpose = options.purpose ?? 'work'
  }

  reset(): void {
    this.cache.clear()
    this.diagramIndex = null
  }

  /** Vditor customRenders 回调：IR 模式传单个 preview，预览模式传整个预览根节点 */
  renderElement(element: HTMLElement): void {
    if (element.classList.contains('language-excalidraw')) {
      this.renderCodeBlock(element, false)
      return
    }
    if (element.classList.contains('vditor-ir__preview')) {
      this.renderPreviewPanel(element, false)
      return
    }
    element.querySelectorAll<HTMLElement>('.vditor-ir__preview').forEach((panel) => {
      if (panel.querySelector('.language-excalidraw, .ws-excalidraw-embed')) {
        this.renderPreviewPanel(panel, false)
      }
    })
    element.querySelectorAll<HTMLElement>('.language-excalidraw').forEach((code) => {
      this.renderCodeBlock(code, false)
    })
  }

  /** 图保存或主题切换后，重新渲染编辑区内的所有内嵌块 */
  rerenderAll(root: HTMLElement): void {
    this.reset()
    root.querySelectorAll<HTMLElement>('.vditor-ir__preview').forEach((panel) => {
      if (panel.querySelector('.language-excalidraw, .ws-excalidraw-embed')) {
        this.renderPreviewPanel(panel, true)
      }
    })
    root.querySelectorAll<HTMLElement>('.vditor-preview .language-excalidraw, .vditor-preview .ws-excalidraw-embed')
      .forEach((code) => {
        const target = code.closest<HTMLElement>('.language-excalidraw') ?? code
        this.renderCodeBlock(target, true)
      })
  }

  private sourceOf(panel: HTMLElement): string {
    const existing = panel.querySelector<HTMLElement>('.ws-excalidraw-embed')
    if (existing?.dataset.source !== undefined) return existing.dataset.source
    if (panel.dataset.excalidrawSource !== undefined) return panel.dataset.excalidrawSource
    const code = panel.querySelector<HTMLElement>('.language-excalidraw')
    return (code?.textContent ?? '').trim()
  }

  private renderPreviewPanel(panel: HTMLElement, force: boolean): void {
    const source = this.sourceOf(panel)
    if (!source) {
      panel.innerHTML = '<div class="ws-excalidraw-embed ws-excalidraw-embed--error" contenteditable="false">' +
        'Excalidraw 图内容为空</div>'
      return
    }
    const existing = panel.querySelector<HTMLElement>('.ws-excalidraw-embed')
    if (!force && existing?.dataset.renderedSource === source) return
    panel.dataset.excalidrawSource = source
    panel.setAttribute('data-render', '1')
    const wrapper = this.renderWrapper(source, panel)
    panel.replaceChildren(wrapper)
  }

  private renderCodeBlock(code: HTMLElement, force: boolean): void {
    const source = code.dataset.excalidrawSource ?? this.sourceOf(code)
    if (!source) return
    const existing = code.querySelector<HTMLElement>('.ws-excalidraw-embed')
    if (!force && existing?.dataset.renderedSource === source) return
    code.dataset.excalidrawSource = source
    const wrapper = this.renderWrapper(source, code)
    code.replaceChildren(wrapper)
  }

  private renderWrapper(source: string, host: HTMLElement): HTMLElement {
    const wrapper = document.createElement('div')
    wrapper.className = 'ws-excalidraw-embed'
    wrapper.contentEditable = 'false'
    wrapper.dataset.source = source
    wrapper.innerHTML = `
      <div class="ws-excalidraw-embed__head">
        <span class="ws-excalidraw-embed__badge">图</span>
        <span class="ws-excalidraw-embed__title">Excalidraw</span>
        <span class="ws-excalidraw-embed__spacer"></span>
        <span class="ws-excalidraw-embed__state">渲染中…</span>
      </div>
      <div class="ws-excalidraw-embed__canvas"></div>
    `
    const token = `${Date.now()}-${Math.random()}`
    wrapper.dataset.token = token
    const cached = this.cache.get(source)
    const pending = cached ?? this.resolve(source)
    if (!cached) this.cache.set(source, pending)
    const editSource = (): void => {
      // 让 Vditor 自己把光标落到 marker--pre 源码，保留它的展开逻辑
      const panel = host.classList.contains('vditor-ir__preview')
        ? host
        : host.closest<HTMLElement>('.vditor-ir__preview')
      panel?.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
    }

    void pending.then((result) => {
      if (!wrapper.isConnected || wrapper.dataset.token !== token) return
      wrapper.dataset.renderedSource = source
      wrapper.querySelector<HTMLElement>('.ws-excalidraw-embed__title')!.textContent = result.title
      wrapper.querySelector<HTMLElement>('.ws-excalidraw-embed__state')?.remove()
      const head = wrapper.querySelector<HTMLElement>('.ws-excalidraw-embed__head')!
      if (result.diagramName) {
        const diagramName = result.diagramName
        const openButton = this.buildAction('打开编辑', '在编辑器里修改这张图', () => {
          this.onOpenDiagram(diagramName)
        })
        openButton.dataset.action = 'open'
        head.appendChild(openButton)
      }
      const sourceButton = this.buildAction('源码', '回到代码块源码', editSource)
      sourceButton.dataset.action = 'source'
      head.appendChild(sourceButton)
      const canvas = wrapper.querySelector<HTMLElement>('.ws-excalidraw-embed__canvas')!
      // 同一张图可能被多个内嵌块共用缓存，必须克隆节点，不能复用同一个 SVG 元素
      canvas.appendChild(result.svg.cloneNode(true))
      if (result.diagramName) {
        const diagramName = result.diagramName
        wrapper.addEventListener('click', (event) => {
          const target = event.target as HTMLElement | null
          if (!target?.closest('.ws-excalidraw-embed__canvas')) return
          event.preventDefault()
          event.stopPropagation()
          this.onOpenDiagram(diagramName)
        })
      }
    }).catch((error) => {
      this.cache.delete(source)
      if (!wrapper.isConnected || wrapper.dataset.token !== token) return
      wrapper.classList.add('ws-excalidraw-embed--error')
      wrapper.dataset.renderedSource = source
      wrapper.querySelector<HTMLElement>('.ws-excalidraw-embed__title')!.textContent = 'Excalidraw'
      const state = wrapper.querySelector<HTMLElement>('.ws-excalidraw-embed__state')
      if (state) state.textContent = messageOf(error)
      wrapper.querySelector<HTMLElement>('.ws-excalidraw-embed__canvas')?.remove()
      const head = wrapper.querySelector<HTMLElement>('.ws-excalidraw-embed__head')!
      const sourceButton = this.buildAction('源码', '编辑代码块源码', editSource)
      sourceButton.dataset.action = 'source'
      head.appendChild(sourceButton)
    })
    return wrapper
  }

  private buildAction(label: string, title: string, onClick: () => void): HTMLButtonElement {
    const button = document.createElement('button')
    button.type = 'button'
    button.className = 'ws-excalidraw-embed__action'
    button.textContent = label
    button.title = title
    button.addEventListener('click', (event) => {
      event.preventDefault()
      event.stopPropagation()
      onClick()
    })
    return button
  }

  private async resolve(source: string): Promise<RenderResult> {
    const trimmed = source.trim()
    if (!trimmed) throw new Error('Excalidraw 图内容为空')
    if (trimmed.startsWith('{')) {
      const svg = await renderSceneToSvg(trimmed)
      return { title: '内嵌 Excalidraw 图', svg, diagramName: null }
    }
    let diagram: Diagram | null = null
    try {
      diagram = await getDiagram(trimmed)
    } catch (error) {
      if (error instanceof ApiError && error.status !== 404) throw error
      const summaries = await this.loadDiagramIndex()
      const match = summaries.find((item) => item.title.trim() === trimmed)
      if (!match) throw new Error(`找不到图：${trimmed}`)
      diagram = await getDiagram(match.name)
    }
    const svg = await renderSceneToSvg(diagram.scene)
    return { title: diagram.title, svg, diagramName: diagram.name }
  }

  private loadDiagramIndex(): Promise<DiagramSummary[]> {
    if (!this.diagramIndex) this.diagramIndex = listDiagrams({ purpose: this.purpose })
    return this.diagramIndex
  }
}
