# CodeFinder Retrieval Evaluation

Documents: 3798  
Queries: 40  
Judgments: deterministic seed qrels, not expert human judgments.

| Mode | NDCG@10 | MAP | Precision@10 | Recall@10 | F1@10 | Mean latency (ms) | p95 latency (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|
| tfidf | 0.7287 | 0.3008 | 0.5950 | 0.0846 | 0.1268 | 108.95 | 143.44 |
| bm25 | 0.7916 | 0.3265 | 0.6675 | 0.0929 | 0.1405 | 121.73 | 149.88 |
| semantic | 0.8125 | 0.3994 | 0.7425 | 0.1056 | 0.1586 | 23.77 | 35.99 |
| hybrid_rrf | 0.8354 | 0.3986 | 0.7475 | 0.1045 | 0.1596 | 155.92 | 189.72 |
| hybrid_weighted | 0.8429 | 0.4216 | 0.7675 | 0.1066 | 0.1631 | 158.37 | 193.88 |
| hybrid_prf | 0.8038 | 0.4059 | 0.7425 | 0.1041 | 0.1582 | 309.39 | 580.25 |

## Crawled pages (MDN and Rust)

Queries: 24  
Judgments: one right page per question, chosen before running the search; not yet checked by a person.

| Mode | Right page first | In the top 3 | In the top 10 | MRR@10 |
|---|---:|---:|---:|---:|
| tfidf | 0.2500 | 0.5000 | 0.7917 | 0.4150 |
| bm25 | 0.3750 | 0.6250 | 0.7500 | 0.5167 |
| semantic | 0.4583 | 0.5833 | 0.8333 | 0.5483 |
| hybrid_rrf | 0.5000 | 0.6667 | 0.8333 | 0.5976 |
| hybrid_weighted | 0.5417 | 0.7500 | 0.8750 | 0.6472 |
| hybrid_prf | 0.4583 | 0.5833 | 0.8333 | 0.5569 |

## Limitations

- Seed qrels are deterministic corpus-derived judgments and must not be interpreted as human relevance assessments.
- Evaluation queries include anchor-derived text; this can favor lexical matching and creates a known selection bias.
- For formal claims, independently judge a held-out query set with multiple assessors.
