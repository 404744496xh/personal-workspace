<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import {
  ApiError,
  getReportDefaults,
  getWorkspaceSettings,
  saveWorkspaceSettings,
  testAiConnection
} from '../api'
import type { AiTestResult, WorkspaceSettings } from '../types'
import { messageOf } from '../utils'
import { useToast } from '../lib/toast'
import Button from '../components/ui/Button.vue'
import Input from '../components/ui/Input.vue'
import BackupView from './BackupView.vue'
import Toast from '../components/Toast.vue'

const emit = defineEmits<{ close: []; unauthorized: [] }>()

const EMPTY: WorkspaceSettings = {
  collapseShortcut: 'z+d+v',
  quickTodoShortcut: 'n+t',
  searchShortcut: 's+s',
  aiBaseUrl: '',
  aiModel: '',
  aiApiKey: '',
  reportOwnerName: '',
  reportGroupName: '',
  reportRequirements: '',
  weekTemplate: '',
  monthTemplate: '',
  yearTemplate: '',
  autoWeeklyEnabled: false,
  autoWeeklyDay: 5,
  autoWeeklyTime: '18:00',
  autoMonthlyEnabled: false,
  autoMonthlyDay: 0,
  autoMonthlyTime: '18:00',
  autoYearlyEnabled: false,
  autoYearlyMonth: 12,
  autoYearlyDay: 31,
  autoYearlyTime: '18:00'
}

type Category = 'shortcuts' | 'ai' | 'reports' | 'backup'

const CATEGORIES: { key: Category; label: string; keywords: string }[] = [
  { key: 'shortcuts', label: '快捷键', keywords: '快捷键 折叠 新建待办 搜索 键盘 z+d+v n+t s+s' },
  { key: 'ai', label: 'AI 设置', keywords: 'AI 接口 地址 模型 API Key 连接' },
  { key: 'reports', label: '报告', keywords: '报告 周报 月报 年终总结 模板 自动生成 负责人 团队 时间' },
  { key: 'backup', label: '数据备份', keywords: '备份 导出 导入 ZIP 数据 恢复' }
]

const WEEKDAYS = [
  { value: 1, label: '周一' },
  { value: 2, label: '周二' },
  { value: 3, label: '周三' },
  { value: 4, label: '周四' },
  { value: 5, label: '周五' },
  { value: 6, label: '周六' },
  { value: 7, label: '周日' }
]
const MONTHS = Array.from({ length: 12 }, (_, index) => index + 1)
const DAYS = Array.from({ length: 31 }, (_, index) => index + 1)

const form = ref<WorkspaceSettings>({ ...EMPTY })
const loading = ref(true)
const saving = ref(false)
const error = ref('')
const keyword = ref('')
const selected = ref<Category>('shortcuts')
const testing = ref(false)
const testResult = ref<AiTestResult | null>(null)
const testError = ref('')
const { toast, show } = useToast()

const filtered = computed(() => {
  const term = keyword.value.trim().toLowerCase()
  if (!term) return [selected.value]
  return CATEGORIES
    .filter((category) => category.keywords.toLowerCase().includes(term)
      || category.label.toLowerCase().includes(term))
    .map((category) => category.key)
})

function handleError(err: unknown): void {
  if (err instanceof ApiError && err.status === 401) {
    emit('unauthorized')
    return
  }
  error.value = messageOf(err)
}

async function load(): Promise<void> {
  loading.value = true
  error.value = ''
  try {
    const [settings, defaults] = await Promise.all([
      getWorkspaceSettings(),
      getReportDefaults().catch(() => null)
    ])
    form.value = settings
    if (defaults) {
      if (!form.value.reportRequirements.trim()) form.value.reportRequirements = defaults.requirements
      if (!form.value.weekTemplate.trim()) form.value.weekTemplate = defaults.weekTemplate
      if (!form.value.monthTemplate.trim()) form.value.monthTemplate = defaults.monthTemplate
      if (!form.value.yearTemplate.trim()) form.value.yearTemplate = defaults.yearTemplate
    }
  } catch (err) {
    handleError(err)
  } finally {
    loading.value = false
  }
}

async function save(): Promise<void> {
  if (saving.value) return
  saving.value = true
  error.value = ''
  try {
    form.value = await saveWorkspaceSettings(form.value)
    show('已保存设置；快捷键刷新页面后生效')
  } catch (err) {
    handleError(err)
  } finally {
    saving.value = false
  }
}

async function testAi(): Promise<void> {
  if (testing.value) return
  testing.value = true
  testResult.value = null
  testError.value = ''
  try {
    testResult.value = await testAiConnection({
      baseUrl: form.value.aiBaseUrl,
      model: form.value.aiModel,
      apiKey: form.value.aiApiKey
    })
    show('AI 连接成功')
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    testError.value = messageOf(err)
  } finally {
    testing.value = false
  }
}

function selectCategory(key: Category): void {
  selected.value = key
  keyword.value = ''
}

function reloadPage(): void {
  window.location.reload()
}

watch(() => [form.value.aiBaseUrl, form.value.aiModel, form.value.aiApiKey], () => {
  testResult.value = null
  testError.value = ''
})

function onKeydown(event: KeyboardEvent): void {
  if (event.key === 'Escape') emit('close')
}

onMounted(() => {
  document.addEventListener('keydown', onKeydown)
  void load()
})
onUnmounted(() => document.removeEventListener('keydown', onKeydown))
</script>

<template>
  <div
    class="fixed inset-0 z-[1000] flex items-center justify-center bg-black/40 p-4 backdrop-blur-[2px]"
    @mousedown.self="emit('close')"
  >
    <div
      class="flex h-[min(84vh,760px)] w-full max-w-[980px] flex-col overflow-hidden rounded-[16px] border border-white/30 bg-white/[0.96] shadow-[0_24px_80px_rgba(0,0,0,0.22)] backdrop-blur-xl saturate-[180%] dark:border-white/10 dark:bg-[#1c1c1e]/[0.97]"
      role="dialog"
      aria-modal="true"
      aria-label="设置"
    >
      <header class="flex items-center gap-2 border-b border-black/[0.06] px-4 py-3 dark:border-white/[0.08]">
        <h2 class="text-[15px] font-semibold tracking-[-0.01em]">设置</h2>
        <div class="relative ml-4 min-w-[160px] flex-1">
          <Input v-model="keyword" class="ws-search h-9 pl-9" placeholder="搜索设置" />
          <svg
            class="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-black/30 dark:text-white/30"
            viewBox="0 0 16 16"
            fill="none"
            aria-hidden="true"
          >
            <circle cx="7" cy="7" r="4.5" stroke="currentColor" stroke-width="1.5" />
            <path d="M10.5 10.5L14 14" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
          </svg>
        </div>
        <Button size="sm" :disabled="saving || loading" @click="save">{{ saving ? '保存中…' : '保存' }}</Button>
        <button
          type="button"
          class="inline-flex h-8 w-8 items-center justify-center rounded-full text-[#6e6e73] transition-colors hover:bg-black/[0.05] hover:text-[#1d1d1f] dark:text-[#98989d] dark:hover:bg-white/[0.08] dark:hover:text-[#f5f5f7]"
          aria-label="关闭设置"
          @click="emit('close')"
        >
          <svg viewBox="0 0 16 16" class="h-4 w-4" fill="none" aria-hidden="true">
            <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
          </svg>
        </button>
      </header>

      <div class="flex min-h-0 flex-1">
        <nav class="w-[180px] shrink-0 overflow-y-auto border-r border-black/[0.06] p-2 dark:border-white/[0.08]" aria-label="设置分类">
          <button
            v-for="category in CATEGORIES"
            :key="category.key"
            type="button"
            class="flex w-full items-center gap-2 rounded-[8px] px-2.5 py-2 text-left text-[13px] font-medium transition-colors"
            :class="selected === category.key && !keyword
              ? 'bg-[#007AFF]/[0.10] text-[#0062CC] dark:bg-[#0A84FF]/[0.16] dark:text-[#64B5FF]'
              : 'text-[#6e6e73] hover:bg-black/[0.04] dark:text-[#98989d] dark:hover:bg-white/[0.06]'"
            @click="selectCategory(category.key)"
          >
            <svg v-if="category.key === 'shortcuts'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3" y="6" width="18" height="12" rx="2.5" stroke="currentColor" stroke-width="1.5" />
              <path d="M7 10h1M11 10h1M15 10h2M7 14h2M11 14h6" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            <svg v-else-if="category.key === 'ai'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <path d="M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8L12 3Z" stroke="currentColor" stroke-width="1.5" stroke-linejoin="round" />
              <path d="M18 15l.9 2.1L21 18l-2.1.9L18 21l-.9-2.1L15 18l2.1-.9L18 15Z" stroke="currentColor" stroke-width="1.4" stroke-linejoin="round" />
            </svg>
            <svg v-else-if="category.key === 'reports'" class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="4" y="3.5" width="16" height="17" rx="2" stroke="currentColor" stroke-width="1.5" />
              <path d="M8 16v-4M12 16V8M16 16v-6" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            <svg v-else class="h-4 w-4 shrink-0" viewBox="0 0 24 24" fill="none" aria-hidden="true">
              <rect x="3.5" y="4" width="17" height="5" rx="1.5" stroke="currentColor" stroke-width="1.5" />
              <path d="M5 9v9.5A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5V9M10 13h4" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
            </svg>
            {{ category.label }}</button>
        </nav>

        <div class="min-w-0 flex-1 overflow-y-auto p-5">
          <p
            v-if="error"
            class="mb-4 rounded-[12px] bg-[#FF3B30]/10 px-3 py-2 text-[12px] text-[#D70015] dark:text-[#FF6961]"
          >
            {{ error }}
          </p>

          <div v-if="loading" class="flex flex-col gap-4">
            <div class="h-32 animate-pulse rounded-[14px] bg-black/[0.05] dark:bg-white/[0.06]"></div>
            <div class="h-48 animate-pulse rounded-[14px] bg-black/[0.05] dark:bg-white/[0.06]"></div>
          </div>

          <div v-else-if="!filtered.length" class="py-12 text-center text-[13px] text-[#6e6e73] dark:text-[#98989d]">
            没有匹配的设置
          </div>

          <template v-else>
            <template v-for="key in filtered" :key="key">
              <section v-if="key === 'shortcuts'" class="mb-6">
                <div class="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h3 class="text-[16px] font-semibold">快捷键</h3>
                    <p class="mt-1 text-[12px] leading-relaxed text-[#6e6e73] dark:text-[#98989d]">
                      用 + 分隔，按顺序按下；焦点不在输入框或编辑器时生效，保存后刷新页面生效
                    </p>
                  </div>
                  <Button variant="ghost" size="sm" @click="reloadPage">刷新页面</Button>
                </div>
                <div class="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">折叠全部</span>
                    <Input v-model="form.collapseShortcut" placeholder="z+d+v" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">新建待办</span>
                    <Input v-model="form.quickTodoShortcut" placeholder="n+t" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">全局搜索</span>
                    <Input v-model="form.searchShortcut" placeholder="s+s" />
                  </label>
                </div>
              </section>

              <section v-else-if="key === 'ai'" class="mb-6">
                <h3 class="text-[16px] font-semibold">AI 设置</h3>
                <p class="mt-1 text-[12px] leading-relaxed text-[#6e6e73] dark:text-[#98989d]">
                  OpenAI 兼容接口，API Key 只保存在服务端；留空则关闭 AI 识别
                </p>
                <p class="mt-1 text-[11px] leading-relaxed text-[#8e8e93] dark:text-[#8e8e93]">
                  OpenCode Go：接口地址填 https://opencode.ai/inference/go/v1，模型名从 /v1/models 里选，例如 deepseek-v4.1-flash
                </p>
                <div class="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">接口地址</span>
                    <Input v-model="form.aiBaseUrl" placeholder="https://api.deepseek.com/v1" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">模型名</span>
                    <Input v-model="form.aiModel" placeholder="deepseek-chat" />
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">API Key</span>
                    <Input v-model="form.aiApiKey" type="password" placeholder="留空则不启用 AI" autocomplete="off" />
                  </label>
                  <div class="flex flex-wrap items-center gap-2 sm:col-span-2">
                    <Button variant="ghost" size="sm" :disabled="testing" @click="testAi">
                      {{ testing ? '测试中…' : '测试连接' }}
                    </Button>
                    <span v-if="testResult" class="text-[12px] font-medium text-[#1D7A3C] dark:text-[#5FD98B]">
                      连接成功 · {{ testResult.model }} · {{ testResult.latencyMs }}ms
                    </span>
                    <span v-else-if="testError" class="text-[12px] text-[#D70015] dark:text-[#FF6961]">
                      {{ testError }}
                    </span>
                  </div>
                </div>
              </section>

              <section v-else-if="key === 'reports'" class="mb-6">
                <h3 class="text-[16px] font-semibold">报告</h3>
                <p class="mt-1 text-[12px] leading-relaxed text-[#6e6e73] dark:text-[#98989d]">
                  周报、月报、年终总结各自使用一份模板；通用写作要求会叠加到三种报告上
                </p>
                <div class="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">报告人姓名</span>
                    <Input v-model="form.reportOwnerName" placeholder="负责人一栏使用，留空用 Halo 昵称" />
                  </label>
                  <label class="flex flex-col gap-1">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">团队 / 分组名称</span>
                    <Input v-model="form.reportGroupName" placeholder="填写后输出「团队名1130-1206」抬头" />
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">通用写作要求</span>
                    <textarea
                      v-model="form.reportRequirements"
                      spellcheck="false"
                      placeholder="留空使用内置通用要求：结果导向、一分钟读完、按模块归纳、不编造数据"
                      class="min-h-[120px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 text-[12px] leading-relaxed outline-none focus:border-[#007AFF]/50 focus:ring-[3px] focus:ring-[#007AFF]/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
                    ></textarea>
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">周报模板</span>
                    <textarea
                      v-model="form.weekTemplate"
                      spellcheck="false"
                      placeholder="留空使用内置周报模板"
                      class="min-h-[200px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 font-mono text-[12px] leading-relaxed outline-none focus:border-[#007AFF]/50 focus:ring-[3px] focus:ring-[#007AFF]/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
                    ></textarea>
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">月报模板</span>
                    <textarea
                      v-model="form.monthTemplate"
                      spellcheck="false"
                      placeholder="留空使用内置月报模板"
                      class="min-h-[200px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 font-mono text-[12px] leading-relaxed outline-none focus:border-[#007AFF]/50 focus:ring-[3px] focus:ring-[#007AFF]/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
                    ></textarea>
                  </label>
                  <label class="flex flex-col gap-1 sm:col-span-2">
                    <span class="text-[12px] font-medium text-[#6e6e73] dark:text-[#98989d]">年终总结模板</span>
                    <textarea
                      v-model="form.yearTemplate"
                      spellcheck="false"
                      placeholder="留空使用内置年终总结模板"
                      class="min-h-[240px] w-full resize-y rounded-[12px] border border-black/[0.08] bg-white/80 p-3 font-mono text-[12px] leading-relaxed outline-none focus:border-[#007AFF]/50 focus:ring-[3px] focus:ring-[#007AFF]/15 dark:border-white/[0.10] dark:bg-[#111113]/80"
                    ></textarea>
                  </label>
                </div>

                <div class="mt-5 rounded-[12px] bg-black/[0.03] p-3 dark:bg-white/[0.04]">
                  <h4 class="text-[13px] font-semibold">自动生成</h4>
                  <p class="mt-0.5 text-[11px] leading-relaxed text-[#8e8e93]">
                    按服务器时区执行，日期和时间都可改；到点后当天内可补跑，生成后写入同标题报告文档。第一次使用需保存一次设置，定时任务才会记录执行账号。
                  </p>
                  <div class="mt-3 flex flex-col gap-2">
                    <label class="flex flex-wrap items-center gap-2 text-[12px]">
                      <input v-model="form.autoWeeklyEnabled" type="checkbox" class="h-4 w-4 accent-[#007AFF]">
                      <span class="w-[64px] font-medium">周报</span>
                      <span class="text-[#6e6e73] dark:text-[#98989d]">每周</span>
                      <select v-model.number="form.autoWeeklyDay" class="ws-time-input">
                        <option v-for="day in WEEKDAYS" :key="day.value" :value="day.value">{{ day.label }}</option>
                      </select>
                      <input v-model="form.autoWeeklyTime" type="time" class="ws-time-input">
                    </label>
                    <label class="flex flex-wrap items-center gap-2 text-[12px]">
                      <input v-model="form.autoMonthlyEnabled" type="checkbox" class="h-4 w-4 accent-[#007AFF]">
                      <span class="w-[64px] font-medium">月报</span>
                      <span class="text-[#6e6e73] dark:text-[#98989d]">每月</span>
                      <select v-model.number="form.autoMonthlyDay" class="ws-time-input">
                        <option :value="0">最后一天</option>
                        <option v-for="day in DAYS" :key="day" :value="day">{{ day }} 日</option>
                      </select>
                      <input v-model="form.autoMonthlyTime" type="time" class="ws-time-input">
                    </label>
                    <label class="flex flex-wrap items-center gap-2 text-[12px]">
                      <input v-model="form.autoYearlyEnabled" type="checkbox" class="h-4 w-4 accent-[#007AFF]">
                      <span class="w-[64px] font-medium">年终总结</span>
                      <span class="text-[#6e6e73] dark:text-[#98989d]">每年</span>
                      <select v-model.number="form.autoYearlyMonth" class="ws-time-input">
                        <option v-for="month in MONTHS" :key="month" :value="month">{{ month }} 月</option>
                      </select>
                      <select v-model.number="form.autoYearlyDay" class="ws-time-input">
                        <option v-for="day in DAYS" :key="day" :value="day">{{ day }} 日</option>
                      </select>
                      <input v-model="form.autoYearlyTime" type="time" class="ws-time-input">
                    </label>
                  </div>
                </div>
              </section>

              <section v-else class="mb-4">
                <h3 class="mb-3 text-[16px] font-semibold">数据备份</h3>
                <BackupView @unauthorized="emit('unauthorized')" />
              </section>
            </template>
          </template>
        </div>
      </div>
    </div>

    <Toast :message="toast" />
  </div>
</template>
