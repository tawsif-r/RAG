import { useEffect } from 'react'

import type { Source } from '../types'

export default function SourceDrawer({ source, onClose }: { source: Source; onClose: () => void }) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && onClose()
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [onClose])

  return (
    <div className="fixed inset-0 z-10 flex justify-end bg-black/50" onClick={onClose}>
      <section
        role="dialog"
        aria-label="Source passage"
        className="flex h-full w-full max-w-md flex-col border-l border-(--accent)/40 bg-panel shadow-2xl"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="flex items-start gap-3 border-b border-line p-4">
          <div className="min-w-0 flex-1">
            <p className="label">Source {source.n}</p>
            <p className="font-display truncate text-lg">{source.filename}</p>
            <p className="font-mono text-[11px] text-muted">
              {source.page ? `page ${source.page} · ` : ''}similarity {source.score.toFixed(2)}
            </p>
          </div>
          <button type="button" className="btn" onClick={onClose}>
            Close
          </button>
        </header>
        <p className="min-h-0 flex-1 overflow-y-auto p-4 leading-relaxed whitespace-pre-wrap">{source.text}</p>
      </section>
    </div>
  )
}
