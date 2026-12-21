import { useEffect, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { ErrorDemo } from '../components/ErrorDemo'
import { languageColour } from '../components/Language'
import { getLanguages, getTechnologies } from '../services/api'
import type { Facet } from '../types/api'

function FacetLinks({ title, param, facets }: { title: string; param: 'language' | 'technology'; facets: Facet[] }) {
  if (facets.length === 0) return null
  const largest = facets[0].count
  return (
    <section>
      <h2>{title}</h2>
      <ul className="facet-bars">
        {facets.slice(0, 10).map((facet) => (
          <li key={facet.name}>
            <Link to={`/search?${new URLSearchParams({ q: 'error', [param]: facet.name })}`}>
              <span>{facet.name}</span>
              <i aria-hidden="true"><b style={{ width: `${(facet.count / largest) * 100}%`, background: param === 'language' ? languageColour(facet.name) : undefined }} /></i>
              <span>{facet.count}</span>
            </Link>
          </li>
        ))}
      </ul>
    </section>
  )
}

export function HomePage() {
  const [query, setQuery] = useState('')
  const [languages, setLanguages] = useState<Facet[]>([])
  const [technologies, setTechnologies] = useState<Facet[]>([])
  const navigate = useNavigate()

  useEffect(() => {
    getLanguages().then(setLanguages).catch(() => undefined)
    getTechnologies().then(setTechnologies).catch(() => undefined)
  }, [])

  function submit() {
    const trimmed = query.trim()
    if (trimmed) navigate(`/search?q=${encodeURIComponent(trimmed)}`)
  }

  return (
    <main>
      <div className="band home-band">
        <div className="wrap home-top">
          <div>
            <h1>What error are you getting?</h1>
            <form className="search-form" role="search" onSubmit={(event) => { event.preventDefault(); submit() }}>
              <input
                type="search"
                aria-label="Search programming errors and questions"
                placeholder="Paste the error message"
                value={query}
                onChange={(event) => setQuery(event.target.value)}
              />
              <button type="submit">Search</button>
            </form>
            <p>Searches answered Stack Overflow questions and the official MDN and Rust error pages, by exact words and by meaning.</p>
          </div>
          <ErrorDemo />
        </div>
      </div>
      <div className="wrap browse">
        <FacetLinks title="Browse by language" param="language" facets={languages} />
        <FacetLinks title="Browse by tool" param="technology" facets={technologies} />
      </div>
    </main>
  )
}
