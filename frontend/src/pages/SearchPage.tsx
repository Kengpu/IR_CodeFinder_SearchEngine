import { useEffect, useState } from 'react'
import { Link, useLocation, useSearchParams } from 'react-router-dom'
import { AiAnswer } from '../components/AiAnswer'
import { Highlight } from '../components/Highlight'
import { Language, languageColour } from '../components/Language'
import { getLanguages, getTechnologies, search } from '../services/api'
import type { Facet, SearchDocument, SearchMode, SearchResponse } from '../types/api'

const RESULT_LIMIT = 20

const modes: Array<{ value: SearchMode; label: string; description: string }> = [
  { value: 'hybrid_rrf', label: 'Hybrid (RRF)', description: 'Combines BM25 and semantic results by rank.' },
  { value: 'hybrid_weighted', label: 'Hybrid (weighted)', description: 'Combines BM25 and semantic scores.' },
  { value: 'hybrid_prf', label: 'Hybrid + PRF', description: 'Expands the query using terms from the top results.' },
  { value: 'bm25', label: 'BM25', description: 'Matches words, adjusted for document length.' },
  { value: 'tfidf', label: 'TF-IDF', description: 'Matches words, weighted by how rare they are, and compares with cosine similarity.' },
  { value: 'semantic', label: 'Semantic', description: 'Matches meaning using embeddings.' },
  { value: 'boolean', label: 'Boolean', description: 'Use AND, OR and NOT in capitals, e.g. python AND NOT django.' },
]

const flatten = (text: string) => text.replace(/`/g, '').replace(/\s+/g, ' ').trim()

/** Avoid printing the same line as title, error and snippet. */
function resultLines(document: SearchDocument) {
  const title = flatten(document.title).toLowerCase()
  const error = flatten(document.error_message ?? '')
  const showError = error !== '' && !title.includes(error.toLowerCase())
  const snippet = flatten(document.snippet ?? '').toLowerCase()
  const repeated = snippet === '' || title.includes(snippet) || error.toLowerCase().includes(snippet)
  const description = flatten(document.description.replace(/```[\s\S]*?(```|$)/g, ' '))
  const excerpt = description.length > 220 ? `${description.slice(0, 220).replace(/\s\S*$/, '')}…` : description
  return { error: showError ? error : '', repeated, excerpt }
}

function Result({ document, query }: { document: SearchDocument; query: string }) {
  const { search: from } = useLocation()
  const { error, repeated, excerpt } = resultLines(document)
  const scores = Object.entries(document.ranking_explanation)
    .filter(([key, value]) => key.endsWith('_score') && typeof value === 'number')
  const labels = document.technologies.slice(0, 4).filter((name) => name !== document.language)
  return (
    <li className="result">
      <h2><Link to={`/documents/${encodeURIComponent(document.doc_id)}`} state={{ from }}><Highlight text={flatten(document.title)} query={query} /></Link></h2>
      {error && <code className="error-text">{error}</code>}
      {repeated || !document.highlighted_snippet
        ? <p><Highlight text={excerpt} query={query} /></p>
        // The API escapes this text and only adds <mark> tags.
        : <p dangerouslySetInnerHTML={{ __html: document.highlighted_snippet }} />}
      <div className="result-meta">
        {document.language && <Language name={document.language} />}
        {labels.length > 0 && <span>{labels.join(', ')}</span>}
        <span>score {document.score.toFixed(3)}</span>
        <a href={document.source_url} target="_blank" rel="noreferrer">{document.source_site}</a>
        <details>
          <summary>Why this result?</summary>
          <p>{document.ranking_explanation.reason || 'Ranked by the selected search method.'}</p>
          {scores.length > 0 && <dl>{scores.map(([key, value]) => (
            <div key={key}><dt>{key.replaceAll('_', ' ')}</dt><dd>{Number(value).toFixed(4)}</dd></div>
          ))}</dl>}
        </details>
      </div>
    </li>
  )
}

function count(names: string[]): Array<[string, number]> {
  const counts = new Map<string, number>()
  names.forEach((name) => counts.set(name, (counts.get(name) ?? 0) + 1))
  return [...counts].sort((a, b) => b[1] - a[1])
}

/** What the current results are about; each row narrows the search. */
function Breakdown({ results, onPick }: { results: SearchDocument[]; onPick: (next: Record<string, string>) => void }) {
  const languages = count(results.flatMap((item) => item.language ? [item.language] : []))
  const tools = count(results.flatMap((item) => item.technologies)).slice(0, 8)
  return (
    <aside className="breakdown">
      {languages.length > 0 && <section>
        <h2>In these results</h2>
        <div className="share" aria-hidden="true">{languages.map(([name, total]) => <i key={name} style={{ flexGrow: total, background: languageColour(name) }} />)}</div>
        <ul>{languages.map(([name, total]) => (
          <li key={name}><button type="button" onClick={() => onPick({ language: name })}><Language name={name} /><span>{total}</span></button></li>
        ))}</ul>
      </section>}
      {tools.length > 0 && <section>
        <h2>Tools mentioned</h2>
        <ul>{tools.map(([name, total]) => (
          <li key={name}><button type="button" onClick={() => onPick({ technology: name })}>{name}<span>{total}</span></button></li>
        ))}</ul>
      </section>}
    </aside>
  )
}

export function SearchPage() {
  // The URL is the only source of truth, so Back/Forward restore every control.
  const [params, setParams] = useSearchParams()
  const query = params.get('q') || ''
  const mode = modes.find((item) => item.value === params.get('mode')) ?? modes[0]
  const language = params.get('language') || ''
  const technology = params.get('technology') || ''

  const [input, setInput] = useState(query)
  const [response, setResponse] = useState<SearchResponse | null>(null)
  const [languages, setLanguages] = useState<Facet[]>([])
  const [technologies, setTechnologies] = useState<Facet[]>([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    getLanguages().then(setLanguages).catch(() => undefined)
    getTechnologies().then(setTechnologies).catch(() => undefined)
  }, [])
  useEffect(() => { setInput(query) }, [query])
  useEffect(() => {
    setError('')
    if (!query) { setResponse(null); setLoading(false); return }
    const controller = new AbortController()
    setLoading(true)
    search({ q: query, mode: mode.value, language: language || undefined, technology: technology || undefined, top_k: RESULT_LIMIT }, controller.signal)
      .then((result) => { if (!controller.signal.aborted) setResponse(result) })
      .catch((reason: unknown) => { if (!controller.signal.aborted) setError((reason as Error).message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [query, mode.value, language, technology])

  function update(next: Record<string, string>) {
    const nextParams = new URLSearchParams(params)
    Object.entries(next).forEach(([key, value]) => value ? nextParams.set(key, value) : nextParams.delete(key))
    setParams(nextParams)
  }

  const total = response?.results.length ?? 0
  const summary = total >= RESULT_LIMIT ? `Top ${total} results` : `${total} ${total === 1 ? 'result' : 'results'}`

  return (
    <main>
      <div className="band"><div className="wrap">
      <h1 className="visually-hidden">Search results</h1>
      <form className="search-form" role="search" onSubmit={(event) => { event.preventDefault(); if (input.trim()) update({ q: input.trim() }) }}>
        <input type="search" aria-label="Search" value={input} placeholder="Paste the message or describe the problem" onChange={(event) => setInput(event.target.value)} />
        <button type="submit">Search</button>
      </form>
      <div className="controls">
        <label>Method
          <select value={mode.value} onChange={(event) => update({ mode: event.target.value })}>
            {modes.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}
          </select>
        </label>
        <label>Language
          <select value={language} onChange={(event) => update({ language: event.target.value })}>
            <option value="">Any</option>
            {language && !languages.some((facet) => facet.name === language) && <option value={language}>{language}</option>}
            {languages.map((facet) => <option value={facet.name} key={facet.name}>{facet.name} ({facet.count})</option>)}
          </select>
        </label>
        <label>Tool
          <select value={technology} onChange={(event) => update({ technology: event.target.value })}>
            <option value="">Any</option>
            {technology && !technologies.some((facet) => facet.name === technology) && <option value={technology}>{technology}</option>}
            {technologies.map((facet) => <option value={facet.name} key={facet.name}>{facet.name} ({facet.count})</option>)}
          </select>
        </label>
        {(language || technology) && <button type="button" className="text-button" onClick={() => update({ language: '', technology: '' })}>Clear filters</button>}
      </div>
      </div></div>
      <div className="wrap page">
      <p className="summary" role="status">
        {loading ? 'Searching…' : !error && response && query ? <><strong>{summary}.</strong> {mode.description}</> : null}
      </p>

      {error && <div className="notice error"><strong>Search unavailable</strong><p>{error}</p></div>}
      {!loading && !error && query && response && total === 0 && (
        <div className="notice"><strong>No matching questions found.</strong><p>Try just the error name, a different method, or fewer filters.</p></div>
      )}
      {!error && query && total > 0 && (
        <div className={loading ? 'result-layout stale' : 'result-layout'}>
        <div>
          <AiAnswer key={`${query}|${language}|${technology}`} query={query} language={language} technology={technology} />
          <ol className="results">
            {response?.results.map((document) => <Result key={document.doc_id} document={document} query={response.query} />)}
          </ol>
        </div>
        <Breakdown results={response?.results ?? []} onPick={update} />
        </div>
      )}
      </div>
    </main>
  )
}
