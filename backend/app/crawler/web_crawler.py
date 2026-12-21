"""Focused, polite web crawler for programming-error reference pages (IDX-01/03).

Owner: Tha Bunnaroth (Indexing Engineer).

Complements the Stack Exchange API collector with a real crawl of permitted
documentation sites. Each site has one page per error message, which maps
directly onto the CodeFinder ``Document`` schema:

- MDN JavaScript error reference  (developer.mozilla.org, CC BY-SA 2.5)
- Rust compiler error index        (doc.rust-lang.org, MIT OR Apache-2.0)

Responsible-crawling rules (project criterion "data collection and crawling"):

1. robots.txt is fetched once per host and every URL is checked against it
   before it is requested. If robots.txt cannot be read (other than 404) the
   host is skipped rather than assumed open.
2. One request at a time with a politeness delay of
   ``max(CRAWLER_DELAY_SECONDS, robots Crawl-delay)``; 429/503 responses are
   retried after ``Retry-After`` with a bounded number of attempts.
3. A descriptive User-Agent identifies the crawler.
4. Scope is restricted: a fixed seed per site, a URL pattern for listing and
   document pages, a depth limit, and a page budget. Links outside the scope
   are recorded as graph edges but never fetched.
5. Successful responses are cached on disk (``data/raw/web/html``), so the
   crawl can be replayed offline without re-downloading (``--offline``).
6. Content-hash duplicates (same main text under different URLs) are
   detected during the crawl; near-duplicates are removed later by
   ``extract.deduplicate``.

Outputs (all under ``data/raw/web/``):
    pages.jsonl          one record per fetched page (url, status, depth, hash...)
    skipped.csv          every URL seen but not fetched, with the reason
    edges.csv            every hyperlink found in page content (source -> target)
    crawl_metadata.json  limits, delay, robots status, and fetch statistics
    robots/<host>.txt    the robots.txt that was in force during the crawl

Run:
    cd backend
    python -m app.crawler.web_crawler                 # crawl all sites
    python -m app.crawler.web_crawler --site mdn --max-pages 50
    python -m app.crawler.web_crawler --offline       # replay from cache only
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import time
from collections import Counter, deque
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Optional
from urllib import robotparser
from urllib.parse import parse_qsl, urldefrag, urlencode, urljoin, urlsplit, urlunsplit

from bs4 import BeautifulSoup

from .. import config

USER_AGENT = "CodeFinderBot/1.0 (educational IR course project; polite focused crawler)"
REQUEST_TIMEOUT = 20
MAX_RETRIES = 2
MAX_RETRY_AFTER_SECONDS = 60

# FetchResult.status values that are not HTTP codes.
BLOCKED, UNREACHABLE, UNSUPPORTED = -1, 0, -2

WEB_RAW_DIR = config.RAW_DIR / "web"
HTML_CACHE_DIR = WEB_RAW_DIR / "html"
ROBOTS_DIR = WEB_RAW_DIR / "robots"
PAGES_PATH = WEB_RAW_DIR / "pages.jsonl"
EDGES_PATH = WEB_RAW_DIR / "edges.csv"
SKIPPED_PATH = WEB_RAW_DIR / "skipped.csv"
CRAWL_META_PATH = WEB_RAW_DIR / "crawl_metadata.json"


# ----------------------------------------------------------------------
# Site definitions: seed + scope
# ----------------------------------------------------------------------
@dataclass(frozen=True)
class SiteConfig:
    name: str
    seed: str
    host: str
    listing_re: re.Pattern
    document_re: re.Pattern
    license: str
    max_pages: int = 600
    max_depth: int = 2

    def page_kind(self, url: Optional[str]) -> Optional[str]:
        """Classify a normalized URL as 'listing', 'document', or out of scope."""
        if not url:
            return None
        parts = urlsplit(url)
        if parts.scheme != "https" or parts.netloc != self.host or parts.query:
            return None
        if self.listing_re.fullmatch(parts.path):
            return "listing"
        if self.document_re.fullmatch(parts.path):
            return "document"
        return None


SITES: dict[str, SiteConfig] = {
    "mdn": SiteConfig(
        name="mdn",
        seed="https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Errors",
        host="developer.mozilla.org",
        listing_re=re.compile(r"/en-US/docs/Web/JavaScript/Reference/Errors"),
        document_re=re.compile(r"/en-US/docs/Web/JavaScript/Reference/Errors/[A-Za-z0-9_-]+"),
        license="CC BY-SA 2.5 (Mozilla Contributors, MDN Web Docs)",
        max_pages=200,
    ),
    "rust": SiteConfig(
        name="rust",
        seed="https://doc.rust-lang.org/error_codes/error-index.html",
        host="doc.rust-lang.org",
        listing_re=re.compile(r"/error_codes/(?:error-index|index)\.html"),
        document_re=re.compile(r"/error_codes/E\d{4}\.html"),
        license="MIT OR Apache-2.0 (The Rust Project Developers)",
        max_pages=600,
    ),
}


# ----------------------------------------------------------------------
# URL normalization (same rules as Lab 6)
# ----------------------------------------------------------------------
def normalize_url(href: str, page_url: str) -> Optional[str]:
    """Resolve ``href`` against ``page_url`` and canonicalize it.

    Drops fragments, tracking parameters (utm_*), credentials and non-HTTP
    schemes; lowercases scheme/host; removes a trailing slash on non-root
    paths so ``/Errors/X`` and ``/Errors/X/`` are the same page.
    """
    if not href:
        return None
    href = href.strip()
    if href.lower().startswith(("mailto:", "javascript:", "tel:", "data:")):
        return None
    url, _ = urldefrag(urljoin(page_url, href))
    parts = urlsplit(url)
    if parts.scheme.lower() not in ("http", "https") or not parts.hostname:
        return None
    if parts.username is not None or parts.password is not None:
        return None
    query = [(k, v) for k, v in parse_qsl(parts.query, keep_blank_values=True)
             if not k.lower().startswith("utm")]
    path = parts.path or "/"
    if len(path) > 1 and path.endswith("/"):
        path = path.rstrip("/")
    netloc = parts.hostname.lower() + (f":{parts.port}" if parts.port else "")
    return urlunsplit((parts.scheme.lower(), netloc, path, urlencode(query), ""))


def url_hash(url: str) -> str:
    return hashlib.sha1(url.encode("utf-8")).hexdigest()


def content_hash(text: str) -> str:
    return hashlib.sha1(re.sub(r"\s+", " ", text).strip().lower().encode("utf-8")).hexdigest()


# ----------------------------------------------------------------------
# Polite fetching: robots, delay, retries, disk cache
# ----------------------------------------------------------------------
@dataclass
class FetchResult:
    url: str
    status: int
    html: str = ""
    location: Optional[str] = None
    from_cache: bool = False
    fetched_at: str = ""


class PoliteFetcher:
    """Single-threaded fetcher that enforces robots.txt, delay, and caching.

    ``transport`` is injectable for tests: ``transport(url) -> (status, text,
    headers)``. The default uses ``requests`` without following redirects,
    so every redirect target is re-checked against scope and robots.
    """

    def __init__(self, *, delay: float | None = None, offline: bool = False,
                 cache_dir: Path = HTML_CACHE_DIR, robots_dir: Path = ROBOTS_DIR,
                 transport: Callable[[str], tuple[int, str, dict]] | None = None,
                 sleep: Callable[[float], None] = time.sleep,
                 known_dates: dict[str, str] | None = None):
        self.base_delay = config.CRAWLER_DELAY_SECONDS if delay is None else delay
        self.offline = offline
        self.cache_dir = cache_dir
        self.robots_dir = robots_dir
        self._transport = transport or self._requests_transport
        self._sleep = sleep
        self.known_dates = known_dates or {}
        self._robots: dict[str, Optional[robotparser.RobotFileParser]] = {}
        self.robots_status: dict[str, int | str] = {}
        self._last_request_end = 0.0
        self.stats: Counter = Counter()
        self._session = None

    # -- transport --------------------------------------------------------
    def _requests_transport(self, url: str) -> tuple[int, str, dict]:
        import requests
        if self._session is None:
            self._session = requests.Session()
            self._session.headers.update({"User-Agent": USER_AGENT,
                                          "Accept": "text/html,text/plain;q=0.9"})
        resp = self._session.get(url, timeout=REQUEST_TIMEOUT, allow_redirects=False)
        resp.encoding = resp.encoding if resp.encoding and resp.encoding.lower() != "iso-8859-1" else "utf-8"
        return resp.status_code, resp.text, dict(resp.headers)

    def _wait_turn(self, host: str) -> None:
        delay = max(self.base_delay, self.crawl_delay(host))
        elapsed = time.monotonic() - self._last_request_end
        if elapsed < delay:
            self._sleep(delay - elapsed)

    def _network_get(self, url: str) -> tuple[int, str, dict]:
        host = urlsplit(url).hostname or ""
        for attempt in range(MAX_RETRIES + 1):
            self._wait_turn(host)
            self.stats["network_requests"] += 1
            try:
                status, text, headers = self._transport(url)
            except Exception as exc:  # timeout, DNS, reset: retry a bounded number of times
                self.stats["transport_errors"] += 1
                self.stats[f"error_{type(exc).__name__}"] += 1
                self._last_request_end = time.monotonic()
                if attempt < MAX_RETRIES:
                    self.stats["retries"] += 1
                    self._sleep(self.base_delay * (2 ** (attempt + 1)))
                    continue
                return 0, "", {}
            self._last_request_end = time.monotonic()
            if status in (429, 503) and attempt < MAX_RETRIES:
                self.stats["retries"] += 1
                retry_after = headers.get("Retry-After", "")
                wait = float(retry_after) if retry_after.isdigit() else self.base_delay * (2 ** (attempt + 1))
                self._sleep(min(wait, MAX_RETRY_AFTER_SECONDS))
                continue
            return status, text, headers
        return status, text, headers

    # -- robots.txt -------------------------------------------------------
    def _robots_for(self, host: str) -> Optional[robotparser.RobotFileParser]:
        """Return the parser for ``host``; ``None`` means the host is blocked."""
        if host in self._robots:
            return self._robots[host]
        robots_url = f"https://{host}/robots.txt"
        cache_file = self.robots_dir / f"{host}.txt"
        if self.offline:
            status, text = (200, cache_file.read_text(encoding="utf-8")) if cache_file.exists() else (404, "")
        else:
            status, text, _ = self._network_get(robots_url)
        rp = robotparser.RobotFileParser(robots_url)
        if status == 200:
            # Blank lines do not end a group (RFC 9309), but robotparser thinks they
            # do and would silently drop the rules after them (as on MDN).
            rp.parse([line for line in text.splitlines() if line.strip()])
            self.robots_dir.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(text, encoding="utf-8")
        elif status == 404:
            rp.parse([])  # no robots.txt: everything allowed
        else:
            rp = None    # cannot verify the rules: do not crawl this host
        self._robots[host] = rp
        self.robots_status[host] = status
        return rp

    def allowed(self, url: str) -> bool:
        host = urlsplit(url).hostname or ""
        rp = self._robots_for(host)
        return rp is not None and rp.can_fetch(USER_AGENT, url)

    def crawl_delay(self, host: str) -> float:
        rp = self._robots.get(host)
        value = rp.crawl_delay(USER_AGENT) if rp is not None else None
        return float(value) if value else 0.0

    # -- page fetch -------------------------------------------------------
    def fetch(self, url: str) -> FetchResult:
        cache_file = self.cache_dir / f"{url_hash(url)}.html"
        if cache_file.exists():
            self.stats["cache_hits"] += 1
            # Keep the original download time: a replay is not a new retrieval.
            fetched_at = self.known_dates.get(url) or datetime.fromtimestamp(
                cache_file.stat().st_mtime, timezone.utc).isoformat(timespec="seconds")
            return FetchResult(url, 200, cache_file.read_text(encoding="utf-8"),
                               from_cache=True, fetched_at=fetched_at)
        if not self.allowed(url):
            self.stats["robots_blocked"] += 1
            return FetchResult(url, BLOCKED)
        if self.offline:
            self.stats["offline_cache_miss"] += 1
            return FetchResult(url, 0)
        status, text, headers = self._network_get(url)
        self.stats[f"http_{status}"] += 1
        content_type = next((v for k, v in headers.items() if k.lower() == "content-type"), "text/html")
        if status == 200 and "html" not in content_type.lower():
            self.stats["unsupported_type"] += 1
            return FetchResult(url, UNSUPPORTED)
        if status == 200:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
            cache_file.write_text(text, encoding="utf-8")
        return FetchResult(url, status, text if status == 200 else "",
                           location=headers.get("Location") or headers.get("location"))


# ----------------------------------------------------------------------
# Parsing helpers used during the crawl
# ----------------------------------------------------------------------
def main_content(soup: BeautifulSoup):
    """Return the main content element, excluding site navigation chrome."""
    return soup.select_one("main article") or soup.select_one("main") or soup.body or soup


def extract_links(soup: BeautifulSoup, page_url: str) -> list[tuple[str, str]]:
    """All distinct outgoing links (url, anchor text) from the content area.

    Only content links are used: header/sidebar/footer navigation repeats on
    every page and would dominate PageRank without saying anything about the
    page itself.
    """
    out, seen = [], set()
    for a in main_content(soup).select("a[href]"):
        if a.find_parent(attrs={"aria-labelledby": "feedback"}):
            continue  # MDN's edit/report links are page chrome, not content
        target = normalize_url(a.get("href", ""), page_url)
        if not target or target == page_url or target in seen:
            continue
        seen.add(target)
        out.append((target, a.get_text(" ", strip=True)[:200]))
    return out


# ----------------------------------------------------------------------
# Crawl loop (breadth-first, scoped)
# ----------------------------------------------------------------------
@dataclass
class CrawlResult:
    site: str
    pages: list[dict] = field(default_factory=list)
    edges: list[dict] = field(default_factory=list)
    skipped: dict[str, str] = field(default_factory=dict)  # url -> reason
    stats: Counter = field(default_factory=Counter)


def crawl_site(site: SiteConfig, fetcher: PoliteFetcher, *, max_pages: int | None = None,
               max_depth: int | None = None) -> CrawlResult:
    """Breadth-first crawl of one site within its scope and budget."""
    max_pages = site.max_pages if max_pages is None else max_pages
    max_depth = site.max_depth if max_depth is None else max_depth
    if max_pages < 1 or max_depth < 0:
        raise ValueError("max_pages must be >= 1 and max_depth >= 0")
    seed = normalize_url(site.seed, site.seed)
    if site.page_kind(seed) != "listing":
        raise ValueError(f"seed is not an in-scope listing page: {seed}")

    result = CrawlResult(site=site.name)
    frontier: deque[tuple[str, int]] = deque([(seed, 0)])
    seen_urls = {seed}
    seen_content: dict[str, str] = {}
    attempts = 0

    while frontier and attempts < max_pages:
        url, depth = frontier.popleft()
        attempts += 1
        res = fetcher.fetch(url)
        record = {"site": site.name, "url": url, "status": res.status, "depth": depth,
                  "kind": site.page_kind(url),
                  "fetched_at": res.fetched_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "from_cache": res.from_cache}

        if res.status in (301, 302, 303, 307, 308) and res.location:
            target = normalize_url(res.location, url)
            result.stats["redirects"] += 1
            record["redirect_to"] = target
            result.pages.append(record)
            if target and target not in seen_urls and site.page_kind(target):
                seen_urls.add(target)
                frontier.appendleft((target, depth))
            continue
        if res.status != 200:
            result.stats["failed_or_blocked"] += 1
            result.skipped[url] = {BLOCKED: "disallowed by robots.txt", UNREACHABLE: "unreachable",
                                   UNSUPPORTED: "not an HTML page"}.get(res.status, f"HTTP {res.status}")
            result.pages.append(record)
            continue

        soup = BeautifulSoup(res.html, "html.parser")
        text = main_content(soup).get_text(" ", strip=True)
        chash = content_hash(text)
        record.update({"content_hash": chash, "html_file": f"{url_hash(url)}.html",
                       "title": (soup.title.get_text(strip=True) if soup.title else "")[:300]})
        if chash in seen_content:
            result.stats["duplicates_avoided"] += 1
            record["duplicate_of"] = seen_content[chash]
            result.pages.append(record)
            continue
        seen_content[chash] = url
        result.stats["saved_pages"] += 1
        result.pages.append(record)

        for target, anchor in extract_links(soup, url):
            kind = site.page_kind(target)
            result.edges.append({"source": url, "target": target, "anchor": anchor,
                                 "in_scope": bool(kind)})
            if not kind:
                result.skipped[target] = "out of scope"
            elif target not in seen_urls:
                if depth + 1 > max_depth:
                    result.skipped[target] = "depth limit"
                    result.stats["depth_skipped"] += 1
                    continue
                seen_urls.add(target)
                frontier.append((target, depth + 1))
                result.stats["queued"] += 1
            else:
                result.stats["already_seen_links"] += 1

    for url, _ in frontier:
        result.skipped[url] = "page budget used up"
    result.skipped = {url: why for url, why in result.skipped.items()
                      if why != "depth limit" or url not in seen_urls}
    result.stats["attempts"] = attempts
    result.stats["frontier_remaining"] = len(frontier)
    return result


# ----------------------------------------------------------------------
# Persistence
# ----------------------------------------------------------------------
def save_results(results: list[CrawlResult], fetcher: PoliteFetcher, limits: dict) -> dict:
    WEB_RAW_DIR.mkdir(parents=True, exist_ok=True)
    with PAGES_PATH.open("w", encoding="utf-8") as f:
        for r in results:
            for page in r.pages:
                f.write(json.dumps(page, ensure_ascii=False) + "\n")
    with EDGES_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=["source", "target", "anchor", "in_scope"])
        writer.writeheader()
        for r in results:
            writer.writerows(r.edges)
    with SKIPPED_PATH.open("w", encoding="utf-8", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["site", "url", "reason"])
        for r in results:
            writer.writerows((r.site, url, reason) for url, reason in sorted(r.skipped.items()))
    meta = {
        "crawled_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "user_agent": USER_AGENT,
        "base_delay_seconds": fetcher.base_delay,
        "robots_status": fetcher.robots_status,
        "limits": limits,
        "sites": {r.site: {"seed": SITES[r.site].seed, "license": SITES[r.site].license,
                           "stats": dict(r.stats), "edges": len(r.edges),
                           "skipped": dict(Counter(r.skipped.values()))} for r in results},
        "fetch_stats": dict(fetcher.stats),
    }
    if not fetcher.stats["network_requests"] and CRAWL_META_PATH.exists():
        # A replay from cache must not erase the record of the real crawl.
        live = json.loads(CRAWL_META_PATH.read_text(encoding="utf-8"))
        meta.update({key: live[key] for key in ("crawled_at", "robots_status", "fetch_stats")})
    CRAWL_META_PATH.write_text(json.dumps(meta, indent=2), encoding="utf-8")
    return meta


def run(site_names: list[str], *, max_pages: int | None = None, max_depth: int | None = None,
        offline: bool = False, delay: float | None = None) -> dict:
    known_dates = {}
    if PAGES_PATH.exists():
        with PAGES_PATH.open(encoding="utf-8") as f:
            known_dates = {row["url"]: row["fetched_at"] for row in map(json.loads, f)
                           if row["status"] == 200}
    fetcher = PoliteFetcher(delay=delay, offline=offline, known_dates=known_dates)
    results = []
    for name in site_names:
        site = SITES[name]
        print(f"[crawl] {name}: seed={site.seed}", flush=True)
        res = crawl_site(site, fetcher, max_pages=max_pages, max_depth=max_depth)
        print(f"[crawl] {name}: {dict(res.stats)}", flush=True)
        results.append(res)
    limits = {"max_pages": max_pages or {n: SITES[n].max_pages for n in site_names},
              "max_depth": max_depth if max_depth is not None else {n: SITES[n].max_depth for n in site_names},
              "offline": offline}
    return save_results(results, fetcher, limits)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="CodeFinder focused web crawler")
    parser.add_argument("--site", choices=sorted(SITES), action="append",
                        help="site to crawl (repeatable); default: all")
    parser.add_argument("--max-pages", type=int, default=None, help="page budget per site")
    parser.add_argument("--max-depth", type=int, default=None)
    parser.add_argument("--delay", type=float, default=None, help="seconds between requests")
    parser.add_argument("--offline", action="store_true", help="replay from the HTML cache only")
    args = parser.parse_args(argv)
    meta = run(args.site or sorted(SITES), max_pages=args.max_pages, max_depth=args.max_depth,
               offline=args.offline, delay=args.delay)
    print(json.dumps(meta["fetch_stats"], indent=2))


if __name__ == "__main__":
    main()
