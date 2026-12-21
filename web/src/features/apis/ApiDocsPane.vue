<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import ApiDocFields from './ApiDocFields.vue'
import ApiDocMarkdown from './ApiDocMarkdown.vue'
import ApiJsonCode from './ApiJsonCode.vue'
import type { ApiRequestDocs } from './types'

const props = defineProps<{
  docs: ApiRequestDocs
}>()

const bodyView = ref<'fields' | 'example'>('fields')
watch(() => props.docs, () => {
  bodyView.value = 'fields'
})

const body = computed(() => props.docs.body)
const bodyExample = computed(() => body.value?.example ?? '')
const hasBodyFields = computed(() => Boolean(body.value?.fields.length))
const showBodyExample = computed(() => (
  Boolean(bodyExample.value) && (bodyView.value === 'example' || !hasBodyFields.value)
))

function locationLabel(location: string): string {
  switch (location.toLowerCase()) {
    case 'path':
      return '路径'
    case 'query':
      return 'Query'
    case 'header':
      return 'Header'
    case 'cookie':
      return 'Cookie'
    case 'formdata':
      return 'FormData'
    default:
      return location
  }
}

function statusBadgeClass(status: string): string {
  const code = Number(status)
  if (!Number.isFinite(code)) {
    return 'bg-black/[0.05] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]'
  }
  if (code >= 200 && code < 300) {
    return 'bg-[#16a34a]/10 text-[#15803d] dark:text-[#4ade80]'
  }
  if (code >= 400) {
    return 'bg-[#dc2626]/10 text-[#b91c1c] dark:text-[#fca5a5]'
  }
  return 'bg-[#d97706]/10 text-[#b45309] dark:text-[#fcd34d]'
}
</script>

<template>
  <div class="ws-api-docs grid gap-4 text-[12px] leading-relaxed text-[#18181b] dark:text-[#ededed]">
    <div
      v-if="docs.description"
      class="rounded-xl bg-black/[0.03] px-3 py-2.5 dark:bg-white/[0.04]"
    >
      <ApiDocMarkdown :text="docs.description" />
    </div>

    <section v-if="docs.parameters.length" class="grid gap-1.5">
      <h4 class="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.04em] text-[#52525b] dark:text-[#a1a1a1]">
        参数
        <span class="rounded-full bg-black/[0.05] px-1.5 py-0.5 text-[10px] font-medium normal-case tabular-nums dark:bg-white/[0.08]">
          {{ docs.parameters.length }}
        </span>
      </h4>
      <div class="divide-y divide-black/[0.06] overflow-hidden rounded-xl border border-black/[0.08] bg-white dark:divide-white/[0.06] dark:border-white/10 dark:bg-white/[0.02]">
        <div
          v-for="(param, index) in docs.parameters"
          :key="`${param.location}-${param.name}-${index}`"
          class="px-3 py-2.5"
        >
          <div class="flex flex-wrap items-center gap-1.5">
            <span class="break-all font-mono text-[12px] font-semibold">{{ param.name }}</span>
            <span
              v-if="param.required"
              class="text-[13px] font-semibold leading-none text-[#dc2626] dark:text-[#f87171]"
              title="必填"
              aria-label="必填"
            >*</span>
            <span class="rounded bg-black/[0.05] px-1.5 py-0.5 text-[10px] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]">
              {{ locationLabel(param.location) }}
            </span>
            <span
              v-if="param.type"
              class="rounded bg-[#2563eb]/[0.07] px-1.5 py-0.5 font-mono text-[10.5px] font-medium text-[#1d4ed8] dark:bg-[#60a5fa]/15 dark:text-[#93c5fd]"
            >{{ param.type }}</span>
          </div>
          <ApiDocMarkdown v-if="param.description" :text="param.description" class="mt-1.5" />
          <div
            v-if="param.enum.length || param.default || param.example"
            class="mt-1.5 grid gap-1"
          >
            <div v-if="param.enum.length" class="flex flex-wrap items-center gap-1">
              <span class="text-[10px] font-semibold uppercase tracking-[0.04em] text-[#a1a1aa] dark:text-[#a1a1a1]">Enum</span>
              <code
                v-for="option in param.enum"
                :key="option"
                class="rounded-md border border-black/[0.08] bg-black/[0.025] px-1.5 py-0.5 font-mono text-[10.5px] text-[#18181b] dark:border-white/10 dark:bg-white/[0.05] dark:text-[#ededed]"
              >{{ option }}</code>
            </div>
            <div
              v-if="param.default || param.example"
              class="flex flex-wrap items-center gap-x-3 gap-y-1 text-[10.5px] text-[#71717a] dark:text-[#a1a1a1]"
            >
              <span v-if="param.default">
                默认值：<span class="font-mono text-[#18181b] dark:text-[#ededed]">{{ param.default }}</span>
              </span>
              <span v-if="param.example" class="min-w-0 break-all">
                示例：<span class="font-mono text-[#18181b] dark:text-[#ededed]">{{ param.example }}</span>
              </span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <section
      v-if="body && (body.contentType || body.description || body.fields.length || bodyExample)"
      class="grid gap-1.5"
    >
      <div class="flex flex-wrap items-center gap-2">
        <h4 class="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.04em] text-[#52525b] dark:text-[#a1a1a1]">
          请求体
          <span
            v-if="body.fields.length"
            class="rounded-full bg-black/[0.05] px-1.5 py-0.5 text-[10px] font-medium normal-case tabular-nums dark:bg-white/[0.08]"
          >{{ body.fields.length }}</span>
        </h4>
        <span
          v-if="body.contentType"
          class="font-mono text-[11px] normal-case tracking-normal text-[#a1a1aa] dark:text-[#a1a1a1]"
        >{{ body.contentType }}</span>
        <div
          v-if="hasBodyFields && bodyExample"
          class="ml-auto flex items-center gap-0.5 rounded-lg bg-black/[0.04] p-0.5 dark:bg-white/[0.06]"
        >
          <button
            type="button"
            class="h-6 rounded-md px-2 text-[11px] font-medium transition-colors"
            :class="bodyView === 'fields'
              ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
              : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
            :aria-pressed="bodyView === 'fields'"
            @click="bodyView = 'fields'"
          >字段说明</button>
          <button
            type="button"
            class="h-6 rounded-md px-2 text-[11px] font-medium transition-colors"
            :class="bodyView === 'example'
              ? 'bg-white text-[#18181b] shadow-[0_1px_2px_rgba(0,0,0,0.08)] dark:bg-white/[0.14] dark:text-[#ededed]'
              : 'text-[#52525b] hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]'"
            :aria-pressed="bodyView === 'example'"
            @click="bodyView = 'example'"
          >示例值</button>
        </div>
      </div>
      <ApiDocMarkdown
        v-if="body.description"
        :text="body.description"
        class="rounded-xl bg-black/[0.03] px-3 py-2 dark:bg-white/[0.04]"
      />
      <ApiJsonCode v-if="showBodyExample" :text="bodyExample" />
      <ApiDocFields v-else-if="body.fields.length" :fields="body.fields" />
    </section>

    <section v-if="docs.responses.length" class="grid gap-1.5">
      <h4 class="flex items-center gap-1.5 text-[11px] font-semibold uppercase tracking-[0.04em] text-[#52525b] dark:text-[#a1a1a1]">
        响应
        <span class="rounded-full bg-black/[0.05] px-1.5 py-0.5 text-[10px] font-medium normal-case tabular-nums dark:bg-white/[0.08]">
          {{ docs.responses.length }}
        </span>
      </h4>
      <div class="grid gap-2">
        <div
          v-for="(item, index) in docs.responses"
          :key="`${item.status}-${index}`"
          class="overflow-hidden rounded-xl border border-black/[0.08] bg-white dark:border-white/10 dark:bg-white/[0.02]"
        >
          <div class="flex flex-wrap items-center gap-1.5 px-3 py-2">
            <span
              class="rounded-md px-1.5 py-0.5 font-mono text-[11px] font-semibold"
              :class="statusBadgeClass(item.status)"
            >{{ item.status }}</span>
            <span
              v-if="item.contentType"
              class="font-mono text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]"
            >{{ item.contentType }}</span>
          </div>
          <div
            v-if="item.description"
            class="border-t border-black/[0.06] px-3 py-2 dark:border-white/[0.06]"
          >
            <ApiDocMarkdown :text="item.description" />
          </div>
          <div
            v-if="item.fields.length"
            class="border-t border-black/[0.06] p-2 dark:border-white/[0.06]"
          >
            <ApiDocFields :fields="item.fields" />
          </div>
          <div
            v-if="item.example"
            class="border-t border-black/[0.06] p-2 dark:border-white/[0.06]"
          >
            <div class="mb-1 px-1 text-[10px] font-semibold uppercase tracking-[0.04em] text-[#a1a1aa] dark:text-[#a1a1a1]">
              示例
            </div>
            <ApiJsonCode :text="item.example" />
          </div>
        </div>
      </div>
    </section>
  </div>
</template>
