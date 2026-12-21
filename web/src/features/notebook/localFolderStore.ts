import { ref } from 'vue'
import type { LocalDirectoryHandle } from './localFs'

interface AssociatedFolderRecord {
  name: string
  handle: LocalDirectoryHandle
}

const DB_NAME = 'personal-workspace-local-store'
const STORE_NAME = 'handles'
const KEY = 'notebook-associated-folder'

export const associatedLocalFolder = ref<AssociatedFolderRecord | null>(null)
let loaded = false

function openDb(): Promise<IDBDatabase | null> {
  return new Promise((resolve) => {
    if (typeof indexedDB === 'undefined') {
      resolve(null)
      return
    }
    try {
      const request = indexedDB.open(DB_NAME, 1)
      request.onupgradeneeded = () => {
        const db = request.result
        if (!db.objectStoreNames.contains(STORE_NAME)) {
          db.createObjectStore(STORE_NAME)
        }
      }
      request.onsuccess = () => resolve(request.result)
      request.onerror = () => resolve(null)
      request.onblocked = () => resolve(null)
    } catch {
      resolve(null)
    }
  })
}

export async function loadAssociatedLocalFolder(): Promise<AssociatedFolderRecord | null> {
  if (loaded) return associatedLocalFolder.value
  loaded = true
  const db = await openDb()
  if (!db) return null
  try {
    const record = await new Promise<AssociatedFolderRecord | null>((resolve) => {
      try {
        const tx = db.transaction(STORE_NAME, 'readonly')
        const request = tx.objectStore(STORE_NAME).get(KEY)
        request.onsuccess = () => resolve((request.result as AssociatedFolderRecord | undefined) ?? null)
        request.onerror = () => resolve(null)
      } catch {
        resolve(null)
      }
    })
    if (record?.handle && typeof record.handle.values === 'function') {
      associatedLocalFolder.value = {
        name: record.name || record.handle.name || '本地文件夹',
        handle: record.handle
      }
    }
  } finally {
    db.close()
  }
  return associatedLocalFolder.value
}

export async function clearAssociatedLocalFolder(): Promise<void> {
  associatedLocalFolder.value = null
  loaded = true
  const db = await openDb()
  if (!db) return
  try {
    await new Promise<void>((resolve) => {
      try {
        const tx = db.transaction(STORE_NAME, 'readwrite')
        tx.objectStore(STORE_NAME).delete(KEY)
        tx.oncomplete = () => resolve()
        tx.onerror = () => resolve()
        tx.onabort = () => resolve()
      } catch {
        resolve()
      }
    })
  } finally {
    db.close()
  }
}

export async function setAssociatedLocalFolder(handle: LocalDirectoryHandle): Promise<void> {
  const record: AssociatedFolderRecord = {
    name: handle.name || '本地文件夹',
    handle
  }
  associatedLocalFolder.value = record
  const db = await openDb()
  if (!db) return
  try {
    await new Promise<void>((resolve) => {
      try {
        const tx = db.transaction(STORE_NAME, 'readwrite')
        tx.objectStore(STORE_NAME).put(record, KEY)
        tx.oncomplete = () => resolve()
        tx.onerror = () => resolve()
        tx.onabort = () => resolve()
      } catch {
        resolve()
      }
    })
  } finally {
    db.close()
  }
}
