# CodeFinder Retrieval Evaluation

Documents: 3331  
Queries: 40  
Judgments: deterministic seed qrels, not expert human judgments.

| Mode | NDCG@10 | MAP | Recall@10 | Mean latency (ms) | p95 latency (ms) |
|---|---:|---:|---:|---:|---:|
| tfidf | 0.7123 | 0.3832 | 0.1232 | 198.61 | 270.74 |
| bm25 | 0.7778 | 0.3843 | 0.1308 | 193.28 | 286.18 |
| semantic | 0.8078 | 0.4508 | 0.1485 | 76.66 | 116.90 |
| hybrid_rrf | 0.8173 | 0.4561 | 0.1468 | 456.58 | 1252.91 |
| hybrid_weighted | 0.8262 | 0.4720 | 0.1527 | 413.17 | 740.28 |
| hybrid_prf | 0.7932 | 0.4577 | 0.1409 | 507.15 | 639.10 |

## Limitations

- Seed qrels are deterministic corpus-derived judgments and must not be interpreted as human relevance assessments.
- Evaluation queries include anchor-derived text; this can favor lexical matching and creates a known selection bias.
- For formal claims, independently judge a held-out query set with multiple assessors.
