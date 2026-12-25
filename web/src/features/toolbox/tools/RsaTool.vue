<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import Button from '../../../shared/components/ui/Button.vue'
import Select from '../../../shared/components/ui/Select.vue'
import ResultPane from '../components/ResultPane.vue'
import SegmentedTabs from '../components/SegmentedTabs.vue'
import { formatRsaKeyPair, generateRsaKeyMaterial } from '../lib/rsa'
import type { RsaKeyFormat, RsaKeyMaterial, RsaKeySize } from '../lib/rsa'

const KEY_SIZES: { value: RsaKeySize; label: string }[] = [
  { value: 2048, label: '2048 位（推荐）' },
  { value: 3072, label: '3072 位' },
  { value: 4096, label: '4096 位' }
]

const FORMAT_OPTIONS = [
  { value: 'pkcs8', label: 'PKCS#8 / SPKI' },
  { value: 'pkcs1', label: 'PKCS#1' }
]

const keySize = ref<number>(2048)
const format = ref<RsaKeyFormat>('pkcs8')
const material = ref<RsaKeyMaterial | null>(null)
const error = ref('')
const generating = ref(false)
let requestSeq = 0

const keyPair = computed(() => (
  material.value
    ? formatRsaKeyPair(material.value, format.value)
    : { publicKey: '', privateKey: '' }
))

const publicLabel = computed(() => (
  `公钥（${keySize.value} 位 · ${format.value === 'pkcs8' ? 'SPKI' : 'PKCS#1'}）`
))

const privateLabel = computed(() => (
  `私钥（${keySize.value} 位 · ${format.value === 'pkcs8' ? 'PKCS#8' : 'PKCS#1'}）`
))

const placeholder = computed(() => (
  generating.value ? `正在生成 ${keySize.value} 位 RSA 密钥…` : '密钥会显示在这里'
))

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

watch(keySize, () => {
  void generate()
}, { immediate: true })
</script>

<template>
  <div class="flex flex-col gap-4">
    <div class="flex flex-wrap items-end gap-3">
      <label class="flex w-[170px] flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">密钥长度</span>
        <Select v-model="keySize" aria-label="密钥长度">
          <option v-for="item in KEY_SIZES" :key="item.value" :value="item.value">{{ item.label }}</option>
        </Select>
      </label>
      <div class="flex flex-col gap-1.5">
        <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">密钥格式</span>
        <SegmentedTabs v-model="format" :options="FORMAT_OPTIONS" label="密钥格式" />
      </div>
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
      />
      <ResultPane
        :label="privateLabel"
        :text="keyPair.privateKey"
        :placeholder="placeholder"
        height-class="min-h-[300px]"
        max-height-class="max-h-[300px]"
      />
    </div>

    <p class="text-[11.5px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
      密钥在浏览器本地生成（Web Crypto），不会上传服务器；切换格式只改变 PEM 编码，不会更换密钥。PKCS#8 / SPKI 适用于 Java、Go、Node 等现代库，PKCS#1 适用于旧版 OpenSSL / PHP 等；请妥善保管私钥，不要提交到代码仓库。
    </p>
  </div>
</template>
