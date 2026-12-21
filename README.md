# CodeFinder — Developer Error & Solution Search Engine

CodeFinder is an information retrieval system designed to help developers find solutions to programming errors and technical questions. It combines traditional lexical retrieval, semantic search, and hybrid ranking techniques to provide relevant and explainable search results.

The system combines **TF-IDF, BM25, Boolean Retrieval, Sentence Transformers, FAISS, Reciprocal Rank Fusion (RRF), Weighted Fusion, Pseudo-Relevance Feedback (PRF), and Field-Aware Re-ranking**.

The current processed dataset contains **3,798 documents**: **3,192 real Stack Overflow Q&A documents** and **606 official error pages crawled from MDN and the Rust docs**. They cover **21 inferred programming languages** and **28 technologies**. Each document includes its source URL, license information, and author attribution where provided by the Stack Exchange API.

Search results are never hardcoded. The React frontend communicates with the FastAPI backend for every search request, document detail, and related-error view.

## 1. Project Features

### Data Collection and Processing

- Collects real programming questions and answers using the Stack Exchange API.
- Crawls MDN and Rust error pages politely (robots.txt, delays, page limits) and saves their link graph.
- Implements API rate limiting and retry backoff.
- Stores raw API responses as JSONL files for reproducibility.
- Extracts text and code from HTML content.
- Validates document schemas and removes duplicate records.
- Tracks source URLs, license information, and author attribution.

### Text Processing and Indexing

- Uses an identifier-preserving tokenizer that keeps programming terms such as `TypeError`, error codes, operators, file paths, and commands like `npm install` and `pip install`.
- Builds a pickle-based inverted index.
- Stores term frequency, document frequency, term positions, and document lengths.
- Uses SQLite for document metadata.
- Creates language and technology indexes for filtering.

### Lexical Retrieval

- Implements TF-IDF retrieval from scratch.
- Implements BM25 with configurable `k1` and `b` parameters.
- Supports Boolean AND, OR, and NOT operations.
- Supports query filters and search snippets.
- Provides safe HTML highlighting using `<mark>`.

### Semantic Retrieval

- Uses Sentence Transformers to generate document and query embeddings.
- Applies L2 normalization to embeddings.
- Uses FAISS with an inner-product index for cosine similarity search.
- Supports semantic filtering.
- Provides similar-error search.

### Hybrid Retrieval and Ranking

- Reciprocal Rank Fusion (RRF).
- Normalized weighted score fusion.
- Pseudo-Relevance Feedback (PRF) for query expansion.
- Field-aware re-ranking.
- Duplicate result suppression.
- Ranking explanations showing why results are relevant.

### Backend API

The backend is developed using FastAPI and provides the following endpoints:

| Endpoint | Description |
|---|---|
| `/health` | Checks backend health |
| `/search` | Searches programming errors and technical questions |
| `/documents/{id}` | Retrieves document details |
| `/similar/{id}` | Finds similar programming errors |
| `/languages` | Returns available programming languages |
| `/technologies` | Returns available technologies |
| `/evaluation` | Returns search evaluation results |
| `/docs` | Opens interactive Swagger API documentation |

### Frontend

The frontend is developed using React, TypeScript, and Vite.

Implemented features include:

- Multiple search modes.
- Programming language and technology filters.
- Loading, error, and empty states.
- Search result details.
- Code copy functionality.
- Source links and attribution.
- Ranking explanations.
- Related programming errors.
- Search evaluation results table.
- Responsive user interface.

### Evaluation and Analysis

- Evaluation query and relevance judgment preparation.
- NDCG@K calculation.
- Mean Average Precision (MAP).
- Precision@K, Recall@K and F1@K calculation.
- Search latency measurement.
- PRF ablation experiments.
- PageRank analysis.
- HITS analysis.
- Graph reports.
- Embedding model comparison.

## 2. Project Architecture and Documentation

The project includes technical documentation describing the system design, implementation, and evaluation.

| Documentation | Description |
|---|---|
| [Architecture](docs/architecture.md) | System architecture and component relationships |
| [API Contract](docs/api_contract.md) | Backend API endpoints and response formats |
| [Dataset, License, and Attribution](docs/dataset.md) | Dataset sources, licensing, and attribution |
| [Indexing and Text Processing](docs/indexing.md) | Tokenization, normalization, and indexing |
| [Retrieval Algorithms](docs/retrieval.md) | Lexical, semantic, and hybrid retrieval methods |
| [Evaluation Report](docs/evaluation.md) | Evaluation methodology and experimental results |
| [Task Status](docs/task_status.md) | Implementation progress and completed tasks |

## 3. System Requirements

Before installing the project, make sure your environment has:

- Python 3.12 or newer.
- Node.js 22.12 or newer.
- npm.
- Internet access for initial Stack Exchange API and model downloads.
- CPU support. GPU acceleration is optional through the installed PyTorch build.

## 4. Installation

Run the following commands from the project root directory.

### Step 1: Create a Python Virtual Environment

```bash
python -m venv .venv
```

### Step 2: Activate the Virtual Environment

For Windows Git Bash:

```bash
source .venv/Scripts/activate
```

For Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

### Step 3: Install Backend Dependencies

```bash
python -m pip install -r backend/requirements.txt
```

### Step 4: Install Frontend Dependencies

```bash
cd frontend
npm install
cd ..
```

## 5. Build the Dataset and Indexes

The repository already includes generated raw data, processed documents, and index artifacts.

To recreate the dataset and indexes from raw API responses, run the following commands from the project root.

### Step 1: Collect Stack Overflow Questions

```bash
PYTHONPATH=backend python scripts/expand_dataset.py --max-questions 6000 --delay 0.35
```

This collects additional programming questions through the public Stack Exchange API.

The MDN and Rust pages come from the crawler (about 20 minutes, results already included):

```bash
PYTHONPATH=backend python -m app.crawler.web_crawler
PYTHONPATH=backend python -m app.crawler.web_extract
```

### Step 2: Process and Validate the Dataset

```bash
PYTHONPATH=backend python -m app.crawler.extract
```

This extracts, normalizes, validates, and deduplicates the collected documents.

### Step 3: Build the Lexical Index

```bash
PYTHONPATH=backend python scripts/build_index.py
```

This generates the inverted index and SQLite metadata artifacts.

### Step 4: Build Semantic Embeddings

```bash
PYTHONPATH=backend python scripts/build_embeddings.py
```

This downloads or loads the selected Sentence Transformer model and generates aligned FAISS artifacts.

### Step 5: Prepare Evaluation Data

```bash
PYTHONPATH=backend python scripts/prepare_evaluation.py --queries 40 --seeds 100
```

This prepares evaluation queries, seed questions, and relevance judgments.

**Important:** The anonymous Stack Exchange API may return HTTP 429 when too many requests are sent. Do not bypass the API rate limit. Wait and retry using a smaller or resumed collection strategy. Collected records remain traceable.

## 6. Start the Backend

Open a terminal in the project root and run:

```bash
cd backend
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

After starting the backend, the following URLs are available:

| Service | URL |
|---|---|
| Backend API | http://127.0.0.1:8000 |
| Swagger Documentation | http://127.0.0.1:8000/docs |
| Health Check | http://127.0.0.1:8000/health |

### Optional: AI Answers (RAG)

The search page has a **Get an AI answer** button. It gives the best 5 documents to an LLM, which writes a short answer and cites them. Everything else works without it.

1. Copy `.env.example` to `.env`.
2. Paste a Google Gemini key after `LLM_API_KEY=`, or use the Ollama lines for a local model.
3. Restart the backend.

With Gemini, the question and the 5 documents are sent to Google. Do not commit `.env`.

## 7. Start the Frontend

Open a second terminal in the project root.

```bash
cd frontend
npm run dev
```

Open the application in your browser:

http://127.0.0.1:5173

Vite proxies `/api/*` requests to the FastAPI backend.

### Production Build

To create and preview a production build:

```bash
npm run build
npm run preview
```

## 8. Run with Docker

Docker Compose builds a production React image and a FastAPI image. The backend image includes the checked-in lexical and FAISS artifacts, so deployment does not need to run the crawlers or rebuild the indexes. On first startup, Sentence Transformers may download its model; the `model-cache` volume keeps that download for later restarts. The host needs internet access for this first model download.

1. Install and start Docker Desktop.
2. From the project root, optionally create `.env` from `.env.example` and set `LLM_API_KEY` for Gemini. The normal search UI does not require an LLM key.
3. Build and start the services:

```bash
docker compose up --build -d
```

Open `http://localhost:8080`. Use `docker compose logs -f backend` to follow backend startup and `docker compose down` to stop the services. To use a different local port, set `CODEFINDER_PORT` in `.env`.

The frontend and API share one origin; Nginx forwards `/api/*` requests to FastAPI. The backend listens only inside the Compose network. AI answers need a reachable LLM provider; for Ollama in another container or host, set `LLM_BASE_URL` to an address reachable from the backend container.

### Deploy the frontend and API separately

For a hosted demo, the frontend can be built on Vercel from the `frontend` directory and the API can be built on Render from the repository root using `render.yaml`. Set Vercel's `VITE_API_ROOT` environment variable to the Render service URL (for example, `https://codefinder-api.onrender.com`). Then set Render's `CODEFINDER_CORS_ORIGINS` to the Vercel site origin (for example, `https://your-project.vercel.app`). Redeploy both services after setting these values.

Render's Free web service sleeps after 15 minutes without traffic and can take about a minute to wake. Its 512 MB RAM limit may be too small for the Python, PyTorch, and transformer model combination; check the Render logs and `/health` after deploy. If startup reports that the service ran out of memory, the full semantic/hybrid backend needs a larger instance. Do not silently present a lexical-only service as the full project.

## 9. Run Tests

### Backend Tests

From the project root:

```bash
cd backend
pytest -q
```

### Frontend Tests

```bash
cd frontend
npm test
```

### Frontend Production Build

```bash
npm run build
```

### Current Test Results

The current local test run reports:

- **41 backend tests passing.**
- **3 frontend tests passing.**
- Frontend production build completes successfully.

There are two non-failing warnings:

- React Router displays a future-flag warning.
- React logs an `act()` warning caused by an asynchronous state update in `HomePage`.

Neither warning causes the current test suite to fail.

## 10. Run Evaluation

Run the evaluation commands from the project root.

### Complete Evaluation

```bash
PYTHONPATH=backend python scripts/evaluate.py
```

### Graph-Only Evaluation

```bash
PYTHONPATH=backend python scripts/evaluate.py --graph-only
```

### Compare Embedding Models

```bash
PYTHONPATH=backend python scripts/compare_embedding_models.py
```

### Evaluation Output

Evaluation results are saved in the following locations:

| Output | Description |
|---|---|
| `data/evaluation/results/summary.json` | Evaluation metrics in JSON format |
| `data/evaluation/results/summary.md` | Human-readable evaluation report |
| `data/evaluation/results/rankings.json` | Search ranking results |
| `data/evaluation/results/embedding_model_comparison.json` | Embedding model comparison |
| `data/processed/` | Graph and other processed artifacts |

The evaluation metrics are produced by actual execution, not generated placeholders.

**Evaluation limitation:** Current relevance judgments (qrels) are deterministic, corpus-derived seed judgments. They are explicitly identified as not expert human judgments. Independent human assessors are recommended for formal research claims.

## 11. Search Modes

CodeFinder supports seven search modes:

| Mode | Implementation |
|---|---|
| `tfidf` | Log-TF and smoothed IDF, ranked by cosine similarity |
| `bm25` | Robertson–Sparck Jones IDF with configurable `k1` and `b` |
| `boolean` | Explicit and implicit AND, OR, and NOT with parentheses |
| `semantic` | Normalized Sentence Transformer embeddings with FAISS cosine similarity |
| `hybrid_rrf` | BM25 and semantic reciprocal-rank fusion |
| `hybrid_weighted` | Independently normalized weighted score fusion |
| `hybrid_prf` | Top-document query expansion followed by hybrid fusion |

Each search result provides:

- Selected retrieval method.
- Source scores and ranks where applicable.
- Final ranking score.
- Matched terms and field evidence.
- Highlighted search snippet.
- Traceable original source link.

These details help users understand how the system retrieves and ranks programming solutions.

## 12. Security and Data Handling

CodeFinder is designed as a local development and demonstration system.

- No login or registration functionality.
- No owner ID or ownership validation.
- No owner-based authorization.
- API CORS is restricted to local development origins.
- HTML content is cleaned before indexing.
- Highlighting escapes untrusted text.
- Generated pickle files are trusted local build artifacts and must not be loaded from untrusted uploads.
- Run `npm audit` before deployment to check frontend dependency vulnerabilities.

The current npm installation reports dependency-tree audit findings. No forced dependency upgrades have been applied.

## 13. Honest Limitations

Although CodeFinder implements multiple retrieval techniques, some limitations remain.

### Dataset Limitations

The dataset is biased toward configured Stack Overflow tags and questions sorted by votes or activity. Therefore, it may not represent all programming errors or developer questions.

### Error Extraction Limitations

Error extraction and programming language and technology classification use heuristic methods.

In the original collection, only **502 out of 2,725 Stack Overflow documents** contain an `error_message` field. Among these, **160 documents** contain bare labels such as `error:` generated by the extractor's fallback pattern.

The evaluation layer filters these records, but the field can still contain noisy information that affects snippets and re-ranking.

### API Collection Limitations

The anonymous Stack Exchange API has request limits. Large collection tasks may not retrieve every requested question. Collection should respect API limits and use smaller or resumed requests when necessary.

### Evaluation Limitations

The current seed qrels and anchor-derived queries support reproducible engineering comparisons. However, they are not an unbiased human relevance study. Independent relevance judgments are needed for stronger research evaluation.

### Performance Limitations

Semantic search on CPU and initial model loading can be slower than a production GPU-based vector search service. Actual p95 latency measurements are recorded by the evaluation runner.

## 14. Project Summary

CodeFinder demonstrates how different information retrieval techniques can work together to help developers find relevant programming solutions.

By combining lexical retrieval, semantic retrieval, and hybrid ranking, the system supports both exact error matching and meaning-based search.

It also provides explainable ranking, source attribution, related-error discovery, and evaluation tools to help analyze retrieval performance.

The project serves as a practical demonstration of information retrieval concepts using real-world programming questions and answers.

---

**Project:** CodeFinder — Developer Error & Solution Search Engine  
**Technology:** Python, FastAPI, React, TypeScript, FAISS, Sentence Transformers  
**Dataset:** 3,192 Stack Overflow Q&A documents and 606 MDN and Rust error pages
