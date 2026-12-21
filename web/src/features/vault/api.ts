import { request } from '../../shared/api'
import type { VaultItemRecord, VaultKeyPayload, VaultState } from './types'

export function getVault(): Promise<VaultState> {
  return request('/vault')
}

export function setupVault(payload: VaultKeyPayload): Promise<VaultState> {
  return request('/vault/setup', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function updateVaultKey(payload: VaultKeyPayload): Promise<VaultState> {
  return request('/vault/key', {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}

export function restoreVault(payload: {
  vault: VaultKeyPayload
  items: { id: string; ciphertext: string }[]
}): Promise<VaultState> {
  return request('/vault/restore', {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}

export function createVaultItem(payload: { id: string; ciphertext: string }): Promise<VaultItemRecord> {
  return request('/vault/items', {
    method: 'POST',
    body: JSON.stringify(payload)
  })
}

export function updateVaultItem(
  id: string,
  payload: { ciphertext: string; expectedRevision: number }
): Promise<VaultItemRecord> {
  return request(`/vault/items/${encodeURIComponent(id)}`, {
    method: 'PUT',
    body: JSON.stringify(payload)
  })
}

export function deleteVaultItem(id: string): Promise<void> {
  return request(`/vault/items/${encodeURIComponent(id)}?confirm=true`, {
    method: 'DELETE'
  })
}
