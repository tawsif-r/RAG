import { keyHeaders, type Keys } from './keys'
import type { Box, Config, Doc, Source } from './types'

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(path, init)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    const detail = typeof body?.detail === 'string' ? body.detail : null
    throw new Error(detail ?? `Request failed (${response.status}). Is the backend running?`)
  }
  return (response.status === 204 ? undefined : await response.json()) as T
}

const json = (method: string, body: unknown, headers: Record<string, string> = {}): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json', ...headers },
  body: JSON.stringify(body),
})

export const api = {
  config: () => request<Config>('/api/config'),
  boxes: () => request<Box[]>('/api/boxes'),
  createBox: (name: string) => request<Box>('/api/boxes', json('POST', { name })),
  renameBox: (id: string, name: string) => request<Box>(`/api/boxes/${id}`, json('PATCH', { name })),
  deleteBox: (id: string) => request<void>(`/api/boxes/${id}`, { method: 'DELETE' }),
  documents: (boxId: string) => request<Doc[]>(`/api/boxes/${boxId}/documents`),
  upload: (boxId: string, file: File, keys: Keys) => {
    const form = new FormData()
    form.append('file', file)
    return request<Doc>(`/api/boxes/${boxId}/documents`, {
      method: 'POST',
      body: form,
      headers: keyHeaders(keys),
    })
  },
  deleteDocument: (boxId: string, docId: string) =>
    request<void>(`/api/boxes/${boxId}/documents/${docId}`, { method: 'DELETE' }),
  models: (provider: string, keys: Keys) =>
    request<{ models: string[] }>(
      '/api/models',
      json('POST', { provider }, keyHeaders(keys, provider)),
    ),
}

export type ChatEvent =
  | { event: 'sources'; data: Source[] }
  | { event: 'delta'; data: string }
  | { event: 'error'; data: string }
  | { event: 'done'; data: null }

/** Split a server-sent event buffer into complete events and the unfinished remainder. */
export function parseEvents(buffer: string): { events: ChatEvent[]; rest: string } {
  const blocks = buffer.split('\n\n')
  const rest = blocks.pop() ?? ''
  const events = blocks.map((block) => {
    const [first, second] = block.split('\n')
    return {
      event: first.slice('event: '.length),
      data: JSON.parse(second.slice('data: '.length)),
    } as ChatEvent
  })
  return { events, rest }
}

export interface ChatRequest {
  provider: string
  model: string
  question: string
  history: { role: 'user' | 'assistant'; content: string }[]
}

export async function chat(
  boxId: string,
  body: ChatRequest,
  keys: Keys,
  onEvent: (event: ChatEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const response = await fetch(`/api/boxes/${boxId}/chat`, {
    ...json('POST', body, keyHeaders(keys, body.provider)),
    signal,
  })
  if (!response.ok || !response.body) {
    const error = await response.json().catch(() => null)
    throw new Error(typeof error?.detail === 'string' ? error.detail : 'The request failed.')
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader()
  let buffer = ''
  let finished = false
  for (;;) {
    const { value, done } = await reader.read()
    if (done) break
    const parsed = parseEvents(buffer + value)
    buffer = parsed.rest
    for (const event of parsed.events) {
      finished ||= event.event === 'done'
      onEvent(event)
    }
  }
  if (!finished) throw new Error('The answer was interrupted.')
}
