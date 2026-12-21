import { computed, onScopeDispose, ref } from 'vue'
import type { ComputedRef, Ref } from 'vue'

export interface UseHistoryOptions<T> {
  snapshot: () => T
  restore: (state: T) => void
  equals?: (left: T, right: T) => boolean
  limit?: number
  editDebounceMs?: number
  maxChars?: number
}

export interface HistoryControls {
  canUndo: ComputedRef<boolean>
  canRedo: ComputedRef<boolean>
  beginEdit: () => void
  action: (mutator: () => void) => void
  undo: () => void
  redo: () => void
}

function estimateSize(state: unknown): number {
  if (typeof state === 'string') return state.length
  try {
    return JSON.stringify(state)?.length ?? 0
  } catch {
    return 0
  }
}

export function useHistory<T>(options: UseHistoryOptions<T>): HistoryControls {
  const undoStack = ref([]) as Ref<T[]>
  const redoStack = ref([]) as Ref<T[]>
  const pendingActive = ref(false)
  const limit = options.limit ?? 50
  const maxChars = options.maxChars ?? 10_000_000
  const equals = options.equals ?? ((left: T, right: T): boolean => JSON.stringify(left) === JSON.stringify(right))
  let pendingBase: T | null = null
  let pendingTimer: ReturnType<typeof setTimeout> | undefined

  function trim(stack: Ref<T[]>): void {
    while (stack.value.length > limit) stack.value.shift()
    let total = stack.value.reduce((sum, state) => sum + estimateSize(state), 0)
    while (total > maxChars && stack.value.length > 1) {
      const removed = stack.value.shift()
      if (removed !== undefined) total -= estimateSize(removed)
    }
  }

  function pushUndo(state: T): void {
    undoStack.value.push(state)
    trim(undoStack)
    redoStack.value = []
  }

  function flushPending(): void {
    if (pendingTimer) {
      clearTimeout(pendingTimer)
      pendingTimer = undefined
    }
    if (pendingBase === null) return
    const base = pendingBase
    pendingBase = null
    pendingActive.value = false
    if (!equals(base, options.snapshot())) pushUndo(base)
  }

  function beginEdit(): void {
    if (pendingBase === null) {
      pendingBase = options.snapshot()
      pendingActive.value = true
    }
    if (pendingTimer) clearTimeout(pendingTimer)
    pendingTimer = setTimeout(() => {
      flushPending()
    }, options.editDebounceMs ?? 500)
  }

  function action(mutator: () => void): void {
    flushPending()
    const before = options.snapshot()
    mutator()
    const after = options.snapshot()
    if (!equals(before, after)) pushUndo(before)
  }

  function undo(): void {
    flushPending()
    const previous = undoStack.value.pop()
    if (previous === undefined) return
    redoStack.value.push(options.snapshot())
    trim(redoStack)
    options.restore(previous)
  }

  function redo(): void {
    flushPending()
    const next = redoStack.value.pop()
    if (next === undefined) return
    undoStack.value.push(options.snapshot())
    trim(undoStack)
    options.restore(next)
  }

  onScopeDispose(() => {
    if (pendingTimer) clearTimeout(pendingTimer)
  })

  const canUndo = computed(() => undoStack.value.length > 0 || pendingActive.value)
  const canRedo = computed(() => redoStack.value.length > 0)

  return { canUndo, canRedo, beginEdit, action, undo, redo }
}
