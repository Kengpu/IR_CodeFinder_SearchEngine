import { useEffect, useState } from 'react'
import { getEvaluation } from '../services/api'
import type { EvaluationResponse } from '../types/api'

interface SavedRun {
  metrics?: Record<string, Record<string, number>>
  dataset_documents?: number
  evaluation_query_count?: number
  judgments?: string
  web_queries?: { query_count: number; judgments: string; metrics: Record<string, Record<string, number>> }
}

const modeNames: Record<string, string> = {
  tfidf: 'TF-IDF', bm25: 'BM25', semantic: 'Semantic', hybrid_rrf: 'Hybrid (RRF)',
  hybrid_weighted: 'Hybrid (weighted)', hybrid_prf: 'Hybrid + PRF',
}
interface Column { key: string; label: string; digits: number; lowerIsBetter?: boolean }
const columns: Column[] = [
  { key: 'ndcg@10', label: 'NDCG@10', digits: 3 },
  { key: 'map', label: 'MAP', digits: 3 },
  { key: 'precision@10', label: 'Precision@10', digits: 3 },
  { key: 'recall@10', label: 'Recall@10', digits: 3 },
  { key: 'f1@10', label: 'F1@10', digits: 3 },
  { key: 'latency_p95_ms', label: 'p95 time (ms)', digits: 0, lowerIsBetter: true },
]

const webColumns: Column[] = [
  { key: 'found@1', label: 'Right page first', digits: 3 },
  { key: 'found@3', label: 'In the top 3', digits: 3 },
  { key: 'found@10', label: 'In the top 10', digits: 3 },
  { key: 'mrr@10', label: 'MRR@10', digits: 3 },
]

function MethodTable({ metrics, columns }: { metrics: Record<string, Record<string, number>>; columns: Column[] }) {
  const rows = Object.entries(metrics).sort(([, a], [, b]) => (b[columns[0].key] ?? 0) - (a[columns[0].key] ?? 0))
  const best = (column: Column) => {
    const values = rows.map(([, row]) => row[column.key]).filter((value) => value !== undefined)
    return column.lowerIsBetter ? Math.min(...values) : Math.max(...values)
  }
  return (
    <div className="table-wrap">
      <table>
        <thead><tr><th scope="col">Method</th>{columns.map((column) => <th scope="col" key={column.key}>{column.label}</th>)}</tr></thead>
        <tbody>{rows.map(([name, row]) => (
          <tr key={name}>
            <th scope="row">{modeNames[name] ?? name}</th>
            {columns.map((column) => {
              const value = row[column.key]
              const text = value === undefined ? '–' : value.toFixed(column.digits)
              return <td key={column.key}>{value === best(column) ? <strong>{text}</strong> : text}</td>
            })}
          </tr>
        ))}</tbody>
      </table>
    </div>
  )
}

export function EvaluationPage() {
  const [evaluation, setEvaluation] = useState<EvaluationResponse | null>(null)
  const [error, setError] = useState('')
  useEffect(() => {
    const controller = new AbortController()
    getEvaluation(controller.signal)
      .then((result) => { if (!controller.signal.aborted) setEvaluation(result) })
      .catch((reason: unknown) => { if (!controller.signal.aborted) setError((reason as Error).message) })
    return () => controller.abort()
  }, [])

  const run = evaluation?.metrics as SavedRun | undefined
  const web = run?.web_queries

  return (
    <main className="wrap page">
      <h1>How the search methods compare</h1>
      {!evaluation && !error && <p role="status">Loading…</p>}
      {error && <div className="notice error"><strong>Evaluation unavailable</strong><p>{error}</p></div>}
      {evaluation && !evaluation.available && <div className="notice"><strong>No evaluation run found.</strong><p>{evaluation.message || 'Run the evaluation script first.'}</p></div>}
      {evaluation?.available && <>
        <p>Each method ran the same {run?.evaluation_query_count ?? '–'} test queries over {run?.dataset_documents?.toLocaleString() ?? '–'} documents. The best value in each column is in bold.</p>
        <MethodTable metrics={run?.metrics ?? {}} columns={columns} />
        {run?.judgments && <p className="attribution">Relevance labels: {run.judgments}. Use the scores to compare methods, not as proof of real-world quality.</p>}
        {web && <>
          <h2>Questions about the crawled pages</h2>
          <p>{web.query_count} more questions about MDN and Rust errors. Each has one right page, so the table shows how often that page is found.</p>
          <MethodTable metrics={web.metrics} columns={webColumns} />
          <p className="attribution">Labels: {web.judgments}.</p>
        </>}
      </>}
    </main>
  )
}
