export interface ZipEntry {
  path: string
  data: Uint8Array
  directory: boolean
}

export interface UnzipResult {
  entries: ZipEntry[]
  skipped: number
  warnings: string[]
}

export interface ZipInputFile {
  path: string
  data: Uint8Array | string
  directory?: boolean
}

const MAX_ZIP_FILES = 2000
const MAX_ZIP_UNCOMPRESSED = 200 * 1024 * 1024
const MAX_ZIP_ENTRY = 32 * 1024 * 1024

const encoder = new TextEncoder()
let crcTable: Uint32Array | null = null

function table(): Uint32Array {
  if (crcTable) return crcTable
  const result = new Uint32Array(256)
  for (let index = 0; index < 256; index += 1) {
    let value = index
    for (let bit = 0; bit < 8; bit += 1) {
      value = value & 1 ? 0xedb88320 ^ (value >>> 1) : value >>> 1
    }
    result[index] = value >>> 0
  }
  crcTable = result
  return result
}

function crc32(data: Uint8Array): number {
  const lookup = table()
  let crc = 0xffffffff
  for (let index = 0; index < data.length; index += 1) {
    crc = lookup[(crc ^ data[index]) & 0xff] ^ (crc >>> 8)
  }
  return (crc ^ 0xffffffff) >>> 0
}

function decodeName(bytes: Uint8Array, utf8: boolean): string {
  if (utf8) return new TextDecoder('utf-8').decode(bytes)
  try {
    return new TextDecoder('utf-8', { fatal: true }).decode(bytes)
  } catch {
    try {
      return new TextDecoder('gbk').decode(bytes)
    } catch {
      return new TextDecoder('utf-8').decode(bytes)
    }
  }
}

function normalizeZipPath(raw: string): string | null {
  let value = raw.replace(/\\/g, '/').replace(/^\.\//, '')
  const directory = value.endsWith('/')
  value = value.replace(/\/+$/, '')
  if (!value) return null
  if (value.startsWith('/') || /^[a-zA-Z]:/.test(value)) return null
  const parts = value.split('/')
  const safe: string[] = []
  for (const part of parts) {
    if (!part || part === '.') continue
    if (part === '..') return null
    if (part.startsWith('.') || part === '__MACOSX') return null
    safe.push(part)
  }
  if (!safe.length) return null
  return safe.join('/') + (directory ? '/' : '')
}

async function inflateRaw(data: Uint8Array): Promise<Uint8Array> {
  if (typeof DecompressionStream === 'undefined') {
    throw new Error('当前浏览器不支持解压该 ZIP，请升级 Chrome 或 Edge')
  }
  const source = new Blob([new Uint8Array(data)]).stream()
  const stream = source.pipeThrough(new DecompressionStream('deflate-raw'))
  return new Uint8Array(await new Response(stream).arrayBuffer())
}

export async function unzipEntries(buffer: ArrayBuffer): Promise<UnzipResult> {
  const bytes = new Uint8Array(buffer)
  const view = new DataView(buffer)
  if (bytes.length < 22) throw new Error('不是有效的 ZIP 文件')

  let eocd = -1
  const searchFrom = Math.max(0, bytes.length - 65557)
  for (let index = bytes.length - 22; index >= searchFrom; index -= 1) {
    if (view.getUint32(index, true) === 0x06054b50) {
      eocd = index
      break
    }
  }
  if (eocd < 0) throw new Error('不是有效的 ZIP 文件')
  const totalEntries = view.getUint16(eocd + 10, true)
  const directorySize = view.getUint32(eocd + 12, true)
  const directoryOffset = view.getUint32(eocd + 16, true)
  if (totalEntries === 0xffff || directoryOffset === 0xffffffff) {
    throw new Error('暂不支持分卷或 ZIP64 压缩包')
  }
  if (totalEntries > MAX_ZIP_FILES) {
    throw new Error(`ZIP 内文件数量超过 ${MAX_ZIP_FILES} 个限制`)
  }
  if (directoryOffset + directorySize > bytes.length) throw new Error('ZIP 文件已损坏')

  const entries: ZipEntry[] = []
  const warnings: string[] = []
  let skipped = 0
  let totalSize = 0
  let offset = directoryOffset

  for (let index = 0; index < totalEntries; index += 1) {
    if (offset + 46 > bytes.length || view.getUint32(offset, true) !== 0x02014b50) {
      throw new Error('ZIP 中央目录损坏')
    }
    const recordStart = offset
    const flags = view.getUint16(recordStart + 8, true)
    const method = view.getUint16(recordStart + 10, true)
    const compressedSize = view.getUint32(recordStart + 20, true)
    const expectedSize = view.getUint32(recordStart + 24, true)
    const nameLength = view.getUint16(recordStart + 28, true)
    const extraLength = view.getUint16(recordStart + 30, true)
    const commentLength = view.getUint16(recordStart + 32, true)
    const localOffset = view.getUint32(recordStart + 42, true)
    const nameBytes = bytes.subarray(recordStart + 46, recordStart + 46 + nameLength)
    const rawName = decodeName(nameBytes, (flags & 0x0800) !== 0)
    offset = recordStart + 46 + nameLength + extraLength + commentLength

    const normalized = normalizeZipPath(rawName)
    if (!normalized) {
      skipped += 1
      continue
    }
    if (flags & 0x0001) {
      skipped += 1
      warnings.push(`${normalized} 已加密，已跳过`)
      continue
    }
    const isDirectory = normalized.endsWith('/')
    const path = isDirectory ? normalized.slice(0, -1) : normalized
    if (isDirectory) {
      entries.push({ path, data: new Uint8Array(), directory: true })
      continue
    }
    if (localOffset + 30 > bytes.length || view.getUint32(localOffset, true) !== 0x04034b50) {
      throw new Error('ZIP 本地文件头损坏')
    }
    const localNameLength = view.getUint16(localOffset + 26, true)
    const localExtraLength = view.getUint16(localOffset + 28, true)
    const dataStart = localOffset + 30 + localNameLength + localExtraLength
    if (dataStart + compressedSize > bytes.length) throw new Error('ZIP 文件数据越界')
    const compressed = bytes.subarray(dataStart, dataStart + compressedSize)
    let data: Uint8Array
    if (method === 0) {
      data = new Uint8Array(compressed)
    } else if (method === 8) {
      try {
        data = await inflateRaw(compressed)
      } catch (err) {
        if (err instanceof Error && err.message.startsWith('当前浏览器')) throw err
        skipped += 1
        warnings.push(`${path} 解压失败，已跳过`)
        continue
      }
    } else {
      skipped += 1
      warnings.push(`${path} 使用了不支持的压缩方式，已跳过`)
      continue
    }
    if (data.length > MAX_ZIP_ENTRY || expectedSize > MAX_ZIP_ENTRY) {
      skipped += 1
      warnings.push(`${path} 超过单文件大小限制，已跳过`)
      continue
    }
    totalSize += data.length
    if (totalSize > MAX_ZIP_UNCOMPRESSED) {
      throw new Error('ZIP 解压后总大小超过 200MB 限制')
    }
    entries.push({ path, data, directory: false })
  }
  return { entries, skipped, warnings }
}

function pushU16(view: DataView, offset: number, value: number): void {
  view.setUint16(offset, value & 0xffff, true)
}

function pushU32(view: DataView, offset: number, value: number): void {
  view.setUint32(offset, value >>> 0, true)
}

function dosTimeDate(date: Date): { time: number; date: number } {
  const year = Math.max(1980, date.getFullYear())
  return {
    time: (date.getHours() << 11) | (date.getMinutes() << 5) | Math.floor(date.getSeconds() / 2),
    date: ((year - 1980) << 9) | ((date.getMonth() + 1) << 5) | date.getDate()
  }
}

function joinChunks(chunks: Uint8Array[]): Uint8Array {
  const total = chunks.reduce((sum, chunk) => sum + chunk.length, 0)
  const output = new Uint8Array(total)
  let cursor = 0
  for (const chunk of chunks) {
    output.set(chunk, cursor)
    cursor += chunk.length
  }
  return output
}

export function zipStore(files: ZipInputFile[]): Uint8Array {
  const { time, date } = dosTimeDate(new Date())
  const chunks: Uint8Array[] = []
  const central: Uint8Array[] = []
  let offset = 0
  let count = 0

  for (const file of files) {
    let name = file.path.replace(/\\/g, '/').replace(/^\/+/, '')
    const isDirectory = Boolean(file.directory) || name.endsWith('/')
    name = name.replace(/\/+$/, '')
    if (!name || name.split('/').some((part) => !part || part === '.' || part === '..')) continue
    const entryName = isDirectory ? `${name}/` : name
    const nameBytes = encoder.encode(entryName)
    if (nameBytes.length > 0xffff) continue
    const data = isDirectory
      ? new Uint8Array()
      : typeof file.data === 'string'
        ? encoder.encode(file.data)
        : file.data
    const crc = isDirectory ? 0 : crc32(data)
    const flags = 0x0800

    const local = new Uint8Array(30)
    const localView = new DataView(local.buffer)
    pushU32(localView, 0, 0x04034b50)
    pushU16(localView, 4, 20)
    pushU16(localView, 6, flags)
    pushU16(localView, 8, 0)
    pushU16(localView, 10, time)
    pushU16(localView, 12, date)
    pushU32(localView, 14, crc)
    pushU32(localView, 18, data.length)
    pushU32(localView, 22, data.length)
    pushU16(localView, 26, nameBytes.length)
    pushU16(localView, 28, 0)
    chunks.push(local, nameBytes)
    if (!isDirectory && data.length) chunks.push(data)

    const record = new Uint8Array(46)
    const recordView = new DataView(record.buffer)
    pushU32(recordView, 0, 0x02014b50)
    pushU16(recordView, 4, 20)
    pushU16(recordView, 6, 20)
    pushU16(recordView, 8, flags)
    pushU16(recordView, 10, 0)
    pushU16(recordView, 12, time)
    pushU16(recordView, 14, date)
    pushU32(recordView, 16, crc)
    pushU32(recordView, 20, data.length)
    pushU32(recordView, 24, data.length)
    pushU16(recordView, 28, nameBytes.length)
    pushU16(recordView, 30, 0)
    pushU16(recordView, 32, 0)
    pushU16(recordView, 34, 0)
    pushU16(recordView, 36, 0)
    pushU32(recordView, 38, isDirectory ? 0x10 : 0)
    pushU32(recordView, 42, offset)
    central.push(record, nameBytes)

    offset += local.length + nameBytes.length + (isDirectory ? 0 : data.length)
    count += 1
  }

  const centralSize = central.reduce((sum, chunk) => sum + chunk.length, 0)
  const end = new Uint8Array(22)
  const endView = new DataView(end.buffer)
  pushU32(endView, 0, 0x06054b50)
  pushU16(endView, 4, 0)
  pushU16(endView, 6, 0)
  pushU16(endView, 8, count)
  pushU16(endView, 10, count)
  pushU32(endView, 12, centralSize)
  pushU32(endView, 16, offset)
  pushU16(endView, 20, 0)
  return joinChunks([...chunks, ...central, end])
}
