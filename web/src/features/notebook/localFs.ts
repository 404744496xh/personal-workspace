export interface LocalFileWritable {
  write(data: string | Blob | ArrayBuffer | ArrayBufferView): Promise<void>
  close(): Promise<void>
}


export interface LocalFileHandle {
  kind: 'file'
  name: string
  getFile(): Promise<File>
  createWritable(): Promise<LocalFileWritable>
}


export interface LocalDirectoryHandle {
  kind: 'directory'
  name: string
  values(): AsyncIterable<LocalFileHandle | LocalDirectoryHandle>
  getDirectoryHandle?: (name: string, options?: { create?: boolean }) => Promise<LocalDirectoryHandle>
  getFileHandle?: (name: string, options?: { create?: boolean }) => Promise<LocalFileHandle>
}


interface PickerWindow extends Window {
  showDirectoryPicker?: (options?: { mode?: 'read' | 'readwrite' }) => Promise<LocalDirectoryHandle>
}


export function supportsLocalFolder(): boolean {
  return typeof (window as unknown as PickerWindow).showDirectoryPicker === 'function'
}


export async function pickLocalFolder(): Promise<LocalDirectoryHandle | null> {
  const picker = (window as unknown as PickerWindow).showDirectoryPicker
  if (!picker) return null
  try {
    return await picker.call(window, { mode: 'readwrite' })
  } catch (error) {
    if (error instanceof DOMException && error.name === 'AbortError') return null
    throw error
  }
}


export interface LocalPermissionDescriptor {
  mode?: 'read' | 'readwrite'
}


export interface LocalBackupFile {
  path: string
  file: File
}


export const LOCAL_IMAGE_SUFFIXES = ['.png', '.jpg', '.jpeg', '.gif', '.webp', '.bmp', '.svg', '.ico', '.avif']
const MAX_BACKUP_FILES = 400
const MAX_BACKUP_FILE_BYTES = 32 * 1024 * 1024
const MAX_BACKUP_TOTAL_BYTES = 80 * 1024 * 1024


export async function ensureLocalReadPermission(handle: LocalDirectoryHandle): Promise<boolean> {
  const candidate = handle as LocalDirectoryHandle & {
    queryPermission?: (descriptor?: LocalPermissionDescriptor) => Promise<PermissionState>
    requestPermission?: (descriptor?: LocalPermissionDescriptor) => Promise<PermissionState>
  }
  if (typeof candidate.queryPermission === 'function') {
    try {
      if (await candidate.queryPermission({ mode: 'read' }) === 'granted') return true
    } catch {
      // 没有权限查询接口时继续尝试申请
    }
  }
  if (typeof candidate.requestPermission === 'function') {
    try {
      return await candidate.requestPermission({ mode: 'read' }) === 'granted'
    } catch {
      return false
    }
  }
  return true
}


export async function collectLocalFolderBackupFiles(
  handle: LocalDirectoryHandle
): Promise<{ name: string; files: LocalBackupFile[] }> {
  const files: LocalBackupFile[] = []
  let totalBytes = 0
  let count = 0
  async function walk(dir: LocalDirectoryHandle, prefix: string): Promise<void> {
    for await (const entry of dir.values()) {
      if (!entry || typeof entry.name !== 'string' || entry.name.startsWith('.')) continue
      if (entry.kind === 'directory') {
        await walk(entry, prefix ? `${prefix}/${entry.name}` : entry.name)
        continue
      }
      if (entry.kind !== 'file') continue
      const lower = entry.name.toLowerCase()
      const supported = lower.endsWith('.md')
        || lower.endsWith('.markdown')
        || lower.endsWith('.excalidraw')
        || LOCAL_IMAGE_SUFFIXES.some((suffix) => lower.endsWith(suffix))
      if (!supported || count >= MAX_BACKUP_FILES) continue
      let file: File
      try {
        file = await entry.getFile()
      } catch {
        continue
      }
      if (file.size > MAX_BACKUP_FILE_BYTES || totalBytes + file.size > MAX_BACKUP_TOTAL_BYTES) {
        continue
      }
      files.push({ path: prefix ? `${prefix}/${entry.name}` : entry.name, file })
      totalBytes += file.size
      count += 1
    }
  }
  await walk(handle, '')
  return { name: handle.name || '本地文件夹', files }
}


export interface LocalFolderEntry {
  id: string
  parentId: string | null
  name: string
  path: string
}


export interface LocalFileEntry {
  id: string
  kind: 'note' | 'diagram'
  name: string
  fileName: string
  title: string
  parentId: string | null
  path: string
}


export interface LocalScanResult {
  folders: LocalFolderEntry[]
  files: LocalFileEntry[]
  handles: Map<string, LocalFileHandle>
  dirs: Map<string, LocalDirectoryHandle>
}


export async function queryLocalPermission(
  handle: LocalDirectoryHandle,
  mode: 'read' | 'readwrite' = 'readwrite'
): Promise<'granted' | 'prompt' | 'denied' | 'unknown'> {
  const candidate = handle as LocalDirectoryHandle & {
    queryPermission?: (descriptor?: LocalPermissionDescriptor) => Promise<PermissionState>
  }
  if (typeof candidate.queryPermission !== 'function') return 'unknown'
  try {
    return await candidate.queryPermission({ mode })
  } catch {
    return 'unknown'
  }
}


export async function requestLocalPermission(
  handle: LocalDirectoryHandle,
  mode: 'read' | 'readwrite' = 'readwrite'
): Promise<boolean> {
  const candidate = handle as LocalDirectoryHandle & {
    queryPermission?: (descriptor?: LocalPermissionDescriptor) => Promise<PermissionState>
    requestPermission?: (descriptor?: LocalPermissionDescriptor) => Promise<PermissionState>
  }
  try {
    if (typeof candidate.queryPermission === 'function'
      && await candidate.queryPermission({ mode }) === 'granted') {
      return true
    }
    if (typeof candidate.requestPermission !== 'function') return true
    return await candidate.requestPermission({ mode }) === 'granted'
  } catch {
    return false
  }
}


export function localFileKind(name: string): 'note' | 'diagram' | null {
  const lower = name.toLowerCase()
  if (lower.endsWith('.excalidraw')) return 'diagram'
  if (lower.endsWith('.md') || lower.endsWith('.markdown')) return 'note'
  return null
}


export function isLocalImageName(name: string): boolean {
  const lower = name.toLowerCase()
  return LOCAL_IMAGE_SUFFIXES.some((suffix) => lower.endsWith(suffix))
}


function scanKind(name: string): 'note' | 'diagram' | null {
  return localFileKind(name)
}


function scanTitle(name: string, kind: 'note' | 'diagram'): string {
  const lower = name.toLowerCase()
  let suffix = '.md'
  if (kind === 'diagram') suffix = '.excalidraw'
  else if (lower.endsWith('.markdown')) suffix = '.markdown'
  return name.slice(0, name.length - suffix.length).trim()
    || (kind === 'diagram' ? '未命名图' : '未命名笔记')
}


export async function scanLocalFolder(handle: LocalDirectoryHandle): Promise<LocalScanResult> {
  const folders: LocalFolderEntry[] = []
  const files: LocalFileEntry[] = []
  const handles = new Map<string, LocalFileHandle>()
  const dirMap = new Map<string, LocalDirectoryHandle>([['', handle]])
  let visited = 0
  const MAX_VISITED = 5000

  async function walk(dir: LocalDirectoryHandle, path: string): Promise<boolean> {
    const dirs: LocalDirectoryHandle[] = []
    const fileEntries: LocalFileHandle[] = []
    try {
      for await (const entry of dir.values()) {
        if (!entry || typeof entry.name !== 'string' || entry.name.startsWith('.')) continue
        if (++visited > MAX_VISITED) break
        if (entry.kind === 'directory') dirs.push(entry)
        else if (entry.kind === 'file' && scanKind(entry.name)) fileEntries.push(entry)
      }
    } catch {
      // 单个子目录无权限时跳过
    }
    dirs.sort((left, right) => left.name.localeCompare(right.name, 'zh-CN'))
    fileEntries.sort((left, right) => left.name.localeCompare(right.name, 'zh-CN'))
    let hasContent = false
    for (const fileHandle of fileEntries) {
      const kind = scanKind(fileHandle.name)
      if (!kind) continue
      const filePath = path ? `${path}/${fileHandle.name}` : fileHandle.name
      files.push({
        id: filePath,
        kind,
        name: fileHandle.name,
        fileName: fileHandle.name,
        title: scanTitle(fileHandle.name, kind),
        parentId: path || null,
        path: filePath
      })
      handles.set(filePath, fileHandle)
      hasContent = true
    }
    for (const dir of dirs) {
      const childPath = path ? `${path}/${dir.name}` : dir.name
      const childHasContent = await walk(dir, childPath)
      if (!childHasContent) continue
      folders.push({
        id: childPath,
        parentId: path || null,
        name: dir.name,
        path: childPath
      })
      dirMap.set(childPath, dir)
      hasContent = true
    }
    return hasContent
  }

  await walk(handle, '')
  return { folders, files, handles, dirs: dirMap }
}


function pathSegments(path: string): string[] {
  return path.split('/').filter((part) => part && part !== '.')
}


export async function resolveLocalDirectory(
  root: LocalDirectoryHandle,
  dirPath: string,
  create = false,
  cache?: Map<string, LocalDirectoryHandle>
): Promise<LocalDirectoryHandle> {
  let current = root
  cache?.set('', root)
  let prefix = ''
  for (const segment of pathSegments(dirPath)) {
    prefix = prefix ? `${prefix}/${segment}` : segment
    const cached = cache?.get(prefix)
    if (cached) {
      current = cached
      continue
    }
    if (typeof current.getDirectoryHandle !== 'function') {
      throw new Error('当前浏览器不支持写入本地文件夹')
    }
    current = await current.getDirectoryHandle(segment, create ? { create: true } : undefined)
    cache?.set(prefix, current)
  }
  return current
}


export async function resolveLocalFile(
  root: LocalDirectoryHandle,
  filePath: string,
  create = false,
  cache?: Map<string, LocalDirectoryHandle>
): Promise<LocalFileHandle> {
  const parts = pathSegments(filePath)
  if (!parts.length) throw new Error('文件路径为空')
  const fileName = parts.pop() as string
  const dir = await resolveLocalDirectory(root, parts.join('/'), create, cache)
  if (typeof dir.getFileHandle !== 'function') {
    throw new Error('当前浏览器不支持写入本地文件夹')
  }
  return dir.getFileHandle(fileName, create ? { create: true } : undefined)
}
