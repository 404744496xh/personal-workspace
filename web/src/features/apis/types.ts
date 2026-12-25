export type ApiMethod = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE' | 'HEAD' | 'OPTIONS'

export type ApiBodyType = 'none' | 'json' | 'text' | 'form-data'

export type ApiAuthType = 'none' | 'environment' | 'bearer' | 'basic' | 'apiKey'

export type ApiAuthLocation = 'header' | 'query'

export type ApiSource = 'MANUAL' | 'SWAGGER'


export interface ApiKeyValue {
  key: string
  value: string
  enabled: boolean
  description?: string
  location?: 'query' | 'path'
}


export interface ApiFormField {
  key: string
  value: string
  enabled: boolean
  kind: 'text' | 'file'
  description?: string
}


export interface ApiDocParam {
  name: string
  location: string
  type: string
  required: boolean
  description: string
  default: string
  enum: string[]
  example: string
}


export interface ApiDocField {
  name: string
  type: string
  required: boolean
  description: string
  default: string
  enum: string[]
  example: string
}


export interface ApiDocBody {
  contentType: string
  description: string
  example?: string
  fields: ApiDocField[]
}


export interface ApiDocResponse {
  status: string
  description: string
  contentType: string
  example: string
  fields: ApiDocField[]
}


export interface ApiRequestDocs {
  description: string
  parameters: ApiDocParam[]
  body: ApiDocBody | null
  responses: ApiDocResponse[]
}


export interface SelectedFormFile {
  index: number
  file: File
}


export interface ApiAuthConfig {
  type: ApiAuthType
  token: string
  username: string
  password: string
  key: string
  value: string
  location: ApiAuthLocation
}


export interface ApiRequestSummary {
  name: string
  title: string
  project: string | null
  groupName: string | null
  method: ApiMethod
  url: string
  environment: string | null
  source: ApiSource
  sourceOrder?: number | null
  updatedAt: string
}


export interface ApiRequest extends ApiRequestSummary {
  params: ApiKeyValue[]
  headers: ApiKeyValue[]
  bodyType: ApiBodyType
  body: string
  formFields: ApiFormField[]
  auth: ApiAuthConfig
  docs: ApiRequestDocs
}


export interface ApiRequestPayload {
  title: string
  project: string | null
  groupName?: string | null
  environment?: string | null
  method: ApiMethod
  url: string
  params: ApiKeyValue[]
  headers: ApiKeyValue[]
  bodyType: ApiBodyType
  body: string
  formFields: ApiFormField[]
  auth: ApiAuthConfig
  docs?: ApiRequestDocs
}


export interface ApiHistorySnapshot {
  project: string | null
  requestName: string | null
  title: string
  environment: string | null
  groupName: string | null
  method: ApiMethod
  url: string
  params: ApiKeyValue[]
  headers: ApiKeyValue[]
  bodyType: ApiBodyType
  body: string
  formFields: ApiFormField[]
  auth: ApiAuthConfig
}


export interface ApiFormFilePayload {
  key: string
  filename: string
  contentType: string
  dataBase64: string
}


export interface ApiSendPayload {
  method: ApiMethod
  url: string
  params: ApiKeyValue[]
  headers: ApiKeyValue[]
  bodyType: ApiBodyType
  body: string
  formData?: ApiKeyValue[]
  files?: ApiFormFilePayload[]
  snapshot?: ApiHistorySnapshot
  skipHistory?: boolean
}


export interface ApiResponseHeader {
  key: string
  value: string
}


export interface ApiResponse {
  statusCode: number
  statusText: string
  headers: ApiResponseHeader[]
  body: string
  bodyBase64: string | null
  sizeBytes: number
  durationMs: number
  truncated: boolean
  url: string
}


export interface ApiHistorySummary {
  name: string
  project: string | null
  requestName: string | null
  title: string
  method: ApiMethod
  url: string
  environment: string | null
  statusCode: number | null
  statusText: string
  durationMs: number | null
  sizeBytes: number | null
  error: string | null
  createdAt: string
}


export interface ApiHistoryDetail extends ApiHistorySummary {
  snapshot: ApiHistorySnapshot
}


export interface SwaggerImportPayload {
  project: string
  sourceUrl?: string | null
  swaggerUrl?: string | null
  content?: string | null
  environment?: string | null
  sync: boolean
}


export interface SwaggerImportResult {
  sourceUrl: string | null
  total: number
  created: number
  updated: number
  skipped: number
  removed?: number
  removedNames?: string[]
  createdNames?: string[]
  updatedNames?: string[]
}



export interface ApiAiContextResponse {
  statusCode: number | null
  statusText: string
  durationMs: number | null
  error: string
  body: string
  headers: ApiResponseHeader[]
}


export interface ApiAiContext {
  title: string
  project: string
  projectName: string
  requestName: string
  environment: string
  authType: string
  method: ApiMethod
  url: string
  bodyType: ApiBodyType
  body: string
  formFields: ApiFormField[]
  params: ApiKeyValue[]
  headers: ApiKeyValue[]
  response: ApiAiContextResponse | null
}


export interface ApiAiSuggestion {
  method?: ApiMethod | null
  url?: string | null
  params?: ApiKeyValue[] | null
  headers?: ApiKeyValue[] | null
  bodyType?: ApiBodyType | null
  body?: string | null
}


export interface ApiAiChatResponse {
  reply: string
  suggestion?: ApiAiSuggestion | null
}


export interface ApiAiChatMessage {
  role: 'user' | 'assistant'
  content: string
}
