export type RsaKeySize = 2048 | 3072 | 4096
export type RsaPrivateFormat = 'pkcs8' | 'pkcs1'
export type RsaPublicFormat = 'spki' | 'pkcs1'

export interface RsaKeyMaterial {
  publicKeySpki: Uint8Array
  privateKeyPkcs8: Uint8Array
}

export interface RsaKeyPair {
  publicKey: string
  privateKey: string
}

interface DerElement {
  tag: number
  contentStart: number
  contentEnd: number
  next: number
}

function ensureCrypto(): Crypto {
  if (!globalThis.crypto?.subtle || typeof globalThis.crypto.getRandomValues !== 'function') {
    throw new Error('当前环境不支持 Web Crypto（需要 HTTPS 或 localhost）')
  }
  return globalThis.crypto
}

function ensureSubtle(): SubtleCrypto {
  return ensureCrypto().subtle
}

function readDerElement(bytes: Uint8Array, offset: number): DerElement {
  if (offset + 2 > bytes.length) throw new Error('密钥编码解析失败')
  const tag = bytes[offset]
  let cursor = offset + 1
  let length = bytes[cursor++]
  if (length & 0x80) {
    const count = length & 0x7f
    if (count === 0 || count > 4 || cursor + count > bytes.length) {
      throw new Error('密钥编码解析失败')
    }
    length = 0
    for (let index = 0; index < count; index += 1) {
      length = length * 256 + bytes[cursor++]
    }
  }
  const contentStart = cursor
  const contentEnd = cursor + length
  if (contentEnd > bytes.length) throw new Error('密钥编码解析失败')
  return { tag, contentStart, contentEnd, next: contentEnd }
}

function readDerChildren(bytes: Uint8Array, start: number, end: number): DerElement[] {
  const children: DerElement[] = []
  let offset = start
  while (offset < end) {
    const element = readDerElement(bytes, offset)
    if (element.next > end) throw new Error('密钥编码解析失败')
    children.push(element)
    offset = element.next
  }
  return children
}

function pkcs8ToPkcs1(der: Uint8Array): Uint8Array {
  const outer = readDerElement(der, 0)
  if (outer.tag !== 0x30) throw new Error('私钥格式转换失败')
  const children = readDerChildren(der, outer.contentStart, outer.contentEnd)
  const privateKey = children.find((child) => child.tag === 0x04)
  if (!privateKey) throw new Error('私钥格式转换失败')
  return der.slice(privateKey.contentStart, privateKey.contentEnd)
}

function spkiToPkcs1(der: Uint8Array): Uint8Array {
  const outer = readDerElement(der, 0)
  if (outer.tag !== 0x30) throw new Error('公钥格式转换失败')
  const children = readDerChildren(der, outer.contentStart, outer.contentEnd)
  const bitString = children.find((child) => child.tag === 0x03)
  if (!bitString || bitString.contentEnd <= bitString.contentStart || der[bitString.contentStart] !== 0) {
    throw new Error('公钥格式转换失败')
  }
  return der.slice(bitString.contentStart + 1, bitString.contentEnd)
}

function bytesToBase64(bytes: Uint8Array): string {
  const chunkSize = 0x8000
  let binary = ''
  for (let index = 0; index < bytes.length; index += chunkSize) {
    binary += String.fromCharCode(...bytes.subarray(index, index + chunkSize))
  }
  return btoa(binary)
}

function derToPem(der: Uint8Array, label: string): string {
  const base64 = bytesToBase64(der)
  const lines: string[] = []
  for (let index = 0; index < base64.length; index += 64) {
    lines.push(base64.slice(index, index + 64))
  }
  return `-----BEGIN ${label}-----\n${lines.join('\n')}\n-----END ${label}-----\n`
}

function concatBytes(parts: Uint8Array[]): Uint8Array {
  const total = parts.reduce((sum, part) => sum + part.length, 0)
  const result = new Uint8Array(total)
  let offset = 0
  for (const part of parts) {
    result.set(part, offset)
    offset += part.length
  }
  return result
}

function encodeUint32(value: number): Uint8Array {
  const bytes = new Uint8Array(4)
  new DataView(bytes.buffer).setUint32(0, value)
  return bytes
}

function sshString(value: Uint8Array | string): Uint8Array {
  const bytes = typeof value === 'string' ? new TextEncoder().encode(value) : value
  return concatBytes([encodeUint32(bytes.length), bytes])
}

interface RsaComponents {
  n: Uint8Array
  e: Uint8Array
  d: Uint8Array
  p: Uint8Array
  q: Uint8Array
  iqmp: Uint8Array
}

function parseRsaComponents(pkcs1Der: Uint8Array): RsaComponents {
  const outer = readDerElement(pkcs1Der, 0)
  if (outer.tag !== 0x30) throw new Error('私钥格式解析失败')
  const integers = readDerChildren(pkcs1Der, outer.contentStart, outer.contentEnd)
    .filter((child) => child.tag === 0x02)
    .map((child) => pkcs1Der.slice(child.contentStart, child.contentEnd))
  // RSAPrivateKey ::= version, n, e, d, p, q, dP, dQ, qInv
  if (integers.length < 9) throw new Error('私钥格式解析失败')
  return {
    n: integers[1],
    e: integers[2],
    d: integers[3],
    p: integers[4],
    q: integers[5],
    iqmp: integers[8]
  }
}

export async function generateRsaKeyMaterial(size: RsaKeySize): Promise<RsaKeyMaterial> {
  const subtle = ensureSubtle()
  const pair = await subtle.generateKey(
    {
      name: 'RSASSA-PKCS1-v1_5',
      modulusLength: size,
      publicExponent: new Uint8Array([1, 0, 1]),
      hash: 'SHA-256'
    },
    true,
    ['sign', 'verify']
  )
  const [publicSpki, privatePkcs8] = await Promise.all([
    subtle.exportKey('spki', pair.publicKey),
    subtle.exportKey('pkcs8', pair.privateKey)
  ])
  return {
    publicKeySpki: new Uint8Array(publicSpki),
    privateKeyPkcs8: new Uint8Array(privatePkcs8)
  }
}

export function formatRsaKeyPair(
  material: RsaKeyMaterial,
  privateFormat: RsaPrivateFormat,
  publicFormat: RsaPublicFormat
): RsaKeyPair {
  const publicKey = publicFormat === 'pkcs1'
    ? derToPem(spkiToPkcs1(material.publicKeySpki), 'RSA PUBLIC KEY')
    : derToPem(material.publicKeySpki, 'PUBLIC KEY')
  const privateKey = privateFormat === 'pkcs1'
    ? derToPem(pkcs8ToPkcs1(material.privateKeyPkcs8), 'RSA PRIVATE KEY')
    : derToPem(material.privateKeyPkcs8, 'PRIVATE KEY')
  return { publicKey, privateKey }
}

export function formatOpenSshKeyPair(material: RsaKeyMaterial, comment = ''): RsaKeyPair {
  const components = parseRsaComponents(pkcs8ToPkcs1(material.privateKeyPkcs8))
  const publicBlob = concatBytes([
    sshString('ssh-rsa'),
    sshString(components.e),
    sshString(components.n)
  ])
  const cleanComment = comment.trim()
  const publicKey = `ssh-rsa ${bytesToBase64(publicBlob)}${cleanComment ? ` ${cleanComment}` : ''}\n`

  const check = ensureCrypto().getRandomValues(new Uint8Array(4))
  let privateBody = concatBytes([
    check,
    check,
    sshString('ssh-rsa'),
    sshString(components.n),
    sshString(components.e),
    sshString(components.d),
    sshString(components.iqmp),
    sshString(components.p),
    sshString(components.q),
    sshString(cleanComment)
  ])
  const paddingLength = (8 - (privateBody.length % 8)) % 8
  if (paddingLength > 0) {
    const padding = new Uint8Array(paddingLength)
    for (let index = 0; index < paddingLength; index += 1) padding[index] = index + 1
    privateBody = concatBytes([privateBody, padding])
  }
  const blob = concatBytes([
    new TextEncoder().encode('openssh-key-v1\0'),
    sshString('none'),
    sshString('none'),
    sshString(new Uint8Array()),
    encodeUint32(1),
    sshString(publicBlob),
    sshString(privateBody)
  ])
  const base64 = bytesToBase64(blob)
  const lines: string[] = []
  for (let index = 0; index < base64.length; index += 70) {
    lines.push(base64.slice(index, index + 70))
  }
  return {
    publicKey,
    privateKey: `-----BEGIN OPENSSH PRIVATE KEY-----\n${lines.join('\n')}\n-----END OPENSSH PRIVATE KEY-----\n`
  }
}
