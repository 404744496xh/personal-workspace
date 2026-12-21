<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { ApiError } from '../../shared/api'
import { messageOf } from '../../shared/utils'
import Button from '../../shared/components/ui/Button.vue'
import { chatApiAssistant } from './api'
import type {
  ApiAiChatMessage,
  ApiAiContext,
  ApiAiSuggestion
} from './types'

const props = defineProps<{
  open: boolean
  context: ApiAiContext
  sessionKey: number
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  apply: [suggestion: ApiAiSuggestion]
  unauthorized: []
}>()

interface ChatMessage {
  id: number
  role: 'user' | 'assistant'
  content: string
  suggestion: ApiAiSuggestion | null
  applied: boolean
}

const QUICK_PROMPTS: { label: string; text: string }[] = [
  { label: '写请求体', text: '请根据当前请求写一个合理的请求体，并给出完整内容。' },
  { label: '优化请求体', text: '请基于当前请求体做优化，并给出完整内容。' },
  { label: '补全参数/请求头', text: '请根据当前请求补全可能需要的查询参数和请求头。' },
  { label: '生成请求', text: '请根据我下面提供的接口描述或文档生成请求配置：' },
  { label: '解释响应', text: '请结合当前响应解释状态码、关键字段和可能的业务问题。' },
  { label: '排查失败', text: '请结合当前请求和响应分析失败或异常原因，并给出修改建议。' },
  { label: '生成 TS 类型', text: '请根据当前响应 JSON 生成对应的 TypeScript 类型定义。' }
]

const messages = ref<ChatMessage[]>([])
const draft = ref('')
const sending = ref(false)
const error = ref('')
const listRef = ref<HTMLElement | null>(null)
const inputRef = ref<HTMLTextAreaElement | null>(null)
let nextId = 1
let generation = 0

const contextLabel = computed(() => {
  const url = props.context.url.trim()
  return `${props.context.method}${url ? ` ${url}` : ' · 未填写 URL'}`
})

function scrollToBottom(): void {
  void nextTick(() => {
    const element = listRef.value
    if (element) element.scrollTop = element.scrollHeight
  })
}

function focusInput(): void {
  void nextTick(() => inputRef.value?.focus())
}

function reset(): void {
  generation += 1
  messages.value = []
  draft.value = ''
  error.value = ''
  sending.value = false
}

watch(() => props.sessionKey, () => reset())

watch(() => props.open, (open) => {
  if (open) focusInput()
})

function prefill(text: string): void {
  if (sending.value) return
  draft.value = text
  void nextTick(() => {
    const input = inputRef.value
    if (!input) return
    input.focus()
    input.setSelectionRange(input.value.length, input.value.length)
  })
}

defineExpose({ prefill })

function historyContent(message: ChatMessage): string {
  if (message.role !== 'assistant' || !message.suggestion) return message.content
  return `${message.content}\n\n[上一条 suggestion]\n${JSON.stringify(message.suggestion)}`
}

function suggestionTags(suggestion: ApiAiSuggestion): string[] {
  const tags: string[] = []
  if (suggestion.method) tags.push(`方法 ${suggestion.method}`)
  if (suggestion.url) tags.push('URL')
  if (suggestion.params) tags.push(`参数 ${suggestion.params.length} 项`)
  if (suggestion.headers) tags.push(`请求头 ${suggestion.headers.length} 项`)
  if (suggestion.bodyType) tags.push(`Body ${suggestion.bodyType}`)
  if (suggestion.body !== undefined && suggestion.body !== null) tags.push('请求体')
  return tags
}

function applyMessage(message: ChatMessage): void {
  if (!message.suggestion) return
  emit('apply', message.suggestion)
  message.applied = true
}

function onInputKeydown(event: KeyboardEvent): void {
  if (event.key !== 'Enter' || event.shiftKey || event.isComposing || event.keyCode === 229) return
  event.preventDefault()
  void send()
}

async function send(): Promise<void> {
  const text = draft.value.trim()
  if (!text || sending.value) return
  error.value = ''
  const currentGeneration = generation
  const userMessageId = nextId++
  messages.value.push({
    id: userMessageId,
    role: 'user',
    content: text,
    suggestion: null,
    applied: false
  })
  draft.value = ''
  sending.value = true
  scrollToBottom()
  const wireMessages: ApiAiChatMessage[] = messages.value.map((message) => ({
    role: message.role,
    content: historyContent(message)
  }))
  try {
    const result = await chatApiAssistant({
      messages: wireMessages,
      context: props.context
    })
    if (currentGeneration !== generation) return
    messages.value.push({
      id: nextId++,
      role: 'assistant',
      content: result.reply,
      suggestion: result.suggestion ?? null,
      applied: false
    })
    scrollToBottom()
  } catch (err) {
    if (currentGeneration !== generation) return
    messages.value = messages.value.filter((message) => message.id !== userMessageId)
    if (!draft.value) draft.value = text
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    error.value = messageOf(err)
  } finally {
    if (currentGeneration === generation) sending.value = false
  }
}
</script>

<template>
  <aside
    v-if="open"
    class="ws-api-ai-panel fixed bottom-3 right-3 top-3 z-[70] flex w-[min(400px,calc(100vw-1.5rem))] flex-col overflow-hidden rounded-xl border border-black/[0.10] bg-white shadow-[0_18px_60px_rgba(0,0,0,0.18)] dark:border-white/[0.12] dark:bg-[#111111]"
    role="dialog"
    aria-label="API AI 助手"
  >
    <header class="flex shrink-0 items-center gap-2 border-b border-black/[0.06] px-4 py-3 dark:border-white/[0.08]">
      <div class="min-w-0 flex-1">
        <h2 class="flex items-center gap-1.5 text-[14px] font-semibold">
          <svg class="h-4 w-4" viewBox="0 0 16 16" fill="none" aria-hidden="true">
            <path d="M8 1.8l1.2 3.2 3.2 1.2-3.2 1.2L8 10.6 6.8 7.4 3.6 6.2l3.2-1.2z" stroke="currentColor" stroke-width="1.3" stroke-linejoin="round" />
            <path d="M12.4 10.2l.5 1.3 1.3.5-1.3.5-.5 1.3-.5-1.3-1.3-.5 1.3-.5z" stroke="currentColor" stroke-width="1.1" stroke-linejoin="round" />
          </svg>
          AI 助手
        </h2>
        <p
          class="mt-0.5 truncate text-[11px] text-[#52525b] dark:text-[#a1a1a1]"
          :title="contextLabel"
        >当前请求：{{ contextLabel }}</p>
      </div>
      <Button
        v-if="messages.length"
        variant="ghost"
        size="sm"
        class="h-7 min-h-0 shrink-0 px-2 text-[11px]"
        :disabled="sending"
        title="清空对话"
        @click="reset"
      >清空</Button>
      <button
        type="button"
        class="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-full text-[#52525b] transition-colors hover:bg-black/[0.05] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:bg-white/[0.08] dark:hover:text-[#ededed]"
        aria-label="关闭 AI 助手"
        title="关闭"
        @click="emit('update:open', false)"
      >
        <svg viewBox="0 0 16 16" class="h-4 w-4" fill="none" aria-hidden="true">
          <path d="M4 4l8 8M12 4l-8 8" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" />
        </svg>
      </button>
    </header>

    <div ref="listRef" class="min-h-0 flex-1 overflow-y-auto overscroll-contain px-4 py-3">
      <div
        v-if="!messages.length"
        class="flex h-full flex-col items-center justify-center gap-2 px-2 text-center"
      >
        <p class="text-[13px] font-medium text-[#18181b] dark:text-[#ededed]">让 AI 帮你调接口</p>
        <p class="max-w-[290px] text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
          会自动带上当前请求和最近响应，认证信息会脱敏。可以写或改请求体、补全参数和请求头、根据文档生成请求、解释响应或排查报错。
        </p>
      </div>
      <div v-else class="flex flex-col gap-3">
        <div
          v-for="message in messages"
          :key="message.id"
          class="flex flex-col gap-1"
          :class="message.role === 'user' ? 'items-end' : 'items-start'"
        >
          <div
            class="max-w-[92%] whitespace-pre-wrap break-words rounded-xl px-3 py-2 text-[12px] leading-relaxed"
            :class="message.role === 'user'
              ? 'bg-[#18181b] text-white dark:bg-[#ededed] dark:text-[#0a0a0a]'
              : 'border border-black/[0.08] bg-black/[0.025] text-[#18181b] dark:border-white/[0.10] dark:bg-white/[0.05] dark:text-[#ededed]'"
          >{{ message.content }}</div>

          <div
            v-if="message.suggestion"
            class="w-full max-w-[92%] rounded-xl border border-black/[0.08] bg-white p-3 dark:border-white/[0.10] dark:bg-[#181818]"
          >
            <div class="flex flex-wrap items-center gap-1.5">
              <span class="text-[11px] font-semibold">建议修改</span>
              <span
                v-for="tag in suggestionTags(message.suggestion)"
                :key="tag"
                class="rounded-md bg-black/[0.05] px-1.5 py-0.5 text-[10px] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]"
              >{{ tag }}</span>
            </div>
            <pre
              v-if="message.suggestion.body !== undefined && message.suggestion.body !== null"
              class="mt-2 max-h-56 overflow-auto whitespace-pre-wrap break-words rounded-lg bg-black/[0.04] p-2 font-mono text-[11px] leading-relaxed text-[#18181b] dark:bg-white/[0.05] dark:text-[#ededed]"
            >{{ message.suggestion.body }}</pre>
            <div class="mt-2 flex items-center justify-end gap-2">
              <Button
                variant="primary"
                size="sm"
                class="h-7 min-h-0 px-2.5 text-[11px]"
                @click="applyMessage(message)"
              >{{ message.applied ? '再次应用' : '应用到请求' }}</Button>
            </div>
          </div>
        </div>
        <div
          v-if="sending"
          class="flex items-center gap-2 text-[11px] text-[#52525b] dark:text-[#a1a1a1]"
        >
          <span class="h-3 w-3 animate-spin rounded-full border-2 border-current/30 border-t-current"></span>
          AI 思考中…
        </div>
      </div>
    </div>

    <div class="shrink-0 border-t border-black/[0.06] p-3 dark:border-white/[0.08]">
      <p
        v-if="error"
        class="mb-2 rounded-lg bg-[#dc2626]/[0.08] px-2.5 py-2 text-[11px] leading-relaxed text-[#b91c1c] dark:text-[#f87171]"
        role="alert"
      >{{ error }}</p>
      <div class="flex items-end gap-2">
        <textarea
          ref="inputRef"
          v-model="draft"
          rows="2"
          maxlength="4000"
          class="min-h-[58px] flex-1 resize-none rounded-xl border border-black/[0.08] bg-white/80 px-3 py-2 text-[12px] leading-relaxed text-[#18181b] outline-none transition-[border-color,box-shadow] placeholder:text-black/25 focus:border-black/20 focus:ring-[3px] focus:ring-black/15 dark:border-white/10 dark:bg-white/[0.04] dark:text-[#ededed] dark:placeholder:text-white/25"
          placeholder="描述你想让 AI 做什么，Enter 发送，Shift+Enter 换行"
          aria-label="AI 输入"
          :disabled="sending"
          @keydown="onInputKeydown"
        ></textarea>
        <Button
          variant="primary"
          size="sm"
          class="h-9 min-h-9 shrink-0 px-3"
          :disabled="sending || !draft.trim()"
          @click="send"
        >{{ sending ? '发送中' : '发送' }}</Button>
      </div>
      <div class="mt-2 flex flex-wrap gap-1">
        <button
          v-for="quick in QUICK_PROMPTS"
          :key="quick.label"
          type="button"
          class="rounded-full border border-black/[0.08] px-2 py-0.5 text-[11px] text-[#52525b] transition-colors hover:border-black/[0.15] hover:bg-black/[0.04] hover:text-[#18181b] disabled:opacity-40 dark:border-white/10 dark:text-[#a1a1a1] dark:hover:border-white/20 dark:hover:bg-white/[0.06] dark:hover:text-[#ededed]"
          :disabled="sending"
          :title="quick.text"
          @click="prefill(quick.text)"
        >{{ quick.label }}</button>
      </div>
    </div>
  </aside>
</template>
