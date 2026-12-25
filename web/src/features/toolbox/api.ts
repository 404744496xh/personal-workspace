import { request } from '../../shared/api'

export interface OcrResult {
  text: string
}

export function recognizeScreenshot(imageBase64: string): Promise<OcrResult> {
  return request<OcrResult>('/toolbox/ocr', {
    method: 'POST',
    body: JSON.stringify({ imageBase64 })
  })
}
