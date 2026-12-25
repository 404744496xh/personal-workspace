<script setup lang="ts">
import { computed, onActivated, onBeforeUnmount, onDeactivated, ref } from 'vue'
import { ApiError } from '../../../shared/api'
import Button from '../../../shared/components/ui/Button.vue'
import CodeArea from '../components/CodeArea.vue'
import CopyButton from '../components/CopyButton.vue'
import { recognizeScreenshot } from '../api'
import { textStats } from '../lib/text'

const MAX_FILE_BYTES = 20 * 1024 * 1024
const MAX_EDGE = 4096
const UPSCALE_LIMIT = 2000

interface DecodedImage {
  source: CanvasImageSource
  width: number
  height: number
  release: () => void
}

const imageUrl = ref('')
const imageMeta = ref('')
const text = ref('')
const error = ref('')
const busy = ref(false)
const scanned = ref(false)
const dragging = ref(false)
const fileInput = ref<HTMLInputElement | null>(null)

let dragDepth = 0
let requestSeq = 0
let pasteBound = false

const canCapture = typeof navigator !== 'undefined'
  && typeof navigator.mediaDevices?.getDisplayMedia === 'function'

const resultStats = computed(() => {
  if (!text.value) return ''
  const stats = textStats(text.value)
  return `${stats.lines} 行 · ${stats.characters} 字符`
})

async function decodeImageBlob(blob: Blob): Promise<DecodedImage> {
  if (typeof createImageBitmap === 'function') {
    try {
      const bitmap = await createImageBitmap(blob)
      return {
        source: bitmap,
        width: bitmap.width,
        height: bitmap.height,
        release: () => bitmap.close()
      }
    } catch {
      // 个别格式无法直接 decode，回退到 HTMLImageElement 再试一次。
    }
  }
  const objectUrl = URL.createObjectURL(blob)
  try {
    const image = new Image()
    await new Promise<void>((resolve, reject) => {
      image.onload = () => resolve()
      image.onerror = () => reject(new Error('image decode failed'))
      image.src = objectUrl
    })
    return {
      source: image,
      width: image.naturalWidth,
      height: image.naturalHeight,
      release: () => URL.revokeObjectURL(objectUrl)
    }
  } catch (err) {
    URL.revokeObjectURL(objectUrl)
    throw err
  }
}

function drawPrepared(
  source: CanvasImageSource,
  width: number,
  height: number
): { canvas: HTMLCanvasElement; scale: number } {
  let scale = 1
  const maxSide = Math.max(width, height)
  // 小字号截图先放大 2 倍再交给 Windows OCR，识别率高很多。
  if (maxSide <= UPSCALE_LIMIT) scale = 2
  if (maxSide * scale > MAX_EDGE) scale = MAX_EDGE / maxSide
  const canvas = document.createElement('canvas')
  canvas.width = Math.max(1, Math.round(width * scale))
  canvas.height = Math.max(1, Math.round(height * scale))
  const context = canvas.getContext('2d')
  if (!context) throw new Error('canvas unavailable')
  context.imageSmoothingEnabled = true
  context.imageSmoothingQuality = 'high'
  context.fillStyle = '#ffffff'
  context.fillRect(0, 0, canvas.width, canvas.height)
  context.drawImage(source, 0, 0, canvas.width, canvas.height)
  return { canvas, scale }
}

function applyPrepared(
  canvas: HTMLCanvasElement,
  scale: number,
  width: number,
  height: number
): void {
  const dataUrl = canvas.toDataURL('image/png')
  const sizeText = `${width} × ${height}`
  const ratio = Math.round(scale * 10) / 10
  if (ratio > 1.05) imageMeta.value = `${sizeText} · 放大 ${ratio} 倍识别`
  else if (ratio < 0.95) imageMeta.value = `${sizeText} · 缩小识别`
  else imageMeta.value = sizeText
  imageUrl.value = dataUrl
  void runOcr(dataUrl)
}

async function runOcr(dataUrl: string): Promise<void> {
  const seq = ++requestSeq
  busy.value = true
  error.value = ''
  scanned.value = false
  text.value = ''
  try {
    const result = await recognizeScreenshot(dataUrl)
    if (seq !== requestSeq) return
    text.value = result.text
    scanned.value = true
  } catch (err) {
    if (seq !== requestSeq) return
    error.value = err instanceof ApiError ? err.message : '识别失败，请稍后重试'
    scanned.value = true
  } finally {
    if (seq === requestSeq) busy.value = false
  }
}

async function loadBlob(blob: Blob): Promise<void> {
  if (blob.type && !blob.type.startsWith('image/')) {
    error.value = '请选择图片文件'
    return
  }
  if (blob.size > MAX_FILE_BYTES) {
    error.value = '图片超过 20MB，请压缩或裁剪后重试'
    return
  }
  error.value = ''
  let decoded: DecodedImage
  try {
    decoded = await decodeImageBlob(blob)
  } catch {
    error.value = '无法读取该图片，请更换 PNG / JPEG 等常见格式'
    return
  }
  try {
    if (!decoded.width || !decoded.height) throw new Error('empty image')
    const { canvas, scale } = drawPrepared(decoded.source, decoded.width, decoded.height)
    applyPrepared(canvas, scale, decoded.width, decoded.height)
  } catch {
    error.value = '图片处理失败，请更换图片重试'
  } finally {
    decoded.release()
  }
}

function clearAll(): void {
  requestSeq += 1
  busy.value = false
  imageUrl.value = ''
  imageMeta.value = ''
  text.value = ''
  error.value = ''
  scanned.value = false
  if (fileInput.value) fileInput.value.value = ''
}

function clearResult(): void {
  text.value = ''
  scanned.value = false
}

function openFilePicker(): void {
  fileInput.value?.click()
}

function handleFileChange(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (file) void loadBlob(file)
}

async function pasteFromClipboard(): Promise<void> {
  const clipboard = navigator.clipboard
  if (!clipboard || typeof clipboard.read !== 'function') {
    error.value = '当前浏览器不支持读取剪贴板，请直接按 Ctrl+V 粘贴截图'
    return
  }
  try {
    const items = await clipboard.read()
    for (const item of items) {
      const type = item.types.find((candidate) => candidate.startsWith('image/'))
      if (!type) continue
      const blob = await item.getType(type)
      await loadBlob(blob)
      return
    }
    error.value = '剪贴板里没有图片，请先截图或复制图片'
  } catch {
    error.value = '无法读取剪贴板，请直接按 Ctrl+V 粘贴截图'
  }
}

async function captureScreen(): Promise<void> {
  if (!canCapture) {
    error.value = '当前浏览器不支持屏幕截图，请系统截图后按 Ctrl+V 粘贴'
    return
  }
  let stream: MediaStream
  try {
    stream = await navigator.mediaDevices.getDisplayMedia({ video: true, audio: false })
  } catch (err) {
    if (err instanceof DOMException && (err.name === 'NotAllowedError' || err.name === 'AbortError')) return
    error.value = '无法获取屏幕画面，请检查浏览器屏幕共享权限'
    return
  }
  const video = document.createElement('video')
  video.muted = true
  video.playsInline = true
  video.srcObject = stream
  try {
    await new Promise<void>((resolve, reject) => {
      const timer = window.setTimeout(() => reject(new Error('video timeout')), 6000)
      video.onloadeddata = () => {
        window.clearTimeout(timer)
        resolve()
      }
      video.onerror = () => {
        window.clearTimeout(timer)
        reject(new Error('video error'))
      }
    })
    await video.play().catch(() => undefined)
    if (!video.videoWidth || !video.videoHeight) throw new Error('empty video')
    await new Promise<void>((resolve) => {
      requestAnimationFrame(() => requestAnimationFrame(() => resolve()))
    })
    const { canvas, scale } = drawPrepared(video, video.videoWidth, video.videoHeight)
    applyPrepared(canvas, scale, video.videoWidth, video.videoHeight)
  } catch {
    error.value = '屏幕截图失败，请改用粘贴或选择图片'
  } finally {
    video.pause()
    video.srcObject = null
    stream.getTracks().forEach((track) => track.stop())
  }
}

function hasFiles(event: DragEvent): boolean {
  return Array.from(event.dataTransfer?.types ?? []).includes('Files')
}

function handleDragEnter(event: DragEvent): void {
  if (!hasFiles(event)) return
  dragDepth += 1
  dragging.value = true
}

function handleDragOver(event: DragEvent): void {
  if (!hasFiles(event)) return
  event.preventDefault()
  if (event.dataTransfer) event.dataTransfer.dropEffect = 'copy'
}

function handleDragLeave(): void {
  dragDepth = Math.max(0, dragDepth - 1)
  if (dragDepth === 0) dragging.value = false
}

function handleDrop(event: DragEvent): void {
  dragDepth = 0
  dragging.value = false
  const files = Array.from(event.dataTransfer?.files ?? [])
  const file = files.find((item) => item.type.startsWith('image/')) ?? files[0]
  if (!file) {
    error.value = '请拖入图片文件'
    return
  }
  void loadBlob(file)
}

function isEditableTarget(target: EventTarget | null): boolean {
  const element = target as HTMLElement | null
  if (!element) return false
  return element.tagName === 'INPUT'
    || element.tagName === 'TEXTAREA'
    || element.isContentEditable
}

function handleWindowPaste(event: ClipboardEvent): void {
  const items = event.clipboardData?.items
  if (!items) return
  const list = Array.from(items)
  const hasText = list.some((item) => item.type === 'text/plain')
  if (hasText && isEditableTarget(event.target)) return
  const imageItem = list.find((item) => item.type.startsWith('image/'))
  if (!imageItem) return
  const file = imageItem.getAsFile()
  if (!file) return
  event.preventDefault()
  void loadBlob(file)
}

function bindPaste(): void {
  if (pasteBound) return
  window.addEventListener('paste', handleWindowPaste)
  pasteBound = true
}

function unbindPaste(): void {
  if (!pasteBound) return
  window.removeEventListener('paste', handleWindowPaste)
  pasteBound = false
}

onActivated(bindPaste)

onDeactivated(unbindPaste)

onBeforeUnmount(() => {
  unbindPaste()
  requestSeq += 1
})
</script>

<template>
  <div
    class="flex flex-col gap-4"
    @dragenter.prevent="handleDragEnter"
    @dragover.prevent="handleDragOver"
    @dragleave.prevent="handleDragLeave"
    @drop.prevent="handleDrop"
  >
    <div class="flex flex-wrap items-center gap-2">
      <Button
        variant="primary"
        :title="canCapture ? '选择屏幕、窗口或浏览器标签页截图' : '当前浏览器不支持屏幕截图'"
        @click="captureScreen"
      >
        截取屏幕
      </Button>
      <Button @click="pasteFromClipboard">粘贴截图</Button>
      <Button @click="openFilePicker">选择图片</Button>
      <span class="ml-auto hidden text-[11.5px] text-[#52525b] sm:inline dark:text-[#a1a1a1]">
        系统截图后可直接按 Ctrl+V 粘贴
      </span>
      <input
        ref="fileInput"
        type="file"
        accept="image/*"
        class="hidden"
        @change="handleFileChange"
      >
    </div>

    <div
      v-if="error"
      class="flex items-start justify-between gap-3 rounded-lg border border-[#dc2626]/25 bg-[#dc2626]/[0.04] px-3 py-2 text-[12.5px] leading-relaxed text-[#dc2626] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.06] dark:text-[#f87171]"
      role="alert"
    >
      <span>{{ error }}</span>
      <button
        type="button"
        class="shrink-0 rounded px-1 text-[11px] opacity-70 transition-opacity hover:opacity-100"
        aria-label="关闭提示"
        @click="error = ''"
      >
        关闭
      </button>
    </div>

    <div class="grid gap-4 lg:grid-cols-2">
      <div class="flex min-w-0 flex-col gap-1.5">
        <div class="flex min-h-6 items-center justify-between gap-2">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">截图</span>
          <div class="flex flex-wrap items-center justify-end gap-1.5">
            <span v-if="imageMeta" class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">{{ imageMeta }}</span>
            <Button size="sm" :disabled="!imageUrl && !text && !error" @click="clearAll">清空</Button>
          </div>
        </div>
        <div
          class="flex min-h-[280px] items-center justify-center overflow-hidden rounded-lg border transition-colors duration-200"
          :class="dragging
            ? 'border-[#18181b]/35 bg-black/[0.04] dark:border-white/30 dark:bg-white/[0.06]'
            : imageUrl
              ? 'border-black/[0.08] dark:border-white/10'
              : 'border-dashed border-black/[0.12] bg-black/[0.015] dark:border-white/15 dark:bg-white/[0.02]'"
        >
          <div v-if="!imageUrl" class="flex w-full flex-col items-center justify-center gap-2 px-4 py-10 text-center">
            <svg class="h-8 w-8 text-black/25 dark:text-white/25" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3.5" y="4.5" width="17" height="15" rx="2.5" stroke="currentColor" stroke-width="1.4" />
              <circle cx="9" cy="10" r="1.6" stroke="currentColor" stroke-width="1.3" />
              <path d="M4.5 17l4.8-4.6 3.4 3.2 2.4-2.2 4.4 3.8" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            <span class="text-[13px] font-medium text-[#18181b] dark:text-[#ededed]">粘贴、拖入或选择截图</span>
            <span class="text-[11.5px] text-[#52525b] dark:text-[#a1a1a1]">支持 PNG / JPEG / BMP / GIF，最大 20MB</span>
            <span class="text-[11px] text-[#52525b]/80 dark:text-[#a1a1a1]/80">
              也可系统截图（Win+Shift+S）后按 Ctrl+V，或点击「截取屏幕」
            </span>
          </div>
          <div v-else class="relative flex w-full items-center justify-center bg-black/[0.02] p-2 dark:bg-white/[0.02]">
            <img
              :src="imageUrl"
              alt="待识别截图预览"
              class="max-h-[360px] w-auto max-w-full rounded-md object-contain"
            >
            <div
              v-if="busy"
              class="absolute inset-0 flex flex-col items-center justify-center gap-2 bg-white/70 backdrop-blur-[1px] dark:bg-[#111111]/70"
            >
              <span class="h-5 w-5 animate-spin rounded-full border-2 border-black/20 border-t-black/70 dark:border-white/20 dark:border-t-white/80"></span>
              <span class="text-[12px] font-medium text-[#18181b] dark:text-[#ededed]">正在识别文字…</span>
            </div>
          </div>
        </div>
      </div>

      <div class="flex min-w-0 flex-col gap-1.5">
        <div class="flex min-h-6 items-center justify-between gap-2">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">识别结果</span>
          <div class="flex flex-wrap items-center justify-end gap-1.5">
            <span v-if="!busy && scanned && !error && !text" class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
              未识别到文字
            </span>
            <span v-if="resultStats" class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">{{ resultStats }}</span>
            <CopyButton :text="text" label="复制" />
            <Button size="sm" :disabled="!text" @click="clearResult">清空</Button>
          </div>
        </div>
        <CodeArea
          v-model="text"
          :placeholder="busy ? '正在识别文字…' : '识别出的文字会显示在这里，可直接修改'"
          height-class="min-h-[280px]"
          :mono="false"
        />
      </div>
    </div>

    <p class="text-[11.5px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
      使用 Windows 本机 OCR 识别，图片只发送到本机工作台服务，不会上传云端；小尺寸截图会自动放大 2 倍后再识别。系统截图（
      <kbd class="rounded border border-black/10 px-1 py-px font-mono text-[10.5px] dark:border-white/15">Win</kbd> +
      <kbd class="rounded border border-black/10 px-1 py-px font-mono text-[10.5px] dark:border-white/15">Shift</kbd> +
      <kbd class="rounded border border-black/10 px-1 py-px font-mono text-[10.5px] dark:border-white/15">S</kbd>
      ）后可直接按 <kbd class="rounded border border-black/10 px-1 py-px font-mono text-[10.5px] dark:border-white/15">Ctrl</kbd> +
      <kbd class="rounded border border-black/10 px-1 py-px font-mono text-[10.5px] dark:border-white/15">V</kbd> 粘贴。
    </p>
  </div>
</template>
