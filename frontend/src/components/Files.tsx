import { useState, type DragEvent } from 'react'

import type { Doc, Upload } from '../types'

const ACCEPT = '.md,.txt,.pdf,.docx'

interface Props {
  documents: Doc[]
  uploads: Upload[]
  onUpload: (files: File[]) => void
  onDelete: (id: string) => void
  onDismiss: (id: number) => void
}

export default function Files({ documents, uploads, onUpload, onDelete, onDismiss }: Props) {
  const [over, setOver] = useState(false)

  function drop(event: DragEvent) {
    event.preventDefault()
    setOver(false)
    onUpload([...event.dataTransfer.files])
  }

  return (
    <aside className="flex min-h-0 flex-col border-l border-line bg-panel/80">
      <h2 className="label px-4 pt-4 pb-2">Files</h2>
      <label
        onDragOver={(e) => {
          e.preventDefault()
          setOver(true)
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
        className={`mx-3 cursor-pointer rounded-xl border-2 border-dashed px-3 py-6 text-center text-sm transition focus-within:border-(--accent) ${
          over ? 'border-(--accent) bg-(--accent)/10' : 'border-line hover:border-slate-500'
        }`}
      >
        Drop files here or click to choose
        <span className="mt-1 block font-mono text-[11px] text-muted">md · txt · pdf · docx</span>
        <input
          type="file"
          multiple
          accept={ACCEPT}
          className="sr-only"
          onChange={(e) => {
            onUpload([...(e.target.files ?? [])])
            e.target.value = ''
          }}
        />
      </label>
      <ul className="min-h-0 flex-1 space-y-2 overflow-y-auto p-3 text-sm">
        {uploads.map((upload) => (
          <li key={upload.id} className="rounded-lg border border-line bg-raised px-3 py-2">
            <p className="truncate">{upload.name}</p>
            {upload.state === 'indexing' ? (
              <p className="animate-pulse text-[11px] text-(--accent)">Indexing… large files can take minutes</p>
            ) : (
              <p role="alert" className="text-[11px] text-rose-300">
                {upload.error}{' '}
                <button type="button" className="cursor-pointer underline" onClick={() => onDismiss(upload.id)}>
                  Dismiss
                </button>
              </p>
            )}
          </li>
        ))}
        {documents.map((doc) => (
          <li key={doc.id} className="rounded-lg border border-line bg-raised px-3 py-2">
            <div className="flex items-start gap-2">
              <p className="min-w-0 flex-1 truncate" title={doc.filename}>
                {doc.filename}
              </p>
              <button
                type="button"
                aria-label={`Remove ${doc.filename}`}
                className="cursor-pointer text-muted hover:text-rose-300"
                onClick={() => onDelete(doc.id)}
              >
                ✕
              </button>
            </div>
            <p className={`text-[11px] ${doc.status === 'error' ? 'text-rose-300' : 'font-mono text-muted'}`}>
              {doc.status === 'error' ? `${doc.error} Upload it again to retry.` : `${doc.chunk_count} ${doc.chunk_count === 1 ? 'chunk' : 'chunks'}`}
            </p>
          </li>
        ))}
        {!documents.length && !uploads.length && <li className="text-center text-xs text-muted">No files yet.</li>}
      </ul>
    </aside>
  )
}
