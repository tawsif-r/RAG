import Markdown from 'react-markdown'
import remarkGfm from 'remark-gfm'

import type { Source } from '../types'

/** Turn "[1]" or "[1, 2]" into links, but only for numbers that match a source. */
export function linkCitations(text: string, count: number): string {
  return text.replace(/\[(\d+(?:\s*,\s*\d+)*)\](?!\()/g, (match, list: string) => {
    const numbers = list.split(',').map(Number)
    if (numbers.some((n) => n < 1 || n > count)) return match
    return numbers.map((n) => `[${n}](#cite-${n})`).join(' ')
  })
}

interface Props {
  text: string
  sources: Source[]
  onCite: (source: Source) => void
}

export default function Answer({ text, sources, onCite }: Props) {
  return (
    <div className="answer leading-relaxed">
      {/* react-markdown does not render raw HTML, and images are dropped so that text in a
          document cannot make the browser call another server. */}
      <Markdown
        remarkPlugins={[remarkGfm]}
        disallowedElements={['img']}
        components={{
          a: ({ href, children }) => {
            const n = href?.startsWith('#cite-') ? Number(href.slice(6)) : 0
            const source = sources[n - 1]
            if (!source) {
              return (
                <a href={href} target="_blank" rel="noreferrer noopener" className="underline">
                  {children}
                </a>
              )
            }
            return (
              <button
                type="button"
                onClick={() => onCite(source)}
                title={source.filename}
                aria-label={`Source ${n}`}
                className="mx-0.5 cursor-pointer rounded border border-(--accent)/50 bg-(--accent)/10 px-1.5 align-baseline text-xs font-semibold text-(--accent) hover:bg-(--accent)/25"
              >
                {children}
              </button>
            )
          },
        }}
      >
        {linkCitations(text, sources.length)}
      </Markdown>
    </div>
  )
}
