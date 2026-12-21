import { Link, NavLink, Outlet } from 'react-router-dom'
import { useHealth } from '../hooks/useHealth'

export function Layout() {
  const health = useHealth()
  return (
    <div className="shell">
      <header className="site-header"><div className="wrap">
        <Link to="/" className="wordmark">CodeFinder</Link>
        <nav aria-label="Main">
          <NavLink to="/" end>Search</NavLink>
          <NavLink to="/evaluation">Evaluation</NavLink>
          <a href="http://127.0.0.1:8000/docs" target="_blank" rel="noreferrer">API</a>
        </nav>
      </div></header>
      <Outlet />
      <footer className="site-footer">
        <p className="wrap">
          {health?.lexical_index
            ? `${health.documents.toLocaleString()} pages indexed. `
            : health !== undefined && 'The search index is not reachable. '}
          Content comes from Stack Overflow, MDN and the Rust docs. Every result links to its source and licence.
        </p>
      </footer>
    </div>
  )
}
