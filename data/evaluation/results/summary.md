# CodeFinder Retrieval Evaluation

Documents: 3432  
Queries: 40  
Judgments: deterministic seed qrels, not expert human judgments.

| Mode | NDCG@10 | MAP | Precision@10 | Recall@10 | F1@10 | Mean latency (ms) | p95 latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| tfidf | 0.7365 | 0.3527 | 0.5725 | 0.1240 | 0.1528 | 97.64 | 125.16 |
| bm25 | 0.7733 | 0.3786 | 0.5975 | 0.1292 | 0.1601 | 108.35 | 145.95 |
| semantic | 0.8055 | 0.4470 | 0.6875 | 0.1481 | 0.1864 | 23.98 | 32.48 |
| hybrid_rrf | 0.8141 | 0.4521 | 0.6925 | 0.1465 | 0.1865 | 140.73 | 186.42 |
| hybrid_weighted | 0.8237 | 0.4684 | 0.7175 | 0.1525 | 0.1951 | 138.46 | 181.81 |
| hybrid_prf | 0.7929 | 0.4545 | 0.6800 | 0.1410 | 0.1785 | 265.32 | 365.15 |

## Crawled pages (MDN and Rust)

Queries: 24  
Judgments: one right page per question, chosen before running the search; not yet checked by a person.

| Mode | Right page first | In the top 3 | In the top 10 | MRR@10 |
|---|---:|---:|---:|---:|
| tfidf | 0.2500 | 0.5417 | 0.7917 | 0.4208 |
| bm25 | 0.4583 | 0.6667 | 0.7500 | 0.5799 |
| semantic | 0.5417 | 0.6667 | 0.8333 | 0.6226 |
| hybrid_rrf | 0.5833 | 0.7500 | 0.8333 | 0.6701 |
| hybrid_weighted | 0.6250 | 0.7917 | 0.9167 | 0.7194 |
| hybrid_prf | 0.5417 | 0.7083 | 0.8333 | 0.6314 |

## Limitations

- Seed qrels are deterministic corpus-derived judgments and must not be interpreted as human relevance assessments.
- Evaluation queries include anchor-derived text; this can favor lexical matching and creates a known selection bias.
- For formal claims, independently judge a held-out query set with multiple assessors.
