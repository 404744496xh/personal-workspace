<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { ApiError } from '../../shared/api'
import { backupZipUrl, createBackupSnapshot, deleteBackupSnapshot, downloadBackupSnapshot, exportBackupWithLocalFolders, importBackupZip, listBackupSnapshots, restoreBackupSnapshot } from './api'
import type { BackupCounts, BackupKind, BackupSnapshot } from './types'
import { formatDateTime, messageOf } from '../../shared/utils'
import { useToast } from '../../shared/lib/toast'
import Button from '../../shared/components/ui/Button.vue'
import Modal from '../../shared/components/ui/Modal.vue'
import ConfirmDialog from '../../shared/components/ConfirmDialog.vue'
import Toast from '../../shared/components/Toast.vue'
import { associatedLocalFolder, loadAssociatedLocalFolder } from '../notebook/localFolderStore'
import { collectLocalFolderBackupFiles, ensureLocalReadPermission } from '../notebook/localFs'
import Checkbox from '../../shared/components/ui/Checkbox.vue'
import Radio from '../../shared/components/ui/Radio.vue'

const emit = defineEmits<{ unauthorized: []; supported: [value: boolean] }>()

const { toast, show } = useToast()
const zipInput = ref<HTMLInputElement | null>(null)
const result = ref<BackupCounts | null>(null)
const zipFile = ref<File | null>(null)
const zipFileName = ref('')
const zipError = ref('')
const zipImporting = ref(false)
const zipProgress = ref(0)
const zipReplaceConfirm = ref(false)
const includeLocalFolders = ref(false)
const exportingZip = ref(false)

const snapshots = ref<BackupSnapshot[]>([])
const snapshotsLoading = ref(true)
const snapshotsError = ref('')
const supported = ref(true)
const creating = ref(false)
const downloading = ref('')
const pendingDelete = ref<BackupSnapshot | null>(null)
const restoreTarget = ref<BackupSnapshot | null>(null)
const restoreReplace = ref(true)
const restoreBackupFirst = ref(true)
const restoring = ref(false)
const restoreError = ref('')

const MAX_ZIP_BYTES = 512 * 1024 * 1024

const KIND_LABELS: Record<BackupKind, string> = {
  MANUAL: '手动',
  AUTO: '自动',
  PRE_RESTORE: '恢复前'
}

function stamp(): string {
  const now = new Date()
  const pad = (part: number): string => String(part).padStart(2, '0')
  return `${now.getFullYear()}${pad(now.getMonth() + 1)}${pad(now.getDate())}-`
    + `${pad(now.getHours())}${pad(now.getMinutes())}`
}

function formatSize(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

function countsSummary(counts: BackupCounts): string {
  const parts = [
    `待办 ${counts.todos}`,
    `项目 ${counts.projects}`,
    `命令 ${counts.commands}`,
    `文档 ${counts.notes}`,
    `图 ${counts.diagrams ?? 0}`,
    `Skill ${counts.skills}`
  ]
  if (counts.wiki) parts.push(`架构 ${counts.wiki}`)
  return parts.join(' · ')
}

function handleError(err: unknown): void {
  if (err instanceof ApiError && err.status === 401) {
    emit('unauthorized')
    return
  }
  show(messageOf(err))
}

async function loadSnapshots(): Promise<void> {
  snapshotsLoading.value = true
  snapshotsError.value = ''
  try {
    snapshots.value = await listBackupSnapshots()
    supported.value = true
    emit('supported', true)
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    snapshotsError.value = messageOf(err)
  } finally {
    snapshotsLoading.value = false
  }
}

async function createSnapshot(): Promise<void> {
  if (creating.value) return
  creating.value = true
  try {
    const created = await createBackupSnapshot()
    snapshots.value = [created, ...snapshots.value]
    show('已创建备份')
  } catch (err) {
    handleError(err)
  } finally {
    creating.value = false
  }
}

async function downloadSnapshot(snapshot: BackupSnapshot): Promise<void> {
  if (downloading.value) return
  downloading.value = snapshot.name
  try {
    await downloadBackupSnapshot(snapshot)
    show('备份已开始下载')
  } catch (err) {
    handleError(err)
  } finally {
    downloading.value = ''
  }
}

function openRestore(snapshot: BackupSnapshot): void {
  restoreTarget.value = snapshot
  restoreReplace.value = true
  restoreBackupFirst.value = true
  restoreError.value = ''
}

async function confirmRestore(): Promise<void> {
  const target = restoreTarget.value
  if (!target || restoring.value) return
  restoring.value = true
  restoreError.value = ''
  try {
    result.value = await restoreBackupSnapshot(target.name, {
      replace: restoreReplace.value,
      backupFirst: restoreBackupFirst.value
    })
    restoreTarget.value = null
    show(restoreReplace.value ? '已覆盖恢复备份' : '已合并恢复备份')
    await loadSnapshots()
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    restoreError.value = messageOf(err)
  } finally {
    restoring.value = false
  }
}

async function removeConfirmed(): Promise<void> {
  const target = pendingDelete.value
  pendingDelete.value = null
  if (!target) return
  try {
    await deleteBackupSnapshot(target.name)
    snapshots.value = snapshots.value.filter((item) => item.name !== target.name)
    show('已删除备份')
  } catch (err) {
    handleError(err)
  }
}

async function runZipExport(): Promise<void> {
  if (!includeLocalFolders.value) {
    const anchor = document.createElement('a')
    anchor.href = backupZipUrl()
    anchor.download = `personal-workspace-backup-${stamp()}.zip`
    document.body.appendChild(anchor)
    anchor.click()
    document.body.removeChild(anchor)
    show('完整备份已开始下载')
    return
  }
  if (exportingZip.value) return
  exportingZip.value = true
  try {
    const folder = associatedLocalFolder.value ?? await loadAssociatedLocalFolder()
    let notebookFolder: string | null = null
    let files: { path: string; file: File }[] = []
    if (folder?.handle) {
      if (!(await ensureLocalReadPermission(folder.handle))) {
        show('未授权读取关联的本地文件夹，已取消导出')
        return
      }
      const collected = await collectLocalFolderBackupFiles(folder.handle)
      notebookFolder = collected.name
      files = collected.files
    }
    const exported = await exportBackupWithLocalFolders({ notebookFolder, files })
    const url = URL.createObjectURL(exported.blob)
    const anchor = document.createElement('a')
    anchor.href = url
    anchor.download = `personal-workspace-backup-${stamp()}.zip`
    document.body.appendChild(anchor)
    anchor.click()
    document.body.removeChild(anchor)
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
    if (exported.localFolders > 0) {
      const skipped = exported.skipped > 0 ? `，跳过 ${exported.skipped} 项` : ''
      show(`已导出备份（含 ${exported.localFolders} 个本地文件夹${skipped}）`)
    } else {
      show('已导出备份（未找到可导出的本地文件夹）')
    }
  } catch (err) {
    handleError(err)
  } finally {
    exportingZip.value = false
  }
}

function pickZipFile(): void {
  zipInput.value?.click()
}

function onZipFile(event: Event): void {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  input.value = ''
  if (!file) return
  if (!file.name.toLowerCase().endsWith('.zip')) {
    zipError.value = '请选择 ZIP 备份文件'
    zipFile.value = null
    return
  }
  if (file.size > MAX_ZIP_BYTES) {
    zipError.value = '备份文件不能超过 512MB'
    zipFile.value = null
    return
  }
  zipFile.value = file
  zipFileName.value = file.name
  zipError.value = ''
  zipProgress.value = 0
  result.value = null
}

async function runZipImport(replace: boolean): Promise<void> {
  if (!zipFile.value) return
  zipImporting.value = true
  zipError.value = ''
  zipProgress.value = 0
  try {
    result.value = await importBackupZip(zipFile.value, replace, (percent) => {
      zipProgress.value = percent
    })
    show(replace ? '已覆盖导入完整备份' : '已合并导入完整备份')
    zipFile.value = null
    zipFileName.value = ''
  } catch (err) {
    if (err instanceof ApiError && err.status === 401) {
      emit('unauthorized')
      return
    }
    zipError.value = messageOf(err)
  } finally {
    zipImporting.value = false
  }
}

function confirmZipReplace(): void {
  zipReplaceConfirm.value = false
  void runZipImport(true)
}

onMounted(() => {
  void loadSnapshots()
  void loadAssociatedLocalFolder()
})
</script>

<template>
  <div class="ws-view">
    <section
      class="ws-backup-card rounded-xl border border-black/[0.08] bg-white p-6 shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-white/[0.08] dark:bg-[#111111]"
    >
      <div class="flex flex-wrap items-start justify-between gap-4">
        <div class="min-w-0">
          <h3 class="text-[16px] font-semibold tracking-[-0.01em]">备份列表</h3>
          <p class="mt-1 max-w-[760px] text-[13px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
            ZIP 包含待办、项目、命令、文档、图、API 请求与发送历史、附件（含未引用附件）、Skill 包、项目 AGENTS、项目架构与增量状态、Git 提交与分支、笔记文件夹、设置与文档模板；单包最大 512MB。不含保险箱、账号令牌与浏览器本地偏好；关联的本地文件夹默认不导出，需要时在下方勾选。备份保存在服务器上，可随时下载、恢复或删除。
          </p>
        </div>
        <div class="flex flex-wrap gap-2">
          <template v-if="supported">
            <Button variant="ghost" size="sm" :disabled="snapshotsLoading" @click="loadSnapshots">
              {{ snapshotsLoading ? '加载中…' : '刷新' }}
            </Button>
            <Button variant="secondary" :disabled="creating" @click="createSnapshot">
              {{ creating ? '备份中…' : '新建备份' }}
            </Button>
          </template>
          <Button :variant="supported ? 'ghost' : 'primary'" :disabled="exportingZip" @click="runZipExport">{{ exportingZip ? '导出中…' : '导出 ZIP' }}</Button>
          <Button :variant="supported ? 'secondary' : 'secondary'" :disabled="zipImporting" @click="pickZipFile">
            导入 ZIP
          </Button>
        </div>
      </div>
      <label
        class="mt-4 flex cursor-pointer items-start gap-2 rounded-lg bg-black/[0.03] px-3 py-2 text-[12px] leading-relaxed text-[#52525b] dark:bg-white/[0.05] dark:text-[#a1a1a1]"
      >
        <Checkbox
          v-model="includeLocalFolders"
          class="mt-0.5 h-3.5 w-3.5 shrink-0"
         />
        <span>
          <strong class="font-medium text-[#18181b] dark:text-[#ededed]">同时导出关联的本地文件夹</strong>（默认不导出）
          <span class="block">
            勾选后额外打包：项目里配置的本地文件夹（完整导出项目代码与资源文件，跳过 .git、node_modules、__pycache__、dist/build 等版本库、依赖与构建目录）和笔记页关联的本地文件夹（Markdown、Excalidraw 及 Markdown 引用的图片）。导入备份后，项目本地文件夹解压到服务端数据目录 imported-repos/ 并把项目仓库的本机路径改到该目录，笔记本地文件夹还原为笔记页云端文件夹。
          </span>
        </span>
      </label>
      <input
        ref="zipInput"
        class="hidden"
        type="file"
        accept=".zip,application/zip"
        @change="onZipFile"
      />

      <p
        v-if="zipError"
        class="ws-form-error mt-3 rounded-lg bg-[#dc2626]/[0.08] px-3 py-2 text-[12px] text-[#dc2626]"
        role="alert"
      >{{ zipError }}</p>

      <div v-if="zipFile" class="mt-4 rounded-xl bg-black/[0.04] p-4 dark:bg-white/[0.05]">
        <p class="truncate text-[13px] font-medium" :title="zipFileName">{{ zipFileName }}</p>
        <p class="mt-1 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
          {{ formatSize(zipFile.size) }}
        </p>
        <div v-if="zipImporting" class="mt-3">
          <div class="h-1.5 overflow-hidden rounded-full bg-black/[0.08] dark:bg-white/[0.12]">
            <div
              class="h-full rounded-full bg-[#18181b] transition-[width] duration-200"
              :style="{ width: `${zipProgress}%` }"
            ></div>
          </div>
          <p class="mt-1.5 text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
            {{ zipProgress >= 100 ? '上传完成，正在写入…' : `上传中 ${zipProgress}%` }}
          </p>
        </div>
        <div v-else class="mt-3 flex flex-wrap gap-2">
          <Button variant="primary" @click="runZipImport(false)">合并导入</Button>
          <Button variant="danger" @click="zipReplaceConfirm = true">覆盖导入</Button>
        </div>
      </div>

      <template v-if="supported">
        <p
          v-if="snapshotsError"
          class="mt-4 flex items-center justify-between gap-3 rounded-lg bg-[#dc2626]/[0.08] px-3 py-2 text-[12px] text-[#dc2626]"
          role="alert"
        >
          <span>{{ snapshotsError }}</span>
          <Button variant="ghost" size="sm" @click="loadSnapshots">重试</Button>
        </p>
        <div v-else-if="snapshotsLoading && !snapshots.length" class="mt-4 flex flex-col gap-2">
          <div
            v-for="index in 2"
            :key="index"
            class="h-16 animate-pulse rounded-xl bg-black/[0.04] dark:bg-white/[0.06]"
          ></div>
        </div>
        <div
          v-else-if="!snapshots.length"
          class="mt-4 rounded-xl border border-dashed border-black/[0.12] px-4 py-10 text-center text-[13px] text-[#52525b] dark:border-white/[0.12] dark:text-[#a1a1a1]"
        >
          还没有服务器端备份，点「新建备份」保存一份当前数据。
        </div>
        <ul v-else class="mt-4 flex flex-col gap-2">
          <li
            v-for="snapshot in snapshots"
            :key="snapshot.name"
            class="flex flex-wrap items-center gap-3 rounded-xl border border-black/[0.08] px-4 py-3 dark:border-white/[0.08]"
          >
            <div class="min-w-0 flex-1">
              <div class="flex flex-wrap items-center gap-2">
                <span
                  class="rounded-full px-2 py-0.5 text-[10px] font-medium"
                  :class="snapshot.kind === 'AUTO'
                    ? 'bg-black/[0.06] text-[#52525b] dark:bg-white/[0.10] dark:text-[#a1a1a1]'
                    : snapshot.kind === 'PRE_RESTORE'
                      ? 'bg-[#d97706]/[0.12] text-[#B25000] dark:bg-[#fbbf24]/[0.16] dark:text-[#f59e0b]'
                      : 'bg-black/[0.06] text-[#18181b] dark:bg-white/[0.12] dark:text-[#ededed]'"
                >{{ KIND_LABELS[snapshot.kind] ?? snapshot.kind }}</span>
                <span class="truncate text-[13px] font-medium text-[#18181b] dark:text-[#ededed]">
                  {{ formatDateTime(snapshot.createdAt) }}
                </span>
                <span class="text-[11px] text-[#a1a1aa] dark:text-[#a1a1a1]">
                  {{ formatSize(snapshot.size) }}
                </span>
              </div>
              <p class="mt-1 truncate text-[11px] text-[#52525b] dark:text-[#a1a1a1]">
                {{ countsSummary(snapshot.counts) }}
              </p>
            </div>
            <div class="flex shrink-0 items-center gap-1">
              <Button
                variant="ghost"
                size="sm"
                :disabled="downloading === snapshot.name"
                @click="downloadSnapshot(snapshot)"
              >{{ downloading === snapshot.name ? '下载中…' : '下载' }}</Button>
              <Button variant="secondary" size="sm" @click="openRestore(snapshot)">恢复</Button>
              <Button
                variant="ghost"
                size="sm"
                class="text-[#dc2626] hover:bg-[#dc2626]/[0.08] dark:text-[#f87171]"
                @click="pendingDelete = snapshot"
              >删除</Button>
            </div>
          </li>
        </ul>
      </template>
    </section>

    <section
      v-if="result"
      class="ws-backup-result mt-4 rounded-xl border border-[#16a34a]/25 bg-[#16a34a]/[0.08] px-6 py-4 text-[13px] text-[#18181b] dark:text-[#ededed]"
    >
      导入完成：待办 {{ result.todos }}、项目 {{ result.projects }}、命令 {{ result.commands }}、
      文档 {{ result.notes }}、图 {{ result.diagrams ?? 0 }}、Skill {{ result.skills }}、
      AGENTS {{ result.projectAgents }}、Git 历史 {{ result.projectGit ?? 0 }}。
    </section>

    <section
      class="ws-backup-card mt-4 rounded-xl border border-black/[0.08] bg-white p-6 shadow-[0_1px_2px_rgba(0,0,0,0.04)] dark:border-white/[0.08] dark:bg-[#111111]"
    >
      <h3 class="text-[15px] font-semibold">备份内容</h3>
      <ul class="mt-2 space-y-1.5 text-[13px] text-[#52525b] dark:text-[#a1a1a1]">
        <li>待办：标题、详情、优先级、项目/标签、截止日期、完成时间</li>
        <li>项目：名称、标签、状态、备注、关联链接、仓库</li>
        <li>命令：名称、分类、命令内容、备注</li>
        <li>文档、图、Skill、项目架构页与 Git 历史</li>
        <li>文档引用的图片附件会一并打包</li>
      </ul>
    </section>

    <Modal
      v-if="restoreTarget"
      title="恢复备份"
      @close="restoreTarget = null"
    >
      <div class="flex flex-col gap-3 text-[13px]">
        <p class="text-[12px] leading-relaxed text-[#52525b] dark:text-[#a1a1a1]">
          将使用 {{ formatDateTime(restoreTarget.createdAt) }} 的{{ KIND_LABELS[restoreTarget.kind] }}备份恢复当前账号数据。
        </p>
        <label class="flex cursor-pointer items-start gap-2 rounded-lg border border-black/[0.08] p-2.5 dark:border-white/[0.08]">
          <Radio v-model="restoreReplace" :value="true" class="mt-0.5 h-3.5 w-3.5" />
          <span>
            <span class="block font-medium">覆盖恢复</span>
            <span class="block text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
              先删除当前待办、项目、命令、文档、图等业务数据，再导入备份内容。
            </span>
          </span>
        </label>
        <label class="flex cursor-pointer items-start gap-2 rounded-lg border border-black/[0.08] p-2.5 dark:border-white/[0.08]">
          <Radio v-model="restoreReplace" :value="false" class="mt-0.5 h-3.5 w-3.5" />
          <span>
            <span class="block font-medium">合并恢复</span>
            <span class="block text-[12px] text-[#52525b] dark:text-[#a1a1a1]">
              保留现有数据，再把备份里的内容作为新条目导入，可能产生重复项。
            </span>
          </span>
        </label>
        <label class="flex cursor-pointer items-center gap-2 text-[12px]">
          <Checkbox v-model="restoreBackupFirst" class="h-4 w-4" />
          恢复前先备份当前数据（生成一份「恢复前」备份）
        </label>
        <p
          v-if="restoreError"
          class="rounded-lg bg-[#dc2626]/[0.08] px-3 py-2 text-[12px] text-[#dc2626]"
          role="alert"
        >{{ restoreError }}</p>
        <div class="mt-1 flex justify-end gap-2">
          <Button variant="ghost" :disabled="restoring" @click="restoreTarget = null">取消</Button>
          <Button variant="primary" :disabled="restoring" @click="confirmRestore">
            {{ restoring ? '恢复中…' : '确认恢复' }}
          </Button>
        </div>
      </div>
    </Modal>

    <ConfirmDialog
      v-if="pendingDelete"
      title="删除备份"
      :message="`确定删除 ${formatDateTime(pendingDelete.createdAt)} 的备份？删除后无法恢复。`"
      confirm-text="删除"
      @confirm="removeConfirmed"
      @close="pendingDelete = null"
    />

    <ConfirmDialog
      v-if="zipReplaceConfirm"
      title="覆盖导入完整备份"
      message="这将先删除当前账号的所有待办、项目、命令和文档，再导入 ZIP 内容。确定继续？"
      confirm-text="覆盖导入"
      @confirm="confirmZipReplace"
      @close="zipReplaceConfirm = false"
    />

    <Toast :message="toast" />
  </div>
</template>
