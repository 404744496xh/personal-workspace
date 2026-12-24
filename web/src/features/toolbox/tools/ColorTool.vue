<script setup lang="ts">
import { computed, ref } from 'vue'
import CopyButton from '../components/CopyButton.vue'
import SegmentedTabs from '../components/SegmentedTabs.vue'
import {
  contrastRatio,
  hslToCss,
  hslToRgb,
  parseHexColor,
  rgbToCss,
  rgbToHex,
  rgbToHsl
} from '../lib/web'
import type { Rgb } from '../lib/web'

const mode = ref<'hex' | 'rgb' | 'hsl'>('hex')
const modeOptions = [
  { value: 'hex', label: 'HEX' },
  { value: 'rgb', label: 'RGB' },
  { value: 'hsl', label: 'HSL' }
]

const hexInput = ref('#18181b')
const red = ref(24)
const green = ref(24)
const blue = ref(27)
const hue = ref(240)
const saturation = ref(5)
const lightness = ref(10)
const error = ref('')
const rgb = ref<Rgb>({ r: 24, g: 24, b: 27 })

const hex = computed(() => rgbToHex(rgb.value))
const rgbCss = computed(() => rgbToCss(rgb.value))
const hslCss = computed(() => hslToCss(rgbToHsl(rgb.value)))
const whiteContrast = computed(() => contrastRatio(rgb.value, { r: 255, g: 255, b: 255 }))
const blackContrast = computed(() => contrastRatio(rgb.value, { r: 0, g: 0, b: 0 }))

function populateFields(value: Rgb): void {
  hexInput.value = rgbToHex(value)
  red.value = value.r
  green.value = value.g
  blue.value = value.b
  const hsl = rgbToHsl(value)
  hue.value = Math.round(hsl.h)
  saturation.value = Math.round(hsl.s)
  lightness.value = Math.round(hsl.l)
}

function setMode(next: string): void {
  mode.value = next as 'hex' | 'rgb' | 'hsl'
  populateFields(rgb.value)
  error.value = ''
}

const modeModel = computed({
  get: () => mode.value,
  set: (value: string) => setMode(value)
})

function onHexInput(): void {
  try {
    const value = parseHexColor(hexInput.value)
    rgb.value = value
    red.value = value.r
    green.value = value.g
    blue.value = value.b
    const hsl = rgbToHsl(value)
    hue.value = Math.round(hsl.h)
    saturation.value = Math.round(hsl.s)
    lightness.value = Math.round(hsl.l)
    error.value = ''
  } catch (err) {
    error.value = err instanceof Error ? err.message : '无效的 HEX 颜色'
  }
}

function onRgbInput(): void {
  const values = [red.value, green.value, blue.value].map(Number)
  if (values.some((value) => !Number.isInteger(value) || value < 0 || value > 255)) {
    error.value = 'RGB 通道需为 0–255 的整数'
    return
  }
  const value: Rgb = { r: values[0], g: values[1], b: values[2] }
  rgb.value = value
  hexInput.value = rgbToHex(value)
  const hsl = rgbToHsl(value)
  hue.value = Math.round(hsl.h)
  saturation.value = Math.round(hsl.s)
  lightness.value = Math.round(hsl.l)
  error.value = ''
}

function onHslInput(): void {
  const h = Number(hue.value)
  const s = Number(saturation.value)
  const l = Number(lightness.value)
  if (!Number.isFinite(h) || h < 0 || h > 360) {
    error.value = '色相 H 需在 0–360 之间'
    return
  }
  if (!Number.isFinite(s) || s < 0 || s > 100 || !Number.isFinite(l) || l < 0 || l > 100) {
    error.value = '饱和度 S 与亮度 L 需在 0–100 之间'
    return
  }
  const value = hslToRgb({ h, s, l })
  rgb.value = value
  hexInput.value = rgbToHex(value)
  red.value = value.r
  green.value = value.g
  blue.value = value.b
  error.value = ''
}

function onPickerInput(event: Event): void {
  const value = (event.target as HTMLInputElement).value
  try {
    const parsed = parseHexColor(value)
    rgb.value = parsed
    populateFields(parsed)
    error.value = ''
  } catch (err) {
    error.value = err instanceof Error ? err.message : '无效的颜色'
  }
}

function ratioLabel(ratio: number): string {
  if (ratio >= 7) return 'AAA'
  if (ratio >= 4.5) return 'AA'
  if (ratio >= 3) return 'AA 大字'
  return '不达标'
}

const fieldClass = 'h-9 w-full rounded-lg border border-black/[0.08] bg-white px-3 font-mono text-[13px] text-[#18181b] outline-none transition-[border-color,box-shadow] duration-200 focus:border-black/20 focus:ring-[3px] focus:ring-black/10 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:focus:border-white/25 dark:focus:ring-white/10'
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-center gap-3">
      <SegmentedTabs v-model="modeModel" :options="modeOptions" label="输入颜色格式" />
      <div class="flex items-center gap-2 sm:ml-auto">
        <span class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">取色器</span>
        <input
          type="color"
          :value="hex"
          class="ws-color-input h-9 w-12 cursor-pointer rounded-lg border border-black/[0.08] bg-white p-0.5 dark:border-white/10 dark:bg-white/[0.06]"
          aria-label="选择颜色"
          @input="onPickerInput"
        >
      </div>
    </div>

    <div v-if="mode === 'hex'" class="flex flex-wrap items-end gap-3">
      <label class="flex w-[200px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">HEX（3 位或 6 位）</span>
        <input v-model="hexInput" :class="fieldClass" placeholder="#18181b" aria-label="HEX 颜色" @input="onHexInput">
      </label>
    </div>

    <div v-else-if="mode === 'rgb'" class="flex flex-wrap items-end gap-3">
      <label class="flex w-[108px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">R（0–255）</span>
        <input v-model.number="red" type="number" min="0" max="255" :class="fieldClass" aria-label="红色通道" @input="onRgbInput">
      </label>
      <label class="flex w-[108px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">G（0–255）</span>
        <input v-model.number="green" type="number" min="0" max="255" :class="fieldClass" aria-label="绿色通道" @input="onRgbInput">
      </label>
      <label class="flex w-[108px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">B（0–255）</span>
        <input v-model.number="blue" type="number" min="0" max="255" :class="fieldClass" aria-label="蓝色通道" @input="onRgbInput">
      </label>
    </div>

    <div v-else class="flex flex-wrap items-end gap-3">
      <label class="flex w-[120px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">H（0–360）</span>
        <input v-model.number="hue" type="number" min="0" max="360" :class="fieldClass" aria-label="色相" @input="onHslInput">
      </label>
      <label class="flex w-[120px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">S（0–100%）</span>
        <input v-model.number="saturation" type="number" min="0" max="100" :class="fieldClass" aria-label="饱和度" @input="onHslInput">
      </label>
      <label class="flex w-[120px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">L（0–100%）</span>
        <input v-model.number="lightness" type="number" min="0" max="100" :class="fieldClass" aria-label="亮度" @input="onHslInput">
      </label>
    </div>

    <p v-if="error" class="text-[12px] text-[#dc2626] dark:text-[#f87171]">{{ error }}</p>

    <div class="grid gap-4 lg:grid-cols-[220px_minmax(0,1fr)]">
      <div
        class="flex min-h-[180px] flex-col justify-end rounded-lg border border-black/[0.08] p-3 dark:border-white/10"
        :style="{ backgroundColor: hex }"
      >
        <span
          class="w-fit rounded-md px-2 py-1 font-mono text-[12px] backdrop-blur-sm"
          :style="{ backgroundColor: blackContrast > whiteContrast ? '#ffffffcc' : '#000000aa', color: blackContrast > whiteContrast ? '#18181b' : '#ffffff' }"
        >{{ hex }}</span>
      </div>

      <div class="flex flex-col gap-3">
        <div class="overflow-hidden rounded-lg border border-black/[0.08] dark:border-white/10">
          <div class="flex items-center justify-between gap-2 border-b border-black/[0.06] px-3 py-2 dark:border-white/[0.08]">
            <span class="w-[48px] text-[12px] text-[#52525b] dark:text-[#a1a1a1]">HEX</span>
            <span class="min-w-0 flex-1 font-mono text-[12.5px] break-all">{{ hex }}</span>
            <CopyButton :text="hex" icon-only />
          </div>
          <div class="flex items-center justify-between gap-2 border-b border-black/[0.06] px-3 py-2 dark:border-white/[0.08]">
            <span class="w-[48px] text-[12px] text-[#52525b] dark:text-[#a1a1a1]">RGB</span>
            <span class="min-w-0 flex-1 font-mono text-[12.5px] break-all">{{ rgbCss }}</span>
            <CopyButton :text="rgbCss" icon-only />
          </div>
          <div class="flex items-center justify-between gap-2 px-3 py-2">
            <span class="w-[48px] text-[12px] text-[#52525b] dark:text-[#a1a1a1]">HSL</span>
            <span class="min-w-0 flex-1 font-mono text-[12.5px] break-all">{{ hslCss }}</span>
            <CopyButton :text="hslCss" icon-only />
          </div>
        </div>

        <div class="grid gap-2 sm:grid-cols-2">
          <div class="flex items-center justify-between gap-2 rounded-lg border border-black/[0.08] px-3 py-2 dark:border-white/10">
            <div>
              <p class="text-[11.5px] text-[#52525b] dark:text-[#a1a1a1]">对比白色文字</p>
              <p class="font-mono text-[13px]">{{ whiteContrast.toFixed(2) }} : 1</p>
            </div>
            <span class="rounded-md bg-black/[0.05] px-1.5 py-0.5 text-[11px] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]">{{ ratioLabel(whiteContrast) }}</span>
          </div>
          <div class="flex items-center justify-between gap-2 rounded-lg border border-black/[0.08] px-3 py-2 dark:border-white/10">
            <div>
              <p class="text-[11.5px] text-[#52525b] dark:text-[#a1a1a1]">对比黑色文字</p>
              <p class="font-mono text-[13px]">{{ blackContrast.toFixed(2) }} : 1</p>
            </div>
            <span class="rounded-md bg-black/[0.05] px-1.5 py-0.5 text-[11px] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]">{{ ratioLabel(blackContrast) }}</span>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
