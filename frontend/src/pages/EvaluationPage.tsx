import { useEffect, useState } from 'react'
import { getEvaluation } from '../services/api'
import type { EvaluationResponse } from '../types/api'

interface SavedRun {
  metrics?: Record<string, Record<string, number>>
  dataset_documents?: number
  evaluation_query_count?: number
  judgments?: string
}

const modeNames: Record<string, string> = {
  tfidf: 'TF-IDF', bm25: 'BM25', semantic: 'Semantic', hybrid_rrf: 'Hybrid (RRF)',
  hybrid_weighted: 'Hybrid (weighted)', hybrid_prf: 'Hybrid + PRF',
}
const columns: Array<{ key: string; label: string; digits: number; lowerIsBetter?: boolean }> = [
  { key: 'ndcg@10', label: 'NDCG@10', digits: 3 },
  { key: 'map', label: 'MAP', digits: 3 },
  { key: 'precision@10', label: 'Precision@10', digits: 3 },
  { key: 'recall@10', label: 'Recall@10', digits: 3 },
  { key: 'f1@10', label: 'F1@10', digits: 3 },
  { key: 'latency_p95_ms', label: 'p95 time (ms)', digits: 0, lowerIsBetter: true },
]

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
  const rows = Object.entries(run?.metrics ?? {}).sort(([, a], [, b]) => (b['ndcg@10'] ?? 0) - (a['ndcg@10'] ?? 0))
  const best = (column: typeof columns[number]) => {
    const values = rows.map(([, row]) => row[column.key]).filter((value) => value !== undefined)
    return column.lowerIsBetter ? Math.min(...values) : Math.max(...values)
  }

  return (
    <main className="wrap page">
      <h1>How the search methods compare</h1>
      {!evaluation && !error && <p role="status">Loading…</p>}
      {error && <div className="notice error"><strong>Evaluation unavailable</strong><p>{error}</p></div>}
      {evaluation && !evaluation.available && <div className="notice"><strong>No evaluation run found.</strong><p>{evaluation.message || 'Run the evaluation script first.'}</p></div>}
      {evaluation?.available && <>
        <p>Each method ran the same {run?.evaluation_query_count ?? '–'} test queries over {run?.dataset_documents?.toLocaleString() ?? '–'} documents. The best value in each column is in bold.</p>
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
        {run?.judgments && <p className="attribution">Relevance labels: {run.judgments}. Use the scores to compare methods, not as proof of real-world quality.</p>}
      </>}
    </main>
  )
}
