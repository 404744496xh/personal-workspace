<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import CodeArea from '../components/CodeArea.vue'
import CopyButton from '../components/CopyButton.vue'
import HistoryButtons from '../components/HistoryButtons.vue'
import Button from '../../../shared/components/ui/Button.vue'
import Input from '../../../shared/components/ui/Input.vue'
import { REGEX_MAX_MATCHES, REGEX_MAX_TEXT_CHARS, runRegex } from '../lib/regex'
import type { RegexMatchInfo } from '../lib/regex'
import { useHistory } from '../lib/history'
import Checkbox from '../../../shared/components/ui/Checkbox.vue'

const flagOptions = [
  { value: 'g', label: 'g 全局' },
  { value: 'i', label: 'i 忽略大小写' },
  { value: 'm', label: 'm 多行' },
  { value: 's', label: 's 点匹配换行' },
  { value: 'u', label: 'u Unicode' },
  { value: 'y', label: 'y 粘连' }
]

const pattern = ref('')
const flags = ref<string[]>(['g'])
const text = ref('')
const matches = ref<RegexMatchInfo[]>([])
const truncated = ref(false)
const running = ref(false)
const error = ref('')
let timer: ReturnType<typeof setTimeout> | undefined
let requestId = 0

const { canUndo, canRedo, beginEdit, action, undo, redo } = useHistory<string>({
  snapshot: () => text.value,
  restore: (value) => {
    text.value = value
  },
  equals: (left, right) => left === right
})

function handleTextInput(next: string): void {
  beginEdit()
  text.value = next
}

function clearText(): void {
  action(() => {
    text.value = ''
  })
}

const flagString = computed(() => flagOptions.map((option) => option.value).filter((value) => flags.value.includes(value)).join(''))

function toggleFlag(value: string, event: Event): void {
  const checked = (event.target as HTMLInputElement).checked
  flags.value = checked
    ? [...flags.value, value]
    : flags.value.filter((item) => item !== value)
}

async function execute(): Promise<void> {
  if (!pattern.value) {
    matches.value = []
    truncated.value = false
    error.value = ''
    running.value = false
    return
  }
  if (text.value.length > REGEX_MAX_TEXT_CHARS) {
    matches.value = []
    truncated.value = false
    error.value = `测试文本超过 ${REGEX_MAX_TEXT_CHARS.toLocaleString()} 字符上限`
    running.value = false
    return
  }
  const current = ++requestId
  running.value = true
  const response = await runRegex({
    pattern: pattern.value,
    flags: flagString.value,
    text: text.value
  })
  if (current !== requestId) return
  running.value = false
  if (response.ok) {
    matches.value = response.matches ?? []
    truncated.value = Boolean(response.truncated)
    error.value = ''
  } else {
    matches.value = []
    truncated.value = false
    error.value = response.error ?? '正则执行失败'
  }
}

watch([pattern, flags, text], () => {
  if (timer) clearTimeout(timer)
  timer = setTimeout(() => {
    void execute()
  }, 180)
}, { deep: true, immediate: true })

onBeforeUnmount(() => {
  if (timer) clearTimeout(timer)
})

const highlightParts = computed(() => {
  const source = text.value
  if (!source) return []
  const usable = matches.value
    .filter((match) => match.length > 0 && match.index >= 0 && match.index + match.length <= source.length)
    .slice(0, 500)
  if (!usable.length) return [{ text: source, match: false }]
  const parts: { text: string; match: boolean }[] = []
  let cursor = 0
  for (const match of usable) {
    if (match.index < cursor) continue
    if (match.index > cursor) parts.push({ text: source.slice(cursor, match.index), match: false })
    parts.push({ text: source.slice(match.index, match.index + match.length), match: true })
    cursor = match.index + match.length
  }
  if (cursor < source.length) parts.push({ text: source.slice(cursor), match: false })
  return parts
})

const previewMatches = computed(() => matches.value.slice(0, 200))

function displayValue(value: string): string {
  if (!value) return '（空字符串）'
  const visible = value.replace(/\n/g, '\\n').replace(/\r/g, '\\r').replace(/\t/g, '\\t')
  return visible.length > 160 ? `${visible.slice(0, 160)}…` : visible
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="grid gap-3 sm:grid-cols-[minmax(0,1fr)_auto]">
      <label class="flex min-w-0 flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">正则表达式</span>
        <Input v-model="pattern" class="font-mono" placeholder="例如 \\d{4}-\\d{2}-\\d{2}" aria-label="正则表达式" />
      </label>
      <div class="flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">标志</span>
        <div class="flex flex-wrap items-center gap-x-3 gap-y-1.5 sm:h-9 sm:max-w-[460px]">
          <label v-for="option in flagOptions" :key="option.value" class="inline-flex items-center gap-1.5 text-[12px]">
            <Checkbox
              :checked="flags.includes(option.value)"
              class="h-3.5 w-3.5"
              @change="toggleFlag(option.value, $event)"
            />
            <span class="font-mono">{{ option.label }}</span>
          </label>
        </div>
      </div>
    </div>

    <CodeArea
      :model-value="text"
      label="测试文本"
      placeholder="粘贴需要匹配的文本"
      height-class="min-h-[150px]"
      @update:model-value="handleTextInput"
    >
      <template #actions>
        <HistoryButtons :can-undo="canUndo" :can-redo="canRedo" @undo="undo" @redo="redo" />
        <Button size="sm" :disabled="!text" @click="clearText">清空</Button>
      </template>
    </CodeArea>

    <div v-if="error" class="rounded-lg border border-[#dc2626]/25 bg-[#dc2626]/[0.04] px-3 py-2 break-words text-[12.5px] text-[#dc2626] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.06] dark:text-[#f87171]">
      {{ error }}
    </div>

    <template v-else>
      <div class="flex flex-wrap items-center gap-x-3 gap-y-1 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
        <span v-if="running">正在匹配…</span>
        <template v-else>
          <span class="font-medium text-[#18181b] dark:text-[#ededed]">共 {{ matches.length }} 处匹配</span>
          <span v-if="truncated">已达到 {{ REGEX_MAX_MATCHES }} 条上限，仅保留前 {{ REGEX_MAX_MATCHES }} 条</span>
          <CopyButton
            v-if="matches.length"
            :text="matches.map((match) => match.value).join('\n')"
            label="复制全部匹配"
            class="ml-auto"
          />
        </template>
      </div>

      <div
        v-if="text"
        class="max-h-[220px] overflow-auto whitespace-pre-wrap break-all rounded-lg border border-black/[0.08] bg-black/[0.02] px-3 py-2.5 font-mono text-[12.5px] leading-relaxed dark:border-white/10 dark:bg-white/[0.03]"
      >
        <template v-for="(part, index) in highlightParts" :key="index">
          <mark
            v-if="part.match"
            class="rounded-sm bg-black/[0.16] text-inherit dark:bg-white/[0.24]"
          >{{ part.text }}</mark>
          <span v-else>{{ part.text }}</span>
        </template>
      </div>

      <div v-if="previewMatches.length" class="overflow-hidden rounded-lg border border-black/[0.08] dark:border-white/10">
        <div
          v-for="(match, index) in previewMatches"
          :key="`${match.index}-${index}`"
          class="border-b border-black/[0.06] px-3 py-2 last:border-b-0 dark:border-white/[0.08]"
        >
          <div class="flex flex-wrap items-center gap-x-2 gap-y-1 text-[12px]">
            <span class="text-[#52525b] dark:text-[#a1a1a1]">#{{ index + 1 }}</span>
            <span class="text-[#52525b] dark:text-[#a1a1a1]">位置 {{ match.index }}–{{ match.index + match.length }}</span>
            <span class="font-mono break-all text-[#18181b] dark:text-[#ededed]">{{ displayValue(match.value) }}</span>
          </div>
          <div v-if="match.groups.length || match.namedGroups" class="mt-1.5 flex flex-wrap gap-x-4 gap-y-1 text-[11.5px]">
            <span v-for="(group, groupIndex) in match.groups" :key="groupIndex" class="text-[#52525b] dark:text-[#a1a1a1]">
              <span class="font-mono text-[#18181b] dark:text-[#ededed]">${{ groupIndex + 1 }}</span> =
              <span class="font-mono break-all">{{ group === null ? '未参与匹配' : displayValue(group) }}</span>
            </span>
            <template v-if="match.namedGroups">
              <span v-for="(value, name) in match.namedGroups" :key="name" class="text-[#52525b] dark:text-[#a1a1a1]">
                <span class="font-mono text-[#18181b] dark:text-[#ededed]">{{ name }}</span> =
                <span class="font-mono break-all">{{ value === null ? '未参与匹配' : displayValue(value) }}</span>
              </span>
            </template>
          </div>
        </div>
        <p v-if="matches.length > previewMatches.length" class="border-t border-black/[0.06] px-3 py-2 text-[12px] text-[#52525b] dark:border-white/[0.08] dark:text-[#a1a1a1]">
          仅列出前 {{ previewMatches.length }} 条匹配
        </p>
      </div>
    </template>
  </div>
</template>
