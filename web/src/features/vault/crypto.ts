// 保险箱的加解密全部在浏览器完成：主密码和明文永不离开这个文件所在的前端。
// 服务端只拿到 base64 的包裹密钥与条目密文。

export const KDF_NAME = 'PBKDF2-SHA256'
export const KDF_ITERATIONS = 600_000

const KEY_VERSION = 1
const KEY_AAD = 'workspace-vault-key-v1'
const ITEM_AAD_PREFIX = 'workspace-vault-item-v1:'
const IV_BYTES = 12
const encoder = new TextEncoder()
const decoder = new TextDecoder()

function requireCrypto(): SubtleCrypto {
  if (typeof crypto === 'undefined' || !crypto.subtle) {
    throw new Error('当前页面不是安全上下文（需要 HTTPS 或 localhost），无法使用浏览器加密')
  }
  return crypto.subtle
}

// 复制成独立 ArrayBuffer，避开不同 TS 版本对 Uint8Array 泛型参数的严格约束
function bufferOf(bytes: Uint8Array): ArrayBuffer {
  const copy = new Uint8Array(bytes.length)
  copy.set(bytes)
  return copy.buffer
}

export function toBase64(bytes: Uint8Array): string {
  let binary = ''
  const chunk = 0x8000
  for (let index = 0; index < bytes.length; index += chunk) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunk))
  }
  return btoa(binary)
}

export function fromBase64(value: string): Uint8Array {
  const binary = atob(value)
  const bytes = new Uint8Array(binary.length)
  for (let index = 0; index < binary.length; index += 1) {
    bytes[index] = binary.charCodeAt(index)
  }
  return bytes
}

export function randomBytes(length: number): Uint8Array {
  if (typeof crypto === 'undefined' || !crypto.getRandomValues) {
    throw new Error('当前浏览器不支持安全随机数')
  }
  const bytes = new Uint8Array(length)
  crypto.getRandomValues(bytes)
  return bytes
}

async function deriveKek(passphrase: string, salt: Uint8Array, iterations: number): Promise<CryptoKey> {
  const subtle = requireCrypto()
  const material = await subtle.importKey(
    'raw',
    bufferOf(encoder.encode(passphrase)),
    'PBKDF2',
    false,
    ['deriveKey']
  )
  return subtle.deriveKey(
    { name: 'PBKDF2', salt: bufferOf(salt), iterations, hash: 'SHA-256' },
    material,
    { name: 'AES-GCM', length: 256 },
    false,
    ['encrypt', 'decrypt']
  )
}

export async function importDek(raw: Uint8Array): Promise<CryptoKey> {
  const subtle = requireCrypto()
  return subtle.importKey('raw', bufferOf(raw), { name: 'AES-GCM' }, false, ['encrypt', 'decrypt'])
}

export async function wrapRawKey(
  raw: Uint8Array,
  passphrase: string,
  salt: Uint8Array,
  iterations: number
): Promise<string> {
  const subtle = requireCrypto()
  const kek = await deriveKek(passphrase, salt, iterations)
  const iv = randomBytes(IV_BYTES)
  const encrypted = new Uint8Array(await subtle.encrypt(
    { name: 'AES-GCM', iv: bufferOf(iv), additionalData: bufferOf(encoder.encode(KEY_AAD)) },
    kek,
    bufferOf(raw)
  ))
  const packed = new Uint8Array(iv.length + encrypted.length)
  packed.set(iv)
  packed.set(encrypted, iv.length)
  return toBase64(packed)
}

export async function unwrapRawKey(
  wrappedKey: string,
  passphrase: string,
  saltBase64: string,
  iterations: number
): Promise<Uint8Array> {
  const subtle = requireCrypto()
  let packed: Uint8Array
  let salt: Uint8Array
  try {
    packed = fromBase64(wrappedKey)
    salt = fromBase64(saltBase64)
  } catch {
    throw new Error('保险箱密钥数据格式不正确')
  }
  if (packed.length <= IV_BYTES) throw new Error('保险箱密钥数据格式不正确')
  const iv = packed.slice(0, IV_BYTES)
  const data = packed.slice(IV_BYTES)
  const kek = await deriveKek(passphrase, salt, iterations)
  try {
    const raw = await subtle.decrypt(
      { name: 'AES-GCM', iv: bufferOf(iv), additionalData: bufferOf(encoder.encode(KEY_AAD)) },
      kek,
      bufferOf(data)
    )
    return new Uint8Array(raw)
  } catch {
    throw new Error('主密码错误')
  }
}

export interface NewVaultKeys {
  kdf: string
  iterations: number
  salt: string
  wrappedKey: string
  keyVersion: number
  raw: Uint8Array
  key: CryptoKey
}

export async function createVaultKeys(passphrase: string): Promise<NewVaultKeys> {
  const raw = randomBytes(32)
  const salt = randomBytes(16)
  const iterations = KDF_ITERATIONS
  const wrappedKey = await wrapRawKey(raw, passphrase, salt, iterations)
  const key = await importDek(raw)
  return {
    kdf: KDF_NAME,
    iterations,
    salt: toBase64(salt),
    wrappedKey,
    keyVersion: KEY_VERSION,
    raw,
    key
  }
}

function itemAad(id: string): Uint8Array {
  return encoder.encode(ITEM_AAD_PREFIX + id)
}

export async function encryptPayload(key: CryptoKey, id: string, payload: unknown): Promise<string> {
  const subtle = requireCrypto()
  const iv = randomBytes(IV_BYTES)
  const encrypted = new Uint8Array(await subtle.encrypt(
    { name: 'AES-GCM', iv: bufferOf(iv), additionalData: bufferOf(itemAad(id)) },
    key,
    bufferOf(encoder.encode(JSON.stringify(payload)))
  ))
  const packed = new Uint8Array(iv.length + encrypted.length)
  packed.set(iv)
  packed.set(encrypted, iv.length)
  return toBase64(packed)
}

export async function decryptPayload<T>(key: CryptoKey, id: string, ciphertext: string): Promise<T> {
  const subtle = requireCrypto()
  let packed: Uint8Array
  try {
    packed = fromBase64(ciphertext)
  } catch {
    throw new Error('密文格式不正确')
  }
  if (packed.length <= IV_BYTES) throw new Error('密文格式不正确')
  const iv = packed.slice(0, IV_BYTES)
  const data = packed.slice(IV_BYTES)
  try {
    const plain = await subtle.decrypt(
      { name: 'AES-GCM', iv: bufferOf(iv), additionalData: bufferOf(itemAad(id)) },
      key,
      bufferOf(data)
    )
    return JSON.parse(decoder.decode(plain)) as T
  } catch {
    throw new Error('密文无法解密，可能条目已损坏或主密码不匹配')
  }
}

// 不做强度校验：只要非空即可（允许单个数字等简单主密码）
export function masterPasswordError(password: string): string {
  if (!password) return '请输入主密码'
  return ''
}

function randomIndex(max: number): number {
  if (max <= 0) return 0
  const limit = Math.floor(0x100000000 / max) * max
  const buffer = new Uint32Array(1)
  let value = 0
  do {
    crypto.getRandomValues(buffer)
    value = buffer[0]
  } while (value >= limit)
  return value % max
}

function pick(charset: string): string {
  return charset[randomIndex(charset.length)]
}

/** 本地生成强密码：至少包含大写、小写、数字、符号各一位，再整体洗牌。 */
export function generatePassword(length = 20): string {
  const upper = 'ABCDEFGHJKLMNPQRSTUVWXYZ'
  const lower = 'abcdefghijkmnopqrstuvwxyz'
  const digits = '23456789'
  const symbols = '!@#$%^&*()-_=+[]{};:,.?'
  const all = upper + lower + digits + symbols
  const target = Math.max(length, 12)
  const chars = [pick(upper), pick(lower), pick(digits), pick(symbols)]
  while (chars.length < target) chars.push(pick(all))
  for (let index = chars.length - 1; index > 0; index -= 1) {
    const swap = randomIndex(index + 1)
    const temp = chars[index]
    chars[index] = chars[swap]
    chars[swap] = temp
  }
  return chars.join('')
}
