# CodeFinder Retrieval Evaluation

Documents: 3331  
Queries: 40  
Judgments: deterministic seed qrels, not expert human judgments.

| Mode | NDCG@10 | MAP | Precision@10 | Recall@10 | F1@10 | Mean latency (ms) | p95 latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| tfidf | 0.7382 | 0.3533 | 0.5750 | 0.1242 | 0.1531 | 109.54 | 144.86 |
| bm25 | 0.7778 | 0.3843 | 0.6075 | 0.1308 | 0.1626 | 114.26 | 191.44 |
| semantic | 0.8078 | 0.4508 | 0.6950 | 0.1485 | 0.1870 | 31.38 | 41.80 |
| hybrid_rrf | 0.8173 | 0.4561 | 0.6975 | 0.1468 | 0.1869 | 168.67 | 232.71 |
| hybrid_weighted | 0.8262 | 0.4720 | 0.7225 | 0.1527 | 0.1955 | 162.60 | 214.19 |
| hybrid_prf | 0.7932 | 0.4577 | 0.6850 | 0.1409 | 0.1785 | 300.56 | 463.35 |

## Limitations

- Seed qrels are deterministic corpus-derived judgments and must not be interpreted as human relevance assessments.
- Evaluation queries include anchor-derived text; this can favor lexical matching and creates a known selection bias.
- For formal claims, independently judge a held-out query set with multiple assessors.
