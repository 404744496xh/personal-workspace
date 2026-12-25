<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import Button from '../../../shared/components/ui/Button.vue'
import Select from '../../../shared/components/ui/Select.vue'
import ResultPane from '../components/ResultPane.vue'
import { downloadText } from '../lib/download'
import { formatRsaKeyPair, generateRsaKeyMaterial } from '../lib/rsa'
import type { RsaKeyMaterial, RsaKeySize, RsaPrivateFormat, RsaPublicFormat } from '../lib/rsa'

const KEY_SIZES: { value: RsaKeySize; label: string }[] = [
  { value: 2048, label: '2048 位（推荐）' },
  { value: 3072, label: '3072 位' },
  { value: 4096, label: '4096 位' }
]

const PRIVATE_FORMATS: { value: RsaPrivateFormat; label: string }[] = [
  { value: 'pkcs8', label: 'PKCS#8（PRIVATE KEY）' },
  { value: 'pkcs1', label: 'PKCS#1（RSA PRIVATE KEY）' }
]

const PUBLIC_FORMATS: { value: RsaPublicFormat; label: string }[] = [
  { value: 'spki', label: 'SPKI（PUBLIC KEY）' },
  { value: 'pkcs1', label: 'PKCS#1（RSA PUBLIC KEY）' }
]

const keySize = ref<number>(2048)
const privateFormat = ref<RsaPrivateFormat>('pkcs8')
const publicFormat = ref<RsaPublicFormat>('spki')
const material = ref<RsaKeyMaterial | null>(null)
const error = ref('')
const generating = ref(false)
let requestSeq = 0

const keyPair = computed(() => (
  material.value
    ? formatRsaKeyPair(material.value, privateFormat.value, publicFormat.value)
    : { publicKey: '', privateKey: '' }
))

const publicLabel = computed(() => (
  `公钥（${keySize.value} 位 · ${publicFormat.value === 'pkcs1' ? 'PKCS#1' : 'SPKI'}）`
))

const privateLabel = computed(() => (
  `私钥（${keySize.value} 位 · ${privateFormat.value === 'pkcs1' ? 'PKCS#1' : 'PKCS#8'}）`
))

const placeholder = computed(() => (
  generating.value ? `正在生成 ${keySize.value} 位 RSA 密钥…` : '密钥会显示在这里'
))

const commands = computed(() => {
  const privateCommand = privateFormat.value === 'pkcs1'
    ? `openssl genrsa -traditional -out rsa_private_key.pem ${keySize.value}`
    : `openssl genpkey -algorithm RSA -pkeyopt rsa_keygen_bits:${keySize.value} -out rsa_private_key.pem`
  const publicCommand = publicFormat.value === 'pkcs1'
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
    kind === 'public' ? 'rsa_public_key.pem' : 'rsa_private_key.pem',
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
      <label class="flex w-[272px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">私钥格式</span>
        <Select v-model="privateFormat" aria-label="私钥格式">
          <option v-for="item in PRIVATE_FORMATS" :key="item.value" :value="item.value">{{ item.label }}</option>
        </Select>
      </label>
      <label class="flex w-[272px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">公钥格式</span>
        <Select v-model="publicFormat" aria-label="公钥格式">
          <option v-for="item in PUBLIC_FORMATS" :key="item.value" :value="item.value">{{ item.label }}</option>
        </Select>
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
          <Button size="sm" :disabled="!keyPair.publicKey" @click="downloadKey('public')">下载 .pem</Button>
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
          <Button size="sm" :disabled="!keyPair.privateKey" @click="downloadKey('private')">下载 .pem</Button>
        </template>
      </ResultPane>
    </div>

    <ResultPane
      label="对应命令（OpenSSL）"
      :text="commands"
      height-class="min-h-0"
      max-height-class="max-h-none"
    />

    <p class="text-[11.5px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
      命令会随所选密钥长度与私钥 / 公钥格式更新（OpenSSL 3；旧版 OpenSSL 1.1 的 <code class="rounded bg-black/[0.05] px-1 py-px font-mono text-[10.5px] dark:bg-white/[0.08]">openssl rsa</code> 默认输出传统 PKCS#1 格式）。切换格式只改变 PEM 编码，不会更换密钥；密钥在浏览器本地生成（Web Crypto），不会上传服务器，请妥善保管私钥，不要提交到代码仓库。
    </p>
  </div>
</template>
