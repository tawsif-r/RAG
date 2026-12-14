import { useState, type FormEvent } from 'react'

import type { Box } from '../types'
import BottleIcon from './BottleIcon'

const count = (n: number, word: string) => `${n} ${word}${n === 1 ? '' : 's'}`

interface Props {
  boxes: Box[]
  selectedId: string | null
  onSelect: (id: string) => void
  onCreate: (name: string) => Promise<boolean>
  onRename: (id: string, name: string) => Promise<boolean>
  onDelete: (id: string) => void
}

export default function Sidebar({ boxes, selectedId, onSelect, onCreate, onRename, onDelete }: Props) {
  const [name, setName] = useState('')
  const [editing, setEditing] = useState<{ id: string; name: string } | null>(null)
  const [deleting, setDeleting] = useState<string | null>(null)

  async function create(event: FormEvent) {
    event.preventDefault()
    if (name.trim() && (await onCreate(name.trim()))) setName('')
  }

  async function rename(event: FormEvent) {
    event.preventDefault()
    if (editing?.name.trim() && (await onRename(editing.id, editing.name.trim()))) setEditing(null)
  }

  return (
    <aside className="flex min-h-0 flex-col border-r border-line bg-panel/80">
      <h2 className="label px-4 pt-4 pb-2">Bottles</h2>
      <ul className="min-h-0 flex-1 space-y-2 overflow-y-auto px-3">
        {boxes.map((box) => (
          <li
            key={box.id}
            style={{ '--accent': box.color } as React.CSSProperties}
            className={`rounded-xl border border-l-4 border-l-(--accent) transition ${
              box.id === selectedId
                ? 'border-(--accent)/60 bg-(--accent)/10'
                : 'border-line bg-raised hover:border-slate-500'
            }`}
          >
            {editing?.id === box.id ? (
              <form onSubmit={rename} className="p-2">
                <input
                  autoFocus
                  aria-label="Bottle name"
                  className="field w-full"
                  maxLength={60}
                  value={editing.name}
                  onChange={(e) => setEditing({ id: box.id, name: e.target.value })}
                  onKeyDown={(e) => e.key === 'Escape' && setEditing(null)}
                />
              </form>
            ) : (
              <button
                type="button"
                onClick={() => onSelect(box.id)}
                aria-current={box.id === selectedId}
                className="flex w-full cursor-pointer items-center gap-2 px-3 pt-2.5 pb-1 text-left"
              >
                <BottleIcon className="size-11" />
                <span className="min-w-0">
                <span className="font-display block truncate text-base">{box.name}</span>
                <span className="font-mono text-[11px] text-muted">
                  {count(box.document_count, 'file')} · {count(box.chunk_count, 'chunk')}
                </span>
                </span>
              </button>
            )}
            <div className="flex justify-end gap-3 px-3 pb-2 text-[11px] text-muted">
              {deleting === box.id ? (
                <>
                  <span className="mr-auto text-rose-300">Delete bottle and files?</span>
                  <button type="button" className="cursor-pointer text-rose-300" onClick={() => onDelete(box.id)}>
                    Yes
                  </button>
                  <button type="button" className="cursor-pointer" onClick={() => setDeleting(null)}>
                    No
                  </button>
                </>
              ) : (
                <>
                  <button
                    type="button"
                    className="cursor-pointer hover:text-slate-200"
                    onClick={() => setEditing({ id: box.id, name: box.name })}
                  >
                    Rename
                  </button>
                  <button type="button" className="cursor-pointer hover:text-rose-300" onClick={() => setDeleting(box.id)}>
                    Delete
                  </button>
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
      <form onSubmit={create} className="flex gap-2 border-t border-line p-3">
        <input
          className="field min-w-0 flex-1"
          placeholder="New bottle, e.g. Company A"
          aria-label="New bottle name"
          maxLength={60}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <button className="btn" disabled={!name.trim()}>
          Add
        </button>
      </form>
    </aside>
  )
}
