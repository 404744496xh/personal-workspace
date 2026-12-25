<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import Button from '../../../shared/components/ui/Button.vue'
import Input from '../../../shared/components/ui/Input.vue'
import Select from '../../../shared/components/ui/Select.vue'
import ResultPane from '../components/ResultPane.vue'
import { downloadText } from '../lib/download'
import { formatOpenSshKeyPair, formatRsaKeyPair, generateRsaKeyMaterial } from '../lib/rsa'
import type { RsaKeyMaterial, RsaKeySize } from '../lib/rsa'

type OutputFormat = 'openssh' | 'pkcs8-spki' | 'pkcs1-spki' | 'pkcs1-pkcs1'

const KEY_SIZES: { value: RsaKeySize; label: string }[] = [
  { value: 4096, label: '4096 位（推荐）' },
  { value: 3072, label: '3072 位' },
  { value: 2048, label: '2048 位' }
]

const OUTPUT_FORMATS: { value: OutputFormat; label: string }[] = [
  { value: 'openssh', label: 'OpenSSH（ssh-keygen / GitHub SSH）' },
  { value: 'pkcs8-spki', label: 'PEM：PKCS#8 私钥 + SPKI 公钥' },
  { value: 'pkcs1-spki', label: 'PEM：PKCS#1 私钥 + SPKI 公钥' },
  { value: 'pkcs1-pkcs1', label: 'PEM：PKCS#1 私钥 + PKCS#1 公钥' }
]

const keySize = ref<number>(4096)
const outputFormat = ref<OutputFormat>('openssh')
const comment = ref('')
const material = ref<RsaKeyMaterial | null>(null)
const error = ref('')
const generating = ref(false)
let requestSeq = 0

const keyPair = computed(() => {
  if (!material.value) return { publicKey: '', privateKey: '' }
  if (outputFormat.value === 'openssh') {
    return formatOpenSshKeyPair(material.value, comment.value)
  }
  if (outputFormat.value === 'pkcs8-spki') {
    return formatRsaKeyPair(material.value, 'pkcs8', 'spki')
  }
  if (outputFormat.value === 'pkcs1-spki') {
    return formatRsaKeyPair(material.value, 'pkcs1', 'spki')
  }
  return formatRsaKeyPair(material.value, 'pkcs1', 'pkcs1')
})

const publicLabel = computed(() => {
  if (outputFormat.value === 'openssh') return `公钥（id_rsa.pub · ${keySize.value} 位）`
  const kind = outputFormat.value === 'pkcs1-pkcs1' ? 'PKCS#1' : 'SPKI'
  return `公钥（${keySize.value} 位 · ${kind}）`
})

const privateLabel = computed(() => {
  if (outputFormat.value === 'openssh') return `私钥（id_rsa · ${keySize.value} 位）`
  const kind = outputFormat.value === 'pkcs8-spki' ? 'PKCS#8' : 'PKCS#1'
  return `私钥（${keySize.value} 位 · ${kind}）`
})

const publicFileName = computed(() => (outputFormat.value === 'openssh' ? 'id_rsa.pub' : 'rsa_public_key.pem'))
const privateFileName = computed(() => (outputFormat.value === 'openssh' ? 'id_rsa' : 'rsa_private_key.pem'))

const placeholder = computed(() => (
  generating.value ? `正在生成 ${keySize.value} 位 RSA 密钥…` : '密钥会显示在这里'
))

const commands = computed(() => {
  if (outputFormat.value === 'openssh') {
    const clean = comment.value.trim().replace(/"/g, '\\"')
    const commentFlag = clean ? ` -C "${clean}"` : ''
    return `ssh-keygen -t rsa -b ${keySize.value}${commentFlag}`
  }
  const privateFormat = outputFormat.value === 'pkcs8-spki' ? 'pkcs8' : 'pkcs1'
  const publicFormat = outputFormat.value === 'pkcs1-pkcs1' ? 'pkcs1' : 'spki'
  const privateCommand = privateFormat === 'pkcs1'
    ? `openssl genrsa -traditional -out rsa_private_key.pem ${keySize.value}`
    : `openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:${keySize.value} -out rsa_private_key.pem`
  const publicCommand = publicFormat === 'pkcs1'
    ? 'openssl rsa -in rsa_private_key.pem -RSAPublicKey_out -out rsa_public_key.pem'
    : 'openssl rsa -in rsa_private_key.pem -pubout -out rsa_public_key.pem'
  return `${privateCommand}\n${publicCommand}`
})

async function generate(): Promise<void> {
  const seq = ++requestSeq
  generating.value = true
  error.value = ''
  material.value = null
  try {
    const result = await generateRsaKeyMaterial(keySize.value as RsaKeySize)
    if (seq !== requestSeq) return
    material.value = result
  } catch (err) {
    if (seq !== requestSeq) return
    error.value = err instanceof Error ? err.message : '生成失败'
  } finally {
    if (seq === requestSeq) generating.value = false
  }
}

function downloadKey(kind: 'public' | 'private'): void {
  const text = kind === 'public' ? keyPair.value.publicKey : keyPair.value.privateKey
  if (!text) return
  downloadText(
    kind === 'public' ? publicFileName.value : privateFileName.value,
    text,
    'application/x-pem-file'
  )
}

watch(keySize, () => {
  void generate()
}, { immediate: true })
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-end gap-3">
      <label class="flex w-[150px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">密钥长度</span>
        <Select v-model="keySize" aria-label="密钥长度">
          <option v-for="item in KEY_SIZES" :key="item.value" :value="item.value">{{ item.label }}</option>
        </Select>
      </label>
      <label class="flex w-[330px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">输出格式</span>
        <Select v-model="outputFormat" aria-label="输出格式">
          <option v-for="item in OUTPUT_FORMATS" :key="item.value" :value="item.value">{{ item.label }}</option>
        </Select>
      </label>
      <label v-if="outputFormat === 'openssh'" class="flex w-[240px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">注释（Comment）</span>
        <Input v-model="comment" placeholder="可选，例如 GitHub 邮箱" aria-label="密钥注释" />
      </label>
      <Button variant="primary" class="sm:ml-auto" :disabled="generating" @click="generate">
        {{ generating ? '生成中…' : '重新生成' }}
      </Button>
    </div>

    <div
      v-if="error"
      class="rounded-lg border border-[#dc2626]/25 bg-[#dc2626]/[0.04] px-3 py-2 text-[12.5px] leading-relaxed text-[#dc2626] dark:border-[#f87171]/25 dark:bg-[#f87171]/[0.06] dark:text-[#f87171]"
      role="alert"
    >
      {{ error }}
    </div>

    <div class="grid gap-4 lg:grid-cols-2">
      <ResultPane
        :label="publicLabel"
        :text="keyPair.publicKey"
        :placeholder="placeholder"
        height-class="min-h-[300px]"
        max-height-class="max-h-[300px]"
      >
        <template #actions>
          <Button size="sm" :disabled="!keyPair.publicKey" @click="downloadKey('public')">下载</Button>
        </template>
      </ResultPane>
      <ResultPane
        :label="privateLabel"
        :text="keyPair.privateKey"
        :placeholder="placeholder"
        height-class="min-h-[300px]"
        max-height-class="max-h-[300px]"
      >
        <template #actions>
          <Button size="sm" :disabled="!keyPair.privateKey" @click="downloadKey('private')">下载</Button>
        </template>
      </ResultPane>
    </div>

    <ResultPane
      label="对应命令"
      :text="commands"
      height-class="min-h-0"
      max-height-class="max-h-none"
    />

    <p v-if="outputFormat === 'openssh'" class="text-[11.5px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
      命令对应 <code class="rounded bg-black/[0.05] px-1 py-px font-mono text-[10.5px] dark:bg-white/[0.08]">ssh-keygen -t rsa</code> 的 OpenSSH 格式：生成的私钥未设口令（等价于 <code class="rounded bg-black/[0.05] px-1 py-px font-mono text-[10.5px] dark:bg-white/[0.08]">-N ""</code>），文件名对应 <code class="rounded bg-black/[0.05] px-1 py-px font-mono text-[10.5px] dark:bg-white/[0.08]">id_rsa</code> / <code class="rounded bg-black/[0.05] px-1 py-px font-mono text-[10.5px] dark:bg-white/[0.08]">id_rsa.pub</code>；把公钥内容贴到 GitHub → Settings → SSH and GPG keys 即可。密钥在浏览器本地生成（Web Crypto），不会上传服务器。
    </p>
    <p v-else class="text-[11.5px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
      命令会随所选密钥长度与输出格式更新（OpenSSL 3；旧版 OpenSSL 1.1 的 <code class="rounded bg-black/[0.05] px-1 py-px font-mono text-[10.5px] dark:bg-white/[0.08]">openssl rsa</code> 默认输出传统 PKCS#1 格式）。切换格式只改变 PEM 编码，不会更换密钥；密钥在浏览器本地生成（Web Crypto），不会上传服务器，请妥善保管私钥，不要提交到代码仓库。
    </p>
  </div>
</template>
