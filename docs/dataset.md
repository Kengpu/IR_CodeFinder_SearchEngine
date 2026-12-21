# Dataset collection and attribution

## Source and collection

The corpus holds **3,798 documents**: 3,192 Stack Overflow Q&A documents and 606 crawled documentation pages.

The Stack Overflow part was collected via the documented Stack Exchange API (`https://api.stackexchange.com/2.3`). Queries covered the configured programming-language and technology tags, sorted by votes/activity. Requests include a User-Agent, obey the API's returned `backoff`, and run with a delay. The anonymous API began returning HTTP 429 near the end of the final expansion; the crawler retained collected responses and skipped failed tail batches.

The first run yielded **2,725 normalized Q&A documents**, from **5,200 collected question bodies and 5,100 answer records**. Each normalized document uses the API's returned canonical question URL; author display names/profile links and `content_license` are retained when present. The solution is the accepted answer when available, otherwise the highest-scored fetched answer. Records without a usable question and answer are dropped.

### Common errors

The first collection took popular questions per tag, not errors, so everyday errors such as `KeyError` were missing. `scripts/collect_errors.py` searches question titles for 135 common errors in 24 languages and tools, and keeps up to 4 top-voted answered questions for each. This added **467 documents** and removed none.

Checks on the added documents: every one has its own Stack Overflow link, a licence and an answer, and none has a duplicate title.

Four problems were found and fixed on the way:

- **Damaged code.** The HTML cleaner decoded code first and removed tags afterwards, so `#include <vector>` became `#include` and HTML examples disappeared. Code is now set aside before cleaning and keeps its spaces. This repaired 1,238 documents.
- **Ignored filter.** The title filter was sent as `intitle`, which this API endpoint ignores. It is now `title`.
- **Missing answers.** Only the first page of answers was read. In the first collection, 5,005 questions have answers but only 2,725 got theirs. The crawler class now reads every page. `scripts/expand_dataset.py`, which made the first collection, still reads one page.
- **Rejected answers.** An accepted answer that readers voted below zero is no longer used as the solution.

About half of the Stack Overflow documents are still general programming questions rather than errors.

The Python documentation was checked as a crawl source and not used: its exception reference says what each error means, but not how to fix it.

## Crawled documentation pages

`backend/app/crawler/web_crawler.py` adds official error pages from two sites. Stack Overflow is still collected through its API, never crawled.

| Site | Seed page | Pages fetched | Documents kept | Licence |
|---|---|---:|---:|---|
| MDN (`developer.mozilla.org`) | JavaScript error reference | 132 | 131 | CC BY-SA 2.5 |
| Rust docs (`doc.rust-lang.org`) | Error codes index | 519 | 475 | MIT OR Apache-2.0 |

The crawl is breadth-first from each seed, limited to that site's error pages, to depth 2 and to a page budget. It reads robots.txt first, waits at least 1.5 seconds between requests, honours `Retry-After`, and retries a failed request at most twice. Of 651 pages, 2 are index pages, 42 have no usable fix or explanation, and 1 is a near-duplicate, which leaves 606 documents.

Files in `data/raw/web/`: `pages.jsonl` (every page, status, depth, date), `edges.csv` (every link), `skipped.csv` (every link not followed, with the reason) and `crawl_metadata.json`. The HTML cache is not in Git; running the crawler recreates it. `data/processed/web_graph_report.json` holds PageRank and HITS over the real hyperlinks.

```bash
cd backend
python -m app.crawler.web_crawler      # about 20 minutes the first time
python -m app.crawler.web_extract      # pages -> documents and link graph
python -m app.crawler.extract          # merge everything into corpus.jsonl
```

A crawl replaces the saved results, so do not run it with a small `--max-pages` unless that is intended.

## License and attribution

Stack Overflow content is distributed under the content license returned by the API (for this snapshot, typically CC BY-SA 4.0). Each record retains `license`, the question's `source_author` and profile URL, the selected answer's `answer_author` and profile URL, and the canonical question source URL. Details pages expose the source and author attribution. If redistributing content, preserve attribution and comply with the applicable CC BY-SA version's share-alike and attribution requirements. The dataset is a research/educational snapshot, not a substitute for reviewing Stack Overflow's current terms and license notices.

The API may omit owner information for deleted/unregistered accounts. In that case the source and license still remain traceable, but no author name is fabricated.

## Validation and statistics

`data/processed/stats.json` is generated from the corpus and records counts by language/technology, validation drops, duplicate counts, and the license note. `data/raw/` stores the raw API questions and answers so extraction can be replayed. To rebuild:

```bash
PYTHONPATH=backend python scripts/expand_dataset.py --max-questions 6000
PYTHONPATH=backend python -m app.crawler.extract
```

The crawler is rate-limited; HTTP 429 responses should be respected and retried later rather than bypassed.

## Known limitations

- Collection is biased toward highly voted/activity-sorted questions, English text, and configured tags.
- Error messages are extracted heuristically; only a subset contains a distinct `error_message` field, while the original problem remains in `description`.
- The corpus covers 21 languages and 28 technologies as inferred from source tags; inferred metadata is not manual annotation.
- The evaluation qrels are deterministic seed judgments anchored to corpus records, not judgments by independent human assessors.
- Stack Exchange API limits and content terms may change. Recheck current terms/licenses before a new crawl or redistribution.

## Provenance

- Source endpoint: `https://api.stackexchange.com/2.3`
- Sites: Stack Overflow (API), MDN and Rust docs (crawled)
- Raw data: `data/raw/stackexchange_raw.jsonl`, `data/raw/stackexchange_answers.jsonl`, `data/raw/web/`
- Processed data: `data/processed/corpus.jsonl`
- Statistics: `data/processed/stats.json`
- License field: per-document `license`
- Attribution fields: `source_author`, `source_author_url`, `answer_author`, `answer_author_url`
