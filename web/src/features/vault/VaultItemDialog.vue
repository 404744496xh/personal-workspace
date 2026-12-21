<script setup lang="ts">
import { computed, ref } from 'vue'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import Modal from '../../shared/components/ui/Modal.vue'
import Textarea from '../../shared/components/ui/Textarea.vue'
import { generatePassword } from './crypto'
import { API_PROVIDERS, ITEM_TYPES, fieldsFromTemplates, templateFields } from './templates'
import type { VaultCategory, VaultEntry, VaultField, VaultItemPayload, VaultItemType } from './types'

const props = defineProps<{
  entry: VaultEntry | null
  categories: VaultCategory[]
  busy: boolean
  error: string
}>()

const emit = defineEmits<{
  save: [payload: VaultItemPayload, newCategoryName: string | null]
  close: []
}>()

const editing = props.entry
const title = ref(editing?.payload.title ?? '')
const type = ref<string>(editing?.payload.type ?? 'login')
const categoryChoice = ref<string>(editing?.payload.categoryId
  && props.categories.some((item) => item.id === editing?.payload.categoryId)
  ? editing.payload.categoryId
  : '__none__')
const newCategory = ref('')
const favorite = ref(editing?.payload.favorite ?? false)
const notes = ref(editing?.payload.notes ?? '')
const fields = ref<VaultField[]>((editing?.payload.fields ?? templateFields('login')).map((field) => ({ ...field })))
const showValues = ref<Record<string, boolean>>({})
const providerLabel = ref('')
const localError = ref('')

const dialogTitle = computed(() => (editing ? '编辑条目' : '新建条目'))
const showProvider = computed(() => type.value === 'api_key')
const needsNewCategory = computed(() => categoryChoice.value === '__new__')
const errorText = computed(() => localError.value || props.error)

function fieldsAreBlank(): boolean {
  return fields.value.every((field) => !field.label.trim() && !field.value.trim())
}

function onTypeChange(value: string): void {
  type.value = value
  providerLabel.value = ''
  if (!editing || fieldsAreBlank()) {
    fields.value = templateFields(value as VaultItemType)
    showValues.value = {}
  }
}

function applyTemplate(): void {
  fields.value = templateFields(type.value as VaultItemType)
  showValues.value = {}
  localError.value = ''
}

function onProviderChange(value: string): void {
  providerLabel.value = value
  if (!value) return
  const preset = API_PROVIDERS.find((item) => item.label === value)
  if (!preset) return
  fields.value = fieldsFromTemplates(preset.fields, { 服务商: preset.label })
  showValues.value = {}
  if (!title.value.trim()) title.value = preset.title
}

function addField(): void {
  fields.value = [...fields.value, {
    id: crypto.randomUUID(),
    label: '',
    value: '',
    secret: true,
    multiline: false
  }]
}

function removeField(fieldId: string): void {
  fields.value = fields.value.filter((field) => field.id !== fieldId)
}

function fillGenerated(field: VaultField): void {
  field.value = generatePassword(20)
  showValues.value = { ...showValues.value, [field.id]: true }
}

function toggleValue(fieldId: string): void {
  showValues.value = { ...showValues.value, [fieldId]: !showValues.value[fieldId] }
}

// 不用原生 select：部分浏览器展开下拉时会触发 window blur，导致保险箱误锁
function chipClass(active: boolean): string {
  return active
    ? 'border-black/30 bg-black/[0.06] font-medium text-[#18181b] dark:border-white/30 dark:bg-white/[0.10] dark:text-[#ededed]'
    : 'border-black/[0.08] text-[#52525b] hover:bg-black/[0.04] dark:border-white/[0.10] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]'
}

function submit(): void {
  localError.value = ''
  const trimmedTitle = title.value.trim()
  if (!trimmedTitle) {
    localError.value = '请填写标题'
    return
  }
  if (trimmedTitle.length > 120) {
    localError.value = '标题不要超过 120 个字符'
    return
  }

  let categoryId = categoryChoice.value !== '__none__' && categoryChoice.value !== '__new__'
    ? categoryChoice.value
    : null
  let newCategoryName: string | null = null
  if (needsNewCategory.value) {
    const name = newCategory.value.trim()
    if (!name) {
      localError.value = '请填写新分类名称'
      return
    }
    if (name.length > 30) {
      localError.value = '分类名称不要超过 30 个字符'
      return
    }
    const existing = props.categories.find((item) => item.name.toLowerCase() === name.toLowerCase())
    if (existing) {
      categoryId = existing.id
    } else {
      newCategoryName = name
    }
  }

  const cleanedFields = fields.value
    .map((field) => ({
      id: field.id,
      label: field.label.trim() || '未命名字段',
      value: field.value,
      secret: field.secret,
      multiline: Boolean(field.multiline)
    }))
    .filter((field) => field.label !== '未命名字段' || field.value.trim() !== '')

  const resolvedType = ITEM_TYPES.some((item) => item.type === type.value)
    ? (type.value as VaultItemType)
    : 'custom'
  const now = new Date().toISOString()
  const payload: VaultItemPayload = {
    v: 1,
    kind: 'item',
    type: resolvedType,
    title: trimmedTitle,
    categoryId,
    favorite: favorite.value,
    fields: cleanedFields,
    notes: notes.value.trim(),
    createdAt: editing?.payload.createdAt ?? now,
    updatedAt: now
  }
  emit('save', payload, newCategoryName)
}
</script>

<template>
  <Modal :title="dialogTitle" size="wide" @close="emit('close')">
    <div class="space-y-4">
      <label class="block">
        <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">标题</span>
        <Input
          v-model="title"
          placeholder="例如：高德地图 Web 服务"
          autocomplete="off"
          maxlength="120"
        />
      </label>

      <div>
        <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">类型</span>
        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="item in ITEM_TYPES"
            :key="item.type"
            type="button"
            class="rounded-full border px-3 py-1 text-[12px] transition-colors"
            :class="chipClass(type === item.type)"
            @click="onTypeChange(item.type)"
          >{{ item.label }}</button>
        </div>
      </div>

      <div v-if="showProvider">
        <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">常见服务商（选择后填入模板字段）</span>
        <div class="flex flex-wrap gap-1.5">
          <button
            v-for="preset in API_PROVIDERS"
            :key="preset.label"
            type="button"
            class="rounded-full border px-3 py-1 text-[12px] transition-colors"
            :class="chipClass(providerLabel === preset.label)"
            @click="onProviderChange(preset.label)"
          >{{ preset.label }}</button>
        </div>
      </div>

      <div>
        <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">分类</span>
        <div class="flex flex-wrap gap-1.5">
          <button
            type="button"
            class="rounded-full border px-3 py-1 text-[12px] transition-colors"
            :class="chipClass(categoryChoice === '__none__')"
            @click="categoryChoice = '__none__'"
          >未分类</button>
          <button
            v-for="item in categories"
            :key="item.id"
            type="button"
            class="rounded-full border px-3 py-1 text-[12px] transition-colors"
            :class="chipClass(categoryChoice === item.id)"
            @click="categoryChoice = item.id"
          >{{ item.name }}</button>
          <button
            type="button"
            class="rounded-full border px-3 py-1 text-[12px] transition-colors"
            :class="chipClass(categoryChoice === '__new__')"
            @click="categoryChoice = '__new__'"
          >＋ 新建分类</button>
        </div>
        <div v-if="needsNewCategory" class="mt-2">
          <Input v-model="newCategory" placeholder="新分类名称，例如：AI 服务" autocomplete="off" maxlength="30" />
        </div>
      </div>

      <div class="flex items-center justify-between">
        <div class="flex items-center gap-2">
          <span class="text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">字段</span>
          <Button
            v-if="editing"
            variant="ghost"
            size="sm"
            class="!min-h-7 !px-2 !text-[12px]"
            @click="applyTemplate"
          >套用模板</Button>
        </div>
        <Button variant="secondary" size="sm" @click="addField">添加字段</Button>
      </div>

      <div v-if="!fields.length" class="rounded-[10px] border border-dashed border-black/[0.10] px-3 py-4 text-center text-[12px] text-[#52525b] dark:border-white/[0.12] dark:text-[#a1a1a1]">
        还没有字段，点击「添加字段」开始填写
      </div>

      <div v-else class="space-y-3">
        <div
          v-for="field in fields"
          :key="field.id"
          class="rounded-[10px] border border-black/[0.07] p-3 dark:border-white/[0.10]"
        >
          <div class="flex flex-wrap items-center gap-2">
            <Input
              v-model="field.label"
              class="!h-8 min-w-[140px] flex-1 !text-[13px]"
              placeholder="字段名称"
              autocomplete="off"
            />
            <label class="inline-flex items-center gap-1 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
              <input v-model="field.secret" type="checkbox" class="h-3.5 w-3.5 accent-[#18181b] dark:accent-[#ededed]">
              密文
            </label>
            <label class="inline-flex items-center gap-1 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
              <input v-model="field.multiline" type="checkbox" class="h-3.5 w-3.5 accent-[#18181b] dark:accent-[#ededed]">
              多行
            </label>
            <Button
              variant="ghost"
              size="sm"
              class="!min-h-7 !px-2 !text-[12px]"
              @click="removeField(field.id)"
            >删除</Button>
          </div>
          <div class="mt-2 flex items-start gap-2">
            <Textarea
              v-if="field.multiline"
              v-model="field.value"
              class="!rounded-lg !py-2 !text-[13px]"
              :rows="3"
              autocomplete="off"
              :class="field.secret && !showValues[field.id] ? 'font-mono' : ''"
              :placeholder="field.secret ? '密文内容' : '字段内容'"
            />
            <Input
              v-else
              v-model="field.value"
              class="!text-[13px]"
              :type="field.secret && !showValues[field.id] ? 'password' : 'text'"
              autocomplete="off"
              :placeholder="field.secret ? '密文内容' : '字段内容'"
            />
            <div class="flex shrink-0 gap-1">
              <Button
                v-if="field.secret"
                variant="ghost"
                size="sm"
                class="!min-h-9 !px-2 !text-[12px]"
                @click="toggleValue(field.id)"
              >{{ showValues[field.id] ? '隐藏' : '显示' }}</Button>
              <Button
                v-if="field.secret && !field.multiline"
                variant="ghost"
                size="sm"
                class="!min-h-9 !px-2 !text-[12px]"
                @click="fillGenerated(field)"
              >生成</Button>
            </div>
          </div>
        </div>
      </div>

      <label class="block">
        <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">备注</span>
        <Textarea v-model="notes" class="!rounded-lg !py-2 !text-[13px]" :rows="3" autocomplete="off" placeholder="用途、关联项目等（同样会加密）" />
      </label>

      <label class="inline-flex items-center gap-2 text-[13px]">
        <input v-model="favorite" type="checkbox" class="h-4 w-4 accent-[#18181b] dark:accent-[#ededed]">
        标记为收藏
      </label>

      <p v-if="errorText" class="text-[12px] text-[#dc2626] dark:text-[#f87171]">{{ errorText }}</p>

      <footer class="flex justify-end gap-2 pt-1">
        <Button variant="ghost" :disabled="busy" @click="emit('close')">取消</Button>
        <Button variant="primary" :disabled="busy" @click="submit">
          {{ busy ? '正在加密保存…' : '保存' }}
        </Button>
      </footer>
    </div>
  </Modal>
</template>
