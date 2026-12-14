import type { Keys } from '../keys'
import type { Config } from '../types'
import FireLoader from './FireLoader'

export interface ModelState {
  status: 'idle' | 'loading' | 'ok' | 'error'
  models: string[]
  error?: string
}

interface Props {
  config: Config
  provider: string
  model: string
  keys: Keys
  state: ModelState
  onProvider: (id: string) => void
  onModel: (id: string) => void
  onKey: (provider: string, key: string) => void
  onTest: () => void
}

export default function ModelBar({
  config, provider, model, keys, state, onProvider, onModel, onKey, onTest,
}: Props) {
  const info = config.providers.find((p) => p.id === provider)
  const envKey = config.has_env_gemini_key

  const keyField = (id: string, label: string, hasEnv: boolean) => (
    <input
      key={id}
      type="password"
      autoComplete="off"
      aria-label={`${label} API key`}
      className="field w-56"
      placeholder={hasEnv ? `${label}: using key from .env` : `${label} API key`}
      value={keys[id] ?? ''}
      onChange={(e) => onKey(id, e.target.value.trim())}
    />
  )

  return (
    <header className="col-span-full flex flex-wrap items-center gap-2 border-b border-line bg-panel px-4 py-3">
      <h1 className="font-display mr-auto flex items-center gap-2.5 text-xl tracking-wide">
        <FireLoader size={44} decorative />
        TIKTIKI
      </h1>
      <select className="field" aria-label="Provider" value={provider} onChange={(e) => onProvider(e.target.value)}>
        {config.providers.map((p) => (
          <option key={p.id} value={p.id}>
            {p.label}
          </option>
        ))}
      </select>
      {state.status === 'loading' && <FireLoader size={44} label="Loading models" />}
      <select
        className="field max-w-64"
        aria-label="Model"
        value={model}
        disabled={!state.models.length}
        onChange={(e) => onModel(e.target.value)}
      >
        {!state.models.length && <option value="">{state.status === 'loading' ? 'Loading…' : 'No models yet'}</option>}
        {state.models.map((m) => (
          <option key={m}>{m}</option>
        ))}
      </select>
      {info?.needs_key && keyField(provider, info.label, provider === 'gemini' && envKey)}
      <button type="button" className="btn" onClick={onTest} disabled={state.status === 'loading'}>
        {info?.needs_key ? 'Test key' : 'Refresh'}
      </button>
      {/* Embeddings always use Gemini, so ask for that key too when .env has none. */}
      {provider !== 'gemini' && !envKey && keyField('gemini', 'Gemini (embeddings)', false)}
      {state.status === 'ok' && <span className="text-xs text-emerald-400">Connected</span>}
      {state.error && (
        <p role="alert" className="w-full text-right text-xs text-rose-300">
          {state.error}
        </p>
      )}
    </header>
  )
}
