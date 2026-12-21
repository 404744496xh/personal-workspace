import { reactive } from 'vue'

export interface JsonWorkbenchContext {
  source: 'request' | 'response'
  title: string
  method: string
  url: string
  text: string
  requestName: string | null
}

interface JsonBridgeState {
  context: JsonWorkbenchContext | null
  openToolboxNonce: number
  openApiNonce: number
}

export const jsonBridge = reactive<JsonBridgeState>({
  context: null,
  openToolboxNonce: 0,
  openApiNonce: 0
})

export function openJsonWorkbench(context: JsonWorkbenchContext): void {
  jsonBridge.context = context
  jsonBridge.openToolboxNonce += 1
}

export function clearJsonContext(): void {
  jsonBridge.context = null
}

export function requestOpenApiView(): void {
  jsonBridge.openApiNonce += 1
}

type JsonApplyHandler = (text: string, context: JsonWorkbenchContext) => boolean

let applyHandler: JsonApplyHandler | null = null

export function registerJsonApplyHandler(handler: JsonApplyHandler): () => void {
  applyHandler = handler
  return () => {
    if (applyHandler === handler) applyHandler = null
  }
}

export function applyJsonToApi(text: string): boolean {
  const context = jsonBridge.context
  if (!context || !applyHandler) return false
  return applyHandler(text, context)
}
