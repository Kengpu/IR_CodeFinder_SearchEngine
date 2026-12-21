# CodeFinder Retrieval Evaluation

Documents: 3331  
Queries: 40  
Judgments: deterministic seed qrels, not expert human judgments.

| Mode | NDCG@10 | MAP | Precision@10 | Recall@10 | F1@10 | Mean latency (ms) | p95 latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| tfidf | 0.7382 | 0.3533 | 0.5750 | 0.1242 | 0.1531 | 105.91 | 141.62 |
| bm25 | 0.7778 | 0.3843 | 0.6075 | 0.1308 | 0.1626 | 110.90 | 154.22 |
| semantic | 0.8078 | 0.4508 | 0.6950 | 0.1485 | 0.1870 | 25.45 | 32.58 |
| hybrid_rrf | 0.8173 | 0.4561 | 0.6975 | 0.1468 | 0.1869 | 145.72 | 185.42 |
| hybrid_weighted | 0.8262 | 0.4720 | 0.7225 | 0.1527 | 0.1955 | 148.81 | 201.19 |
| hybrid_prf | 0.7932 | 0.4577 | 0.6850 | 0.1409 | 0.1785 | 282.85 | 406.22 |

## Crawled pages (MDN and Rust)

Queries: 24  
Judgments: one right page per question, chosen before running the search; not yet checked by a person.

| Mode | Right page first | In the top 3 | In the top 10 | MRR@10 |
|---|---:|---:|---:|---:|
| tfidf | 0.2500 | 0.5417 | 0.7917 | 0.4272 |
| bm25 | 0.4583 | 0.6667 | 0.7500 | 0.5799 |
| semantic | 0.5833 | 0.6667 | 0.8333 | 0.6503 |
| hybrid_rrf | 0.5833 | 0.7500 | 0.8333 | 0.6701 |
| hybrid_weighted | 0.6250 | 0.7917 | 0.9167 | 0.7194 |
| hybrid_prf | 0.5417 | 0.7083 | 0.8333 | 0.6377 |

## Limitations

- Seed qrels are deterministic corpus-derived judgments and must not be interpreted as human relevance assessments.
- Evaluation queries include anchor-derived text; this can favor lexical matching and creates a known selection bias.
- For formal claims, independently judge a held-out query set with multiple assessors.
