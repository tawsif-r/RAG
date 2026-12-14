/** API keys live in this browser tab only: sessionStorage is cleared when the tab closes. */

export type Keys = Record<string, string>

const STORAGE_KEY = 'rag.keys'

export function loadKeys(): Keys {
  try {
    return JSON.parse(sessionStorage.getItem(STORAGE_KEY) ?? '{}')
  } catch {
    return {}
  }
}

export function saveKeys(keys: Keys): void {
  sessionStorage.setItem(STORAGE_KEY, JSON.stringify(keys))
}

/** Only the key each request needs: Gemini for embeddings, plus the chosen chat provider's. */
export function keyHeaders(keys: Keys, provider?: string): Record<string, string> {
  const headers: Record<string, string> = {}
  if (keys.gemini) headers['X-Gemini-Key'] = keys.gemini
  if (provider && keys[provider]) headers['X-Provider-Key'] = keys[provider]
  return headers
}
