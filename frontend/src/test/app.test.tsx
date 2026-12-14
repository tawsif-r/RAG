// @vitest-environment jsdom
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, expect, test, vi } from 'vitest'

import { parseEvents } from '../api'
import App from '../App'
import { linkCitations } from '../components/Answer'
import { keyHeaders, loadKeys, saveKeys } from '../keys'

const box = (id: string, name: string) => ({
  id, name, color: '#fff', embedding_model: 'e', document_count: 1, chunk_count: 1,
})
const calls: { url: string; headers: Record<string, string>; body?: string }[] = []
const stream = (events: [string, unknown][]) =>
  new Response(events.map(([e, d]) => `event: ${e}\ndata: ${JSON.stringify(d)}\n\n`).join(''))

beforeEach(() => {
  calls.length = 0
  sessionStorage.clear()
  // Newer browsers return a Promise here; jsdom does not implement it at all.
  Element.prototype.scrollIntoView = (() => Promise.resolve()) as Element['scrollIntoView']
  vi.stubGlobal('fetch', async (url: string, init: RequestInit = {}) => {
    calls.push({ url, headers: (init.headers ?? {}) as Record<string, string>, body: init.body as string })
    if (url === '/api/config') {
      return Response.json({
        has_env_gemini_key: true,
        providers: [
          { id: 'gemini', label: 'Gemini', needs_key: true, preferred_model: 'g-flash' },
          { id: 'openai', label: 'OpenAI', needs_key: true, preferred_model: null },
        ],
      })
    }
    if (url === '/api/boxes') return Response.json([box('a', 'Company A'), box('b', 'Company B')])
    if (url === '/api/models') return Response.json({ models: ['g-pro', 'g-flash'] })
    if (url.endsWith('/documents')) return Response.json([])
    if (url.endsWith('/chat')) {
      return stream([['sources', []], ['delta', 'Falcon is PELICAN'], ['done', null]])
    }
    throw new Error(url)
  })
})
afterEach(() => {
  cleanup()
  vi.unstubAllGlobals()
})

test('keys are kept for this tab only and sent only where needed', () => {
  saveKeys({ gemini: 'g', openai: 'o', anthropic: 'a' })
  expect(localStorage.length).toBe(0)
  expect(keyHeaders(loadKeys(), 'openai')).toEqual({ 'X-Gemini-Key': 'g', 'X-Provider-Key': 'o' })
  expect(keyHeaders(loadKeys())).toEqual({ 'X-Gemini-Key': 'g' })
})

test('events split across network packets are reassembled', () => {
  const first = parseEvents('event: delta\ndata: "Hel"\n\nevent: delta\nda')
  expect(first.events).toEqual([{ event: 'delta', data: 'Hel' }])
  expect(parseEvents(first.rest + 'ta: "lo"\n\n').events).toEqual([{ event: 'delta', data: 'lo' }])
})

test('only real citations become links', () => {
  expect(linkCitations('A [1, 2] B [9]', 2)).toBe('A [1](#cite-1) [2](#cite-2) B [9]')
})

test('each box keeps its own chat', async () => {
  render(<App />)
  const model = (await screen.findByLabelText('Model')) as HTMLSelectElement
  await waitFor(() => expect(model.value).toBe('g-flash'))

  fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'Falcon code?' } })
  fireEvent.click(screen.getByText('Ask'))
  await screen.findByText('Falcon is PELICAN')
  expect(calls.find((c) => c.url.endsWith('/chat'))!.url).toBe('/api/boxes/a/chat')

  fireEvent.click(screen.getByText('Company B'))
  expect(screen.queryByText('Falcon is PELICAN')).toBeNull()
  fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'Other?' } })
  fireEvent.click(screen.getByText('Ask'))
  await waitFor(() => expect(calls.filter((c) => c.url.endsWith('/chat'))).toHaveLength(2))
  expect(JSON.parse(calls.filter((c) => c.url.endsWith('/chat'))[1].body!).history).toEqual([])

  fireEvent.click(screen.getByText('Company A'))
  expect(screen.getByText('Falcon is PELICAN')).toBeTruthy()
})

test('switching provider waits for a key, then sends it in a header', async () => {
  render(<App />)
  fireEvent.change(await screen.findByLabelText('Provider'), { target: { value: 'openai' } })
  const before = calls.filter((c) => c.url === '/api/models').length
  fireEvent.change(screen.getByLabelText('OpenAI API key'), { target: { value: 'sk-test' } })
  expect(calls.filter((c) => c.url === '/api/models')).toHaveLength(before)
  fireEvent.click(screen.getByText('Test key'))
  await screen.findByText('Connected')
  const last = calls.filter((c) => c.url === '/api/models').at(-1)!
  expect(last.headers['X-Provider-Key']).toBe('sk-test')
  expect(last.body).not.toContain('sk-test')
})

test('the loader shows while an answer is on its way, then goes', async () => {
  const fake = globalThis.fetch
  let reply!: (response: Response) => void
  vi.stubGlobal('fetch', (url: string, init?: RequestInit) =>
    url.endsWith('/chat') ? new Promise<Response>((resolve) => (reply = resolve)) : fake(url, init),
  )
  render(<App />)
  await waitFor(() => expect((screen.getByLabelText('Model') as HTMLSelectElement).value).toBe('g-flash'))
  fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'Falcon code?' } })
  fireEvent.click(screen.getByText('Ask'))
  expect(screen.getByRole('status', { name: 'Searching the bottle' })).toBeTruthy()

  reply(stream([['sources', []], ['delta', 'Done'], ['done', null]]))
  await screen.findByText('Done')
  expect(screen.queryByRole('status', { name: 'Searching the bottle' })).toBeNull()
})

test('the mascot greets an empty chat and leaves once a question is asked', async () => {
  render(<App />)
  await waitFor(() => expect((screen.getByLabelText('Model') as HTMLSelectElement).value).toBe('g-flash'))
  expect(screen.queryByText('retrieval desk')).toBeNull()
  expect(screen.getByTestId('mascot')).toBeTruthy()
  expect(screen.queryByRole('status')).toBeNull() // the header fire is a logo, not a loading state

  fireEvent.change(screen.getByLabelText('Question'), { target: { value: 'Falcon code?' } })
  fireEvent.click(screen.getByText('Ask'))
  await screen.findByText('Falcon is PELICAN')
  expect(screen.queryByTestId('mascot')).toBeNull()
})
