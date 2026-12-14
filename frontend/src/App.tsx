import { useCallback, useEffect, useRef, useState } from 'react'

import { api, chat } from './api'
import Chat from './components/Chat'
import Files from './components/Files'
import FireLoader from './components/FireLoader'
import Mascot from './components/Mascot'
import ModelBar, { type ModelState } from './components/ModelBar'
import Sidebar from './components/Sidebar'
import SourceDrawer from './components/SourceDrawer'
import { loadKeys, saveKeys, type Keys } from './keys'
import type { Box, Config, Doc, Message, Source, Upload } from './types'

const reason = (error: unknown) => (error instanceof Error ? error.message : String(error))
const IDLE: ModelState = { status: 'idle', models: [] }

export default function App() {
  const [config, setConfig] = useState<Config | null>(null)
  const [boxes, setBoxes] = useState<Box[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [notice, setNotice] = useState('')

  // Everything below is stored per box, so one box's content never shows under another.
  const [chats, setChats] = useState<Record<string, Message[]>>({})
  const [documents, setDocuments] = useState<Record<string, Doc[]>>({})
  const [uploads, setUploads] = useState<Upload[]>([])
  const [busy, setBusy] = useState<Record<string, boolean>>({})
  const aborts = useRef(new Map<string, AbortController>())
  const uploadId = useRef(0)

  const [keys, setKeys] = useState<Keys>(loadKeys)
  const [provider, setProvider] = useState('gemini')
  const [model, setModel] = useState('')
  const [modelState, setModelState] = useState<ModelState>(IDLE)
  const modelRequest = useRef(0)
  const [source, setSource] = useState<Source | null>(null)
  const closeSource = useCallback(() => setSource(null), [])

  const selected = boxes.find((b) => b.id === selectedId) ?? null

  const run = useCallback(async (work: () => Promise<unknown>) => {
    try {
      await work()
      setNotice('')
      return true
    } catch (error) {
      setNotice(reason(error))
      return false
    }
  }, [])

  const refreshBoxes = useCallback(async () => {
    const list = await api.boxes()
    setBoxes(list)
    setSelectedId((current) => (list.some((b) => b.id === current) ? current : (list[0]?.id ?? null)))
  }, [])

  const refreshDocuments = useCallback(async (boxId: string) => {
    const list = await api.documents(boxId)
    setDocuments((all) => ({ ...all, [boxId]: list }))
  }, [])

  useEffect(() => {
    void run(async () => {
      setConfig(await api.config())
      await refreshBoxes()
    })
  }, [run, refreshBoxes])

  useEffect(() => {
    if (selectedId) void run(() => refreshDocuments(selectedId))
  }, [selectedId, run, refreshDocuments])

  async function loadModels(id: string, currentKeys: Keys) {
    const info = config?.providers.find((p) => p.id === id)
    const turn = ++modelRequest.current // ignore replies for a provider that is no longer selected
    setModel('')
    setModelState({ status: 'loading', models: [] })
    try {
      const { models } = await api.models(id, currentKeys)
      if (turn !== modelRequest.current) return
      setModelState({ status: 'ok', models })
      const preferred = info?.preferred_model
      setModel(preferred && models.includes(preferred) ? preferred : (models[0] ?? ''))
    } catch (error) {
      if (turn !== modelRequest.current) return
      setModelState({ status: 'error', models: [], error: reason(error) })
    }
  }

  function hasKey(id: string, currentKeys: Keys) {
    const info = config?.providers.find((p) => p.id === id)
    return !info?.needs_key || Boolean(currentKeys[id]) || (id === 'gemini' && config!.has_env_gemini_key)
  }

  useEffect(() => {
    if (!config) return
    if (hasKey(provider, keys)) void loadModels(provider, keys)
    else {
      modelRequest.current++
      setModel('')
      setModelState(IDLE)
    }
    // Not on every keystroke in a key field: "Test key" does that.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [config, provider])

  function changeKey(id: string, key: string) {
    const next = { ...keys, [id]: key }
    setKeys(next)
    saveKeys(next)
    if (id === provider) {
      modelRequest.current++
      setModel('')
      setModelState(IDLE)
    }
  }

  async function send(boxId: string, question: string) {
    const past = chats[boxId] ?? []
    const history = past
      .filter((m) => m.content && !m.error)
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.content.slice(0, 20000) }))
    const reply: Message = { role: 'assistant', content: '', model }
    setChats((all) => ({ ...all, [boxId]: [...past, { role: 'user', content: question }, reply] }))

    const updateReply = (change: (m: Message) => Partial<Message>) =>
      setChats((all) => {
        const list = all[boxId]
        if (!list?.length) return all
        const last = list[list.length - 1]
        return { ...all, [boxId]: [...list.slice(0, -1), { ...last, ...change(last) }] }
      })

    const controller = new AbortController()
    aborts.current.set(boxId, controller)
    setBusy((all) => ({ ...all, [boxId]: true }))
    try {
      await chat(
        boxId,
        { provider, model, question, history },
        keys,
        (event) => {
          if (event.event === 'sources') updateReply(() => ({ sources: event.data }))
          if (event.event === 'delta') updateReply((m) => ({ content: m.content + event.data }))
          if (event.event === 'error') updateReply(() => ({ error: event.data }))
        },
        controller.signal,
      )
    } catch (error) {
      if (!controller.signal.aborted) updateReply(() => ({ error: reason(error) }))
    } finally {
      setBusy((all) => ({ ...all, [boxId]: false }))
    }
  }

  async function upload(boxId: string, files: File[]) {
    const queued = files.map((file) => ({
      file,
      item: { id: ++uploadId.current, boxId, name: file.name, state: 'indexing' } as Upload,
    }))
    setUploads((all) => [...all, ...queued.map((q) => q.item)])
    // One at a time, to stay within the embedding rate limit.
    for (const { file, item } of queued) {
      try {
        await api.upload(boxId, file, keys)
        setUploads((all) => all.filter((u) => u.id !== item.id))
      } catch (error) {
        setUploads((all) =>
          all.map((u) => (u.id === item.id ? { ...u, state: 'failed', error: reason(error) } : u)),
        )
      }
      await run(async () => {
        await refreshBoxes()
        await refreshDocuments(boxId)
      })
    }
  }

  function deleteBox(boxId: string) {
    aborts.current.get(boxId)?.abort()
    void run(async () => {
      await api.deleteBox(boxId)
      setChats(({ [boxId]: _, ...rest }) => rest)
      setDocuments(({ [boxId]: _, ...rest }) => rest)
      setUploads((all) => all.filter((u) => u.boxId !== boxId))
      await refreshBoxes()
    })
  }

  if (!config) {
    return (
      <div className="grid h-screen place-content-center justify-items-center gap-3 text-muted">
        {!notice && <FireLoader size={200} label="Opening TIKTIKI" />}
        <p>{notice || 'Opening TIKTIKI…'}</p>
      </div>
    )
  }

  return (
    <div
      style={{ '--accent': selected?.color ?? '#f59e0b' } as React.CSSProperties}
      className="grid h-screen min-w-[900px] grid-cols-[16rem_1fr_17rem] grid-rows-[auto_1fr]"
    >
      <ModelBar
        config={config}
        provider={provider}
        model={model}
        keys={keys}
        state={modelState}
        onProvider={setProvider}
        onModel={setModel}
        onKey={changeKey}
        onTest={() => void loadModels(provider, keys)}
      />
      <Sidebar
        boxes={boxes}
        selectedId={selectedId}
        onSelect={setSelectedId}
        onCreate={(name) =>
          run(async () => {
            const box = await api.createBox(name)
            await refreshBoxes()
            setSelectedId(box.id)
          })
        }
        onRename={(id, name) =>
          run(async () => {
            await api.renameBox(id, name)
            await refreshBoxes()
          })
        }
        onDelete={deleteBox}
      />
      {selected ? (
        <>
          <Chat
            key={selected.id}
            box={selected}
            messages={chats[selected.id] ?? []}
            busy={Boolean(busy[selected.id])}
            canSend={Boolean(model)}
            onSend={(question) => void send(selected.id, question)}
            onStop={() => aborts.current.get(selected.id)?.abort()}
            onClear={() => setChats((all) => ({ ...all, [selected.id]: [] }))}
            onCite={setSource}
          />
          <Files
            documents={documents[selected.id] ?? []}
            loading={!documents[selected.id] && !notice}
            uploads={uploads.filter((u) => u.boxId === selected.id)}
            onUpload={(files) => void upload(selected.id, files)}
            onDismiss={(id) => setUploads((all) => all.filter((u) => u.id !== id))}
            onDelete={(docId) =>
              void run(async () => {
                await api.deleteDocument(selected.id, docId)
                await refreshDocuments(selected.id)
                await refreshBoxes()
              })
            }
          />
        </>
      ) : (
        <main className="col-span-2 flex min-h-0 flex-col items-center justify-center gap-4 text-muted">
          <Mascot />
          <p>Create a bottle to get started.</p>
        </main>
      )}
      {notice && (
        <p role="alert" className="fixed bottom-4 left-1/2 -translate-x-1/2 rounded-lg border border-rose-400/40 bg-panel px-4 py-2 text-sm text-rose-300 shadow-xl">
          {notice}
        </p>
      )}
      {source && <SourceDrawer source={source} onClose={closeSource} />}
    </div>
  )
}
