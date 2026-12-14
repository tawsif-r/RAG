import { useEffect, useRef, useState, type FormEvent } from 'react'

import type { Box, Message, Source } from '../types'
import Answer from './Answer'
import BottleIcon from './BottleIcon'
import Mascot from './Mascot'
import FireLoader from './FireLoader'

interface Props {
  box: Box
  messages: Message[]
  busy: boolean
  canSend: boolean
  onSend: (question: string) => void
  onStop: () => void
  onClear: () => void
  onCite: (source: Source) => void
}

export default function Chat({ box, messages, busy, canSend, onSend, onStop, onClear, onCite }: Props) {
  const [draft, setDraft] = useState('')
  const end = useRef<HTMLDivElement>(null)

  useEffect(() => {
    // Braces matter: an effect must not return scrollIntoView's Promise as its cleanup.
    end.current?.scrollIntoView?.({ block: 'end' })
  }, [messages])

  function submit(event: FormEvent) {
    event.preventDefault()
    if (!draft.trim() || busy || !canSend) return
    onSend(draft.trim())
    setDraft('')
  }

  return (
    <main className="flex min-h-0 min-w-0 flex-col">
      <div className="flex items-center gap-3 border-b border-line px-5 py-2.5">
        <BottleIcon className="size-9" />
        <h2 className="font-display truncate text-lg">{box.name}</h2>
        <span className="text-xs text-muted">answers come only from this bottle</span>
        {messages.length > 0 && !busy && (
          <button type="button" className="ml-auto cursor-pointer text-xs text-muted hover:text-slate-200" onClick={onClear}>
            Clear chat
          </button>
        )}
      </div>

      <div className="min-h-0 flex-1 space-y-5 overflow-y-auto px-5 py-5">
        {!messages.length && (
          <div className="flex h-full flex-col items-center justify-center gap-4 text-center text-muted">
            <Mascot />
            <p>{box.chunk_count ? 'Ask a question about the files in this bottle.' : 'This bottle is empty. Add files on the right.'}</p>
          </div>
        )}
        {messages.map((message, i) =>
          message.role === 'user' ? (
            <div key={i} className="ml-auto w-fit max-w-[80%] rounded-2xl rounded-br-sm border border-(--accent)/30 bg-(--accent)/10 px-4 py-2 whitespace-pre-wrap">
              {message.content}
            </div>
          ) : (
            <article key={i} className="max-w-[92%] rounded-2xl rounded-bl-sm border border-line bg-panel px-4 py-3">
              {message.content ? (
                <Answer text={message.content} sources={message.sources ?? []} onCite={onCite} />
              ) : (
                !message.error &&
                (busy && i === messages.length - 1 ? (
                  <p className="flex items-center gap-3 text-muted">
                    <FireLoader size={104} label="Searching the bottle" />
                    Searching the bottle…
                  </p>
                ) : (
                  <p className="text-muted">Stopped.</p>
                ))
              )}
              {message.error && <p role="alert" className="mt-2 text-sm text-rose-300">{message.error}</p>}
              <footer className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-line pt-2 text-[11px] text-muted">
                <span className="mr-auto font-mono">{message.model}</span>
                {message.sources?.map((source) => (
                  <button key={source.n} type="button" className="btn !px-2 !py-0.5 !text-[11px]" onClick={() => onCite(source)}>
                    {source.n} · {source.filename}
                    {source.page ? ` p.${source.page}` : ''}
                  </button>
                ))}
              </footer>
            </article>
          ),
        )}
        <div ref={end} />
      </div>

      <form onSubmit={submit} className="flex gap-2 border-t border-line p-4">
        <input
          className="field flex-1 !py-2.5"
          aria-label="Question"
          maxLength={4000}
          placeholder={canSend ? `Ask ${box.name}…` : 'Choose a model first (top right)'}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
        />
        {busy ? (
          <button type="button" className="btn" onClick={onStop}>
            Stop
          </button>
        ) : (
          <button className="btn !border-(--accent)/60 !bg-(--accent)/15" disabled={!draft.trim() || !canSend}>
            Ask
          </button>
        )}
      </form>
    </main>
  )
}
