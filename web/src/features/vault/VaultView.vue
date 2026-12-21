<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { ApiError } from '../../shared/api'
import { formatDateTime, messageOf } from '../../shared/utils'
import {
  clearLegacyLocalKey,
  clearVaultSession,
  readLegacyLocalKey,
  readVaultSession,
  saveVaultSession
} from '../../shared/vaultPrefs'
import { useToast } from '../../shared/lib/toast'
import Button from '../../shared/components/ui/Button.vue'
import Input from '../../shared/components/ui/Input.vue'
import Modal from '../../shared/components/ui/Modal.vue'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import Toast from '../../shared/components/Toast.vue'
import { createVaultItem, deleteVaultItem, getVault, restoreVault, setupVault, updateVaultItem, updateVaultKey } from './api'
import { downloadVaultBackup, parseVaultBackup } from './backup'
import {
  KDF_ITERATIONS,
  KDF_NAME,
  createVaultKeys,
  decryptPayload,
  encryptPayload,
  fromBase64,
  importDek,
  masterPasswordError,
  randomBytes,
  toBase64,
  unwrapRawKey,
  wrapRawKey
} from './crypto'
import { typeLabel } from './templates'
import VaultCategoriesDialog from './VaultCategoriesDialog.vue'
import VaultItemDialog from './VaultItemDialog.vue'
import VaultMasterPasswordDialog from './VaultMasterPasswordDialog.vue'
import type {
  VaultBackup,
  VaultCategory,
  VaultEntry,
  VaultField,
  VaultItemPayload,
  VaultKeyPayload,
  VaultMetaPayload,
  VaultMetaRecord,
  VaultPayload,
  VaultState
} from './types'

const emit = defineEmits<{ unauthorized: [] }>()
const { toast, show } = useToast()

const loading = ref(true)
const loadError = ref('')
const vaultState = ref<VaultState | null>(null)
const unlocked = ref(false)

// 解锁后的密钥和解密结果只放在当前组件与页面内存里，不写浏览器存储
const dekKey = ref<CryptoKey | null>(null)
const dekRaw = ref<Uint8Array | null>(null)
const entries = ref<VaultEntry[]>([])
const metaRecord = ref<VaultMetaRecord | null>(null)

const setupPassword = ref('')
const setupConfirm = ref('')
const setupBusy = ref(false)
const setupError = ref('')

const unlockPassword = ref('')
const unlockBusy = ref(false)
const unlockError = ref('')

// 上一版无密码模式遗留在 localStorage 的密钥，首次打开时引导设置主密码完成迁移
const pendingLegacyRaw = ref<Uint8Array | null>(null)
const migratePassword = ref('')
const migrateConfirm = ref('')
const migrateBusy = ref(false)
const migrateError = ref('')

const keyword = ref('')
const categoryFilter = ref('all')
const selectedId = ref<string | null>(null)
const revealed = ref<Record<string, boolean>>({})

const itemDialogOpen = ref(false)
const editingEntry = ref<VaultEntry | null>(null)
const itemSaving = ref(false)
const itemError = ref('')

const categoriesDialogOpen = ref(false)
const categoriesSaving = ref(false)
const categoriesError = ref('')

const masterDialogOpen = ref(false)
const masterBusy = ref(false)
const masterError = ref('')

const pendingDelete = ref<VaultEntry | null>(null)

const restoreInput = ref<HTMLInputElement | null>(null)
const restoreBackup = ref<VaultBackup | null>(null)
const restoreSourceName = ref('')
const restorePassword = ref('')
const restoreConfirm = ref('')
const restoreBusy = ref(false)
const restoreError = ref('')

const phase = computed<'loading' | 'error' | 'setup' | 'migrate' | 'locked' | 'unlocked'>(() => {
  if (loading.value) return 'loading'
  if (loadError.value) return 'error'
  if (!vaultState.value?.initialized || !vaultState.value.vault) return 'setup'
  if (pendingLegacyRaw.value) return 'migrate'
  return unlocked.value ? 'unlocked' : 'locked'
})

const categories = computed<VaultCategory[]>(() => metaRecord.value?.payload.categories ?? [])
const categoryById = computed(() => new Map(categories.value.map((item) => [item.id, item])))

const categoryCounts = computed<Record<string, number>>(() => {
  const counts: Record<string, number> = {}
  for (const entry of entries.value) {
    const id = entry.payload.categoryId
    if (id && categoryById.value.has(id)) counts[id] = (counts[id] ?? 0) + 1
  }
  return counts
})

const favoriteCount = computed(() => entries.value.filter((entry) => entry.payload.favorite).length)
const uncategorizedCount = computed(() => entries.value.filter((entry) => !categoryOf(entry)).length)

const sortedEntries = computed(() => [...entries.value].sort((left, right) => {
  if (left.payload.favorite !== right.payload.favorite) return left.payload.favorite ? -1 : 1
  return (right.payload.updatedAt || '').localeCompare(left.payload.updatedAt || '')
}))

const filteredEntries = computed(() => {
  const needle = keyword.value.trim().toLowerCase()
  return sortedEntries.value.filter((entry) => {
    const category = categoryOf(entry)
    if (categoryFilter.value === 'favorites' && !entry.payload.favorite) return false
    if (categoryFilter.value === 'uncategorized' && category) return false
    if (categoryFilter.value !== 'all' && categoryFilter.value !== 'favorites'
      && categoryFilter.value !== 'uncategorized' && entry.payload.categoryId !== categoryFilter.value) {
      return false
    }
    if (!needle) return true
    const haystack = [
      entry.payload.title,
      entry.payload.notes,
      typeLabel(entry.payload.type),
      category?.name ?? '',
      ...entry.payload.fields.map((field) => `${field.label}\n${field.value}`)
    ].join('\n').toLowerCase()
    return haystack.includes(needle)
  })
})

const selectedEntry = computed(() =>
  filteredEntries.value.find((entry) => entry.id === selectedId.value) ?? null)

const restoreNeedsNewPassword = computed(() => Boolean(restoreBackup.value?.key))

watch(filteredEntries, (list) => {
  if (!list.length) {
    selectedId.value = null
    return
  }
  if (!list.some((entry) => entry.id === selectedId.value)) {
    selectedId.value = list[0].id
  }
}, { immediate: true })

function categoryOf(entry: VaultEntry): VaultCategory | null {
  if (!entry.payload.categoryId) return null
  return categoryById.value.get(entry.payload.categoryId) ?? null
}

function handleUnauthorized(error: unknown): boolean {
  if (error instanceof ApiError && error.status === 401) {
    emit('unauthorized')
    return true
  }
  return false
}

function normalizeItem(raw: VaultItemPayload): VaultItemPayload {
  const fields: VaultField[] = Array.isArray(raw.fields)
    ? raw.fields.map((field, index) => ({
      id: field.id || `field-${index}`,
      label: field.label ?? '',
      value: field.value ?? '',
      secret: Boolean(field.secret),
      multiline: Boolean(field.multiline)
    }))
    : []
  return {
    v: 1,
    kind: 'item',
    type: raw.type ?? 'custom',
    title: raw.title ?? '未命名',
    categoryId: raw.categoryId ?? null,
    favorite: Boolean(raw.favorite),
    fields,
    notes: raw.notes ?? '',
    createdAt: raw.createdAt ?? '',
    updatedAt: raw.updatedAt ?? ''
  }
}

async function decryptState(
  state: VaultState,
  key: CryptoKey
): Promise<{ entries: VaultEntry[]; meta: VaultMetaRecord | null }> {
  const nextEntries: VaultEntry[] = []
  let meta: VaultMetaRecord | null = null
  for (const record of state.items) {
    const payload = await decryptPayload<VaultPayload>(key, record.id, record.ciphertext)
    if (!payload || typeof payload !== 'object') continue
    if (payload.kind === 'meta') {
      meta = {
        id: record.id,
        revision: record.revision,
        payload: {
          v: 1,
          kind: 'meta',
          categories: Array.isArray(payload.categories)
            ? payload.categories.map((item) => ({ id: item.id, name: item.name }))
            : []
        }
      }
      continue
    }
    if (payload.kind === 'item') {
      nextEntries.push({
        id: record.id,
        revision: record.revision,
        createdAt: record.createdAt,
        updatedAt: record.updatedAt,
        payload: normalizeItem(payload)
      })
    }
  }
  return { entries: nextEntries, meta }
}

function applyDecrypted(
  state: VaultState,
  raw: Uint8Array,
  key: CryptoKey,
  decrypted: { entries: VaultEntry[]; meta: VaultMetaRecord | null }
): void {
  vaultState.value = state
  entries.value = decrypted.entries
  metaRecord.value = decrypted.meta
  dekRaw.value = raw
  dekKey.value = key
  unlocked.value = true
}

async function loadVault(): Promise<void> {
  loading.value = true
  loadError.value = ''
  unlockError.value = ''
  pendingLegacyRaw.value = null
  try {
    const state = await getVault()
    vaultState.value = state
    if (!state.initialized || !state.vault) return

    // 上一版无密码模式把密钥存在 localStorage：能解开就引导设置主密码升级，不直接展示明文
    const legacy = readLegacyLocalKey()
    if (legacy) {
      try {
        const raw = fromBase64(legacy)
        const key = await importDek(raw)
        await decryptState(state, key)
        pendingLegacyRaw.value = raw
        return
      } catch {
        // 遗留密钥无法解开当前保险箱时忽略，继续走正常解锁
      }
    }

    // 同一次页面会话里已解锁过，直接恢复，不重复输入主密码
    const saved = readVaultSession()
    if (saved) {
      try {
        const raw = fromBase64(saved)
        const key = await importDek(raw)
        const decrypted = await decryptState(state, key)
        applyDecrypted(state, raw, key, decrypted)
        return
      } catch {
        clearVaultSession()
        unlockError.value = '会话密钥已失效，请重新输入主密码'
      }
    }
  } catch (error) {
    if (handleUnauthorized(error)) return
    loadError.value = messageOf(error)
  } finally {
    loading.value = false
  }
}

async function submitSetup(): Promise<void> {
  setupError.value = ''
  const problem = masterPasswordError(setupPassword.value)
  if (problem) {
    setupError.value = problem
    return
  }
  if (setupPassword.value !== setupConfirm.value) {
    setupError.value = '两次输入的主密码不一致'
    return
  }
  setupBusy.value = true
  try {
    const keys = await createVaultKeys(setupPassword.value)
    const state = await setupVault({
      kdf: keys.kdf,
      iterations: keys.iterations,
      salt: keys.salt,
      wrappedKey: keys.wrappedKey,
      keyVersion: keys.keyVersion
    })
    const meta: VaultMetaPayload = { v: 1, kind: 'meta', categories: [] }
    const metaId = crypto.randomUUID()
    try {
      const ciphertext = await encryptPayload(keys.key, metaId, meta)
      const record = await createVaultItem({ id: metaId, ciphertext })
      metaRecord.value = { id: metaId, revision: record.revision, payload: meta }
    } catch {
      metaRecord.value = null
    }
    vaultState.value = state
    entries.value = []
    saveVaultSession(toBase64(keys.raw))
    dekRaw.value = keys.raw
    dekKey.value = keys.key
    unlocked.value = true
    setupPassword.value = ''
    setupConfirm.value = ''
    show('保险箱已创建，建议立即导出加密备份')
  } catch (error) {
    if (handleUnauthorized(error)) return
    setupError.value = messageOf(error)
    if (error instanceof ApiError && error.status === 409) {
      await loadVault()
    }
  } finally {
    setupBusy.value = false
  }
}

async function submitMigrate(): Promise<void> {
  migrateError.value = ''
  const raw = pendingLegacyRaw.value
  const headerValue = vaultState.value?.vault
  if (!raw || !headerValue) return
  const problem = masterPasswordError(migratePassword.value)
  if (problem) {
    migrateError.value = problem
    return
  }
  if (migratePassword.value !== migrateConfirm.value) {
    migrateError.value = '两次输入的主密码不一致'
    return
  }
  migrateBusy.value = true
  try {
    const salt = randomBytes(16)
    const wrappedKey = await wrapRawKey(raw, migratePassword.value, salt, KDF_ITERATIONS)
    const updated = await updateVaultKey({
      kdf: KDF_NAME,
      iterations: KDF_ITERATIONS,
      salt: toBase64(salt),
      wrappedKey,
      keyVersion: (headerValue.keyVersion || 1) + 1
    })
    const key = await importDek(raw)
    const decrypted = await decryptState(updated, key)
    clearLegacyLocalKey()
    saveVaultSession(toBase64(raw))
    pendingLegacyRaw.value = null
    applyDecrypted(updated, raw, key, decrypted)
    migratePassword.value = ''
    migrateConfirm.value = ''
    show('已设置主密码并升级完成')
  } catch (error) {
    if (handleUnauthorized(error)) return
    migrateError.value = messageOf(error)
  } finally {
    migrateBusy.value = false
  }
}

async function unlockWithPassword(): Promise<void> {
  unlockError.value = ''
  const headerValue = vaultState.value?.vault
  if (!headerValue) return
  if (!unlockPassword.value) {
    unlockError.value = '请输入主密码'
    return
  }
  unlockBusy.value = true
  try {
    const raw = await unwrapRawKey(
      headerValue.wrappedKey,
      unlockPassword.value,
      headerValue.salt,
      headerValue.iterations
    )
    const key = await importDek(raw)
    const state = await getVault()
    if (!state.initialized || !state.vault) throw new Error('保险箱状态异常，请刷新后重试')
    const decrypted = await decryptState(state, key)
    saveVaultSession(toBase64(raw))
    applyDecrypted(state, raw, key, decrypted)
    unlockPassword.value = ''
  } catch (error) {
    if (handleUnauthorized(error)) return
    unlockError.value = messageOf(error)
  } finally {
    unlockBusy.value = false
  }
}

function resetSessionUi(): void {
  revealed.value = {}
  selectedId.value = null
  keyword.value = ''
  categoryFilter.value = 'all'
  itemDialogOpen.value = false
  editingEntry.value = null
  itemError.value = ''
  categoriesDialogOpen.value = false
  categoriesError.value = ''
  masterDialogOpen.value = false
  masterError.value = ''
  pendingDelete.value = null
  unlockError.value = ''
}

function clearMemory(): void {
  unlocked.value = false
  dekKey.value = null
  dekRaw.value = null
  entries.value = []
  metaRecord.value = null
  resetSessionUi()
  setupPassword.value = ''
  setupConfirm.value = ''
  unlockPassword.value = ''
}

function lock(): void {
  clearVaultSession()
  clearMemory()
  show('保险箱已锁定')
}

function openCreate(): void {
  editingEntry.value = null
  itemError.value = ''
  itemDialogOpen.value = true
}

function openEdit(entry: VaultEntry): void {
  editingEntry.value = entry
  itemError.value = ''
  itemDialogOpen.value = true
}

async function persistCategories(nextCategories: VaultCategory[]): Promise<void> {
  const key = dekKey.value
  if (!key) throw new Error('保险箱已锁定')
  const payload: VaultMetaPayload = { v: 1, kind: 'meta', categories: nextCategories }
  if (metaRecord.value) {
    const current = metaRecord.value
    const ciphertext = await encryptPayload(key, current.id, payload)
    const record = await updateVaultItem(current.id, {
      ciphertext,
      expectedRevision: current.revision
    })
    metaRecord.value = { id: current.id, revision: record.revision, payload }
  } else {
    const id = crypto.randomUUID()
    const ciphertext = await encryptPayload(key, id, payload)
    const record = await createVaultItem({ id, ciphertext })
    metaRecord.value = { id, revision: record.revision, payload }
  }
}

async function addCategory(name: string): Promise<VaultCategory> {
  const existing = categories.value.find((item) => item.name.toLowerCase() === name.toLowerCase())
  if (existing) return existing
  const created: VaultCategory = { id: crypto.randomUUID(), name }
  await persistCategories([...categories.value, created])
  return created
}

async function handleSaveItem(payload: VaultItemPayload, newCategoryName: string | null): Promise<void> {
  const key = dekKey.value
  if (!key) return
  itemError.value = ''
  itemSaving.value = true
  try {
    let nextPayload = payload
    if (newCategoryName) {
      const created = await addCategory(newCategoryName)
      nextPayload = { ...payload, categoryId: created.id }
    }
    if (editingEntry.value) {
      const id = editingEntry.value.id
      const ciphertext = await encryptPayload(key, id, nextPayload)
      const record = await updateVaultItem(id, {
        ciphertext,
        expectedRevision: editingEntry.value.revision
      })
      entries.value = entries.value.map((entry) => entry.id === id
        ? { ...entry, revision: record.revision, updatedAt: record.updatedAt, payload: nextPayload }
        : entry)
      selectedId.value = id
      show('条目已更新')
    } else {
      const id = crypto.randomUUID()
      const ciphertext = await encryptPayload(key, id, nextPayload)
      const record = await createVaultItem({ id, ciphertext })
      entries.value = [...entries.value, {
        id,
        revision: record.revision,
        createdAt: record.createdAt,
        updatedAt: record.updatedAt,
        payload: nextPayload
      }]
      selectedId.value = id
      show('条目已保存')
    }
    itemDialogOpen.value = false
    editingEntry.value = null
  } catch (error) {
    if (handleUnauthorized(error)) return
    if (error instanceof ApiError && error.status === 409) {
      itemError.value = '条目或分类已在其他页面修改，请锁定后重新进入'
      return
    }
    itemError.value = messageOf(error)
  } finally {
    itemSaving.value = false
  }
}

async function handleSaveCategories(nextCategories: VaultCategory[]): Promise<void> {
  if (!dekKey.value) return
  categoriesError.value = ''
  categoriesSaving.value = true
  try {
    await persistCategories(nextCategories)
    categoriesDialogOpen.value = false
    const validIds = new Set(nextCategories.map((item) => item.id))
    if (categoryFilter.value !== 'all' && categoryFilter.value !== 'favorites'
      && categoryFilter.value !== 'uncategorized' && !validIds.has(categoryFilter.value)) {
      categoryFilter.value = 'all'
    }
    show('分类已更新')
  } catch (error) {
    if (handleUnauthorized(error)) return
    if (error instanceof ApiError && error.status === 409) {
      categoriesError.value = '分类已在其他页面修改，请锁定后重新进入'
      return
    }
    categoriesError.value = messageOf(error)
  } finally {
    categoriesSaving.value = false
  }
}

async function toggleFavorite(entry: VaultEntry): Promise<void> {
  const key = dekKey.value
  if (!key) return
  const payload: VaultItemPayload = {
    ...entry.payload,
    favorite: !entry.payload.favorite,
    updatedAt: new Date().toISOString()
  }
  try {
    const ciphertext = await encryptPayload(key, entry.id, payload)
    const record = await updateVaultItem(entry.id, {
      ciphertext,
      expectedRevision: entry.revision
    })
    entries.value = entries.value.map((item) => item.id === entry.id
      ? { ...item, revision: record.revision, updatedAt: record.updatedAt, payload }
      : item)
  } catch (error) {
    if (handleUnauthorized(error)) return
    show(error instanceof ApiError && error.status === 409
      ? '条目已在其他页面修改，请锁定后重新进入'
      : messageOf(error))
  }
}

async function confirmDelete(): Promise<void> {
  const target = pendingDelete.value
  if (!target) return
  try {
    await deleteVaultItem(target.id)
    entries.value = entries.value.filter((entry) => entry.id !== target.id)
    pendingDelete.value = null
    show('条目已删除')
  } catch (error) {
    if (handleUnauthorized(error)) return
    if (error instanceof ApiError && error.status === 404) {
      entries.value = entries.value.filter((entry) => entry.id !== target.id)
      pendingDelete.value = null
      return
    }
    show(messageOf(error))
  }
}

async function handleChangeMaster(currentPassword: string, nextPassword: string): Promise<void> {
  const raw = dekRaw.value
  const headerValue = vaultState.value?.vault
  if (!raw || !headerValue) return
  masterError.value = ''
  masterBusy.value = true
  try {
    const verified = await unwrapRawKey(
      headerValue.wrappedKey,
      currentPassword,
      headerValue.salt,
      headerValue.iterations
    )
    if (toBase64(verified) !== toBase64(raw)) {
      masterError.value = '当前主密码不正确'
      return
    }
    const salt = randomBytes(16)
    const wrappedKey = await wrapRawKey(raw, nextPassword, salt, headerValue.iterations)
    const updated = await updateVaultKey({
      kdf: headerValue.kdf,
      iterations: headerValue.iterations,
      salt: toBase64(salt),
      wrappedKey,
      keyVersion: headerValue.keyVersion + 1
    })
    vaultState.value = updated
    masterDialogOpen.value = false
    show('主密码已更新')
  } catch (error) {
    if (handleUnauthorized(error)) return
    masterError.value = messageOf(error)
  } finally {
    masterBusy.value = false
  }
}

async function exportBackup(): Promise<void> {
  try {
    const state = await getVault()
    if (!state.initialized || !state.vault) throw new Error('保险箱尚未初始化')
    vaultState.value = state
    downloadVaultBackup({
      format: 'workspace-vault',
      version: 1,
      exportedAt: new Date().toISOString(),
      vault: state.vault,
      items: state.items
    })
    show('已导出加密备份（恢复时需要主密码）')
  } catch (error) {
    if (handleUnauthorized(error)) return
    show(messageOf(error))
  }
}

function openRestorePicker(): void {
  restoreInput.value?.click()
}

async function onRestoreFileChange(event: Event): Promise<void> {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  restoreError.value = ''
  try {
    const backup = parseVaultBackup(await file.text())
    restoreBackup.value = backup
    restorePassword.value = ''
    restoreConfirm.value = ''
    restoreSourceName.value = file.name
  } catch (error) {
    show(messageOf(error))
  }
}

function closeRestore(): void {
  restoreBackup.value = null
  restorePassword.value = ''
  restoreConfirm.value = ''
  restoreError.value = ''
  restoreSourceName.value = ''
}

async function confirmRestore(): Promise<void> {
  const backup = restoreBackup.value
  if (!backup) return
  restoreError.value = ''
  let raw: Uint8Array
  let headerPayload: VaultKeyPayload
  if (backup.key) {
    // 上一版免密备份：文件带原始密钥，恢复时要求为保险箱设置新的主密码
    const problem = masterPasswordError(restorePassword.value)
    if (problem) {
      restoreError.value = problem
      return
    }
    if (restorePassword.value !== restoreConfirm.value) {
      restoreError.value = '两次输入的主密码不一致'
      return
    }
    try {
      raw = fromBase64(backup.key)
    } catch {
      restoreError.value = '备份文件里的密钥格式不正确'
      return
    }
    if (raw.length !== 32) {
      restoreError.value = '备份文件里的密钥格式不正确'
      return
    }
    const salt = randomBytes(16)
    headerPayload = {
      kdf: KDF_NAME,
      iterations: KDF_ITERATIONS,
      salt: toBase64(salt),
      wrappedKey: await wrapRawKey(raw, restorePassword.value, salt, KDF_ITERATIONS),
      keyVersion: (backup.vault.keyVersion || 1) + 1
    }
  } else {
    if (!restorePassword.value) {
      restoreError.value = '请输入备份文件的主密码'
      return
    }
    try {
      raw = await unwrapRawKey(
        backup.vault.wrappedKey,
        restorePassword.value,
        backup.vault.salt,
        backup.vault.iterations
      )
    } catch (error) {
      restoreError.value = messageOf(error)
      return
    }
    headerPayload = {
      kdf: backup.vault.kdf,
      iterations: backup.vault.iterations,
      salt: backup.vault.salt,
      wrappedKey: backup.vault.wrappedKey,
      keyVersion: backup.vault.keyVersion
    }
  }
  restoreBusy.value = true
  try {
    const key = await importDek(raw)
    for (const item of backup.items) {
      await decryptPayload(key, item.id, item.ciphertext)
    }
    const state = await restoreVault({
      vault: headerPayload,
      items: backup.items.map((item) => ({ id: item.id, ciphertext: item.ciphertext }))
    })
    const decrypted = await decryptState(state, key)
    clearLegacyLocalKey()
    saveVaultSession(toBase64(raw))
    applyDecrypted(state, raw, key, decrypted)
    resetSessionUi()
    const count = backup.items.length
    closeRestore()
    show(`已从备份恢复 ${count} 个条目`)
  } catch (error) {
    if (handleUnauthorized(error)) return
    restoreError.value = messageOf(error)
  } finally {
    restoreBusy.value = false
  }
}

function isRevealed(entryId: string, fieldId: string): boolean {
  return Boolean(revealed.value[`${entryId}:${fieldId}`])
}

function toggleReveal(entryId: string, fieldId: string): void {
  const key = `${entryId}:${fieldId}`
  revealed.value = { ...revealed.value, [key]: !revealed.value[key] }
}

function maskValue(value: string): string {
  if (!value) return '—'
  return '•'.repeat(Math.min(Math.max(value.length, 8), 16))
}

async function copySecret(value: string): Promise<void> {
  if (!value) return
  if (!navigator.clipboard?.writeText) {
    show('当前页面不支持剪贴板复制（需要 HTTPS 或 localhost）')
    return
  }
  try {
    await navigator.clipboard.writeText(value)
    show('已复制，30 秒后自动清除剪贴板')
    const snapshot = value
    window.setTimeout(async () => {
      try {
        if ((await navigator.clipboard.readText()) === snapshot) {
          await navigator.clipboard.writeText('')
        }
      } catch {
        // 浏览器不允许读剪贴板时只能依赖用户后续覆盖
      }
    }, 30_000)
  } catch {
    show('复制失败，请检查剪贴板权限')
  }
}

function filterChipClass(active: boolean): string {
  return active
    ? 'border-black/30 bg-black/[0.06] font-medium text-[#18181b] dark:border-white/30 dark:bg-white/[0.10] dark:text-[#ededed]'
    : 'border-black/[0.08] text-[#52525b] hover:bg-black/[0.04] dark:border-white/[0.10] dark:text-[#a1a1a1] dark:hover:bg-white/[0.06]'
}

onMounted(() => {
  void loadVault()
})

onBeforeUnmount(() => {
  clearMemory()
})
</script>

<template>
  <section class="ws-vault text-[#18181b] dark:text-[#ededed]">
    <input
      ref="restoreInput"
      type="file"
      accept=".json,application/json"
      class="hidden"
      @change="onRestoreFileChange"
    >

    <div v-if="phase === 'loading'" class="flex items-center justify-center gap-2 py-16 text-[13px] text-[#52525b] dark:text-[#a1a1a1]">
      正在读取保险箱…
    </div>

    <div v-else-if="phase === 'error'" class="flex flex-col items-center gap-3 py-16 text-center">
      <p class="text-[13px] text-[#dc2626] dark:text-[#f87171]">{{ loadError }}</p>
      <Button variant="secondary" size="sm" @click="loadVault">重试</Button>
    </div>

    <div v-else-if="phase === 'setup'" class="mx-auto max-w-[460px] space-y-4 py-4">
      <div>
        <h3 class="text-[16px] font-semibold">设置主密码并启用保险箱</h3>
        <p class="mt-2 text-[13px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
          密码和密钥在浏览器本地用主密码加密，服务端只存密文，也不会进入搜索、报告或 AI。
          主密码不会上传，解锁一次后本次打开页面期间无需重复输入。
        </p>
      </div>
      <label class="block">
        <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">主密码</span>
        <Input
          v-model="setupPassword"
          type="password"
          autocomplete="new-password"
          placeholder="主密码"
        />
      </label>
      <label class="block">
        <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">确认主密码</span>
        <Input
          v-model="setupConfirm"
          type="password"
          autocomplete="new-password"
          @keyup.enter="submitSetup"
        />
      </label>
      <div class="rounded-[10px] border border-[#d97706]/30 bg-[#d97706]/[0.06] p-3 text-[12px] leading-relaxed text-[#92400e] dark:text-[#fbbf24]">
        主密码无法找回，请创建后立即导出加密备份；刷新页面、关闭标签或点「锁定」后需要重新输入主密码。
      </div>
      <p v-if="setupError" class="text-[12px] text-[#dc2626] dark:text-[#f87171]">{{ setupError }}</p>
      <div class="flex flex-wrap items-center gap-3">
        <Button variant="primary" :disabled="setupBusy" @click="submitSetup">
          {{ setupBusy ? '正在创建…' : '启用保险箱' }}
        </Button>
        <button
          type="button"
          class="text-[12px] text-[#52525b] underline underline-offset-2 hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]"
          @click="openRestorePicker"
        >已有备份？从备份恢复</button>
      </div>
    </div>

    <div v-else-if="phase === 'migrate'" class="mx-auto max-w-[460px] space-y-4 py-4">
      <div>
        <h3 class="text-[16px] font-semibold">为保险箱设置主密码</h3>
        <p class="mt-2 text-[13px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
          检测到上一版保存在当前浏览器的免密密钥。设置主密码后会用主密码重新保护数据密钥，
          原有条目保持不变；之后需要输入主密码解锁。
        </p>
      </div>
      <label class="block">
        <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">主密码</span>
        <Input
          v-model="migratePassword"
          type="password"
          autocomplete="new-password"
          placeholder="主密码"
        />
      </label>
      <label class="block">
        <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">确认主密码</span>
        <Input
          v-model="migrateConfirm"
          type="password"
          autocomplete="new-password"
          @keyup.enter="submitMigrate"
        />
      </label>
      <p v-if="migrateError" class="text-[12px] text-[#dc2626] dark:text-[#f87171]">{{ migrateError }}</p>
      <Button variant="primary" :disabled="migrateBusy" @click="submitMigrate">
        {{ migrateBusy ? '正在升级…' : '设置主密码并升级' }}
      </Button>
    </div>

    <div v-else-if="phase === 'locked'" class="mx-auto max-w-[420px] py-8 text-center">
      <div class="mx-auto flex h-12 w-12 items-center justify-center rounded-full bg-black/[0.05] dark:bg-white/[0.08]">
        <svg class="h-6 w-6" viewBox="0 0 24 24" fill="none" aria-hidden="true">
          <rect x="5" y="10.5" width="14" height="9.5" rx="2.2" stroke="currentColor" stroke-width="1.7" />
          <path d="M8 10.5V8a4 4 0 0 1 8 0v2.5" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" />
          <circle cx="12" cy="15.2" r="1.3" fill="currentColor" />
        </svg>
      </div>
      <h3 class="mt-3 text-[16px] font-semibold">保险箱已锁定</h3>
      <p class="mt-1.5 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
        输入主密码解锁。解锁一次后本次打开页面期间无需重复输入；刷新、关闭标签或点「锁定」后会重新要求输入。
      </p>
      <div class="mt-4 flex gap-2">
        <Input
          v-model="unlockPassword"
          type="password"
          autocomplete="new-password"
          placeholder="主密码"
          class="!text-left"
          @keyup.enter="unlockWithPassword"
        />
        <Button variant="primary" :disabled="unlockBusy" @click="unlockWithPassword">
          {{ unlockBusy ? '解锁中…' : '解锁' }}
        </Button>
      </div>
      <p v-if="unlockError" class="mt-3 text-[12px] text-[#dc2626] dark:text-[#f87171]">{{ unlockError }}</p>
      <button
        type="button"
        class="mt-4 text-[12px] text-[#52525b] underline underline-offset-2 hover:text-[#18181b] dark:text-[#a1a1a1] dark:hover:text-[#ededed]"
        @click="openRestorePicker"
      >从加密备份恢复</button>
    </div>

    <div v-else class="space-y-4">
      <header class="flex flex-wrap items-start gap-2">
        <div class="min-w-[180px] flex-1">
          <h3 class="text-[16px] font-semibold">保险箱</h3>
          <p class="mt-1 text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
            共 {{ entries.length }} 条 · 本地加密，本次页面会话内免重复解锁
          </p>
        </div>
        <div class="flex flex-wrap gap-2">
          <Button variant="primary" size="sm" @click="openCreate">新建条目</Button>
          <Button variant="secondary" size="sm" @click="categoriesDialogOpen = true">管理分类</Button>
          <Button variant="secondary" size="sm" @click="masterDialogOpen = true">更改主密码</Button>
          <Button variant="secondary" size="sm" @click="exportBackup">导出备份</Button>
          <Button variant="secondary" size="sm" @click="openRestorePicker">导入备份</Button>
          <Button variant="ghost" size="sm" @click="lock">锁定</Button>
        </div>
      </header>

      <Input
        v-model="keyword"
        class="!h-9 !text-[13px]"
        placeholder="本地搜索标题、字段、备注"
        autocomplete="off"
      />

      <nav class="flex flex-wrap gap-1.5" aria-label="保险箱分类">
        <button
          type="button"
          class="rounded-full border px-2.5 py-1 text-[12px] transition-colors"
          :class="filterChipClass(categoryFilter === 'all')"
          @click="categoryFilter = 'all'"
        >全部 {{ entries.length }}</button>
        <button
          type="button"
          class="rounded-full border px-2.5 py-1 text-[12px] transition-colors"
          :class="filterChipClass(categoryFilter === 'favorites')"
          @click="categoryFilter = 'favorites'"
        >★ 收藏 {{ favoriteCount }}</button>
        <button
          v-for="item in categories"
          :key="item.id"
          type="button"
          class="rounded-full border px-2.5 py-1 text-[12px] transition-colors"
          :class="filterChipClass(categoryFilter === item.id)"
          @click="categoryFilter = item.id"
        >{{ item.name }} {{ categoryCounts[item.id] ?? 0 }}</button>
        <button
          type="button"
          class="rounded-full border px-2.5 py-1 text-[12px] transition-colors"
          :class="filterChipClass(categoryFilter === 'uncategorized')"
          @click="categoryFilter = 'uncategorized'"
        >未分类 {{ uncategorizedCount }}</button>
      </nav>

      <div class="grid gap-4 md:grid-cols-[220px_minmax(0,1fr)]">
        <div class="min-w-0 space-y-2">
          <div
            v-if="!filteredEntries.length"
            class="rounded-xl border border-dashed border-black/[0.12] px-3 py-8 text-center text-[12px] text-[#52525b] dark:border-white/[0.14] dark:text-[#a1a1a1]"
          >
            <template v-if="!entries.length">
              保险箱是空的，点击「新建条目」保存第一个密码或密钥
            </template>
            <template v-else>没有匹配的条目，换个关键词或分类试试</template>
          </div>
          <button
            v-for="entry in filteredEntries"
            :key="entry.id"
            type="button"
            class="w-full rounded-[10px] border p-2.5 text-left transition-colors"
            :class="selectedId === entry.id
              ? 'border-black/25 bg-black/[0.04] dark:border-white/30 dark:bg-white/[0.08]'
              : 'border-black/[0.07] hover:bg-black/[0.03] dark:border-white/[0.10] dark:hover:bg-white/[0.05]'"
            @click="selectedId = entry.id"
          >
            <div class="flex items-center gap-2">
              <span class="truncate text-[13px] font-medium">{{ entry.payload.title }}</span>
              <span v-if="entry.payload.favorite" class="ml-auto text-[12px]">★</span>
            </div>
            <div class="mt-1 flex flex-wrap items-center gap-1.5 text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
              <span>{{ typeLabel(entry.payload.type) }}</span>
              <span>·</span>
              <span>{{ categoryOf(entry)?.name ?? '未分类' }}</span>
            </div>
          </button>
        </div>

        <article
          v-if="selectedEntry"
          class="min-w-0 rounded-xl border border-black/[0.08] p-4 dark:border-white/[0.10]"
        >
          <header class="flex items-start gap-2">
            <div class="min-w-0 flex-1">
              <h3 class="break-words text-[16px] font-semibold tracking-[-0.01em]">{{ selectedEntry.payload.title }}</h3>
              <p class="mt-1 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
                {{ typeLabel(selectedEntry.payload.type) }}
                · {{ categoryOf(selectedEntry)?.name ?? '未分类' }}
                <template v-if="selectedEntry.payload.updatedAt">
                  · 更新于 {{ formatDateTime(selectedEntry.payload.updatedAt) }}
                </template>
              </p>
            </div>
            <Button
              variant="ghost"
              size="sm"
              class="!min-h-8 shrink-0 !px-2 !text-[12px]"
              @click="toggleFavorite(selectedEntry)"
            >{{ selectedEntry.payload.favorite ? '取消收藏' : '收藏' }}</Button>
          </header>

          <div class="mt-4 space-y-2">
            <div
              v-for="field in selectedEntry.payload.fields"
              :key="field.id"
              class="rounded-[10px] border border-black/[0.07] px-3 py-2 dark:border-white/[0.10]"
            >
              <div class="flex items-center justify-between gap-2">
                <span class="text-[11px] font-medium text-[#52525b] dark:text-[#a1a1a1]">{{ field.label }}</span>
                <div class="flex items-center gap-0.5">
                  <Button
                    v-if="field.secret"
                    variant="ghost"
                    size="sm"
                    class="!min-h-7 !px-2 !text-[12px]"
                    @click="toggleReveal(selectedEntry.id, field.id)"
                  >{{ isRevealed(selectedEntry.id, field.id) ? '隐藏' : '显示' }}</Button>
                  <Button
                    v-if="field.value"
                    variant="ghost"
                    size="sm"
                    class="!min-h-7 !px-2 !text-[12px]"
                    @click="copySecret(field.value)"
                  >复制</Button>
                </div>
              </div>
              <p
                class="mt-1 break-all font-mono text-[13px] leading-relaxed"
                :class="[
                  field.secret && !isRevealed(selectedEntry.id, field.id) ? 'tracking-wider' : '',
                  field.multiline ? 'whitespace-pre-wrap' : ''
                ]"
              >{{ field.secret && !isRevealed(selectedEntry.id, field.id) ? maskValue(field.value) : (field.value || '—') }}</p>
            </div>
            <p
              v-if="!selectedEntry.payload.fields.length"
              class="text-[12px] text-[#52525b] dark:text-[#a1a1a1]"
            >这个条目还没有字段，点击「编辑」补充。</p>
          </div>

          <div v-if="selectedEntry.payload.notes" class="mt-4">
            <p class="text-[11px] font-medium text-[#52525b] dark:text-[#a1a1a1]">备注</p>
            <p class="mt-1 whitespace-pre-wrap break-words text-[13px] leading-relaxed">{{ selectedEntry.payload.notes }}</p>
          </div>

          <footer class="mt-5 flex gap-2 border-t border-black/[0.06] pt-4 dark:border-white/[0.08]">
            <Button variant="secondary" size="sm" @click="openEdit(selectedEntry)">编辑</Button>
            <Button variant="ghost" size="sm" @click="pendingDelete = selectedEntry">删除</Button>
          </footer>
        </article>

        <div
          v-else
          class="flex min-h-[160px] items-center justify-center rounded-xl border border-dashed border-black/[0.12] px-4 py-8 text-center text-[13px] text-[#52525b] dark:border-white/[0.14] dark:text-[#a1a1a1]"
        >
          选择左侧条目查看详情
        </div>
      </div>
    </div>

    <VaultItemDialog
      v-if="itemDialogOpen && unlocked"
      :key="editingEntry?.id ?? 'new'"
      :entry="editingEntry"
      :categories="categories"
      :busy="itemSaving"
      :error="itemError"
      @save="handleSaveItem"
      @close="itemDialogOpen = false; editingEntry = null; itemError = ''"
    />

    <VaultCategoriesDialog
      v-if="categoriesDialogOpen && unlocked"
      :categories="categories"
      :busy="categoriesSaving"
      :error="categoriesError"
      @save="handleSaveCategories"
      @close="categoriesDialogOpen = false; categoriesError = ''"
    />

    <VaultMasterPasswordDialog
      v-if="masterDialogOpen && unlocked"
      :busy="masterBusy"
      :error="masterError"
      @submit="handleChangeMaster"
      @close="masterDialogOpen = false; masterError = ''"
    />

    <ConfirmDialog
      v-if="pendingDelete"
      title="删除条目"
      :message="`确定删除「${pendingDelete.payload.title}」吗？此操作不可恢复。`"
      confirm-text="删除"
      @confirm="confirmDelete"
      @close="pendingDelete = null"
    />

    <Modal v-if="restoreBackup" title="从加密备份恢复" @close="closeRestore">
      <div class="space-y-4">
        <p class="text-[13px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
          文件「{{ restoreSourceName }}」包含 {{ restoreBackup.items.length }} 个加密条目。
          恢复会<b>覆盖当前保险箱的全部内容</b>。
        </p>
        <template v-if="restoreNeedsNewPassword">
          <p class="rounded-[10px] border border-[#d97706]/30 bg-[#d97706]/[0.06] p-3 text-[12px] leading-relaxed text-[#92400e] dark:text-[#fbbf24]">
            这是上一版免密模式的备份文件，恢复时需要为新保险箱设置主密码。
          </p>
          <label class="block">
            <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">新主密码</span>
            <Input
              v-model="restorePassword"
              type="password"
              autocomplete="new-password"
              placeholder="主密码"
            />
          </label>
          <label class="block">
            <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">确认新主密码</span>
            <Input
              v-model="restoreConfirm"
              type="password"
              autocomplete="new-password"
              @keyup.enter="confirmRestore"
            />
          </label>
        </template>
        <label v-else class="block">
          <span class="mb-1 block text-[12px] font-medium text-[#52525b] dark:text-[#a1a1a1]">备份文件的主密码</span>
          <Input
            v-model="restorePassword"
            type="password"
            autocomplete="new-password"
            @keyup.enter="confirmRestore"
          />
        </label>
        <p v-if="restoreError" class="text-[12px] text-[#dc2626] dark:text-[#f87171]">{{ restoreError }}</p>
        <footer class="flex justify-end gap-2">
          <Button variant="ghost" :disabled="restoreBusy" @click="closeRestore">取消</Button>
          <Button variant="danger" :disabled="restoreBusy" @click="confirmRestore">
            {{ restoreBusy ? '正在恢复…' : '覆盖并恢复' }}
          </Button>
        </footer>
      </div>
    </Modal>

    <Toast :message="toast" />
  </section>
</template>
