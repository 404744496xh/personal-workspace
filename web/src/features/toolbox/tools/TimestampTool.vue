<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref } from 'vue'
import CopyButton from '../components/CopyButton.vue'
import Button from '../../../shared/components/ui/Button.vue'
import Input from '../../../shared/components/ui/Input.vue'
import {
  formatLocalDateTime,
  formatUtcDateTime,
  localDateTimeInputToMs,
  parseTimestampToDate,
  timestampFromMs
} from '../lib/time'

const now = ref(Date.now())
let timer: ReturnType<typeof setInterval> | undefined

onMounted(() => {
  timer = setInterval(() => {
    now.value = Date.now()
  }, 1000)
})

onUnmounted(() => {
  if (timer) clearInterval(timer)
})

const nowSeconds = computed(() => Math.floor(now.value / 1000))
const nowMs = computed(() => now.value)

const timestampInput = ref(String(Math.floor(Date.now() / 1000)))
const parsed = computed<{ local: string; utc: string; iso: string; unit: string; error: string }>(() => {
  if (!timestampInput.value.trim()) return { local: '', utc: '', iso: '', unit: '', error: '' }
  try {
    const result = parseTimestampToDate(timestampInput.value)
    return {
      local: formatLocalDateTime(result.date),
      utc: formatUtcDateTime(result.date),
      iso: result.date.toISOString(),
      unit: result.unit === 's' ? '秒级时间戳（10 位）' : '毫秒级时间戳（13 位）',
      error: ''
    }
  } catch (error) {
    return { local: '', utc: '', iso: '', unit: '', error: error instanceof Error ? error.message : '时间戳无效' }
  }
})

const dateInput = ref('')
const fromDate = computed<{ seconds: string; ms: string; error: string }>(() => {
  if (!dateInput.value) return { seconds: '', ms: '', error: '' }
  try {
    const ms = localDateTimeInputToMs(dateInput.value)
    return { seconds: timestampFromMs(ms, 's'), ms: timestampFromMs(ms, 'ms'), error: '' }
  } catch (error) {
    return { seconds: '', ms: '', error: error instanceof Error ? error.message : '日期无效' }
  }
})

const fieldClass = 'h-9 w-full rounded-lg border border-black/[0.08] bg-white px-3 text-[13px] text-[#18181b] outline-none transition-[border-color,box-shadow] duration-200 focus:border-black/20 focus:ring-[3px] focus:ring-black/10 dark:border-white/10 dark:bg-white/[0.06] dark:text-[#ededed] dark:focus:border-white/25 dark:focus:ring-white/10'

function useNowTimestamp(): void {
  timestampInput.value = String(nowSeconds.value)
}

function useNowDate(): void {
  const date = new Date()
  const pad = (value: number): string => String(value).padStart(2, '0')
  dateInput.value = `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`
}
</script>

<template>
  <div class="flex flex-col gap-5">
    <section class="rounded-lg border border-black/[0.08] p-3.5 dark:border-white/10">
      <div class="mb-3 flex flex-wrap items-center justify-between gap-2">
        <h3 class="text-[13px] font-semibold">当前时间</h3>
        <span class="text-[11.5px] text-[#52525b] dark:text-[#a1a1a1]">每秒更新</span>
      </div>
      <div class="grid gap-3 sm:grid-cols-2">
        <div class="flex items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.04]">
          <div class="min-w-0">
            <p class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">Unix 秒</p>
            <p class="font-mono text-[13px] break-all">{{ nowSeconds }}</p>
          </div>
          <CopyButton :text="String(nowSeconds)" icon-only />
        </div>
        <div class="flex items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.04]">
          <div class="min-w-0">
            <p class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">Unix 毫秒</p>
            <p class="font-mono text-[13px] break-all">{{ nowMs }}</p>
          </div>
          <CopyButton :text="String(nowMs)" icon-only />
        </div>
      </div>
      <div class="mt-3 grid gap-1.5 text-[12.5px]">
        <div class="flex flex-wrap items-center gap-x-2">
          <span class="w-[52px] text-[#52525b] dark:text-[#a1a1a1]">本地</span>
          <span class="font-mono">{{ formatLocalDateTime(now) }}</span>
        </div>
        <div class="flex flex-wrap items-center gap-x-2">
          <span class="w-[52px] text-[#52525b] dark:text-[#a1a1a1]">UTC</span>
          <span class="font-mono">{{ formatUtcDateTime(now) }}</span>
        </div>
      </div>
    </section>

    <div class="grid gap-4 xl:grid-cols-2">
      <section class="flex flex-col gap-3 rounded-lg border border-black/[0.08] p-3.5 dark:border-white/10">
        <h3 class="text-[13px] font-semibold">时间戳 → 日期时间</h3>
        <div class="flex flex-wrap items-end gap-2">
          <label class="flex min-w-[200px] flex-1 flex-col gap-1.5">
            <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">秒（10 位）或毫秒（13 位），自动识别</span>
            <Input v-model="timestampInput" class="font-mono" placeholder="例如 1765843200" aria-label="时间戳" />
          </label>
          <Button @click="useNowTimestamp">填入当前</Button>
        </div>
        <p v-if="parsed.error" class="text-[12px] text-[#dc2626] dark:text-[#f87171]">{{ parsed.error }}</p>
        <div v-else-if="parsed.local" class="flex flex-col gap-1.5 text-[12.5px]">
          <div class="flex items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.04]">
            <div class="min-w-0">
              <p class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">本地时间</p>
              <p class="font-mono break-all">{{ parsed.local }}</p>
            </div>
            <CopyButton :text="parsed.local" icon-only />
          </div>
          <div class="flex items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.04]">
            <div class="min-w-0">
              <p class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">UTC 时间</p>
              <p class="font-mono break-all">{{ parsed.utc }}</p>
            </div>
            <CopyButton :text="parsed.utc" icon-only />
          </div>
          <div class="flex items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.04]">
            <div class="min-w-0">
              <p class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">ISO 8601 · {{ parsed.unit }}</p>
              <p class="font-mono break-all">{{ parsed.iso }}</p>
            </div>
            <CopyButton :text="parsed.iso" icon-only />
          </div>
        </div>
        <p v-else class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">输入时间戳后显示对应的本地与 UTC 时间</p>
      </section>

      <section class="flex flex-col gap-3 rounded-lg border border-black/[0.08] p-3.5 dark:border-white/10">
        <h3 class="text-[13px] font-semibold">日期时间 → 时间戳</h3>
        <div class="flex flex-wrap items-end gap-2">
          <label class="flex min-w-[220px] flex-1 flex-col gap-1.5">
            <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">本地时间（按浏览器所在时区）</span>
            <input v-model="dateInput" type="datetime-local" step="1" :class="fieldClass" aria-label="本地日期时间">
          </label>
          <Button @click="useNowDate">填入当前</Button>
        </div>
        <p v-if="fromDate.error" class="text-[12px] text-[#dc2626] dark:text-[#f87171]">{{ fromDate.error }}</p>
        <div v-else-if="fromDate.ms" class="flex flex-col gap-1.5 text-[12.5px]">
          <div class="flex items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.04]">
            <div class="min-w-0">
              <p class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">Unix 秒</p>
              <p class="font-mono break-all">{{ fromDate.seconds }}</p>
            </div>
            <CopyButton :text="fromDate.seconds" icon-only />
          </div>
          <div class="flex items-center justify-between gap-2 rounded-lg bg-black/[0.03] px-3 py-2 dark:bg-white/[0.04]">
            <div class="min-w-0">
              <p class="text-[11px] text-[#52525b] dark:text-[#a1a1a1]">Unix 毫秒</p>
              <p class="font-mono break-all">{{ fromDate.ms }}</p>
            </div>
            <CopyButton :text="fromDate.ms" icon-only />
          </div>
        </div>
        <p v-else class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]">选择本地日期时间后显示对应的 Unix 时间戳</p>
      </section>
    </div>
  </div>
</template>
