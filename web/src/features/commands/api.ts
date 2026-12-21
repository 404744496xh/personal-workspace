import { request } from '../../shared/api'
import type { QuickCmd, QuickCmdPayload } from './types'


export function listCommands(): Promise<QuickCmd[]> {
  return request('/commands')
}


export function createCommand(payload: QuickCmdPayload): Promise<QuickCmd> {
  return request('/commands', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}


export function updateCommand(name: string, payload: QuickCmdPayload): Promise<QuickCmd> {
  return request(`/commands/${encodeURIComponent(name)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}


export function deleteCommand(name: string): Promise<void> {
  return request(`/commands/${encodeURIComponent(name)}?confirm=true`, {
    method: 'DELETE'
  })
}
