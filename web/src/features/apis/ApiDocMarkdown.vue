<script setup lang="ts">
import { computed } from 'vue'
import ApiJsonCode from './ApiJsonCode.vue'

const props = withDefaults(defineProps<{
  text?: string
}>(), {
  text: ''
})

type DocBlock =
  | { kind: 'heading'; level: number; html: string }
  | { kind: 'paragraph'; html: string }
  | { kind: 'list'; ordered: boolean; items: string[] }
  | { kind: 'code'; lang: string; code: string; json: boolean }

const INLINE_CODE_CLASS = 'rounded bg-[#f4f3ff] px-1 py-0.5 font-mono text-[10.5px] text-[#6d28d9] dark:bg-white/[0.08] dark:text-[#c4b5fd]'
const STRONG_CLASS = 'font-semibold text-[#18181b] dark:text-[#ededed]'
const LINK_CLASS = 'text-[#2563eb] underline underline-offset-2 dark:text-[#93c5fd]'

function escapeHtml(value: string): string {
  return value
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;')
}

function renderInline(raw: string): string {
  const stash: string[] = []
  const keep = (html: string): string => {
    const key = `\u0000${stash.length}\u0000`
    stash.push(html)
    return key
  }
  let text = raw.replace(/`([^`\n]+)`/g, (_, code: string) => (
    keep(`<code class="${INLINE_CODE_CLASS}">${escapeHtml(code)}</code>`)
  ))
  text = text.replace(/\[([^\]\n]+)\]\(([^)\s]+)\)/g, (match, label: string, url: string) => {
    if (!/^(https?:\/\/|mailto:)/i.test(url)) return match
    const labelHtml = escapeHtml(label).replace(/\*\*([^*]+)\*\*/g, `<strong class="${STRONG_CLASS}">$1</strong>`)
    return keep(`<a class="${LINK_CLASS}" href="${escapeHtml(url)}" target="_blank" rel="noopener noreferrer">${labelHtml}</a>`)
  })
  text = escapeHtml(text)
  text = text.replace(/\*\*([^*\n]+)\*\*/g, `<strong class="${STRONG_CLASS}">$1</strong>`)
  text = text.replace(/__([^_\n]+)__/g, `<strong class="${STRONG_CLASS}">$1</strong>`)
  text = text.replace(/~~([^~\n]+)~~/g, '<del class="line-through opacity-70">$1</del>')
  text = text.replace(/\n/g, '<br>')
  return text.replace(/\u0000(\d+)\u0000/g, (_, index: string) => stash[Number(index)] ?? '')
}

function parseBlocks(source: string): DocBlock[] {
  const lines = source.replace(/\r\n?/g, '\n').split('\n')
  const blocks: DocBlock[] = []
  let paragraph: string[] = []
  let list: { ordered: boolean; items: string[] } | null = null
  const flushParagraph = (): void => {
    if (!paragraph.length) return
    blocks.push({ kind: 'paragraph', html: paragraph.map(renderInline).join('<br>') })
    paragraph = []
  }
  const flushList = (): void => {
    if (!list) return
    blocks.push({ kind: 'list', ordered: list.ordered, items: list.items })
    list = null
  }
  for (let index = 0; index < lines.length; index += 1) {
    const line = lines[index]
    const fence = /^\s*```\s*([\w.+-]*)\s*$/.exec(line)
    if (fence) {
      flushParagraph()
      flushList()
      const lang = fence[1] || ''
      const codeLines: string[] = []
      index += 1
      while (index < lines.length && !/^\s*```\s*$/.test(lines[index])) {
        codeLines.push(lines[index])
        index += 1
      }
      const code = codeLines.join('\n')
      const trimmed = code.trim()
      blocks.push({
        kind: 'code',
        lang,
        code,
        json: /json/i.test(lang) || trimmed.startsWith('{') || trimmed.startsWith('[')
      })
      continue
    }
    if (!line.trim()) {
      flushParagraph()
      flushList()
      continue
    }
    const heading = /^(#{1,6})\s+(.*)$/.exec(line)
    if (heading) {
      flushParagraph()
      flushList()
      blocks.push({ kind: 'heading', level: heading[1].length, html: renderInline(heading[2]) })
      continue
    }
    const bullet = /^\s*[-*+]\s+(.*)$/.exec(line)
    const ordered = /^\s*\d+[.)]\s+(.*)$/.exec(line)
    if (bullet || ordered) {
      flushParagraph()
      const isOrdered = Boolean(ordered)
      if (!list || list.ordered !== isOrdered) {
        flushList()
        list = { ordered: isOrdered, items: [] }
      }
      list.items.push((bullet?.[1] ?? ordered?.[1] ?? '').trim())
      continue
    }
    flushList()
    paragraph.push(line)
  }
  flushParagraph()
  flushList()
  return blocks
}

const blocks = computed(() => parseBlocks(props.text))
</script>

<template>
  <div
    v-if="blocks.length"
    class="ws-doc-md grid min-w-0 gap-1.5 text-[11px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]"
  >
    <template v-for="(block, index) in blocks" :key="index">
      <component
        :is="`h${Math.min(4, Math.max(3, block.level + 2))}`"
        v-if="block.kind === 'heading'"
        class="font-semibold text-[#18181b] dark:text-[#ededed]"
        v-html="block.html"
      ></component>
      <p
        v-else-if="block.kind === 'paragraph'"
        class="m-0 min-w-0 break-words"
        v-html="block.html"
      ></p>
      <component
        :is="block.ordered ? 'ol' : 'ul'"
        v-else-if="block.kind === 'list'"
        class="m-0 grid gap-0.5 pl-4"
        :class="block.ordered ? 'list-decimal' : 'list-disc'"
      >
        <li
          v-for="(item, itemIndex) in block.items"
          :key="itemIndex"
          class="min-w-0 break-words"
          v-html="renderInline(item)"
        ></li>
      </component>
      <ApiJsonCode v-else-if="block.json" :text="block.code" />
      <pre
        v-else
        class="ws-doc-pre m-0 max-w-full overflow-x-auto whitespace-pre-wrap break-words rounded-lg border border-black/[0.07] bg-black/[0.025] px-3 py-2 font-mono text-[11px] leading-[1.65] text-[#18181b] dark:border-white/[0.08] dark:bg-white/[0.04] dark:text-[#ededed]"
      ><code>{{ block.code }}</code></pre>
    </template>
  </div>
</template>
