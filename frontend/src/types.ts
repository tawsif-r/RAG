export interface Box {
  id: string
  name: string
  color: string
  embedding_model: string
  document_count: number
  chunk_count: number
}

export interface Doc {
  id: string
  filename: string
  chunk_count: number
  status: 'ready' | 'error'
  error: string | null
}

export interface ProviderInfo {
  id: string
  label: string
  needs_key: boolean
  preferred_model: string | null
}

export interface Config {
  has_env_gemini_key: boolean
  providers: ProviderInfo[]
}

export interface Source {
  n: number
  filename: string
  page: number | null
  text: string
  score: number
}

export interface Message {
  role: 'user' | 'assistant'
  content: string
  sources?: Source[]
  error?: string
  model?: string
}

export interface Upload {
  id: number
  boxId: string
  name: string
  state: 'indexing' | 'failed'
  error?: string
}
