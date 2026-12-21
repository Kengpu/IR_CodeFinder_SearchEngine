import { useEffect, useState } from 'react'
import { Link, useLocation, useParams } from 'react-router-dom'
import { Language } from '../components/Language'
import { RichText } from '../components/RichText'
import { getDocument } from '../services/api'
import type { DocumentDetail } from '../types/api'

function Author({ name, url }: { name: string; url: string | null }) {
  return url ? <a href={url} target="_blank" rel="noreferrer">{name}</a> : <>{name}</>
}

export function DocumentPage() {
  const { id = '' } = useParams()
  const from = (useLocation().state as { from?: string } | null)?.from
  const [document, setDocument] = useState<DocumentDetail | null>(null)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState('')
  const [copied, setCopied] = useState(false)

  useEffect(() => {
    const controller = new AbortController()
    setLoading(true); setError(''); setCopied(false)
    window.scrollTo?.(0, 0)
    getDocument(id, controller.signal)
      .then((result) => { if (!controller.signal.aborted) setDocument(result) })
      .catch((reason: unknown) => { if (!controller.signal.aborted) setError((reason as Error).message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [id])

  async function copyCode() {
    if (!document?.code_example) return
    await navigator.clipboard.writeText(document.code_example)
    setCopied(true)
    window.setTimeout(() => setCopied(false), 1800)
  }

  const back = <Link className="back" to={from ? `/search${from}` : '/'}>{from ? 'Back to results' : 'New search'}</Link>
  if (loading) return <main className="wrap page"><p role="status">Loading…</p></main>
  if (error || !document) return <main className="wrap page">{back}<div className="notice error"><strong>Question unavailable</strong><p>{error || 'This question could not be found.'}</p></div></main>

  const labels = document.technologies.filter((name) => name !== document.language)
  // Crawled documentation pages explain an error; they are not a question and answer.
  const official = !document.source_site.startsWith('stackoverflow')
  const showError = document.error_message && !document.title.toLowerCase().includes(document.error_message.toLowerCase())
  return (
    <main className="wrap page">
      {back}
      <div className="document">
        <article>
          <h1>{document.title.replaceAll('`', '')}</h1>
          <p className="byline">
            {document.language && <Language name={document.language} />}
            {labels.length > 0 && <span>{labels.join(', ')}</span>}
            <a href={document.source_url} target="_blank" rel="noreferrer">Original on {document.source_site}</a>
          </p>
          {showError && <code className="console">{document.error_message}</code>}
          <section>
            <h2>{official ? 'What it means' : 'Question'}</h2>
            <RichText text={document.description} code={document.code_example} />
          </section>
          <section className="answer">
            <div className="heading-row">
              <h2>{official ? 'How to fix it' : 'Answer'}</h2>
              {document.code_example && <button type="button" className="text-button" onClick={copyCode}>{copied ? 'Copied' : 'Copy code'}</button>}
            </div>
            <RichText text={document.solution} code={document.code_example} />
          </section>
          <p className="attribution">
            {document.source_author && <>Question by <Author name={document.source_author} url={document.source_author_url} /> ({document.license}). </>}
            {document.answer_author && <>Answer by <Author name={document.answer_author} url={document.answer_author_url} /> ({document.answer_license ?? document.license}). </>}
            {official
              ? <>From <a href={document.source_url} target="_blank" rel="noreferrer">{document.source_site}</a>, licensed under {document.license}. Text shortened and reformatted.</>
              : 'Reuse must keep this attribution and the same licence.'}
          </p>
        </article>
        {document.related_errors.length > 0 && (
          <aside>
            <h2>Related questions</h2>
            <ul>{document.related_errors.slice(0, 5).map((related) => (
              <li key={related.doc_id}><Link to={`/documents/${encodeURIComponent(related.doc_id)}`} state={{ from }}>{related.title.replaceAll('`', '')}</Link></li>
            ))}</ul>
          </aside>
        )}
      </div>
    </main>
  )
}
