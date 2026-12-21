import { fireEvent, render, screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { BrowserRouter } from 'react-router-dom'
import { RichText } from './components/RichText'
import { HomePage } from './pages/HomePage'
import { SearchPage } from './pages/SearchPage'

const api = vi.hoisted(() => ({
  getAnswer: vi.fn(),
  getHealth: vi.fn(),
  getLanguages: vi.fn(),
  getTechnologies: vi.fn(),
  search: vi.fn(),
}))
vi.mock('./services/api', () => api)

function withRouter(node: React.ReactNode) {
  return <BrowserRouter>{node}</BrowserRouter>
}

describe('frontend API integration', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    window.history.pushState({}, '', '/')
    api.getHealth.mockResolvedValue({ status: 'ok', lexical_index: true, semantic_index: true, documents: 2725, version: '1.0' })
    api.getLanguages.mockResolvedValue([{ name: 'python', count: 10 }])
    api.getTechnologies.mockResolvedValue([{ name: 'django', count: 4 }])
    api.search.mockResolvedValue({ query: 'TypeError', mode: 'hybrid_rrf', total: 1, metadata: {}, results: [{ doc_id: 'so-1', title: 'TypeError fix', error_message: 'TypeError', description: 'description', solution: 'solution', code_example: null, tags: ['python'], language: 'python', technologies: ['django'], source_url: 'https://stackoverflow.com/questions/1', source_site: 'stackoverflow', score: 0.9, ranking_explanation: { reason: 'matched' }, snippet: 'TypeError', highlighted_snippet: '<mark>TypeError</mark>' }] })
  })

  it('submits the homepage query and navigates to search', () => {
    render(withRouter(<HomePage />))
    const input = screen.getByLabelText(/search programming errors/i)
    fireEvent.change(input, { target: { value: 'TypeError' } })
    fireEvent.submit(input.closest('form')!)
    expect(window.location.pathname).toBe('/search')
    expect(window.location.search).toContain('q=TypeError')
  })

  it('renders live results returned by the API', async () => {
    window.history.pushState({}, '', '/search?q=TypeError')
    render(withRouter(<SearchPage />))
    expect(await screen.findByRole('link', { name: 'TypeError fix' })).toBeInTheDocument()
    expect(screen.getAllByText('TypeError', { selector: 'mark' }).length).toBeGreaterThan(0)
    expect(screen.getByText('Why this result?')).toBeInTheDocument()
    expect(api.search).toHaveBeenCalledWith(expect.objectContaining({ q: 'TypeError' }), expect.any(AbortSignal))
  })

  it('shows a backend failure state', async () => {
    api.search.mockRejectedValueOnce(new Error('Search indexes are unavailable'))
    window.history.pushState({}, '', '/search?q=TypeError')
    render(withRouter(<SearchPage />))
    expect(await screen.findByText('Search unavailable')).toBeInTheDocument()
    expect(screen.getByText('Search indexes are unavailable')).toBeInTheDocument()
  })

  it('asks the AI only on click and links its citations', async () => {
    api.getAnswer.mockResolvedValue({ query: 'TypeError', model: 'm', answer: 'Convert it first [1].', sources: [
      { number: 1, doc_id: 'so-9', title: 'Used page', source_url: 'https://stackoverflow.com/questions/9', cited: true },
      { number: 2, doc_id: 'so-8', title: 'Unused page', source_url: 'https://stackoverflow.com/questions/8', cited: false },
    ] })
    window.history.pushState({}, '', '/search?q=TypeError&language=python')
    render(withRouter(<SearchPage />))
    const button = await screen.findByRole('button', { name: 'Get an AI answer' })
    expect(api.getAnswer).not.toHaveBeenCalled()
    fireEvent.click(button)
    expect(await screen.findByRole('link', { name: '[1]' })).toHaveAttribute('href', '/documents/so-9')
    expect(screen.getByRole('link', { name: 'Used page' })).toBeInTheDocument()
    expect(screen.queryByText('Unused page')).not.toBeInTheDocument()
    expect(api.getAnswer).toHaveBeenCalledWith({ q: 'TypeError', language: 'python', technology: '' }, expect.any(AbortSignal))
  })

  it('keeps the results when the AI is unavailable', async () => {
    api.getAnswer.mockRejectedValue(new Error('AI answers are not set up'))
    window.history.pushState({}, '', '/search?q=TypeError')
    render(withRouter(<SearchPage />))
    fireEvent.click(await screen.findByRole('button', { name: 'Get an AI answer' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('not set up')
    expect(screen.getByRole('link', { name: 'TypeError fix' })).toBeInTheDocument()
  })

  it('restores method and filters from the URL', async () => {
    window.history.pushState({}, '', '/search?q=TypeError&mode=bm25&language=python')
    render(withRouter(<SearchPage />))
    await screen.findByRole('link', { name: 'TypeError fix' })
    expect(screen.getByLabelText('Method')).toHaveValue('bm25')
    expect(api.search).toHaveBeenCalledWith(expect.objectContaining({ mode: 'bm25', language: 'python' }), expect.any(AbortSignal))
  })

  it('renders fenced code with its original indentation', () => {
    const { container } = render(<RichText text={'Use `f`:\n\n```\ndef f():\n return 1\n```'} code={'def f():\n    return 1'} />)
    expect(container.querySelector('pre')?.textContent).toBe('def f():\n    return 1')
    expect(container.textContent).not.toContain('`')
  })
})
