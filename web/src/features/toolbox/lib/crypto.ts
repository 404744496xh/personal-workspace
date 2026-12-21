export type HashAlgorithm = 'SHA-1' | 'SHA-256' | 'SHA-384' | 'SHA-512'
export type DigestFormat = 'hex' | 'base64'

function ensureSubtle(): SubtleCrypto {
  if (!globalThis.crypto?.subtle) {
    throw new Error('当前环境不支持 Web Crypto（需要 HTTPS 或 localhost）')
  }
  return globalThis.crypto.subtle
}

function bytesToHex(bytes: Uint8Array): string {
  let output = ''
  for (const byte of bytes) output += byte.toString(16).padStart(2, '0')
  return output
}

function bytesToBase64(bytes: Uint8Array): string {
  const chunkSize = 0x8000
  let binary = ''
  for (let index = 0; index < bytes.length; index += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunkSize))
  }
  return btoa(binary)
}

function formatBytes(bytes: Uint8Array, format: DigestFormat): string {
  return format === 'hex' ? bytesToHex(bytes) : bytesToBase64(bytes)
}

export async function hashText(
  text: string,
  algorithm: HashAlgorithm,
  format: DigestFormat = 'hex'
): Promise<string> {
  const subtle = ensureSubtle()
  const data = new TextEncoder().encode(text)
  const digest = await subtle.digest(algorithm, data)
  return formatBytes(new Uint8Array(digest), format)
}

export async function hmacText(
  text: string,
  key: string,
  algorithm: HashAlgorithm,
  format: DigestFormat = 'hex'
): Promise<string> {
  const subtle = ensureSubtle()
  const encoder = new TextEncoder()
  const cryptoKey = await subtle.importKey(
    'raw',
    encoder.encode(key),
    { name: 'HMAC', hash: { name: algorithm } },
    false,
    ['sign']
  )
  const signature = await subtle.sign('HMAC', cryptoKey, encoder.encode(text))
  return formatBytes(new Uint8Array(signature), format)
}
