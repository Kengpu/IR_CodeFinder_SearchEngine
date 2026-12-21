import { useEffect, useRef, useState } from 'react'
import { Link, useLocation } from 'react-router-dom'
import { getAnswer } from '../services/api'
import type { AnswerResponse } from '../types/api'
import { RichText } from './RichText'

interface Props { query: string; language?: string; technology?: string }

/** Asks only when clicked, because each answer uses up the AI's quota. */
export function AiAnswer({ query, language, technology }: Props) {
  const { search: from } = useLocation()
  const [response, setResponse] = useState<AnswerResponse | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const running = useRef<AbortController | null>(null)
  useEffect(() => () => running.current?.abort(), [])

  async function ask() {
    const controller = new AbortController()
    running.current = controller
    setLoading(true); setError('')
    try {
      const result = await getAnswer({ q: query, language, technology }, controller.signal)
      if (!controller.signal.aborted) setResponse(result)
    } catch (reason) {
      if (!controller.signal.aborted) setError((reason as Error).message)
    } finally {
      if (!controller.signal.aborted) setLoading(false)
    }
  }

  const page = (number: number) => {
    const source = response?.sources.find((item) => item.number === number)
    return source && `/documents/${encodeURIComponent(source.doc_id)}`
  }
  // Without citations the answer cannot be checked, so list everything it was given.
  const cited = response?.sources.filter((source) => source.cited) ?? []
  const shown = cited.length > 0 ? cited : response?.sources ?? []

  if (!response) return (
    <div className="ai-ask">
      <button type="button" onClick={ask} disabled={loading}>{loading ? 'Reading the top pages…' : 'Get an AI answer'}</button>
      {error ? <p role="alert">{error}</p> : <p>A short answer written from the best 5 pages, with links to them.</p>}
    </div>
  )
  return (
    <section className="ai-answer" aria-live="polite">
      <h2>AI answer</h2>
      {response.answer === null
        ? <p>These pages don’t explain this problem, so there is no AI answer. Try adding the language or the full error message.</p>
        : <>
          <RichText text={response.answer} citation={page} />
          <h3>{cited.length > 0 ? 'Pages used' : 'The AI did not say which of these pages it used'}</h3>
          <ol>{shown.map((source) => (
            <li key={source.number} value={source.number}><Link to={page(source.number)!} state={{ from }}>{source.title.replaceAll('`', '')}</Link></li>
          ))}</ol>
          <p className="attribution">Written by AI ({response.model}). It can be wrong, so check the pages.</p>
        </>}
    </section>
  )
}
