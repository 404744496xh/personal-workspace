<script setup lang="ts">
import { computed, ref } from 'vue'
import CodeArea from '../components/CodeArea.vue'
import HistoryButtons from '../components/HistoryButtons.vue'
import ResultPane from '../components/ResultPane.vue'
import Button from '../../../shared/components/ui/Button.vue'
import { decodeJwt } from '../lib/encoding'
import type { DecodedJwt, JwtClaim } from '../lib/encoding'
import { useHistory } from '../lib/history'

const token = ref('')

const { canUndo, canRedo, beginEdit, action, undo, redo } = useHistory<string>({
  snapshot: () => token.value,
  restore: (value) => {
    token.value = value
  },
  equals: (left, right) => left === right
})

const decoded = computed<{ data: DecodedJwt | null; error: string }>(() => {
  if (!token.value.trim()) return { data: null, error: '' }
  try {
    return { data: decodeJwt(token.value), error: '' }
  } catch (error) {
    return { data: null, error: error instanceof Error ? error.message : 'JWT 解码失败' }
  }
})

function handleInput(next: string): void {
  beginEdit()
  token.value = next
}

function clearToken(): void {
  action(() => {
    token.value = ''
  })
}

function claimLabel(claim: JwtClaim): string {
  if (claim.name === 'iat') return '签发时间'
  if (claim.name === 'exp') return claim.state === 'expired' ? '已过期' : '未过期'
  return claim.state === 'not-yet' ? '尚未生效' : '已生效'
}

function claimClass(claim: JwtClaim): string {
  if (claim.name === 'exp' && claim.state === 'expired') {
    return 'bg-[#dc2626]/10 text-[#dc2626] dark:bg-[#dc2626]/20 dark:text-[#f87171]'
  }
  if (claim.name === 'nbf' && claim.state === 'not-yet') {
    return 'bg-[#d97706]/10 text-[#d97706] dark:bg-[#d97706]/20 dark:text-[#fbbf24]'
  }
  return 'bg-black/[0.05] text-[#52525b] dark:bg-white/[0.08] dark:text-[#a1a1a1]'
}

function claimTitle(claim: JwtClaim): string {
  if (claim.name === 'exp') return '过期时间 exp'
  if (claim.name === 'iat') return '签发时间 iat'
  return '生效时间 nbf'
}
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="rounded-lg border border-black/[0.08] bg-black/[0.02] px-3 py-2 text-[12px] leading-relaxed text-[#52525b] dark:border-white/10 dark:bg-white/[0.03] dark:text-[#a1a1a1]">
      只解码展示 header 与 payload，不验证签名。请勿粘贴生产环境的敏感令牌。
    </div>

    <CodeArea
      :model-value="token"
      label="JWT"
      placeholder="粘贴 header.payload.signature 形式的 JWT"
      height-class="min-h-[120px]"
      @update:model-value="handleInput"
    >
      <template #actions>
        <HistoryButtons :can-undo="canUndo" :can-redo="canRedo" @undo="undo" @redo="redo" />
        <Button size="sm" :disabled="!token" @click="clearToken">清空</Button>
      </template>
    </CodeArea>

    <ResultPane
      v-if="decoded.error"
      label="解码结果"
      :error="decoded.error"
      height-class="min-h-0"
      max-height-class="max-h-none"
    />

    <template v-if="decoded.data">
      <div
        v-if="decoded.data.claims.length"
        class="overflow-hidden rounded-lg border border-black/[0.08] dark:border-white/10"
      >
        <div
          v-for="claim in decoded.data.claims"
          :key="claim.name"
          class="flex flex-wrap items-center gap-x-3 gap-y-1 border-b border-black/[0.06] px-3 py-2 last:border-b-0 dark:border-white/[0.08]"
        >
          <span class="w-[104px] shrink-0 text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">{{ claimTitle(claim) }}</span>
          <span class="font-mono text-[12px] text-[#18181b] dark:text-[#ededed]">{{ claim.localText }}</span>
          <span class="ml-auto rounded-md px-1.5 py-0.5 text-[11px]" :class="claimClass(claim)">{{ claimLabel(claim) }}</span>
        </div>
      </div>

      <div class="grid gap-4 xl:grid-cols-2">
        <ResultPane label="Header" :text="decoded.data.headerText" language="json" height-class="min-h-[140px]" />
        <ResultPane label="Payload" :text="decoded.data.payloadText" language="json" height-class="min-h-[140px]" />
      </div>
    </template>
  </div>
</template>
